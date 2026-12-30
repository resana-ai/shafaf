"""Real Shafaf ingest and analytics clients wired through ASGI with a private PostgreSQL store."""

import asyncio
from collections.abc import AsyncIterator
from datetime import timedelta
from typing import Any

import pytest
from alembic import command
from fastapi import FastAPI
from httpx import ASGITransport, HTTPStatusError
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine
from support import REVIEW

from shafaf_analytics.api import InternalApi as Analytics
from shafaf_api import clock
from shafaf_api.db import system_session
from shafaf_api.models.contributions import SalarySubmission
from shafaf_api.models.stats import AdvertisedSalary
from shafaf_common.cloudevents import dumps, make_event
from shafaf_ingest.api import InternalApi
from shafaf_ingest.consumer import Handlers
from shafaf_ingest.migrate import config
from shafaf_ingest.store import Store

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture(scope="module")
def ingest_schema(database_urls: tuple[str, str]) -> str:
    owner = database_urls[0]
    command.upgrade(config(owner), "head")
    return owner


@pytest.fixture
async def pipeline(ingest_schema: str, app: FastAPI) -> AsyncIterator[tuple[Handlers, Analytics]]:
    engine = create_async_engine(
        ingest_schema, connect_args={"server_settings": {"search_path": "shafaf_ingest"}}
    )
    api = InternalApi("http://test", token="internal-test-token", transport=ASGITransport(app=app))
    analytics = Analytics(
        "http://test", token="internal-test-token", transport=ASGITransport(app=app)
    )
    try:
        async with engine.begin() as db:
            assert await db.scalar(text("select current_schema()")) == "shafaf_ingest"
            await db.execute(text("TRUNCATE seen_texts, processed_events"))
        yield Handlers(api, Store(engine), None, ai_enabled=False), analytics
    finally:
        await api.aclose()
        await analytics.aclose()
        await engine.dispose()


def event(name: str, **payload: Any) -> bytes:
    return dumps(make_event(type=name, subject="private", source="shafaf", data=payload))


async def test_advert_edits_and_old_retries_report_the_count_used_for_publication(
    world, pipeline, sessionmaker
):
    consumer, series = pipeline
    role = world["roles"]["frontend-developer"]
    job = {
        "title": "Frontend Developer",
        "tenant_id": "cedar",
        "salary": {"min": 450000000, "max": 620000000},
        "location": {"city": "Tehran"},
    }
    first = event("kadr.job.published", job_id="opal", **job)
    assert await consumer.handle(first)
    assert not await consumer.handle(first)
    assert await consumer.handle(event("kadr.job.published", job_id="amber", **job))
    assert await consumer.handle(event("core.job.published", job_id="unknown"))
    assert await consumer.handle(event("niroo.job.published", hire_id="missing"))
    assert len(await series.export_advertised()) == 1
    async with system_session(sessionmaker) as db:
        row = await db.get(AdvertisedSalary, "kadr:opal")
        assert row
        assert row.role_id == role
        key = row.dedupe_key

    revision = {
        "job_ref": "kadr:amber",
        "role_id": role,
        "min": 310000000,
        "max": 510000000,
        "version": 2,
        "posted_month": "1405-08",
        "dedupe_key": "revised",
        "extraction_confidence": 0.98,
    }
    # A second job starts identical to the first but later advertises an independent band.
    assert (await consumer.api.put_advertised("kadr:amber", revision))["counted"]
    assert sorted(item["min"] for item in await series.export_advertised()) == [
        310000000,
        450000000,
    ]
    prior = {**revision, "version": 1, "dedupe_key": key, "min": 450000000, "max": 620000000}
    assert (await consumer.api.put_advertised("kadr:amber", prior))["counted"]
    assert sorted(item["min"] for item in await series.export_advertised()) == [
        310000000,
        450000000,
    ]
    # Rejoining the original group hides the duplicate without losing its job record.
    assert not (await consumer.api.put_advertised("kadr:amber", {**prior, "version": 3}))["counted"]
    assert not (await consumer.api.put_advertised("kadr:amber", revision))["counted"]
    assert [item["job_ref"] for item in await series.export_advertised()] == ["kadr:opal"]
    assert await consumer.handle(event("kadr.job.closed", job_id="amber"))
    async with system_session(sessionmaker) as db:
        row = await db.get(AdvertisedSalary, "kadr:amber")
        assert row
        assert row.closed_at
        assert row.version == 3
        assert not row.counted


async def test_concurrent_postings_then_revising_the_counted_range_preserves_other_jobs(
    world, pipeline
):
    consumer, series = pipeline
    role = world["roles"]["frontend-developer"]
    original = {
        "role_id": role,
        "min": 320000000,
        "max": 420000000,
        "posted_month": "1405-08",
        "dedupe_key": "first-group",
        "extraction_confidence": 0.9,
    }
    refs = ["niroo:first", "niroo:second", "niroo:third"]
    replies = await asyncio.gather(
        *(consumer.api.put_advertised(ref, {"job_ref": ref, **original}) for ref in refs)
    )
    assert sum(reply["counted"] for reply in replies) == 1
    winner = next(reply["job_ref"] for reply in replies if reply["counted"])
    assert [r["job_ref"] for r in await series.export_advertised()] == [winner]
    changed = {
        "job_ref": winner,
        **original,
        "dedupe_key": "second-group",
        "min": 380000000,
        "version": 2,
    }
    assert (await consumer.api.put_advertised(winner, changed))["counted"]
    assert sorted(r["min"] for r in await series.export_advertised()) == [320000000, 380000000]
    clock.travel(timedelta(days=31))
    assert (
        await consumer.api.put_advertised("niroo:later", {"job_ref": "niroo:later", **original})
    )["counted"]
    assert sorted(r["min"] for r in await series.export_advertised()) == [
        320000000,
        320000000,
        380000000,
    ]


async def test_validation_follows_cell_without_returning_owners_and_honors_withdrawal(
    world, add_accepted, pipeline, sessionmaker
):
    consumer, series = pipeline
    role = world["roles"]["frontend-developer"]
    submitted, *peers = await add_accepted(role, 12)
    async with system_session(sessionmaker) as db:
        row = await db.get(SalarySubmission, submitted)
        assert row
        row.base_net = 4_000_000_000
        row.signals_at = clock.now() - timedelta(days=91)
        row.net_hash = "old-network"
        row.device_hash = "old-device"
    info = await consumer.api.submission(submitted)
    assert len(info["peers"]) == len(peers)
    assert all(isinstance(amount, int) for amount in info["peers"])
    assert "user_id" not in info
    assert "seed" not in info["contributor"]
    request = event("shafaf.salary.submitted", submission_id=submitted)
    assert await consumer.handle(request)
    assert not await consumer.handle(request)
    assert await consumer.api.needs_review_ids(role) == [submitted]
    assert await consumer.api.needs_review_ids("unrelated") == []
    assert len((await series.export_accepted())[0]) == len(peers)
    assert (await consumer.api.purge_signals())["purged"] == 1
    assert (await consumer.api.purge_signals())["purged"] == 0
    assert not (await consumer.api.submission(submitted))["signals"]["device_hash"]
    async with system_session(sessionmaker) as db:
        row = await db.get(SalarySubmission, submitted)
        assert row
        assert row.status_reason == "outlier"
        row.base_net = 425_000_000
    assert await consumer.handle(event("shafaf.benchmark.updated", role_id=role))
    assert await consumer.api.needs_review_ids(role) == []
    assert (await consumer.api.submission(submitted))["status"] == "accepted"
    async with system_session(sessionmaker) as db:
        row = await db.get(SalarySubmission, submitted)
        assert row
        row.status = "withdrawn"
        row.withdrawn_at = clock.now()
    await consumer.api.validated(submitted, "accepted", None, "later", {})
    assert (await consumer.api.submission(submitted))["status"] == "withdrawn"
    assert submitted not in {fact.id for fact in (await series.export_accepted())[0]}


async def test_undelivered_event_is_retriable_and_seen_texts_do_not_cross_companies(pipeline):
    consumer, _ = pipeline
    missing = event("shafaf.salary.submitted", submission_id="missing")
    for _ in range(2):
        with pytest.raises(HTTPStatusError) as error:
            await consumer.handle(missing)
        assert error.value.response.status_code == 404
    await consumer.store.remember("digest", "aaa", "first")
    await consumer.store.remember("digest", "aaa", "second")
    assert await consumer.store.seen_hashes("aaa") == {"digest": "first"}
    assert await consumer.store.seen_hashes("bbb") == {}
    assert await consumer.store.purge() == {"seen_texts": 0, "processed_events": 0}


async def test_recent_reviews_move_together_to_the_human_queue_and_age_out(
    client, world, as_user, ok, key, pipeline
):
    consumer, _ = pipeline
    api = consumer.api
    company = world["companies"]["DigiNow"]
    path = f"/v1/companies/{world['slugs']['DigiNow']}/reviews"
    ids = []
    for user in ("usr_sara", "usr_other"):
        as_user(user)
        entry = ok(await client.post(path, headers=key(), json=REVIEW), 201)
        ids.append(entry["id"])
    recent = await api.recent_reviews()
    assert {r["id"] for r in recent} == set(ids)
    assert all(r["company_id"] == company for r in recent)
    assert all("user_id" not in r for r in recent)
    jobs = await api.claim_jobs(2)
    assert len(jobs) == 2
    for job in jobs:
        # Synthetic worker verdict, no model contact. The publication delay is still in force.
        result = await api.job_result(
            job["job_id"], {"decision": "auto_publish", "risk_level": "low", "ai_used": True}
        )
        assert result["case_id"]
        assert result["case_status"] == "decided"
    assert {r["status"] for r in await api.recent_reviews()} == {"scheduled"}
    wave = await api.report_wave(company, ids, {"signals_hit": 2})
    assert wave["held"] == 2
    assert wave["case_id"]
    assert {r["status"] for r in await api.recent_reviews()} == {"pending_moderation"}
    assert await api.summary() == {
        "decisions": [{"decision": "publish", "reason": "ok", "count": 2}],
        "takedowns": [],
    }
    assert await api.sla_tick() == {"changed": 0, "ack_overdue": 0, "decision_due_within_24h": 0}
    clock.travel(timedelta(hours=73))
    assert await api.recent_reviews() == []


async def test_concurrent_scans_deduplicate_one_company_and_revision_group(
    pipeline, world, client, ok, key, as_user, sessionmaker
):
    from sqlalchemy import select

    from shafaf_api.models.moderation import ModerationCase

    consumer, _ = pipeline
    company = world["companies"]["DigiNow"]
    path = f"/v1/companies/{world['slugs']['DigiNow']}/reviews"
    ids = []
    for user in ("usr_sara", "usr_other", "usr_leila"):
        as_user(user)
        ids.append(ok(await client.post(path, json=REVIEW, headers=key()), 201)["id"])
    group = ids[:2]
    signals = {"signals_hit": 2}
    api = consumer.api
    results = await asyncio.gather(
        api.report_wave(company, group, signals),
        api.report_wave(company, group[::-1], signals),
    )
    assert len({item["case_id"] for item in results}) == 1
    assert sum(item["held"] for item in results) == 2
    async with system_session(sessionmaker) as db:
        rows = (
            await db.scalars(select(ModerationCase).where(ModerationCase.queue == "wave"))
        ).all()
        assert len(rows) == 1
        assert set(rows[0].signals["wave_review_ids"]) == set(group)
        assert rows[0].tenant_id == "public"
        rows[0].status = "decided"
        rows[0].decision = "publish"
    again = await api.report_wave(company, group, {"signals_hit": 3})
    assert again == {"case_id": results[0]["case_id"], "held": 0}
    assert (await api.report_wave(company, ids, signals))["case_id"] != again["case_id"]
    as_user("usr_sara")
    ok(
        await client.patch(
            f"/v1/reviews/{ids[0]}",
            headers={"If-Match": '"1"'},
            json={
                "pros": "Every new colleague had a mentor to guide them through the first month."
            },
        )
    )
    assert (await api.report_wave(company, group, signals))["case_id"] != again["case_id"]
    with pytest.raises(HTTPStatusError) as wrong:
        await api.report_wave(world["companies"]["Acme"], group, signals)
    assert wrong.value.response.status_code == 404
    with pytest.raises(HTTPStatusError) as insufficient:
        await api.report_wave(company, [ids[0], ids[0]], signals)
    assert insufficient.value.response.status_code == 422
