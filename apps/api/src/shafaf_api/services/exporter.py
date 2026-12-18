"""The JSON export of one person's contributions, settings and access (``GET /v1/me/export`` and DSR)."""

from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api import clock
from shafaf_api.models.content import InterviewExperience, Review
from shafaf_api.models.contributions import SalarySubmission
from shafaf_api.models.employer import UserSettings
from shafaf_api.services import content as content_service
from shafaf_api.services import salary
from shafaf_api.services.contributors import Contributors


async def export_user(
    session: AsyncSession, contributors: Contributors, user_id: str
) -> dict[str, Any]:
    salaries = (
        await session.scalars(
            select(SalarySubmission).where(
                SalarySubmission.contributor_hash == contributors.hash(user_id, "salary")
            )
        )
    ).all()
    reviews = (
        await session.scalars(
            select(Review).where(Review.contributor_hash == contributors.hash(user_id, "review"))
        )
    ).all()
    interviews = (
        await session.scalars(
            select(InterviewExperience).where(
                InterviewExperience.contributor_hash == contributors.hash(user_id, "interview")
            )
        )
    ).all()
    settings = await session.get(UserSettings, user_id)
    access = await contributors.access(session, user_id)
    return {
        "exported_at": clock.now().isoformat(),
        "salaries": [salary.view(r) for r in salaries],
        "reviews": [content_service.own_view(r) for r in reviews],
        "interviews": [content_service.own_view(r) for r in interviews],
        "settings": None
        if settings is None
        else {
            "language": settings.language,
            "display_basis": settings.display_basis,
            "display_pay": settings.display_pay,
            "display_unit": settings.display_unit,
            "low_data_mode": settings.low_data_mode,
            "notify": settings.notify,
        },
        "access": {
            "level": access.level,
            "unlock_until": access.unlock_until.isoformat() if access.unlock_until else None,
        },
    }
