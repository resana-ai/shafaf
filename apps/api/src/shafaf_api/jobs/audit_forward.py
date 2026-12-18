"""Every five minutes: forward queued audit records to Core's tamper-evident log (a Core outage loses nothing)."""

from typing import Any

import structlog
from sqlalchemy import select

from shafaf_api import clock
from shafaf_api.db import SessionMaker, system_session
from shafaf_api.jobs import run_cli
from shafaf_api.models.platform import AuditRecord
from shafaf_api.platform import CoreError, CoreUnavailable, Platform
from shafaf_api.settings import Settings

log = structlog.get_logger()
# Core has read this very entry and will never take it: the organisation removed the product or is
# closed, or the entry is malformed.
REFUSALS = {400, 403, 404, 413, 422}


def set_aside(row: AuditRecord) -> None:
    """Never silently: the row keeps the mark that ``/metrics`` counts, and the log has an error."""
    about_deletion = any(word in row.action for word in ("delet", "eras", "purge", "dsr"))
    row.refused = "deletion" if about_deletion else "entry"
    row.forwarded_at = clock.now()
    log.error("audit_entry_refused", entry_id=row.id, action=row.action, kind=row.refused)


async def forward(
    sessionmaker: SessionMaker, platform: Platform, batch: int = 100
) -> dict[str, Any]:
    sent = failed = 0
    async with system_session(sessionmaker) as session:
        rows = (
            await session.scalars(
                select(AuditRecord)
                .where(AuditRecord.forwarded_at.is_(None))
                .order_by(AuditRecord.created_at)
                .limit(batch)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for row in rows:
            try:
                await platform.audit(
                    action=row.action,
                    actor=row.actor,
                    subject=row.subject,
                    meta=row.meta,
                    org_id=row.org_id,
                    idempotency_key=row.id,
                )
            except CoreError as exc:
                failed += 1
                if exc.status not in REFUSALS:
                    break  # busy, or our own sign-in: that says nothing about the entry, it waits
                set_aside(row)
                continue
            except CoreUnavailable:
                failed += 1
                break
            row.forwarded_at = clock.now()
            sent += 1
    return {"forwarded": sent, "failed": failed}


async def body(
    sessionmaker: SessionMaker, settings: Settings
) -> dict[str, Any]:  # pragma: no cover
    from shafaf_api.main import build_platform

    platform = build_platform(settings)
    try:
        total = {"forwarded": 0, "failed": 0}
        for _ in range(50):  # after an outage the whole backlog goes in one run, in steps of 100
            step = await forward(sessionmaker, platform)
            total = {name: total[name] + step[name] for name in total}
            if step["forwarded"] + step["failed"] < 100:
                break
        return total
    finally:
        await platform.aclose()


if __name__ == "__main__":  # pragma: no cover
    run_cli("audit_forward", body)
