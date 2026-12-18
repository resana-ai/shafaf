"""Every 15 minutes: publish the reviews and interviews whose random delay (1 to 7 days) has passed."""

from typing import Any, cast

from sqlalchemy import select

from shafaf_api import clock
from shafaf_api.db import SessionMaker, system_session
from shafaf_api.jobs import run_cli
from shafaf_api.models.content import InterviewExperience, Review
from shafaf_api.platform import Platform
from shafaf_api.services import content as content_service
from shafaf_api.services.contributors import Contributors
from shafaf_api.services.notify import deliver
from shafaf_api.settings import Settings


async def publish_due(
    sessionmaker: SessionMaker,
    settings: Settings,
    platform: Platform | None = None,
    batch: int = 200,
) -> dict[str, Any]:
    published = 0
    async with system_session(sessionmaker) as session:
        for model in cast(tuple[Any, ...], (Review, InterviewExperience)):
            rows = (
                await session.scalars(
                    select(model)
                    .where(model.status == "scheduled", model.publish_at <= clock.now())
                    .order_by(model.publish_at)
                    .limit(batch)
                    .with_for_update(skip_locked=True)
                )
            ).all()
            for item in rows:
                await content_service.publish(session, item)
                session.info.setdefault("notify", []).append(
                    {
                        "pseudonym": item.contributor_hash,
                        "kind": "shafaf.content.published",
                        "reason": None,
                        "target": item.id,
                    }
                )
                published += 1
        if platform is not None:
            await deliver(session, platform, Contributors(settings), settings)
    return {"published": published}


async def body(
    sessionmaker: SessionMaker, settings: Settings
) -> dict[str, Any]:  # pragma: no cover
    from shafaf_api.main import build_platform

    platform = build_platform(settings)
    try:
        return await publish_due(sessionmaker, settings, platform)
    finally:
        await platform.aclose()


if __name__ == "__main__":  # pragma: no cover
    run_cli("publish_reviews", body)
