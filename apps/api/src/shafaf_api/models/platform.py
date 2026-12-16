"""System tables: the transactional outbox, processed events and rate-limit counters."""

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, Index, LargeBinary, String, func, text
from sqlalchemy.orm import Mapped, mapped_column

from shafaf_api.db import Base, utcnow


class OutboxEvent(Base):
    __tablename__ = "outbox_events"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    topic: Mapped[str] = mapped_column(String(80), index=True)
    key: Mapped[str] = mapped_column(String(160))
    payload: Mapped[bytes] = mapped_column(LargeBinary)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), default=utcnow)
    published_at: Mapped[datetime | None] = mapped_column(index=True)


class ProcessedEvent(Base):
    """Idempotent consumption: a CloudEvents id is recorded with its effect (kept 7 days)."""

    __tablename__ = "processed_events"

    id: Mapped[str] = mapped_column(String(80), primary_key=True)
    consumer: Mapped[str] = mapped_column(String(40), primary_key=True)
    processed_at: Mapped[datetime] = mapped_column(server_default=func.now(), default=utcnow)


class RateCounter(Base):
    __tablename__ = "rate_counters"

    key: Mapped[str] = mapped_column(String(160), primary_key=True)
    window_start: Mapped[datetime] = mapped_column(primary_key=True)
    count: Mapped[int] = mapped_column(default=0)
    data: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)


class DsrLog(Base):
    """One row per data-subject request handled: counts only, never the subject."""

    __tablename__ = "dsr_log"

    dsr_id: Mapped[str] = mapped_column(String(60), primary_key=True)
    kind: Mapped[str] = mapped_column(String(20))
    status: Mapped[str] = mapped_column(String(20))
    summary: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    completed_at: Mapped[datetime] = mapped_column(server_default=func.now(), default=utcnow)


class AuditRecord(Base):
    """A decision or an exceptional access, queued here and forwarded to Core's tamper-evident
    audit log by ``jobs/audit_forward`` (so a Core outage never loses or blocks a decision).
    ``meta`` holds ids and codes only: no personal data."""

    __tablename__ = "audit_records"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    action: Mapped[str] = mapped_column(String(80), index=True)
    actor: Mapped[str] = mapped_column(String(80))
    subject: Mapped[str] = mapped_column(String(160))
    meta: Mapped[dict[str, Any]] = mapped_column(JSON, default=dict)
    org_id: Mapped[str | None] = mapped_column(String(40))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), default=utcnow)
    forwarded_at: Mapped[datetime | None] = mapped_column()
    # Core will never take this entry: 'deletion' (about erased data) or 'entry'; an operator looks
    refused: Mapped[str | None] = mapped_column(String(20))

    __table_args__ = (
        Index("ix_audit_records_refused", "refused", postgresql_where=text("refused IS NOT NULL")),
        # what the forwarder and /metrics ask for: only the few rows that still wait
        Index(
            "ix_audit_records_waiting",
            "created_at",
            postgresql_where=text("forwarded_at IS NULL"),
        ),
    )


class OpsApproval(Base):
    """A two-person action in progress (rollback of a data version, exceptional access to a link):
    the first moderator proposes, a different one confirms; nothing happens before that."""

    __tablename__ = "ops_approvals"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    action: Mapped[str] = mapped_column(String(40), index=True)
    subject: Mapped[str] = mapped_column(String(160), index=True)
    requested_by: Mapped[str] = mapped_column(String(60))
    reason: Mapped[str] = mapped_column(String(500))
    approved_by: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(10), default="pending")  # pending | done | refused
    created_at: Mapped[datetime] = mapped_column(server_default=func.now(), default=utcnow)
    decided_at: Mapped[datetime | None] = mapped_column()
