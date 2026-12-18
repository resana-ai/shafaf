"""``shafaf-reports``: drain the report queue (``FOR UPDATE SKIP LOCKED``); a failed render retries with
backoff three times, then the report is ``failed`` and the buyer and support are told."""

from typing import Any

from sqlalchemy import select

from shafaf_api import clock
from shafaf_api.db import SessionMaker, system_session
from shafaf_api.jobs import run_cli
from shafaf_api.models.employer import EmployerAccount
from shafaf_api.platform import Platform
from shafaf_api.services import benchmarks
from shafaf_api.services.notify import to_users
from shafaf_api.settings import Settings


async def drain(
    sessionmaker: SessionMaker, settings: Settings, platform: Platform, limit: int = 20
) -> dict[str, Any]:
    done = failed = 0
    for _ in range(limit):
        async with system_session(sessionmaker) as session:
            job = await benchmarks.claim_job(session)
            if job is None:
                break
            report = await benchmarks.run_job(session, platform, job)
            if report is None:
                continue
            if report.status in {"ready", "failed"}:
                owners = (
                    await session.scalars(
                        select(EmployerAccount.user_id).where(
                            EmployerAccount.org_id == report.org_id,
                            EmployerAccount.role == "owner",
                            EmployerAccount.status == "active",
                        )
                    )
                ).all()
                recipients = sorted({report.buyer_user_id, *owners})
                kind = "shafaf.report.ready" if report.status == "ready" else "shafaf.report.failed"
                await to_users(
                    platform,
                    settings,
                    recipients,
                    kind,
                    path=f"/employer/benchmarks/{report.id}",
                    org_id=report.org_id,
                )
                done += report.status == "ready"
                failed += report.status == "failed"
    return {"ready": done, "failed": failed, "at": clock.now().isoformat()}


async def body(
    sessionmaker: SessionMaker, settings: Settings
) -> dict[str, Any]:  # pragma: no cover
    from shafaf_api.main import build_platform

    platform = build_platform(settings)
    try:
        return await drain(sessionmaker, settings, platform)
    finally:
        await platform.aclose()


if __name__ == "__main__":  # pragma: no cover
    run_cli("reports", body)
