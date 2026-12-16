"""Reviews, interview experiences, votes and the employer's official replies.

Published content carries a pseudonym and a *season*, never a timestamp: the exact time of a review
is an identifying signal in a small company, so the public representation only knows "پاییز ۱۴۰۵".
"""

from datetime import datetime
from typing import Any

from sqlalchemy import ARRAY, Index, SmallInteger, String, Text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from shafaf_api.db import Base, TenantMixin, TimestampMixin, VersionMixin


class ContentMixin(TenantMixin, TimestampMixin, VersionMixin):
    company_id: Mapped[str] = mapped_column(String(40), index=True)
    contributor_hash: Mapped[str] = mapped_column(String(40), index=True)
    verification: Mapped[str] = mapped_column(String(12), default="none")
    status: Mapped[str] = mapped_column(String(20), default="pending_moderation")
    status_reason: Mapped[str | None] = mapped_column(String(80))  # policy code shown to the author
    publish_at: Mapped[datetime | None] = mapped_column()  # random delay: 1 to 7 days
    published_at: Mapped[datetime | None] = mapped_column()  # internal only, never serialised
    published_year: Mapped[int | None] = mapped_column()
    published_season: Mapped[int | None] = mapped_column(SmallInteger)
    edited_season: Mapped[str | None] = mapped_column(String(20))
    solicited: Mapped[bool] = mapped_column(default=False)
    helpful_count: Mapped[int] = mapped_column(default=0)
    policy_version: Mapped[str | None] = mapped_column(String(20))
    search_text: Mapped[str] = mapped_column(Text, default="")
    pending_revision: Mapped[bool] = mapped_column(default=False)
    net_hash: Mapped[str | None] = mapped_column(
        String(40)
    )  # anti-fraud signals, purged after 90 days
    device_hash: Mapped[str | None] = mapped_column(String(40))
    signals_at: Mapped[datetime | None] = mapped_column()


class Review(Base, ContentMixin):
    __tablename__ = "reviews"
    __table_args__ = (
        Index("ix_reviews_company_status", "company_id", "status", "publish_at"),
        Index("ix_reviews_due", "publish_at", postgresql_where="status = 'scheduled'"),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # rev_…
    employment_status: Mapped[str] = mapped_column(String(10))  # current | former
    role_family: Mapped[str | None] = mapped_column(String(40))
    tenure_band: Mapped[str | None] = mapped_column(String(10))
    ratings: Mapped[dict[str, Any]] = mapped_column(JSONB, default=dict)
    pros: Mapped[str] = mapped_column(Text)
    cons: Mapped[str] = mapped_column(Text)
    advice: Mapped[str | None] = mapped_column(Text)


class ReviewRevision(Base, TenantMixin, TimestampMixin):
    """An edit of a published review waits here; readers keep seeing the old text until approved."""

    __tablename__ = "review_revisions"

    id: Mapped[str] = mapped_column(String(40), primary_key=True)
    target_type: Mapped[str] = mapped_column(String(10))  # review | interview
    target_id: Mapped[str] = mapped_column(String(40), index=True)
    body: Mapped[dict[str, Any]] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(20), default="pending_moderation")


class InterviewExperience(Base, ContentMixin):
    __tablename__ = "interview_experiences"
    __table_args__ = (Index("ix_interviews_company_status", "company_id", "status", "publish_at"),)

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # int_…
    role_id: Mapped[str | None] = mapped_column(String(40))
    stages: Mapped[list[str]] = mapped_column(ARRAY(String), default=list)
    duration_band: Mapped[str] = mapped_column(String(12))
    difficulty: Mapped[int] = mapped_column(SmallInteger)
    outcome: Mapped[str] = mapped_column(String(12))
    questions: Mapped[list[str]] = mapped_column(ARRAY(Text), default=list)
    salary_discussed_at_stage: Mapped[str | None] = mapped_column(String(20))
    experience_rating: Mapped[int | None] = mapped_column(SmallInteger)
    description: Mapped[str | None] = mapped_column(Text)


class ReviewVote(Base, TenantMixin):
    __tablename__ = "review_votes"

    target_type: Mapped[str] = mapped_column(String(10), primary_key=True)
    target_id: Mapped[str] = mapped_column(String(40), primary_key=True)
    voter_hash: Mapped[str] = mapped_column(String(40), primary_key=True)
    created_at: Mapped[datetime] = mapped_column()


class EmployerResponse(Base, TenantMixin, TimestampMixin, VersionMixin):
    """The official reply of the managing organisation; tenant = that organisation."""

    __tablename__ = "employer_responses"
    __table_args__ = (
        Index(
            "uq_response_target",
            "target_type",
            "target_id",
            unique=True,
            postgresql_where="status <> 'deleted'",
        ),
    )

    id: Mapped[str] = mapped_column(String(40), primary_key=True)  # rsp_…
    target_type: Mapped[str] = mapped_column(String(10), default="review")
    target_id: Mapped[str] = mapped_column(String(40), index=True)
    company_id: Mapped[str] = mapped_column(String(40), index=True)
    org_id: Mapped[str] = mapped_column(String(40), index=True)
    employer_account_id: Mapped[str] = mapped_column(String(40))
    body: Mapped[str] = mapped_column(Text)
    signature: Mapped[str | None] = mapped_column(String(120))
    status: Mapped[str] = mapped_column(String(20), default="pending_moderation")
    responded_to_version: Mapped[int] = mapped_column(default=1)
    edited: Mapped[bool] = mapped_column(default=False)
    published_at: Mapped[datetime | None] = mapped_column()
    review_removed: Mapped[bool] = mapped_column(default=False)
