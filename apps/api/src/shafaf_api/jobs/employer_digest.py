"""09:00 daily and Saturday weekly: new and unanswered reviews, for the people who manage a page."""

from typing import Any

from sqlalchemy import func, select

from shafaf_api import clock
from shafaf_api.db import SessionMaker, system_session
from shafaf_api.jobs import run_cli
from shafaf_api.models.content import EmployerResponse, Review
from shafaf_api.models.employer import EmployerAccount, OrgSettings
from shafaf_api.models.public import Company
from shafaf_api.platform import Platform
from shafaf_api.services.notify import to_users
from shafaf_api.settings import Settings


async def digest(
    sessionmaker: SessionMaker, settings: Settings, platform: Platform, *, weekly: bool = False
) -> dict[str, Any]:
    sent = 0
    async with system_session(sessionmaker) as session:
        companies = (
            await session.scalars(select(Company).where(Company.managed_by_org_id.is_not(None)))
        ).all()
        for company in companies:
            prefs = await session.get(OrgSettings, company.managed_by_org_id)
            mode = prefs.notify_new_review if prefs else "instant"
            if (weekly and (prefs is not None and not prefs.weekly_digest)) or (
                not weekly and mode != "daily"
            ):
                continue
            answered = select(EmployerResponse.target_id).where(
                EmployerResponse.company_id == company.id, EmployerResponse.status != "deleted"
            )
            unanswered = await session.scalar(
                select(func.count())
                .select_from(Review)
                .where(
                    Review.company_id == company.id,
                    Review.status == "published",
                    Review.id.not_in(answered),
                )
            )
            if not unanswered:
                continue
            members = (
                await session.scalars(
                    select(EmployerAccount.user_id).where(
                        EmployerAccount.company_id == company.id, EmployerAccount.status == "active"
                    )
                )
            ).all()
            await to_users(
                platform,
                settings,
                list(members),
                "shafaf.review.new",
                path=f"/employer/{company.id}/reviews",
                org_id=company.managed_by_org_id,
            )
            sent += 1
    return {"digests": sent, "weekly": weekly, "at": clock.now().isoformat()}


async def body(
    sessionmaker: SessionMaker, settings: Settings
) -> dict[str, Any]:  # pragma: no cover
    from shafaf_api.main import build_platform

    platform = build_platform(settings)
    try:
        return await digest(sessionmaker, settings, platform, weekly=clock.now().weekday() == 5)
    finally:
        await platform.aclose()


if __name__ == "__main__":  # pragma: no cover
    run_cli("employer_digest", body)
