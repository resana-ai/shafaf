"""Employer accounts, claims and settings. Tenant = the managing organisation."""

from datetime import datetime
from typing import Any

from sqlalchemy import ARRAY, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from shafaf_api.db import Base, TenantMixin, TimestampMixin


class EmployerAccount(Base, TenantMixin, TimestampMixin):
    __tablename__ = "employer_accounts"
    __table_args__ = (Index("uq_employer_member", "company_id", "org_id", "user_id", unique=True),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # eac_…
    company_id: Mapped[str] = mapped_column(String(40), index=True)
    org_id: Mapped[str] = mapped_column(String(40), index=True)
    user_id: Mapped[str] = mapped_column(String(40), index=True)
    role: Mapped[str] = mapped_column(String(8))  # owner | editor
    verification_method: Mapped[str] = mapped_column(String(14))
    verified_at: Mapped[datetime] = mapped_column()
    plan: Mapped[str] = mapped_column(String(40), default="shafaf-base")
    status: Mapped[str] = mapped_column(String(10), default="active")


class ClaimRequest(Base, TenantMixin, TimestampMixin):
    __tablename__ = "claim_requests"
    __table_args__ = (
        Index(
            "uq_claim_approved", "company_id", unique=True, postgresql_where="status = 'approved'"
        ),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # clm_…
    company_id: Mapped[str] = mapped_column(String(40), index=True)
    org_id: Mapped[str] = mapped_column(String(40), index=True)
    requested_by: Mapped[str] = mapped_column(String(40))
    method: Mapped[str] = mapped_column(String(14))  # core_company | domain_email | manual
    email_domain: Mapped[str | None] = mapped_column(String(160))
    otp_id: Mapped[str | None] = mapped_column(String(60))
    evidence_refs: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    status: Mapped[str] = mapped_column(String(10), default="pending")
    needs: Mapped[str | None] = mapped_column(String(40))  # what the requester still has to provide
    decided_by: Mapped[str | None] = mapped_column(String(60))
    decided_at: Mapped[datetime | None] = mapped_column()


class OrgSettings(Base, TenantMixin, TimestampMixin):
    __tablename__ = "org_settings"

    org_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    notify_new_review: Mapped[str] = mapped_column(String(8), default="instant")
    weekly_digest: Mapped[bool] = mapped_column(default=True)
    response_signature: Mapped[str | None] = mapped_column(String(120))
    report_defaults: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=lambda: {"basis": "real", "currency": "IRR", "pay": "net"}
    )
    plan: Mapped[str] = mapped_column(String(40), default="shafaf-base")
    entitlements: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    entitlements_at: Mapped[datetime | None] = mapped_column()


class UserSettings(Base, TenantMixin, TimestampMixin):
    __tablename__ = "user_settings"

    user_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    language: Mapped[str] = mapped_column(String(2), default="fa")
    display_basis: Mapped[str] = mapped_column(String(8), default="real")
    display_pay: Mapped[str] = mapped_column(String(6), default="net")
    display_unit: Mapped[str] = mapped_column(String(6), default="toman")
    low_data_mode: Mapped[str] = mapped_column(String(6), default="auto")
    notify: Mapped[dict[str, Any]] = mapped_column(
        JSONB,
        default=lambda: {
            "contribution_status": ["in_app"],
            "employer_response": ["in_app", "email"],
            "access_expiry": ["in_app", "email"],
        },
    )


class CompanyDailyStats(Base, TenantMixin):
    """Page views per company and day: a counter, no visitor data of any kind."""

    __tablename__ = "company_daily_stats"

    company_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    day: Mapped[datetime] = mapped_column(primary_key=True)
    views: Mapped[int] = mapped_column(default=0)


class SummaryText(Base, TenantMixin, TimestampMixin):
    """The AI summary of a company's reviews, versioned; sentences carry their citations."""

    __tablename__ = "company_summaries"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    company_id: Mapped[str] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(10), default="current")  # current | superseded
    review_count: Mapped[int] = mapped_column()
    pros: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    cons: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    method: Mapped[str] = mapped_column(String(10), default="ai")
    prompt_version: Mapped[str | None] = mapped_column(String(60))
    generated_at: Mapped[datetime] = mapped_column()
    error_reports: Mapped[int] = mapped_column(default=0)
    note: Mapped[str | None] = mapped_column(Text)
