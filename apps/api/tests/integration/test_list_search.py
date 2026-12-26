"""The companies are searched, filtered, sorted and counted over the whole stock, not over one page:
a record behind 130 others is found in every spelling, by its own organisation only."""

from datetime import UTC, datetime
from typing import Any

import pytest
from httpx import AsyncClient

from shafaf_api.db import system_session
from shafaf_api.models.public import Company, RoleRef
from shafaf_api.services import companies

from .test_mcp_and_calculators import Mcp, mcp  # noqa: F401 - fixture

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
OLD = datetime(2026, 1, 1, tzinfo=UTC)
# one record, typed as people type: half-space or none, Arabic letters, Persian digits, a part of a word
SPELLINGS = (
    "نرم‌افزار",
    "نرم افزار",
    "نرمافزار",
    "ارشد نرم",
    "react",
    "REACT 12",
    "ری‌اکت ۱۲",
    "كارشناس",
    "افزا",
)
TITLE = "کارشناس ارشد نرم‌افزار React ری‌اکت ۱۲"


async def every_page(client: AsyncClient, path: str, **params: Any) -> list[dict[str, Any]]:
    """All rows by following the cursor; every page but the last is full."""
    rows: list[dict[str, Any]] = []
    cursor = None
    while True:
        query = {**params, "limit": 50} | ({"cursor": cursor} if cursor else {})
        response = await client.get(path, params=query)
        assert response.status_code == 200, response.text
        page = response.json()
        rows += page["items"]
        cursor = page["next_cursor"]
        if cursor is None:
            assert page["total"] == len(rows) == len({r["id"] for r in rows})
            return rows
        assert len(page["items"]) == 50


async def refused(client: AsyncClient, path: str) -> None:
    """Odd input is an empty result or a clear refusal, never a fault of the server."""
    for q in ("%", "_", "\\", "'; --", "\x00", "\u200c", "((", "😀", " "):
        assert (await client.get(path, params={"q": q})).status_code in (200, 400, 422), q
    for cursor in ("x", "W10", "WyJhIiwxLCJiIl0", "٣"):
        assert (await client.get(path, params={"cursor": cursor})).status_code == 400, cursor


@pytest.fixture
async def stock(sessionmaker: Any) -> None:
    async with system_session(sessionmaker) as session:
        for n in range(131):
            made = await companies.create(
                session,
                name_fa="نرم‌افزار آرمان" if n == 0 else f"فروشگاه {n:03d}",
                name_en=f"Arman React {n}" if n == 0 else f"Store {n:03d}",
                website=f"https://c{n:03d}.example",
                industry="software" if n % 2 == 0 else "retail",
                size_band="50-199" if n % 3 == 0 else "1000+",
                cities=["tehran", "rasht"] if n % 5 == 0 else ["yazd"],
            )
            if n % 2 == 0:
                made.rating_cache = {"overall": 4.0}


async def test_a_name_search_keeps_the_other_filters_and_has_more_than_one_page(
    client: AsyncClient, stock: None
) -> None:
    path = "/v1/companies"
    for q in ("نرم‌افزار آرمان", "نرم افزار ارمان", "ارمان", "react", "REACT", "c000.example"):
        found = (await client.get(path, params={"q": q})).json()
        assert found["items"][0]["name_en"] == "Arman React 0", q
    stores = await every_page(client, path, q="فروشگاه")
    assert len(stores) == 130
    some = await every_page(
        client, path, q="فروشگاه", industry="software", city="rasht", size="50-199"
    )
    assert {c["name_en"] for c in some} == {"Store 030", "Store 060", "Store 090", "Store 120"}
    assert await every_page(client, path, q="فروشگاه", industry="software", rated="false") == []


@pytest.mark.parametrize("search", [None, "فروشگاه"])
async def test_directory_returns_to_page_five_and_then_first_without_changing_filters(
    client: AsyncClient, stock: None, search: str | None
) -> None:
    filters: dict[str, Any] = {
        "city": "yazd",
        "industry": "software",
        "size": "1000+",
        "rated": "true",
        "limit": 5,
    }
    if search:
        filters["q"] = search

    async def load(cursor: str | None) -> dict[str, Any]:
        response = await client.get(
            "/v1/companies", params={**filters, **({"cursor": cursor} if cursor else {})}
        )
        assert response.status_code == 200
        return response.json()

    pages = [await load(None)]
    for _ in range(5):
        assert pages[-1]["next_cursor"]
        pages.append(await load(pages[-1]["next_cursor"]))
    assert pages[0]["has_previous"] is False
    assert pages[1]["has_previous"] is True
    assert pages[1]["previous_cursor"] is None
    assert len({item["id"] for page in pages for item in page["items"]}) == 30
    assert await load(pages[-1]["previous_cursor"]) == pages[4]
    previous = pages[-1]
    for expected in reversed(pages[:-1]):
        previous = await load(previous["previous_cursor"])
        assert previous == expected
    assert await load(None) == pages[0]


async def test_browsing_filters_and_counts_over_all_pages(client: AsyncClient, stock: None) -> None:
    path = "/v1/companies"
    assert len(await every_page(client, path)) == 131
    rated = await every_page(client, path, rated="true", city="yazd")
    assert len(rated) == len([n for n in range(131) if n % 2 == 0 and n % 5])
    await refused(client, path)
    assert (await client.get(path, params={"size": "7"})).status_code == 422


async def test_the_search_over_all_products_finds_companies_and_titles_and_no_report(
    client: AsyncClient,
    stock: None,
    mcp: Mcp,  # noqa: F811
) -> None:
    async def search(q: str, **more: Any) -> dict[str, Any]:
        result = await mcp.call("search_records", q=q, **more)
        assert not result.get("isError"), result
        return dict(result["structuredContent"])

    both = "shafaf.companies:read shafaf.salaries:read"
    mcp.act(agent="resana.search", scope=both)
    for q in (
        "نرم‌افزار آرمان",
        "نرم افزار ارمان",
        "نرمافزار ارمان",
        "ارمان react",
        "REACT آرمان",
        "c000.example",
    ):
        found = await search(q)
        assert [i["title"] for i in found["items"]] == ["نرم‌افزار آرمان"], q
        assert found["total"] == 1, q
    item = found["items"][0]
    assert set(item) == {"id", "kind", "title", "note", "url"}
    assert item["kind"] == "company"
    slug = item["url"].rsplit("/companies/", 1)[1]
    assert (await client.get(f"/v1/companies/{slug}")).json()["id"] == item["id"]
    many = await search("فروشگاه", limit=5)
    assert many["total"] >= 130
    assert len(many["items"]) == 5
    nothing = {"total": 0, "items": []}
    assert await search("آرمان قناری") == nothing
    assert await search("\u200c\u200c") == nothing
    mcp.act(agent="resana.search", scope="shafaf.salaries:read")
    assert all(i["kind"] == "role" for i in (await search("react"))["items"])
    mcp.act(agent="resana.search", scope="shafaf.contributions:read")
    assert await search("react") == nothing


async def test_preview_preserves_an_exact_role_behind_many_similar_companies(
    sessionmaker: Any,
    mcp: Mcp,  # noqa: F811
) -> None:
    async with system_session(sessionmaker) as session:
        session.add(
            RoleRef(
                id="role_cabin42",
                slug="cabin-42",
                title_fa="کابین ４２",
                title_en="ＣＶ４２",
                family="engineering",
                taxonomy_version="test",
            )
        )
        for index in range(9):
            session.add(
                Company(
                    id=f"cmp_cabin{index}",
                    slug=f"cabin-provider-{index}",
                    name_fa=f"کابین ۴۲ پرداز {index}",
                    status="active" if index else "hidden",
                )
            )

    async def preview(q: str, limit: int) -> dict[str, Any]:
        result = await mcp.call("search_records", q=q, limit=limit)
        assert not result.get("isError"), result
        return dict(result["structuredContent"])

    mcp.act(agent="resana.search", scope="shafaf.companies:read shafaf.salaries:read")
    english = await preview("cv42", 1)
    assert english["total"] == 1
    role = english["items"][0]
    assert set(role) == {"id", "kind", "title", "note", "url"}
    assert role["id"] == "role_cabin42"
    assert role["url"].endswith("/salaries/cabin-42")
    for q in ("کابین 42", "ك\u0670ابےن ٤٢", "کابین۴۲"):
        page = await preview(q, 6)
        assert page["total"] == 9
        assert len(page["items"]) == 6
        assert page["items"][0] == role
        assert await preview(q, 1) == {"total": 9, "items": [role]}
    # Equally relevant partial names should also surface both public directories.
    mixed = await preview("کابین", 2)
    assert {row["kind"] for row in mixed["items"]} == {"company", "role"}
    mcp.act(agent="resana.search", scope="shafaf.companies:read")
    companies_only = await preview("کابین 42", 10)
    assert companies_only["total"] == 8
    assert {r["id"] for r in companies_only["items"]} == {f"cmp_cabin{n}" for n in range(1, 9)}
    assert await preview("cv42", 1) == {"total": 0, "items": []}


async def test_company_filters_reach_beyond_first_500_matches(
    client: AsyncClient, sessionmaker: Any
) -> None:
    async with system_session(sessionmaker) as session:
        session.add_all(
            [
                Company(
                    id=f"cmp_window{n:04d}",
                    slug=f"window-{n:04d}",
                    name_fa=f"شرکت نمونه {n:04d}",
                    search_text="windowtest",
                    industry="software" if n == 502 else "retail",
                )
                for n in range(503)
            ]
        )
    path = "/v1/companies"
    tail = await client.get(path, params={"q": "windowtest", "cursor": "501"})
    assert tail.status_code == 200
    assert tail.json()["total"] == 503
    assert len(tail.json()["items"]) == 2
    filtered = await client.get(path, params={"q": "windowtest", "industry": "software"})
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["slug"] == "window-0502"


async def test_role_search_respects_requested_limit_and_orders_exact_matches_first(
    client: AsyncClient, world: dict[str, Any]
) -> None:
    names = await client.get("/v1/roles", params={"q": "engineer", "limit": 1})
    assert len(names.json()["items"]) == 1
    exact = await client.get("/v1/roles", params={"q": "برنامه نویس", "limit": 1})
    assert exact.json()["items"][0]["slug"] == "software-engineer"
    assert "برنامه نویس" in exact.json()["items"][0]["aliases"]


async def test_location_directory_includes_provinces_beyond_autocomplete(
    client: AsyncClient,
) -> None:
    from shafaf_common.taxonomy import CITIES, PROVINCES, REMOTE_LOCATIONS

    rows = (await client.get("/v1/locations")).json()["items"]
    ids = {item["id"] for item in rows}
    assert {f"city:{slug}" for slug in CITIES} <= ids
    assert {f"province:{slug}" for slug in PROVINCES} <= ids
    assert REMOTE_LOCATIONS.keys() <= ids
