"""What the public path reads: published aggregate cells, and the reference series behind them.

``AggregateCell`` is the only table of numbers a visitor can reach. It is filled by
``shafaf-analytics`` through ``PUT /internal/v1/aggregates/{version}`` and contains nothing but
cells that passed the anonymity policy.
"""

from datetime import date, datetime
from typing import Any

from sqlalchemy import BigInteger, Index, Integer, Numeric, String
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from shafaf_api.db import Base, TenantMixin, TimestampMixin


class AggregateVersion(Base, TimestampMixin):
    __tablename__ = "aggregate_versions"

    version: Mapped[str] = mapped_column(String(40), primary_key=True)  # dv_…
    status: Mapped[str] = mapped_column(
        String(12), default="active"
    )  # active|superseded|rolled_back
    cell_count: Mapped[int] = mapped_column(default=0)
    cpi_base_month: Mapped[str | None] = mapped_column(String(7))
    published_at: Mapped[datetime] = mapped_column()
    reason: Mapped[str] = mapped_column(String(20), default="nightly")
    note: Mapped[str | None] = mapped_column(String(300))


class AggregateCell(Base, TenantMixin):
    __tablename__ = "aggregate_cells"
    __table_args__ = (
        Index("uq_cell", "cell_key", "data_version", "series", "basis", "pay", unique=True),
        Index("ix_cell_lookup", "role_id", "location", "experience_band", "basis", "pay"),
    )

    id: Mapped[int] = mapped_column(BigInteger, primary_key=True, autoincrement=True)
    cell_key: Mapped[str] = mapped_column(String(200), index=True)
    data_version: Mapped[str] = mapped_column(String(40), index=True)
    series: Mapped[str] = mapped_column(String(10), default="reported")  # reported | advertised
    basis: Mapped[str] = mapped_column(String(8))  # nominal | real
    pay: Mapped[str] = mapped_column(String(6), default="net")
    currency: Mapped[str] = mapped_column(String(3), default="IRR")
    level: Mapped[str] = mapped_column(String(10))  # city|province|country|remote|company|industry
    role_id: Mapped[str] = mapped_column(String(40))
    location: Mapped[str] = mapped_column(String(60))
    experience_band: Mapped[str] = mapped_column(String(8), default="all")
    company_id: Mapped[str | None] = mapped_column(String(40), index=True)
    industry: Mapped[str | None] = mapped_column(String(40))
    size_band: Mapped[str | None] = mapped_column(String(12))
    dimensions: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    p25: Mapped[int | None] = mapped_column(BigInteger)
    p50: Mapped[int] = mapped_column(BigInteger)
    p75: Mapped[int | None] = mapped_column(BigInteger)
    n_bucket: Mapped[str] = mapped_column(String(10))
    companies_bucket: Mapped[str | None] = mapped_column(String(10))
    confidence: Mapped[str] = mapped_column(String(8))
    cpi_base_month: Mapped[str | None] = mapped_column(String(7))
    trend: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    histogram: Mapped[list[dict[str, Any]]] = mapped_column(JSONB, default=list)
    published_at: Mapped[datetime] = mapped_column()
    last_changed_version: Mapped[str | None] = mapped_column(String(40))


class AdvertisedSalary(Base, TimestampMixin):
    """A salary range stated in a job ad; a separate series, never mixed with reported pay."""

    __tablename__ = "advertised_salaries"

    job_ref: Mapped[str] = mapped_column(String(100), primary_key=True)  # kadr:<id> | core:<id> …
    version: Mapped[int] = mapped_column(default=1)
    role_id: Mapped[str | None] = mapped_column(String(40), index=True)
    location: Mapped[str | None] = mapped_column(String(60))
    company_ref: Mapped[str | None] = mapped_column(String(80))
    min_amount: Mapped[int | None] = mapped_column(BigInteger)
    max_amount: Mapped[int | None] = mapped_column(BigInteger)
    currency: Mapped[str] = mapped_column(String(3), default="IRR")
    pay_period: Mapped[str] = mapped_column(String(10), default="monthly")
    net_or_gross: Mapped[str | None] = mapped_column(String(5))
    posted_month: Mapped[str] = mapped_column(String(7))
    dedupe_key: Mapped[str] = mapped_column(String(64), index=True)
    counted: Mapped[bool] = mapped_column(default=True)
    extraction_confidence: Mapped[float] = mapped_column(Numeric(3, 2))
    closed_at: Mapped[datetime | None] = mapped_column()
    expires_on: Mapped[date | None] = mapped_column()


class PriceIndex(Base, TimestampMixin):
    """Monthly consumer price index. Entered by one moderator, approved by a second."""

    __tablename__ = "price_index"

    month: Mapped[str] = mapped_column(String(7), primary_key=True)  # Jalali "1405-06"
    value: Mapped[float] = mapped_column(Numeric(14, 4))
    source: Mapped[str] = mapped_column(String(200))
    entered_by: Mapped[str] = mapped_column(String(60))
    approved_by: Mapped[str | None] = mapped_column(String(60))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    version: Mapped[int] = mapped_column(Integer, default=1)


class FxRate(Base):
    __tablename__ = "fx_rates"

    day: Mapped[date] = mapped_column(primary_key=True)
    pair: Mapped[str] = mapped_column(String(8), primary_key=True)  # USD/IRR
    kind: Mapped[str] = mapped_column(String(12), primary_key=True)  # official | market
    rate: Mapped[float] = mapped_column(Numeric(18, 4))
    source: Mapped[str] = mapped_column(String(120))
    retrieved_at: Mapped[datetime] = mapped_column()


class PayrollRuleRow(Base, TimestampMixin):
    """Snapshot of the labour-law reference pack: read only, kept so the calculator works offline."""

    __tablename__ = "payroll_rulesets"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    year: Mapped[int] = mapped_column(index=True)
    version: Mapped[str] = mapped_column(String(20))
    pack_version: Mapped[str | None] = mapped_column(String(20))
    effective_from: Mapped[date] = mapped_column()
    body: Mapped[dict[str, Any]] = mapped_column(JSONB)
    source_ref: Mapped[str] = mapped_column(String(300))
    reviewed: Mapped[bool] = mapped_column(default=False)
    is_seed: Mapped[bool] = mapped_column(default=False)
    synced_at: Mapped[datetime] = mapped_column()
