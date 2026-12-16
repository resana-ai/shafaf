"""Public reference and directory data: roles, companies, redirects and suggestions."""

from datetime import datetime
from typing import Any

from sqlalchemy import ARRAY, JSON, BigInteger, ForeignKey, Index, Numeric, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from shafaf_api.db import Base, TenantMixin, TimestampMixin, VersionMixin


class RoleRef(Base, TimestampMixin):
    """Cache of the role taxonomy (Core ``skills``; the seed taxonomy when Core has none)."""

    __tablename__ = "role_refs"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # role_…
    slug: Mapped[str] = mapped_column(String(80), unique=True)
    title_fa: Mapped[str] = mapped_column(String(160))
    title_en: Mapped[str] = mapped_column(String(160))
    family: Mapped[str] = mapped_column(String(40), index=True)
    isco_code: Mapped[str | None] = mapped_column(String(8))
    aliases: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    search_keys: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    taxonomy_version: Mapped[str] = mapped_column(String(20))


class RoleSuggestion(Base, TimestampMixin):
    """A title nobody found: queued for the Core ``skills`` taxonomy. Shafaf never creates roles."""

    __tablename__ = "role_suggestions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    title: Mapped[str] = mapped_column(String(200))
    suggested_by_hash: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(20), default="pending")


class Company(Base, TenantMixin, TimestampMixin, VersionMixin):
    __tablename__ = "companies"
    __table_args__ = (
        Index(
            "ix_companies_search",
            "search_text",
            postgresql_using="gin",
            postgresql_ops={"search_text": "gin_trgm_ops"},
        ),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # cmp_…
    slug: Mapped[str] = mapped_column(String(120), unique=True)
    name_fa: Mapped[str] = mapped_column(String(200))
    name_en: Mapped[str | None] = mapped_column(String(200))
    aliases: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    website_domain: Mapped[str | None] = mapped_column(String(160), index=True)
    extra_domains: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    industry: Mapped[str | None] = mapped_column(String(40), index=True)
    size_band: Mapped[str | None] = mapped_column(String(12))
    cities: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    logo_url: Mapped[str | None] = mapped_column(Text)
    core_company_id: Mapped[str | None] = mapped_column(String(60), index=True)
    claim_status: Mapped[str] = mapped_column(String(12), default="unclaimed")
    managed_by_org_id: Mapped[str | None] = mapped_column(String(40), index=True)
    status: Mapped[str] = mapped_column(String(12), default="active")  # active | merged | hidden
    merged_into: Mapped[str | None] = mapped_column(String(40))
    rating_cache: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    search_text: Mapped[str] = mapped_column(Text, default="")
    core_synced_at: Mapped[datetime | None] = mapped_column()
    core_event_at: Mapped[datetime | None] = mapped_column()


class CompanyRedirect(Base):
    __tablename__ = "company_redirects"

    old_slug: Mapped[str] = mapped_column(String(120), primary_key=True)
    company_id: Mapped[str] = mapped_column(ForeignKey("companies.id"))
    reason: Mapped[str] = mapped_column(String(10))  # merge | rename
    created_at: Mapped[datetime] = mapped_column()


class CompanySuggestion(Base, TimestampMixin):
    __tablename__ = "company_suggestions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    name_fa: Mapped[str] = mapped_column(String(200))
    name_en: Mapped[str | None] = mapped_column(String(200))
    city: Mapped[str | None] = mapped_column(String(80))
    website: Mapped[str | None] = mapped_column(String(300))
    suggested_by_hash: Mapped[str] = mapped_column(String(40))
    status: Mapped[str] = mapped_column(String(10), default="pending")
    company_id: Mapped[str | None] = mapped_column(String(40))
    decided_by: Mapped[str | None] = mapped_column(String(60))
    pending_review_ids: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)


__all__ = ["JSON", "BigInteger", "Numeric"]
