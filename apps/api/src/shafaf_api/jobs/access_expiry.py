"""Daily: tell people whose full access ends in about 30 days to update their pay (once per period)."""

from datetime import timedelta
from typing import Any

from sqlalchemy import select

from shafaf_api import clock
from shafaf_api.db import SessionMaker, system_session
from shafaf_api.jobs import run_cli
from shafaf_api.models.contributions import UnlockGrant
from shafaf_api.platform import Platform
from shafaf_api.services.contributors import Contributors
from shafaf_api.services.notify import deliver
from shafaf_api.settings import Settings


async def remind(
    sessionmaker: SessionMaker, settings: Settings, platform: Platform
) -> dict[str, Any]:
    now = clock.now()
    sent = 0
    async with system_session(sessionmaker) as session:
        rows = (
            await session.scalars(
                select(UnlockGrant)
                .where(
                    UnlockGrant.unlock_until > now,
                    UnlockGrant.unlock_until <= now + timedelta(days=30),
                    (UnlockGrant.reminder_sent_for.is_(None))
                    | (UnlockGrant.reminder_sent_for != UnlockGrant.unlock_until),
                )
                .limit(500)
            )
        ).all()
        for grant in rows:
            session.info.setdefault("notify", []).append(
                {
                    "pseudonym": grant.contributor_hash,
                    "kind": "shafaf.access.expiring",
                    "reason": None,
                    "target": "access",
                }
            )
            grant.reminder_sent_for = grant.unlock_until
            sent += 1
        await deliver(session, platform, Contributors(settings), settings)
    return {"reminded": sent}


async def body(
    sessionmaker: SessionMaker, settings: Settings
) -> dict[str, Any]:  # pragma: no cover
    from shafaf_api.main import build_platform

    platform = build_platform(settings)
    try:
        return await remind(sessionmaker, settings, platform)
    finally:
        await platform.aclose()


if __name__ == "__main__":  # pragma: no cover
    run_cli("access_expiry", body)
