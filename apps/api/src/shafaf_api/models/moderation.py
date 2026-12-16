"""Content moderation: the job queue, cases and decisions, user reports, appeals and legal takedowns."""

from datetime import datetime
from typing import Any

from sqlalchemy import ARRAY, Index, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from shafaf_api.db import Base, TenantMixin, TimestampMixin


class ModerationJob(Base, TenantMixin, TimestampMixin):
    """Work for the moderation module of ``shafaf-ingest`` (``FOR UPDATE SKIP LOCKED``), not an event."""

    __tablename__ = "moderation_jobs"
    __table_args__ = (
        Index("ix_modjobs_queued", "priority", "created_at", postgresql_where="status = 'queued'"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # mjb_…
    target_type: Mapped[str] = mapped_column(String(12))  # review | interview | response | answer
    target_id: Mapped[str] = mapped_column(String(40), index=True)
    kind: Mapped[str] = mapped_column(
        String(10), default="initial"
    )  # initial|edit|report|appeal|wave
    status: Mapped[str] = mapped_column(String(10), default="queued")
    priority: Mapped[int] = mapped_column(SmallInteger, default=5)
    locked_until: Mapped[datetime | None] = mapped_column()
    attempt: Mapped[int] = mapped_column(default=0)
    result: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)


class ModerationCase(Base, TenantMixin, TimestampMixin):
    """The record of one decision (or one open question): signals, risk, decision, policy, decider."""

    __tablename__ = "moderation_cases"
    __table_args__ = (Index("ix_cases_queue", "status", "risk_rank", "created_at"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # case_…
    target_type: Mapped[str] = mapped_column(String(12))
    target_id: Mapped[str] = mapped_column(String(40), index=True)
    queue: Mapped[str] = mapped_column(
        String(10), default="review"
    )  # review|report|appeal|wave|edit
    signals: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    risk_level: Mapped[str] = mapped_column(String(8), default="medium")
    risk_rank: Mapped[int] = mapped_column(SmallInteger, default=2)
    status: Mapped[str] = mapped_column(
        String(10), default="open"
    )  # open|claimed|decided|superseded
    decision: Mapped[str | None] = mapped_column(String(16))
    reason_code: Mapped[str | None] = mapped_column(String(40))
    policy_version: Mapped[str | None] = mapped_column(String(20))
    decided_by: Mapped[str | None] = mapped_column(String(60))  # moderator user id: an employee
    second_decider: Mapped[str | None] = mapped_column(String(60))
    decided_at: Mapped[datetime | None] = mapped_column()
    claimed_by: Mapped[str | None] = mapped_column(String(60))
    claimed_at: Mapped[datetime | None] = mapped_column()
    appeal_of: Mapped[str | None] = mapped_column(String(40))
    note: Mapped[str | None] = mapped_column(Text)
    masked_spans: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)


class ContentReport(Base, TenantMixin, TimestampMixin):
    __tablename__ = "content_reports"
    __table_args__ = (
        Index("uq_report_once", "target_type", "target_id", "reporter_hash", unique=True),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # crp_…
    target_type: Mapped[str] = mapped_column(String(10))
    target_id: Mapped[str] = mapped_column(String(40), index=True)
    reporter_hash: Mapped[str | None] = mapped_column(String(40), index=True)
    reporter_kind: Mapped[str] = mapped_column(String(10), default="user")
    reporter_org_id: Mapped[str | None] = mapped_column(String(40))
    company_id: Mapped[str | None] = mapped_column(String(40))
    reason: Mapped[str] = mapped_column(String(24))
    note: Mapped[str | None] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="open")
    case_id: Mapped[str | None] = mapped_column(String(40))
    outcome: Mapped[str | None] = mapped_column(String(40))


class Appeal(Base, TenantMixin, TimestampMixin):
    __tablename__ = "appeals"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # apl_…
    case_id: Mapped[str] = mapped_column(String(40), index=True)
    appellant_hash: Mapped[str] = mapped_column(String(40))
    appellant_kind: Mapped[str] = mapped_column(String(10))  # author | reporter
    explanation: Mapped[str] = mapped_column(Text)
    status: Mapped[str] = mapped_column(String(10), default="open")  # open | upheld | rejected
    decided_by: Mapped[str | None] = mapped_column(String(60))
    decision_case_id: Mapped[str | None] = mapped_column(String(40))


class TakedownRequest(Base, TenantMixin, TimestampMixin):
    """A legal takedown. The requester's contact is encrypted and erased after the case closes."""

    __tablename__ = "takedown_requests"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # tdr_…
    target_type: Mapped[str] = mapped_column(String(10))
    target_id: Mapped[str] = mapped_column(String(40), index=True)
    requester_type: Mapped[str] = mapped_column(String(10))  # company | individual | authority
    requester_name_enc: Mapped[str | None] = mapped_column(Text)
    requester_contact_enc: Mapped[str | None] = mapped_column(Text)
    requester_org_id: Mapped[str | None] = mapped_column(String(40))
    token_hash: Mapped[str] = mapped_column(String(64))
    legal_basis: Mapped[str] = mapped_column(Text)
    evidence_refs: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    state: Mapped[str] = mapped_column(String(16), default="received")
    interim_action: Mapped[str | None] = mapped_column(String(16))
    decision: Mapped[str] = mapped_column(String(14), default="pending")
    reason_code: Mapped[str | None] = mapped_column(String(40))
    decision_text: Mapped[str | None] = mapped_column(Text)
    first_moderator: Mapped[str | None] = mapped_column(String(60))
    decided_by: Mapped[str | None] = mapped_column(String(60))
    acknowledged_at: Mapped[datetime | None] = mapped_column()
    author_notified_at: Mapped[datetime | None] = mapped_column()
    author_deadline: Mapped[datetime | None] = mapped_column()
    author_response: Mapped[str | None] = mapped_column(Text)
    sla_ack_due_at: Mapped[datetime] = mapped_column()
    sla_due_at: Mapped[datetime | None] = mapped_column()
    decided_at: Mapped[datetime | None] = mapped_column()
    appeal_deadline: Mapped[datetime | None] = mapped_column()
    closed_at: Mapped[datetime | None] = mapped_column()
    history: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
