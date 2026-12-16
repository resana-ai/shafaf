"""Contributions without a user id: salary submissions, their verifications and the access grants.

``SalarySubmission`` holds a pseudonym (``contributor_hash``), never a user id. The only mapping
back to a person is ``ContributorLink``: encrypted, with its own key, readable only in a ``link``
scoped session (DSR, author notifications, the two-person ``ops`` path). ``UnlockGrant`` keeps the
give-to-get state by pseudonym, so the hot read path never touches the link table.
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import ARRAY, BigInteger, Index, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from shafaf_api.db import Base, TenantMixin, TimestampMixin, VersionMixin


class SalarySubmission(Base, TenantMixin, TimestampMixin, VersionMixin):
    __tablename__ = "salary_submissions"
    __table_args__ = (
        Index("ix_salary_hash_company", "contributor_hash", "company_id"),
        Index("ix_salary_status", "status", "created_at"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # sub_…
    contributor_hash: Mapped[str] = mapped_column(String(40), index=True)
    role_id: Mapped[str] = mapped_column(String(40), index=True)
    company_id: Mapped[str | None] = mapped_column(String(40), index=True)
    location: Mapped[str] = mapped_column(String(60))
    experience_band: Mapped[str] = mapped_column(String(8))
    employment_type: Mapped[str] = mapped_column(String(12))
    entered_pay_period: Mapped[str] = mapped_column(String(10))
    entered_unit: Mapped[str] = mapped_column(String(8))
    currency: Mapped[str] = mapped_column(String(3), default="IRR")
    # monthly equivalents in the minor unit of ``currency`` (rial, cent); the entered figures are
    # normalised once, here, so every later stage works on one definition
    base_net: Mapped[int | None] = mapped_column(BigInteger)
    base_gross: Mapped[int | None] = mapped_column(BigInteger)
    bonus_annual: Mapped[int | None] = mapped_column(BigInteger)
    benefits: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    pay_delay: Mapped[str | None] = mapped_column(String(10))
    period: Mapped[str] = mapped_column(String(7))  # Jalali month "1405-06"
    verification: Mapped[str] = mapped_column(String(12), default="none")
    email_domain: Mapped[str | None] = mapped_column(String(160))
    status: Mapped[str] = mapped_column(String(14), default="received")
    status_reason: Mapped[str | None] = mapped_column(String(80))
    rules_version: Mapped[str | None] = mapped_column(String(20))
    submitted_on: Mapped[date] = mapped_column()
    withdrawn_at: Mapped[datetime | None] = mapped_column()
    net_hash: Mapped[str | None] = mapped_column(
        String(40)
    )  # anti-fraud signals, purged after 90 days
    device_hash: Mapped[str | None] = mapped_column(String(40))
    signals_at: Mapped[datetime | None] = mapped_column()


class ContributorLink(Base, TenantMixin):
    """Pseudonym → encrypted user id. Restricted: only a ``link`` scoped session may read it."""

    __tablename__ = "contributor_links"

    contributor_hash: Mapped[str] = mapped_column(String(40), primary_key=True)
    purpose: Mapped[str] = mapped_column(String(12))
    user_id_enc: Mapped[str] = mapped_column(Text)
    created_at: Mapped[datetime] = mapped_column()


class UnlockGrant(Base, TenantMixin, TimestampMixin):
    """Give-to-get state of one person, by the pseudonym of purpose ``access``."""

    __tablename__ = "unlock_grants"

    contributor_hash: Mapped[str] = mapped_column(String(40), primary_key=True)
    unlock_until: Mapped[datetime] = mapped_column()
    source: Mapped[str] = mapped_column(String(12))  # salary | review | interview | first_job
    first_job_year: Mapped[int | None] = mapped_column()
    basis: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)  # {id, kind, at}: why
    reminder_sent_for: Mapped[datetime | None] = mapped_column()


class SubmissionVerification(Base, TenantMixin, TimestampMixin):
    """An attempt to verify a submission. Neither the email address nor the payslip is kept."""

    __tablename__ = "submission_verifications"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # ver_…
    submission_id: Mapped[str] = mapped_column(String(40), index=True)
    contributor_hash: Mapped[str] = mapped_column(String(40), index=True)
    method: Mapped[str] = mapped_column(String(10))
    email_domain: Mapped[str | None] = mapped_column(String(160))
    otp_id: Mapped[str | None] = mapped_column(String(60))
    attempts: Mapped[int] = mapped_column(default=0)
    expires_at: Mapped[datetime] = mapped_column()
    result: Mapped[str] = mapped_column(String(10), default="pending")
    mismatch_fields: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
