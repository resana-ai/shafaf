"""Published company pages, consent-safe summaries, and periodic cleanup on synthetic records."""

from datetime import timedelta

import pytest
from sqlalchemy import func, select

from shafaf_api import clock
from shafaf_api.db import PUBLIC, system_session
from shafaf_api.jobs import employer_digest, retention, summaries
from shafaf_api.models.content import InterviewExperience, Review
from shafaf_api.models.contributions import SalarySubmission
from shafaf_api.models.employer import OrgSettings, SummaryText
from shafaf_api.models.moderation import ContentReport
from shafaf_api.models.platform import ProcessedEvent, RateCounter
from shafaf_api.models.public import Company
from shafaf_api.seed import seed
from shafaf_api.services.companies import current_summary
from shafaf_api.settings import get_settings

pytestmark = [pytest.mark.anyio, pytest.mark.integration]


async def test_reopening_the_demo_keeps_the_same_companies_and_reviews(
    client, ok, sessionmaker, platform
):
    first = await seed(sessionmaker, scale=0.2)
    assert first["claims"] == 2
    assert first["companies"] == 12
    assert first["salaries"] > 0
    again = await seed(sessionmaker, scale=0.2)
    assert again["claims"] == 0
    assert "reviews" not in again
    assert "salaries" not in again
    async with system_session(sessionmaker) as db:
        for name, model in [
            ("companies", Company),
            ("salaries", SalarySubmission),
            ("reviews", Review),
            ("interviews", InterviewExperience),
        ]:
            assert await db.scalar(select(func.count()).select_from(model)) == first[name]
        north = await db.scalar(select(Company).where(Company.name_en == "DigiNow"))
        assert north.rating_cache
        assert north.managed_by_org_id == "org_diginow"
        other = await db.scalar(select(Company).where(Company.name_en == "Pakhsh Sample"))
        db.add(
            OrgSettings(
                org_id="org_diginow",
                tenant_id="org_diginow",
                notify_new_review="daily",
                weekly_digest=False,
            )
        )
    path = f"/v1/companies/{north.slug}/reviews"
    page = ok(await client.get(path, params={"sort": "helpful", "limit": 3}))
    following = ok(
        await client.get(
            path, params={"sort": "helpful", "limit": 3, "cursor": page["next_cursor"]}
        )
    )
    combined = page["items"] + following["items"]
    assert len({review["id"] for review in combined}) == 6
    for row in combined:
        assert not {"published_at", "contributor_hash", "helpful_count", "created_at"} & row.keys()
    for weekly, company, user in [(False, north, "usr_negar"), (True, other, "usr_karimi")]:
        sent = await employer_digest.digest(sessionmaker, get_settings(), platform, weekly=weekly)
        assert sent["digests"] == 1
        notice = platform.notifications[-1]
        assert notice["user_ids"] == [user]
        assert notice["org_id"] == company.managed_by_org_id
        assert notice["link"].endswith(f"/employer/{company.id}/reviews")
        assert all(r["id"] not in str(notice) for r in combined)
    assert not platform.emails


async def test_rebuild_uses_each_writer_once_and_preserves_the_previous_summary_on_failure(
    sessionmaker, platform, world
):
    company_id = world["companies"]["Acme"]

    def review(index: int, writer: str) -> Review:
        return Review(
            id=f"rev_{index}",
            company_id=company_id,
            contributor_hash=writer,
            employment_status="former",
            tenant_id=PUBLIC,
            ratings={"overall": 4},
            pros="Helpful team. Contact team@example.org.",
            cons="Long hours.",
            published_at=clock.now() - timedelta(minutes=10 - index),
            status="published",
        )

    settings = get_settings().model_copy(update={"ai_enabled": True})
    async with system_session(sessionmaker) as db:
        company = await db.get(Company, company_id)
        assert company is not None
        for index in range(4):
            db.add(review(index, f"writer{index}"))
        db.add(review(4, "writer0"))
        await db.flush()
        assert await summaries.rebuild(db, platform, company, settings) == "not_enough_reviews"
        db.add(review(5, "writer5"))

    async def run() -> dict[str, int]:
        return await summaries.run(sessionmaker, settings, platform)

    off = settings.model_copy(update={"ai_enabled": False})
    assert await summaries.run(sessionmaker, off, platform) == {"ai_disabled": 1}
    assert not platform.ai_calls
    assert await run() == {"ai_unavailable": 1}
    prompt, payload = platform.ai_calls[-1]
    assert prompt == summaries.PROMPT
    assert [r["id"] for r in payload["reviews"]] == [f"rev_{i}" for i in [5, 4, 3, 2, 1]]
    assert "team@example.org" not in str(payload)
    assert all(set(r) == {"id", "pros", "cons"} for r in payload["reviews"])

    def answer(ids: list[str]):
        return {"pros": [{"text": "The team is helpful.", "citations": ids}]}

    platform.ai = lambda *_: answer(["rev_4", "rev_5"])
    assert await run() == {"rebuilt": 1}
    platform.ai = None
    assert await run() == {"fresh": 1}
    assert len(platform.ai_calls) == 2
    clock.travel(timedelta(days=7))
    for refs in [["rev_5", "rev_5"], ["rev_0", "rev_2"], ["rev_3", "rev_external"]]:
        platform.ai = lambda *_, refs=refs: answer(refs)
        assert await run() == {"unfaithful": 1}
    async with system_session(sessionmaker) as db:
        (original,) = list(await db.scalars(select(SummaryText)))
        assert original.status == "current"
        assert original.review_count == 5
    platform.ai = lambda *_: answer(["rev_3", "rev_1"])
    assert await run() == {"rebuilt": 1}
    async with system_session(sessionmaker) as db:
        current = await db.scalar(select(SummaryText).where(SummaryText.status == "current"))
        assert current.id != original.id
        assert current.pros[0]["citations"] == ["rev_3", "rev_1"]
        assert (await db.get(SummaryText, original.id)).status == "superseded"
        assert (await current_summary(db, company_id)).id == current.id
        withdrawn = await db.get(Review, "rev_1")
        withdrawn.status = "withdrawn"
        await db.flush()
        assert await current_summary(db, company_id) is None


async def test_retention_forgets_old_reporters_without_deleting_their_case_or_current_requests(
    sessionmaker,
):
    for key, seconds in [("before", 1), ("edge", 0), ("new", -1)]:
        at = clock.now() - timedelta(seconds=seconds)
        async with system_session(sessionmaker) as db:
            db.add(ProcessedEvent(id=key, consumer="review", processed_at=at - timedelta(days=7)))
            db.add(RateCounter(key=key, window_start=at - timedelta(days=2), count=2))
            db.add(
                ContentReport(
                    id=key,
                    tenant_id=PUBLIC,
                    reporter_hash="reporter_" + key,
                    target_type="review",
                    target_id="rev_example",
                    reason="spam",
                    created_at=at - timedelta(days=730),
                )
            )
    for removed in [1, 0]:
        counts = await retention.clean(sessionmaker, get_settings())
        assert (
            counts["reporters_forgotten"]
            == counts["processed_events"]
            == counts["rate_counters"]
            == removed
        )
    async with system_session(sessionmaker) as db:
        assert set(await db.scalars(select(RateCounter.key))) == {"edge", "new"}
        assert set(await db.scalars(select(ProcessedEvent.id))) == {"edge", "new"}
        reports = list(await db.scalars(select(ContentReport)))
        assert {r.id: r.reporter_hash for r in reports} == {
            "before": None,
            "edge": "reporter_edge",
            "new": "reporter_new",
        }
        assert all(r.reason == "spam" and r.status == "open" for r in reports)
