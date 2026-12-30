"""Find a company even when a local index is incomplete or two pages share a display name."""

import json
from datetime import timedelta

import httpx
import pytest
from sqlalchemy import select

from shafaf_api.db import system_session
from shafaf_api.errors import Problem
from shafaf_api.listing import contains, listing
from shafaf_api.models.public import Company
from shafaf_api.pagination import paginate, paginate_ascending
from shafaf_api.services import companies
from shafaf_api.services.search import OpenSearchSearch, PostgresSearch

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_index_maps_only_public_fields_and_outage_still_finds_exact_company(sessionmaker):
    indexed = []

    def index(request: httpx.Request) -> httpx.Response:
        data = json.loads(request.content)
        if request.method == "PUT":
            indexed.append((request.url.path, data))
            raise httpx.ConnectError("Test index offline")
        assert request.url.path == "/shafaf-companies/_search"
        assert data["_source"] is False
        assert data["size"] == 5
        assert "ک" in data["query"]["multi_match"]["query"]
        return httpx.Response(503)

    async with (
        system_session(sessionmaker) as db,
        httpx.AsyncClient(transport=httpx.MockTransport(index)) as http,
    ):
        search = OpenSearchSearch("https://search.invalid/", http)
        page = await companies.create(
            db,
            name_fa="کارگاه رنگ",
            name_en="Color Workshop",
            aliases=["رنگین کمان"],
            website="https://www.tint.example/path",
            core_company_id="private_company_id",
        )
        await search.index_company(page)
        [(path, fields)] = indexed
        assert path == f"/shafaf-companies/_doc/{page.id}"
        assert fields == {
            "name_fa": page.name_fa,
            "name_en": page.name_en,
            "aliases": page.aliases,
            "domain": "tint.example",
            "search_text": page.search_text,
            "slug": page.slug,
        }
        assert await companies.by_ref(db, "رنگین كمان", search) == (page, [])
        assert await companies.by_ref(db, page.slug, search) == (page, [])
        assert await companies.by_ref(db, page.id, search) == (page, [])


async def test_directory_preserves_rank_and_never_discards_matches_outside_the_index_window(
    sessionmaker, world
):
    ids: list[str] = []

    def index(request: httpx.Request) -> httpx.Response:
        assert json.loads(request.content)["size"] == 500
        return httpx.Response(200, json={"hits": {"hits": [{"_id": i} for i in ids]}})

    async with (
        system_session(sessionmaker) as db,
        httpx.AsyncClient(transport=httpx.MockTransport(index)) as http,
    ):
        search = OpenSearchSearch("https://search.invalid", http)
        pages = select(Company).where(Company.status == "active")
        match = await search.ranked_companies(db, "Design", pages)
        assert not (await db.scalars(match)).all()
        acme = world["companies"]["Acme"]
        ids.extend([world["companies"]["DigiNow"], acme])
        match = await search.ranked_companies(db, "Tools", pages)
        assert [c.id for c in await db.scalars(match)] == ids
        ids[:] = [f"cmp_nonmatching_{n}" for n in range(500)]
        match = await search.ranked_companies(db, "Acme", pages.where(Company.id == acme))
        assert (await db.scalars(match)).one().id == acme


async def test_same_name_disambiguation_and_tied_page_keys_survive_newer_inserts(sessionmaker):
    async with system_session(sessionmaker) as db:
        directory = PostgresSearch()
        pages = [
            await companies.create(
                db,
                name_fa="باران",
                name_en="Rain",
                website=f"https://rain-{n}.example",
                aliases=[f"Cumulus {n}"],
            )
            for n in range(4)
        ]
        assert len({p.slug for p in pages}) == 4
        page, candidates = await companies.by_ref(db, "Rain", directory)
        assert page is None
        assert {c.id for c in candidates} == {p.id for p in pages}
        assert await companies.by_ref(db, "Cumulus 3", directory) == (pages[3], [])
        ids = sorted(c.id for c in pages)
        stmt = select(Company).where(Company.name_en == "Rain")
        moment = pages[0].created_at
        for page in pages:
            page.created_at = moment
        await db.flush()

        async def recent(cursor: str | None):
            return await paginate(
                db, stmt, created_at=Company.created_at, id_=Company.id, limit=2, cursor=cursor
            )

        first, after = await recent(None)
        assert after
        new = await companies.create(db, name_fa="ابر", name_en="Rain")
        new.created_at = moment + timedelta(hours=1)
        await db.flush()
        second, end = await recent(after)
        assert end is None
        assert [p.id for p in (*first, *second)] == list(reversed(ids))
        assert (await recent(None))[0][0].id == new.id

        async def alphabetic(cursor: str | None):
            return await paginate_ascending(
                db,
                stmt.where(Company.name_fa == "باران"),
                key=Company.name_fa,
                id_=Company.id,
                limit=2,
                cursor=cursor,
            )

        first, after = await alphabetic(None)
        assert after
        second, end = await alphabetic(after)
        assert [p.id for p in (*first, *second)] == ids
        assert end is None
        for fetch in (alphabetic, recent):
            with pytest.raises(Problem) as error:
                await fetch("invalid")
            assert error.value.slug == "invalid-cursor"


async def test_directory_counts_all_normalized_matches_and_refuses_cursors_after_a_sort_change(
    sessionmaker,
):
    async with system_session(sessionmaker) as db:
        pages = [await companies.create(db, name_fa=f"کارگاه شماره ۲ ردیف {n}") for n in range(4)]
        await companies.create(db, name_fa="کارگاه شماره ۳")
        stmt = select(Company).where(*contains("شماره٢ كـارگاه", Company.name_fa))

        async def fetch(sort: str, cursor: str | None = None):
            return await listing(
                db,
                stmt,
                sorts={
                    "name": Company.name_fa,
                    "created": Company.created_at,
                    "version": Company.version,
                },
                sort=sort,
                id_=Company.id,
                limit=2,
                cursor=cursor,
            )

        for order in ("name", "-created", "version"):
            first = await fetch(order)
            assert first.total == 4
            assert first.next_cursor
            last = await fetch(order, first.next_cursor)
            assert last.total == first.total
            assert last.next_cursor is None
            assert sorted(r.id for r in (*first.rows, *last.rows)) == sorted(c.id for c in pages)
            with pytest.raises(Problem) as error:
                await fetch(
                    order.removeprefix("-") if order.startswith("-") else "-" + order,
                    first.next_cursor,
                )
            assert error.value.slug == "invalid-cursor"
        with pytest.raises(Problem, match="Invalid cursor"):
            await fetch("name", "bad")
