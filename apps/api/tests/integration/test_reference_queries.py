"""Public reference reads, bounded staff lists and errors used by the typed client."""

import asyncio
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from fastapi import FastAPI
from httpx import AsyncClient
from sqlalchemy import select
from support import REVIEW

from shafaf_api import clock
from shafaf_api.db import system_session
from shafaf_api.models.content import Review
from shafaf_api.models.employer import SummaryText
from shafaf_api.models.moderation import ModerationJob
from shafaf_api.models.stats import AggregateVersion
from shafaf_api.ratelimit import LIMITS

from .test_mcp_and_calculators import publish_cited_summary

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_public_reference_quota_is_server_selected(
    client: AsyncClient, app: FastAPI, world: dict[str, Any], as_user: Callable[..., Any]
) -> None:
    as_user(None)
    paths = app.openapi()["paths"]
    for path in (
        "roles",
        "roles/{role_id}",
        "locations",
        "industries",
        "methodology",
        "transparency",
    ):
        params = paths[f"/v1/{path}"]["get"].get("parameters", [])
        assert "category" not in {p["name"] for p in params}
    directory = await client.get("/v1/roles", params={"limit": 1})
    assert directory.status_code == 200
    assert len(directory.json()["items"]) == 1
    assert directory.headers["RateLimit-Limit"] == str(LIMITS["public_read"][0])
    prices = await client.get("/v1/reference/price-index?from=1405-01&to=1405-02")
    assert prices.status_code == 200
    assert [r["month"] for r in prices.json()["items"]] == ["1405-01", "1405-02"]
    assert prices.headers["RateLimit-Limit"] == str(LIMITS["calculator"][0])
    empty = await client.get("/v1/reference/price-index?from=1406-01")
    assert empty.status_code == 200
    assert empty.json()["items"] == []


async def test_reference_problem_responses_match_the_public_schema(
    client: AsyncClient, app: FastAPI, world: dict[str, Any], as_user: Callable[..., Any]
) -> None:
    as_user(None)
    paths = app.openapi()["paths"]
    for path in ("payroll-rules", "fx-rates", "price-index"):
        responses = paths[f"/v1/reference/{path}"]["get"]["responses"]
        for status in ("422", "429"):
            assert set(responses[status]["content"]) == {"application/problem+json"}
    for path, params, code in (
        ("fx-rates", {"date": "2026-12-14"}, "rate_unavailable"),
        ("payroll-rules", {"year": "1499"}, "ruleset_unavailable"),
    ):
        url = f"/v1/reference/{path}"
        assert "application/problem+json" in paths[url]["get"]["responses"]["404"]["content"]
        missing = await client.get(url, params=params)
        assert missing.status_code == 404
        assert missing.json()["code"] == code
    rate = await client.get("/v1/reference/fx-rates?date=2026-12-13")
    assert rate.status_code == 200
    assert rate.json()["date"] == "2026-12-06"


@pytest.mark.parametrize(
    ("path", "default", "maximum", "field", "newest"),
    [("price-index", 24, 120, "month", "1405-12"), ("aggregates", 20, 100, "version", "dv_20")],
)
async def test_reference_staff_lists_enforce_advertised_page_sizes(
    client: AsyncClient,
    app: FastAPI,
    world: dict[str, Any],
    sessionmaker: Any,
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    path: str,
    default: int,
    maximum: int,
    field: str,
    newest: str,
) -> None:
    url = f"/v1/ops/{path}"
    if path == "aggregates":
        async with system_session(sessionmaker) as session:
            session.add_all(
                AggregateVersion(
                    version=f"dv_{n}",
                    published_at=clock.now() - timedelta(days=20 - n),
                    status="active" if n == 20 else "superseded",
                )
                for n in range(21)
            )
    as_user("usr_sara", scopes=frozenset({"shafaf.companies:read"}))
    assert (await client.get(url)).status_code == 403
    as_user("usr_mod1", scopes=frozenset({"shafaf.reference:write"}))
    assert len(ok(await client.get(url))["items"]) == default
    [first] = ok(await client.get(url, params={"limit": 1}))["items"]
    assert first[field] == newest
    assert ok(await client.get(url, params={"limit": maximum}))["items"][0] == first
    for size in (0, maximum + 1):
        result = await client.get(url, params={"limit": size})
        assert result.status_code == 422
        assert result.json()["errors"][0]["loc"] == ["query", "limit"]
    parameters = app.openapi()["paths"][url]["get"]["parameters"]
    limit = next(p["schema"] for p in parameters if p["name"] == "limit")
    assert (limit["minimum"], limit["maximum"], limit["default"]) == (1, maximum, default)


async def test_summary_report_is_counted_once_and_only_while_visible(
    client: AsyncClient,
    app: FastAPI,
    world: dict[str, Any],
    sessionmaker: Any,
    key: Callable[[], dict[str, str]],
    ok: Callable[..., Any],
) -> None:
    url = f"/v1/companies/{world['slugs']['DigiNow']}/summary"

    async def reports() -> int:
        async with system_session(sessionmaker) as session:
            row = await session.get_one(SummaryText, "sum_privacy")
            return int(row.error_reports)

    assert not ok(await client.get(url))["available"]
    assert (await client.post(url + "/report", headers=key())).status_code == 404
    await publish_cited_summary(world, sessionmaker)
    assert ok(await client.get(url))["available"]
    assert await reports() == 0
    headers = key()
    for _ in range(2):
        assert ok(await client.post(url + "/report", headers=headers), 202) == {
            "status": "received"
        }
    assert await reports() == 1
    results = await asyncio.gather(*(client.post(url + "/report", headers=key()) for _ in range(3)))
    assert all(result.status_code == 202 for result in results)
    assert await reports() == 4
    async with system_session(sessionmaker) as session:
        source = await session.get_one(Review, "rev_privacy_0")
        source.status = "withdrawn"
    assert not ok(await client.get(url))["available"]
    for language in ("en", "fa"):
        missing = await client.post(url + "/report", headers={**key(), "Accept-Language": language})
        assert missing.status_code == 404
        assert missing.json()["code"] == "summary_not_found"
        assert missing.json()["title"].isascii() == (language == "en")
        assert "Cited passage" not in missing.text
    assert await reports() == 4
    operation = app.openapi()["paths"]["/v1/companies/{slug}/summary/report"]["post"]
    assert "application/problem+json" in operation["responses"]["404"]["content"]


async def test_review_preconditions_match_the_documented_edit_contract(
    client: AsyncClient,
    app: FastAPI,
    world: dict[str, Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
) -> None:
    slug = world["slugs"]["DigiNow"]
    created = ok(
        await client.post(f"/v1/companies/{slug}/reviews", json=REVIEW, headers=key()), 201
    )
    path = f"/v1/reviews/{created['id']}"
    patch = {"pros": "The team documented a clear first week plan for each new colleague."}
    assert (await client.patch(path, json=patch)).status_code == 428
    version = {"If-Match": '"1"'}
    assert ok(await client.patch(path, json=patch, headers=version))["version"] == 2
    assert (await client.patch(path, json=patch, headers=version)).status_code == 412
    for route in ("reviews/{review_id}", "interviews/{interview_id}"):
        responses = app.openapi()["paths"][f"/v1/{route}"]["patch"]["responses"]
        for status in ("412", "428"):
            assert "application/problem+json" in responses[status]["content"]


@pytest.mark.parametrize("tag", ['"older-version"', 'W/"1"', '"01"'])
async def test_review_edit_requires_the_owners_exact_etag_before_replacing_text(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    sessionmaker: Any,
    tag: str,
) -> None:
    slug = world["slugs"]["DigiNow"]
    response = await client.post(f"/v1/companies/{slug}/reviews", json=REVIEW, headers=key())
    item_id = ok(response, 201)["id"]
    current = response.headers["ETag"]
    assert current == '"1"'
    url = f"/v1/reviews/{item_id}"
    changes = {"pros": "The new starter handbook makes the handover straightforward."}
    as_user("usr_other")
    foreign = await client.patch(url, headers={"If-Match": tag}, json=changes)
    assert foreign.status_code == 404
    assert "current_version" not in foreign.json()
    as_user("usr_sara")
    conflict = await client.patch(url, headers={"If-Match": tag}, json=changes)
    assert conflict.status_code == 412
    assert conflict.json()["current_version"] == 1
    async with system_session(sessionmaker) as session:
        row = await session.get_one(Review, item_id)
        assert (row.pros, row.version) == (REVIEW["pros"], 1)
        jobs = await session.scalars(
            select(ModerationJob).where(ModerationJob.target_id == item_id)
        )
        assert [(job.kind, job.status) for job in jobs] == [("initial", "queued")]
    accepted = await client.patch(url, headers={"If-Match": current}, json=changes)
    assert ok(accepted)["pros"] == changes["pros"]
    assert accepted.headers["ETag"] == '"2"'
