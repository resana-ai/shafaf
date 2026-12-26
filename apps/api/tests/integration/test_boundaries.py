"""The data boundaries: what the database refuses, what no response contains, what the contract forbids."""

import json
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select, text

from shafaf_api import clock
from shafaf_api.db import PUBLIC, scoped, system_session, tenant_session
from shafaf_api.models.contributions import ContributorLink, SalarySubmission
from shafaf_api.models.platform import OutboxEvent
from shafaf_api.platform.fake import FakePlatform
from shafaf_api.services.contributors import Contributors
from shafaf_api.settings import get_settings

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
INTERNAL = {"Authorization": "Bearer internal-test-token"}
BODY = {
    "location": "city:shiraz",
    "experience_band": "3-5",
    "employment_type": "full_time",
    "pay_period": "monthly",
    "base_net": {"amount": 420_000_000, "currency": "IRR"},
    "entered_unit": "toman",
    "pay_delay": "sometimes",
}


async def test_the_statistics_session_cannot_read_any_individual_table(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    sessionmaker: Any,
    key: Callable[[], dict[str, str]],
    ok: Callable[..., Any],
) -> None:
    as_user("usr_sara")
    ok(
        await client.post(
            "/v1/salary-submissions",
            json={**BODY, "role_id": world["roles"]["frontend-developer"]},
            headers=key(),
        ),
        202,
    )
    async with tenant_session(sessionmaker, PUBLIC) as session:
        assert (await session.scalar(text("SELECT count(*) FROM salary_submissions"))) == 1
    async with tenant_session(sessionmaker, PUBLIC, scope="stats") as session:
        for table in (
            "salary_submissions",
            "unlock_grants",
            "reviews",
            "interview_experiences",
            "contributor_links",
            "moderation_cases",
            "user_settings",
        ):
            assert (await session.scalar(text(f"SELECT count(*) FROM {table}"))) == 0, table
        # the one table the public path may read is there (and empty until analytics publishes)
        assert (await session.scalar(text("SELECT count(*) FROM aggregate_cells"))) == 0


async def test_contributor_links_are_only_readable_in_a_link_session(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    sessionmaker: Any,
    key: Callable[[], dict[str, str]],
    ok: Callable[..., Any],
) -> None:
    as_user("usr_sara")
    ok(
        await client.post(
            "/v1/salary-submissions",
            json={**BODY, "role_id": world["roles"]["frontend-developer"]},
            headers=key(),
        ),
        202,
    )
    async with tenant_session(sessionmaker, PUBLIC) as session:
        assert (
            await session.scalar(select(ContributorLink.contributor_hash).limit(1))
        ) is None  # not even a public session sees them
        async with scoped(session, "link"):
            assert (
                await session.scalar(text("SELECT count(*) FROM contributor_links"))
            ) >= 2  # the salary and the access pseudonym
    async with tenant_session(sessionmaker, PUBLIC) as session:
        rows = (await session.scalars(select(SalarySubmission))).all()
    assert len(rows) == 1
    assert "usr_sara" not in json.dumps([r.contributor_hash for r in rows])
    # and the sealed link opens only with the vault key
    contributors = Contributors(get_settings())
    pseudonym = contributors.hash("usr_sara", "salary")
    async with tenant_session(sessionmaker, PUBLIC) as session:
        assert await contributors.user_of(session, pseudonym) == "usr_sara"
        async with scoped(session, "link"):
            sealed = await session.scalar(
                select(ContributorLink.user_id_enc).where(
                    ContributorLink.contributor_hash == pseudonym
                )
            )
    assert sealed
    assert "usr_sara" not in sealed


async def test_pseudonyms_differ_per_purpose_so_tables_cannot_be_joined(sessionmaker: Any) -> None:
    contributors = Contributors(get_settings())
    hashes = {
        p: contributors.hash("usr_sara", p)
        for p in ("salary", "review", "interview", "vote", "report", "access")
    }
    assert len(set(hashes.values())) == 6
    assert all("usr_sara" not in h for h in hashes.values())
    assert contributors.hash("usr_sara", "salary") != contributors.hash("usr_omid", "salary")


async def test_internal_endpoints_refuse_users_and_the_export_carries_no_user_id(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    sessionmaker: Any,
    ok: Callable[..., Any],
    add_accepted: Callable[..., Any],
) -> None:
    role = world["roles"]["frontend-developer"]
    await add_accepted(role, 3)
    as_user("usr_sara")
    assert (await client.get("/internal/v1/exports/accepted")).status_code in (401, 403)
    assert (
        await client.put("/internal/v1/aggregates/dv_hack00000001", json={"cells": []})
    ).status_code in (401, 403)
    exported = ok(await client.get("/internal/v1/exports/accepted", headers=INTERNAL))
    assert len(exported["items"]) == 3
    dump = json.dumps(exported)
    assert "usr_" not in dump
    assert "seed0000" not in dump
    assert set(exported["items"][0]) == {
        "id",
        "contributor",
        "role_id",
        "company_id",
        "industry",
        "size_band",
        "location",
        "experience_band",
        "period",
        "currency",
        "base_net",
        "base_gross",
        "verification",
        "employment_type",
    }


async def test_the_api_refuses_a_cell_that_breaks_the_policy_floors(
    client: AsyncClient, world: dict[str, Any], ok: Callable[..., Any]
) -> None:
    role = world["roles"]["frontend-developer"]
    good = {
        "cell_key": "k",
        "series": "reported",
        "basis": "real",
        "pay": "net",
        "currency": "IRR",
        "level": "city",
        "role_id": role,
        "location": "city:shiraz",
        "experience_band": "3-5",
        "p25": None,
        "p50": 450_000_000,
        "p75": None,
        "n_bucket": "5-9",
        "confidence": "low",
        "trend": [],
        "histogram": [],
    }
    bad_cells = [
        {**good, "n_bucket": "4"},
        {**good, "p25": 400_000_000, "p75": 500_000_000},
        {**good, "p50": 452_345_678},
        {**good, "n_bucket_exact": 7},
        {**good, "trend": [{"year": 1405, "season": 1, "p50": 1, "n_bucket": "5-9", "n": 6}]},
    ]
    for index, cell in enumerate(bad_cells):
        response = await client.put(
            f"/internal/v1/aggregates/dv_BAD0000000{index}",
            json={"cells": [cell]},
            headers=INTERNAL,
        )
        assert response.status_code == 422, (cell, response.text)
    assert (
        await client.put(
            "/internal/v1/aggregates/dv_GOOD00000001", json={"cells": [good]}, headers=INTERNAL
        )
    ).status_code == 200


async def test_benchmark_updated_is_thin_keyed_by_cell_and_only_for_changed_cells(
    client: AsyncClient, world: dict[str, Any], sessionmaker: Any, publish_cell: Callable[..., Any]
) -> None:
    role = world["roles"]["frontend-developer"]
    await publish_cell(role_id=role, version="dv_AAAA00000001")
    await publish_cell(role_id=role, version="dv_AAAA00000002")  # identical figures: no event
    await publish_cell(role_id=role, version="dv_AAAA00000003", p50=550_000_000)  # moved: an event
    async with system_session(sessionmaker) as session:
        rows = (
            await session.scalars(
                select(OutboxEvent)
                .where(OutboxEvent.topic == "shafaf.benchmark")
                .order_by(OutboxEvent.created_at)
            )
        ).all()
    events = [json.loads(r.payload) for r in rows]
    assert [e["data"]["data_version"] for e in events] == [
        "dv_AAAA00000001",
        "dv_AAAA00000001",
        "dv_AAAA00000003",
        "dv_AAAA00000003",
    ]  # real + nominal each time
    assert all(
        r.key == e["data"]["cell_key"] for r, e in zip(rows, events, strict=True)
    )  # the Kafka key makes the topic compactable
    for event in events:
        assert set(event["data"]) == {
            "cell_key",
            "role_id",
            "location",
            "experience_band",
            "basis",
            "n_bucket",
            "data_version",
        }
        assert "p50" not in json.dumps(event)
        assert "450000000" not in json.dumps(event)


async def test_no_event_schema_can_carry_a_person_an_amount_or_a_text() -> None:
    from shafaf_api.events.catalog import EVENTS

    forbidden = {
        "user_id",
        "contributor_hash",
        "pseudonym",
        "email",
        "phone",
        "name",
        "text",
        "body",
        "pros",
        "cons",
        "amount",
        "p25",
        "p50",
        "p75",
        "base_net",
        "base_gross",
        "salary",
    }
    for event_type, model in EVENTS.items():
        assert not forbidden & set(model.model_fields), event_type


async def test_dsr_delete_removes_links_first_then_contributions_and_reports_the_result(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    sessionmaker: Any,
    platform: FakePlatform,
    key: Callable[[], dict[str, str]],
    ok: Callable[..., Any],
) -> None:
    from shafaf_api.events.consumer import handle
    from shafaf_api.events.handlers import HANDLERS
    from shafaf_common.cloudevents import dumps, make_event

    as_user("usr_sara")
    ok(
        await client.post(
            "/v1/salary-submissions",
            json={**BODY, "role_id": world["roles"]["frontend-developer"]},
            headers=key(),
        ),
        202,
    )
    ok(
        await client.post(
            "/v1/me/settings".replace("/me/settings", "/role-suggestions"),
            json={"title": "نقش تازه"},
            headers=key(),
        ),
        202,
    )
    raw = dumps(
        make_event(
            type="core.dsr.requested",
            source="https://core.test",
            subject="dsr_1",
            event_id="evt_dsr_1",
            data={
                "dsr_id": "dsr_1",
                "kind": "delete",
                "subject": {"user_id": "usr_sara", "emails": [], "phones": []},
                "products": ["shafaf"],
            },
        )
    )
    access = dumps(
        make_event(
            type="core.dsr.requested",
            source="https://core.test",
            subject="dsr_0",
            event_id="evt_dsr_0",
            data={
                "dsr_id": "dsr_0",
                "kind": "access",
                "subject": {"user_id": "usr_sara", "emails": [], "phones": []},
                "products": ["shafaf"],
            },
        )
    )
    assert await handle(sessionmaker, platform, HANDLERS, access) is True
    exported = platform.dsr_results.pop(0)
    assert exported["summary"]["items"]["salaries"] == 1
    assert exported["export_file_id"] in platform.documents
    assert await handle(sessionmaker, platform, HANDLERS, raw) is True
    assert await handle(sessionmaker, platform, HANDLERS, raw) is False  # idempotent
    assert platform.dsr_results[0]["status"] == "completed"
    assert platform.dsr_results[0]["summary"]["deleted"]["salaries"] == 1
    async with system_session(sessionmaker) as session:
        assert (await session.scalar(text("SELECT count(*) FROM salary_submissions"))) == 0
        assert (await session.scalar(text("SELECT count(*) FROM contributor_links"))) == 0
        assert (await session.scalar(text("SELECT count(*) FROM unlock_grants"))) == 0
    assert ok(await client.get("/v1/me/access"))["level"] == "public"
    _ = clock
