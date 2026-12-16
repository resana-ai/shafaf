"""Market pay reports bought by employers (tenant = the buying organisation)."""

from datetime import datetime
from typing import Any

from sqlalchemy import BigInteger, Index, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from shafaf_api.db import Base, TenantMixin, TimestampMixin


class BenchmarkReport(Base, TenantMixin, TimestampMixin):
    __tablename__ = "benchmark_reports"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # rpt_…
    org_id: Mapped[str] = mapped_column(String(40), index=True)
    buyer_user_id: Mapped[str] = mapped_column(String(40))
    employer_account_id: Mapped[str | None] = mapped_column(String(40))
    buyer_name: Mapped[str] = mapped_column(String(200))  # printed as the PDF watermark
    spec: Mapped[dict[str, Any]] = mapped_column(JSONB)
    data_version: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(18), default="draft")
    file_key: Mapped[str | None] = mapped_column(String(80))
    content: Mapped[dict[str, Any]] = mapped_column(
        JSONB, default=dict
    )  # the pinned cells of the report
    amount_irr: Mapped[int] = mapped_column(BigInteger, default=0)
    invoice_ref: Mapped[str | None] = mapped_column(String(80), index=True)
    paid_via: Mapped[str | None] = mapped_column(String(14))
    ready_at: Mapped[datetime | None] = mapped_column()
    online_expires_at: Mapped[datetime | None] = mapped_column()
    expires_at: Mapped[datetime | None] = mapped_column()
    error_code: Mapped[str | None] = mapped_column(String(40))
    parent_report_id: Mapped[str | None] = mapped_column(String(40))


class ReportJob(Base, TenantMixin, TimestampMixin):
    __tablename__ = "report_jobs"
    __table_args__ = (
        Index("uq_report_job", "report_id", "data_version", unique=True),
        Index("ix_report_jobs_queued", "run_after", postgresql_where="status = 'queued'"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    report_id: Mapped[str] = mapped_column(String(40), index=True)
    data_version: Mapped[str] = mapped_column(String(40))
    attempt: Mapped[int] = mapped_column(default=0)
    status: Mapped[str] = mapped_column(String(10), default="queued")
    error_code: Mapped[str | None] = mapped_column(String(40))
    run_after: Mapped[datetime | None] = mapped_column()
