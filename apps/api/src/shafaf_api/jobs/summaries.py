"""Weekly, or after five new reviews: rebuild a company's strengths and weaknesses with citations.

Every sentence must cite at least two published reviews of that company; a summary that fails the
check keeps the previous one (the faithfulness gate). With no model the latest valid summary stays,
with its date; with none at all the section is hidden. Needs five published reviews.
"""

from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import func, select, update

from shafaf_api import clock
from shafaf_api.db import SessionMaker, system_session
from shafaf_api.ids import new_id
from shafaf_api.jobs import run_cli
from shafaf_api.models.content import Review
from shafaf_api.models.employer import SummaryText
from shafaf_api.models.public import Company
from shafaf_api.platform import CoreError, CoreUnavailable, Platform
from shafaf_api.services.companies import current_summary
from shafaf_api.settings import Settings
from shafaf_common import pii
from shafaf_common.anonymity import DEFAULT_POLICY

log = structlog.get_logger()
PROMPT = "prompts/shafaf/summarize-company"


def faithful(output: dict[str, Any], known_ids: set[str]) -> bool:
    """Zero uncited sentences, at least two citations each, every citation a real review of this company."""
    for key in ("pros", "cons"):
        for item in output.get(key, []):
            citations = set(item.get("citations", []))
            if not item.get("text") or len(citations) < 2 or not citations <= known_ids:
                return False
    return bool(output.get("pros") or output.get("cons"))


async def rebuild(session: Any, platform: Platform, company: Company, settings: Settings) -> str:
    reviews = (
        await session.scalars(
            select(Review)
            .where(Review.company_id == company.id, Review.status == "published")
            .order_by(Review.published_at.desc())
            .limit(60)
        )
    ).all()
    # At most one source per person, even when a user has posted in multiple years.
    unique = {review.contributor_hash: review for review in reversed(reviews)}
    reviews = sorted(
        unique.values(), key=lambda review: review.published_at or clock.now(), reverse=True
    )
    if len(reviews) < DEFAULT_POLICY.min_summary_reviews:
        return "not_enough_reviews"
    current = await current_summary(session, company.id)
    if (
        current is not None
        and len(reviews) - current.review_count < 5
        and clock.now() - current.generated_at < timedelta(days=7)
    ):
        return "fresh"
    if not settings.ai_enabled:
        return "ai_disabled"
    payload = {
        "company": company.name_fa,
        "reviews": [
            {
                "id": r.id,
                "pros": pii.mask(r.pros, pii.detect(r.pros)),
                "cons": pii.mask(r.cons, pii.detect(r.cons)),
            }
            for r in reviews
        ],
    }
    try:
        answer = await platform.ai_chat(PROMPT, payload, locale="fa")
    except CoreUnavailable, CoreError:
        return "ai_unavailable"
    output = answer["output"]
    if not faithful(output, {r.id for r in reviews}):
        log.warning("summary_failed_faithfulness", company=company.id)
        return "unfaithful"
    await session.execute(
        update(SummaryText)
        .where(SummaryText.company_id == company.id, SummaryText.status == "current")
        .values(status="superseded")
    )
    session.add(
        SummaryText(
            id=new_id("sum"),
            company_id=company.id,
            status="current",
            review_count=len(reviews),
            pros=output.get("pros", []),
            cons=output.get("cons", []),
            method="ai",
            prompt_version=answer.get("prompt_version"),
            generated_at=clock.now(),
            tenant_id="public",
        )
    )
    return "rebuilt"


async def run(sessionmaker: SessionMaker, settings: Settings, platform: Platform) -> dict[str, Any]:
    results: dict[str, int] = {}
    async with system_session(sessionmaker) as session:
        ids = (
            await session.scalars(
                select(Review.company_id)
                .where(Review.status == "published")
                .group_by(Review.company_id)
                .having(
                    func.count(Review.contributor_hash.distinct())
                    >= DEFAULT_POLICY.min_summary_reviews
                )
            )
        ).all()
        for company_id in ids:
            company = await session.get(Company, company_id)
            if company is not None:
                outcome = await rebuild(session, platform, company, settings)
                results[outcome] = results.get(outcome, 0) + 1
    return results


async def body(
    sessionmaker: SessionMaker, settings: Settings
) -> dict[str, Any]:  # pragma: no cover
    from shafaf_api.main import build_platform

    platform = build_platform(settings)
    try:
        return await run(sessionmaker, settings, platform)
    finally:
        await platform.aclose()


if __name__ == "__main__":  # pragma: no cover
    run_cli("summaries", body)
