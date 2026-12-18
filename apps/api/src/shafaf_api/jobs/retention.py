"""Daily clean-up of what the product promised not to keep (spec §5 "retention"), and of its own bookkeeping."""

from datetime import timedelta
from typing import Any

from sqlalchemy import delete, select, update

from shafaf_api import clock
from shafaf_api.db import SessionMaker, system_session
from shafaf_api.jobs import run_cli
from shafaf_api.models.contributions import SubmissionVerification
from shafaf_api.models.moderation import ContentReport, ModerationJob
from shafaf_api.models.platform import AuditRecord, OutboxEvent, ProcessedEvent, RateCounter
from shafaf_api.models.stats import AdvertisedSalary
from shafaf_api.services import aggregates, takedown
from shafaf_api.settings import Settings


async def clean(sessionmaker: SessionMaker, settings: Settings) -> dict[str, Any]:
    now = clock.now()
    out: dict[str, Any] = {}
    async with system_session(sessionmaker) as session:
        cutoffs = {
            "processed_events": delete(ProcessedEvent).where(
                ProcessedEvent.processed_at < now - timedelta(days=7)
            ),
            "outbox": delete(OutboxEvent).where(OutboxEvent.published_at < now - timedelta(days=7)),
            "rate_counters": delete(RateCounter).where(
                RateCounter.window_start < now - timedelta(days=2)
            ),
            "verifications": delete(SubmissionVerification).where(
                SubmissionVerification.created_at < now - timedelta(hours=1),
                SubmissionVerification.result != "verified",
            ),
            "moderation_jobs": delete(ModerationJob).where(
                ModerationJob.status == "done", ModerationJob.updated_at < now - timedelta(days=90)
            ),
            "advertised": delete(AdvertisedSalary).where(
                AdvertisedSalary.created_at < now - timedelta(days=3 * 365)
            ),
            "audit": delete(AuditRecord).where(AuditRecord.forwarded_at < now - timedelta(days=30)),
        }
        for name, statement in cutoffs.items():
            result: Any = await session.execute(statement)
            out[name] = result.rowcount or 0
        # a reporter is forgotten after two years; the case stays without them
        old: Any = await session.execute(
            update(ContentReport)
            .where(
                ContentReport.created_at < now - timedelta(days=730),
                ContentReport.reporter_hash.is_not(None),
            )
            .values(reporter_hash=None)
        )
        out["reporters_forgotten"] = old.rowcount or 0
        out["requester_data_erased"] = await takedown.erase_requester_data(session)
        out["old_versions"] = await aggregates.purge_old(session)
    return out


async def body(
    sessionmaker: SessionMaker, settings: Settings
) -> dict[str, Any]:  # pragma: no cover
    return await clean(sessionmaker, settings)


if __name__ == "__main__":  # pragma: no cover
    run_cli("retention", body)


_ = select
