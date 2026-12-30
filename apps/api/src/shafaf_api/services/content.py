"""Reviews and interview experiences: write, preview, publish later, edit, vote, delete.

Both kinds share one lifecycle (spec §5, the state diagram): ``pending_moderation`` →
``scheduled`` (a random 1 to 7 days) → ``published``, with ``needs_changes``, ``hidden_interim``,
``removed``, ``rejected`` and ``withdrawn`` on the side. What a reader gets back has a season and
no time of any kind; the author's pseudonym never leaves the database.
"""

from datetime import timedelta
from typing import Any, Literal

from pydantic import Field, field_validator
from sqlalchemy import Select, and_, false, func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api import clock
from shafaf_api.concurrency import etag
from shafaf_api.domain.seasons import season_label, season_of
from shafaf_api.errors import Problem
from shafaf_api.ids import new_id
from shafaf_api.models.content import (
    EmployerResponse,
    InterviewExperience,
    Review,
    ReviewRevision,
    ReviewVote,
)
from shafaf_api.models.moderation import ModerationCase, ModerationJob
from shafaf_api.models.public import Company
from shafaf_api.schemas.common import Strict
from shafaf_api.services import companies as company_service
from shafaf_api.services.common import advisory_lock, content_text, emit, publish_delay
from shafaf_api.services.contributors import Contributors
from shafaf_common import pii
from shafaf_common.anonymity import DEFAULT_POLICY, count_bucket, is_small_company
from shafaf_common.taxonomy import FAMILIES

Content = Review | InterviewExperience
RATING_KEYS = (
    "overall",
    "work_life",
    "management",
    "growth",
    "pay_fairness",
    "pay_timeliness",
    "job_security",
)
STAGES = ("phone_screen", "technical", "take_home", "manager", "hr", "offer")
EDIT_DAYS = 90
LIVE_STATES = ("pending_moderation", "needs_changes", "scheduled", "published", "hidden_interim")
POLICY_VERSION = "2026-12"


class Consent(Strict):
    terms: bool
    anonymous_publication: bool


def _seven(value: dict[str, int]) -> dict[str, int]:
    if set(value) != set(RATING_KEYS) or not all(1 <= v <= 5 for v in value.values()):
        raise ValueError("ratings need overall and the six sub-ratings, each 1 to 5")
    return value


class ReviewIn(Strict):
    employment_status: Literal["current", "former"]
    role_family: str | None = Field(default=None, max_length=40)
    tenure_band: Literal["<1", "1-3", "3-5", "5+"] | None = None
    ratings: dict[str, int]
    pros: str = Field(min_length=30, max_length=3000)
    cons: str = Field(min_length=30, max_length=3000)
    advice: str | None = Field(default=None, max_length=3000)
    consent: Consent
    invite_token: str | None = Field(default=None, max_length=200)

    @field_validator("ratings")
    @classmethod
    def _ratings(cls, value: dict[str, int]) -> dict[str, int]:
        return _seven(value)

    @field_validator("role_family")
    @classmethod
    def _family(cls, value: str | None) -> str | None:
        if value is not None and value not in FAMILIES:
            raise ValueError("unknown role family")
        return value


class ReviewPatch(Strict):
    ratings: dict[str, int] | None = None
    pros: str | None = Field(default=None, min_length=30, max_length=3000)
    cons: str | None = Field(default=None, min_length=30, max_length=3000)
    advice: str | None = Field(default=None, max_length=3000)

    @field_validator("ratings")
    @classmethod
    def _ratings(cls, value: dict[str, int] | None) -> dict[str, int] | None:
        return None if value is None else _seven(value)


def validate_questions(value: list[str]) -> list[str]:
    if any(len(q) < 5 or len(q) > 600 for q in value):
        raise ValueError("each question is 5 to 600 characters")
    return value


class InterviewIn(Strict):
    role_id: str | None = Field(default=None, max_length=60)
    stages: list[Literal["phone_screen", "technical", "take_home", "manager", "hr", "offer"]] = (
        Field(min_length=1, max_length=6)
    )
    duration_band: Literal["<1w", "1-2w", "2-4w", "1-2m", "2m+"]
    difficulty: int = Field(ge=1, le=5)
    outcome: Literal["offer", "no_offer", "withdrew", "no_response"]
    questions: list[str] = Field(default_factory=list, max_length=10)
    salary_discussed_at_stage: (
        Literal["phone_screen", "technical", "take_home", "manager", "hr", "offer"] | None
    ) = None
    experience_rating: int | None = Field(default=None, ge=1, le=5)
    description: str | None = Field(default=None, max_length=3000)
    consent: Consent

    @field_validator("questions")
    @classmethod
    def _questions(cls, value: list[str]) -> list[str]:
        return validate_questions(value)


def review_text(body: ReviewIn | ReviewPatch | Review) -> str:
    return "\n".join(t for t in (body.pros, body.cons, body.advice) if t)


def interview_text(body: InterviewIn | InterviewExperience) -> str:
    return "\n".join([*(body.questions or []), body.description or ""])


def preview(text: str) -> dict[str, Any]:
    """What the author should look at before submitting: personal data found by rules, the text as a
    reader would see it with that data masked, and whether anything blocks publication."""
    spans = pii.detect(text)
    return {
        "spans": [s.as_dict() for s in spans],
        "blocking": pii.has_blocking(spans),
        "masked_preview": pii.mask(text, spans),
        "needs_review": bool(spans),
    }


def block_if_personal(*texts: str | None) -> None:
    for text in texts:
        if text and pii.has_blocking(pii.detect(text)):
            raise Problem(
                422,
                "pii-blocked",
                "The text contains personal data",
                preview=preview(text)["masked_preview"][:300],
            )


async def is_employer_of(session: AsyncSession, user_id: str, company_id: str) -> bool:
    from shafaf_api.models.employer import EmployerAccount

    return bool(
        await session.scalar(
            select(func.count())
            .select_from(EmployerAccount)
            .where(
                EmployerAccount.company_id == company_id,
                EmployerAccount.user_id == user_id,
                EmployerAccount.status == "active",
            )
        )
    )


async def _guard_company(session: AsyncSession, company_id: str) -> Company:
    company = await session.get(Company, company_id)
    if company is None or company.status != "active":
        raise Problem(404, "company-not-found", "Company not found")
    return company


def _enqueue(
    session: AsyncSession,
    target_type: str,
    target_id: str,
    kind: str = "initial",
    priority: int = 5,
) -> ModerationJob:
    job = ModerationJob(
        id=new_id("mjb"),
        target_type=target_type,
        target_id=target_id,
        kind=kind,
        status="queued",
        priority=priority,
        tenant_id="public",
    )
    session.add(job)
    return job


async def create_review(
    session: AsyncSession,
    contributors: Contributors,
    *,
    user_id: str,
    company_id: str,
    body: ReviewIn,
    employer_check: Any,
) -> Review:
    if not (body.consent.terms and body.consent.anonymous_publication):
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {
                    "loc": ["body", "consent"],
                    "msg": "the content rules and anonymous publication must be accepted",
                    "type": "value_error",
                }
            ],
        )
    company = await _guard_company(session, company_id)
    if await employer_check(user_id, company.id):
        raise Problem(
            403, "self-review-forbidden", "Employer representatives cannot review their own company"
        )
    block_if_personal(body.pros, body.cons, body.advice)
    contributor = await contributors.ensure_link(session, user_id, "review")
    await advisory_lock(session, "review", contributor, company.id)
    taken = await session.scalar(
        select(func.count())
        .select_from(Review)
        .where(
            Review.contributor_hash == contributor,
            Review.company_id == company.id,
            Review.status.in_((*LIVE_STATES, "removed")),
            Review.created_at > clock.now() - timedelta(days=365),
        )
    )
    if taken:
        raise Problem(409, "contribution-limit-reached", "One review per company in 12 months")
    small = is_small_company(company.size_band)
    review = Review(
        id=new_id("rev"),
        company_id=company.id,
        contributor_hash=contributor,
        employment_status=body.employment_status,
        role_family=None if small else body.role_family,
        tenure_band=None if small else body.tenure_band,
        ratings=body.ratings,
        pros=body.pros,
        cons=body.cons,
        advice=body.advice,
        verification="none",
        status="pending_moderation",
        solicited=bool(body.invite_token),
        policy_version=POLICY_VERSION,
        search_text=content_text(body.pros, body.cons, body.advice),
    )
    session.add(review)
    await session.flush()
    _enqueue(session, "review", review.id)
    return review


async def create_interview(
    session: AsyncSession,
    contributors: Contributors,
    *,
    user_id: str,
    company_id: str,
    body: InterviewIn,
    employer_check: Any,
) -> InterviewExperience:
    if not (body.consent.terms and body.consent.anonymous_publication):
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {
                    "loc": ["body", "consent"],
                    "msg": "the content rules and anonymous publication must be accepted",
                    "type": "value_error",
                }
            ],
        )
    company = await _guard_company(session, company_id)
    if await employer_check(user_id, company.id):
        raise Problem(
            403, "self-review-forbidden", "Employer representatives cannot review their own company"
        )
    block_if_personal(*body.questions, body.description)
    contributor = await contributors.ensure_link(session, user_id, "interview")
    await advisory_lock(session, "interview", contributor)
    recent = await session.scalar(
        select(func.count())
        .select_from(InterviewExperience)
        .where(
            InterviewExperience.contributor_hash == contributor,
            InterviewExperience.status.in_((*LIVE_STATES, "removed")),
            InterviewExperience.created_at > clock.now() - timedelta(days=365),
        )
    )
    if (recent or 0) >= 5:
        raise Problem(
            409, "contribution-limit-reached", "At most 5 interview experiences in 12 months"
        )
    item = InterviewExperience(
        id=new_id("int"),
        company_id=company.id,
        contributor_hash=contributor,
        role_id=body.role_id,
        stages=list(body.stages),
        duration_band=body.duration_band,
        difficulty=body.difficulty,
        outcome=body.outcome,
        questions=body.questions,
        salary_discussed_at_stage=body.salary_discussed_at_stage,
        experience_rating=body.experience_rating,
        description=body.description,
        status="pending_moderation",
        policy_version=POLICY_VERSION,
        search_text=content_text(*body.questions, body.description),
    )
    session.add(item)
    await session.flush()
    _enqueue(session, "interview", item.id)
    return item


# --- the public representation ---------------------------------------------------------------------


def contextual_review_ids(company: Company) -> Select[str]:
    """Reveal job details only for a cohort of distinct authors in the same public season.

    The same predicate applies before filtering, pagination and serialization. A filter on a
    suppressed field must never confirm that a particular review matches it.
    """
    if is_small_company(company.size_band):
        return select(Review.id).where(false())
    dimensions = (
        Review.published_year,
        Review.published_season,
        Review.employment_status,
        Review.role_family,
        Review.tenure_band,
        Review.solicited,
        Review.verification,
    )
    published = (Review.company_id == company.id, Review.status == "published")
    cohorts = (
        select(*dimensions)
        .where(*published)
        .group_by(*dimensions)
        .having(func.count(Review.contributor_hash.distinct()) >= DEFAULT_POLICY.min_rating_reviews)
        .subquery()
    )
    matches = and_(*(col.is_not_distinct_from(cohorts.c[col.key]) for col in dimensions))
    return select(Review.id).join(cohorts, matches).where(*published)


def public_review(
    review: Review,
    company: Company,
    response: EmployerResponse | None = None,
    locale: str = "fa",
    *,
    context_visible: bool = False,
) -> dict[str, Any]:
    """The public card and the employer queue share a fail-closed representation."""
    visible = context_visible and not is_small_company(company.size_band)
    body: dict[str, Any] = {
        "id": review.id,
        "company_id": review.company_id,
        "employment_status": review.employment_status if visible else None,
        "role_family": review.role_family if visible else None,
        "tenure_band": review.tenure_band if visible else None,
        "ratings": review.ratings,
        "pros": review.pros,
        "cons": review.cons,
        "advice": review.advice,
        "verified": visible and review.verification != "none",
        "solicited": review.solicited,
        "season": season_label(review.published_year, review.published_season, locale),
        "edited": review.edited_season is not None,
        "helpful": count_bucket(review.helpful_count),
        "response": public_response(response, review.version) if response is not None else None,
    }
    return body


def public_interview(
    item: InterviewExperience,
    company: Company,
    response: EmployerResponse | None = None,
    locale: str = "fa",
) -> dict[str, Any]:
    return {
        "id": item.id,
        "company_id": item.company_id,
        "role_id": item.role_id,
        "stages": item.stages,
        "duration_band": item.duration_band,
        "difficulty": item.difficulty,
        "outcome": item.outcome,
        "questions": item.questions,
        "salary_discussed_at_stage": item.salary_discussed_at_stage,
        "experience_rating": item.experience_rating,
        "description": item.description,
        "verified": item.verification != "none",
        "season": season_label(item.published_year, item.published_season, locale),
        "edited": item.edited_season is not None,
        "helpful": count_bucket(item.helpful_count),
        "response": public_response(response, item.version) if response is not None else None,
    }


def public_response(
    response: EmployerResponse | None, content_version: int
) -> dict[str, Any] | None:
    if response is None or response.status != "published":
        return None
    if response.review_removed:
        return {"id": response.id, "label_fa": "نظر حذف شده", "hidden": True}
    return {
        "id": response.id,
        "body": response.body,
        "signature": response.signature,
        "edited": response.edited,
        "responded_to_older_version": response.responded_to_version < content_version,
    }


def own_view(item: Content) -> dict[str, Any]:
    """The author's own view of their content: status, reason code and the editable text."""
    kind = "review" if isinstance(item, Review) else "interview"
    body: dict[str, Any] = {
        "id": item.id,
        "kind": kind,
        "company_id": item.company_id,
        "status": item.status,
        "reason_code": item.status_reason,
        "version": item.version,
        "pending_revision": item.pending_revision,
        "season": season_label(item.published_year, item.published_season),
    }
    if isinstance(item, Review):
        body.update(
            employment_status=item.employment_status,
            ratings=item.ratings,
            pros=item.pros,
            cons=item.cons,
            advice=item.advice,
        )
    else:
        body.update(
            stages=item.stages,
            outcome=item.outcome,
            difficulty=item.difficulty,
            experience_rating=item.experience_rating,
            questions=item.questions,
            description=item.description,
        )
    return body


# --- publication, edit, withdraw, vote ---------------------------------------------------------------


def schedule(item: Content) -> None:
    """Moderation approved the text: it goes live after a random delay of 1 to 7 days."""
    item.status = "scheduled"
    item.publish_at = clock.now() + publish_delay()
    item.status_reason = None


async def publish(session: AsyncSession, item: Content) -> dict[str, Any]:
    """Make a scheduled item public; returns the data of its ``shafaf.review.published`` event."""
    now = clock.now()
    year, season = season_of(now)
    item.status, item.published_at = "published", now
    if item.published_year is None:
        item.published_year, item.published_season = year, season
    company = await session.get(Company, item.company_id)
    assert company is not None  # noqa: S101 - an item cannot outlive its company page
    cache = await company_service.recompute_rating_cache(session, company)
    kind = "company_review" if isinstance(item, Review) else "interview_experience"
    data = {
        "review_id": item.id,
        "kind": kind,
        "company_id": item.company_id,
        "rating_count": int(cache.get("review_count", 0) or 0),
    }
    if company.core_company_id:
        data["core_company_id"] = company.core_company_id
    if company.managed_by_org_id:
        data["org_id"] = company.managed_by_org_id
    emit(session, type="shafaf.review.published", subject=item.id, data=data, key=company.id)
    return data


async def unpublish(
    session: AsyncSession, item: Content, *, status: str, reason: str | None = None
) -> None:
    """A published item stops being public (author deletion, a decision, a takedown)."""
    was_public = item.status in {"published", "hidden_interim"}
    item.status, item.status_reason = status, reason
    if not was_public:
        return
    company = await session.get(Company, item.company_id)
    if company is None:
        return
    cache = await company_service.recompute_rating_cache(session, company)
    kind = "company_review" if isinstance(item, Review) else "interview_experience"
    data = {
        "review_id": item.id,
        "kind": kind,
        "company_id": company.id,
        "rating_count": int(cache.get("review_count", 0) or 0),
    }
    if company.core_company_id:
        data["core_company_id"] = company.core_company_id
    if company.managed_by_org_id:
        data["org_id"] = company.managed_by_org_id
    emit(session, type="shafaf.review.removed", subject=item.id, data=data, key=company.id)
    for response in (
        await session.scalars(select(EmployerResponse).where(EmployerResponse.target_id == item.id))
    ).all():
        response.review_removed = True


def editable(item: Content) -> bool:
    if item.status not in {"pending_moderation", "scheduled", "published", "needs_changes"}:
        return False
    return not (
        isinstance(item, Review)
        and item.status == "published"
        and item.published_at is not None
        and clock.now() - item.published_at > timedelta(days=EDIT_DAYS)
    )


async def supersede_pending(session: AsyncSession, kind: str, item_id: str) -> None:
    """Retire only the content checks for the previous text under the author's row lock.

    Completed decisions and separate reports, waves and appeals retain their own history.
    A leased worker retry on the old job will see a finished receipt.
    """
    await session.execute(
        update(ModerationJob)
        .where(
            ModerationJob.target_type == kind,
            ModerationJob.target_id == item_id,
            ModerationJob.kind.in_(("initial", "edit")),
            ModerationJob.status.in_(("queued", "locked")),
        )
        .values(status="done", locked_until=None, result={"superseded": True})
    )
    await session.execute(
        update(ModerationCase)
        .where(
            ModerationCase.target_type == kind,
            ModerationCase.target_id == item_id,
            ModerationCase.queue.in_(("review", "edit")),
            ModerationCase.status.in_(("open", "claimed")),
        )
        .values(status="superseded", claimed_by=None, claimed_at=None)
    )


async def edit_review(
    session: AsyncSession,
    contributors: Contributors,
    *,
    user_id: str,
    review_id: str,
    body: ReviewPatch,
    if_match: str,
) -> Review:
    review = await owned(session, contributors, user_id, review_id, "review")
    assert isinstance(review, Review)  # noqa: S101
    # Compare the exact tag only after locking the author's own review.
    if if_match != etag(review.version):
        raise Problem(412, "version-conflict", "Resource changed", current_version=review.version)
    if review.status == "published" and not editable(review):
        raise Problem(409, "edit-window-closed", "The edit window of 90 days has closed")
    if review.status in {"removed", "rejected", "withdrawn"}:
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    block_if_personal(body.pros, body.cons, body.advice)
    changes = {k: v for k, v in body.model_dump(exclude_none=True).items()}
    if not changes or (
        not review.pending_revision and all(getattr(review, k) == v for k, v in changes.items())
    ):
        return review
    await supersede_pending(session, "review", review.id)
    if review.status in {"published", "hidden_interim"}:
        for earlier in await waiting_edits(session, [review.id]):
            changes = {**earlier.body, **changes}  # a second edit adds to the one still waiting
            earlier.status = "replaced"
        session.add(
            ReviewRevision(
                id=new_id("rvn"),
                target_type="review",
                target_id=review.id,
                body=changes,
                tenant_id="public",
            )
        )
        review.pending_revision = True  # readers keep the earlier text until it is approved
    else:
        for key, value in changes.items():
            setattr(review, key, value)
        review.search_text = content_text(review.pros, review.cons, review.advice)
        # A replacement must never inherit publication approval for earlier text.
        review.status = "pending_moderation"
        review.status_reason = None
        review.publish_at = None
    review.version += 1
    _enqueue(session, "review", review.id, "edit")
    return review


async def waiting_edits(session: AsyncSession, ids: list[str]) -> list[ReviewRevision]:
    """Edits of published reviews that a moderator has not decided yet, the oldest first."""
    if not ids:
        return []
    stmt = (
        select(ReviewRevision)
        .where(
            ReviewRevision.target_id.in_(ids),
            ReviewRevision.status == "pending_moderation",
        )
        .order_by(ReviewRevision.created_at)
    )
    return list((await session.scalars(stmt)).all())


async def apply_revision(session: AsyncSession, item: Content) -> None:
    """The edit of a published item was approved: swap the text, mark it edited."""
    revision = (
        await session.scalars(
            select(ReviewRevision)
            .where(
                ReviewRevision.target_id == item.id, ReviewRevision.status == "pending_moderation"
            )
            .order_by(ReviewRevision.created_at.desc())
            .limit(1)
        )
    ).first()
    if revision is None:
        return
    for key, value in revision.body.items():
        setattr(item, key, value)
    revision.status = "approved"
    item.pending_revision = False
    year, season = season_of(clock.now())
    item.edited_season = season_label(year, season) or ""
    if isinstance(item, Review):
        item.search_text = content_text(item.pros, item.cons, item.advice)
        company = await session.get(Company, item.company_id)
        if company is not None:
            await company_service.recompute_rating_cache(session, company)


async def owned(
    session: AsyncSession, contributors: Contributors, user_id: str, item_id: str, kind: str
) -> Content:
    """Serialize edits and withdrawals before checking ownership and If-Match."""
    model: Any = Review if kind == "review" else InterviewExperience
    row = await session.scalar(
        select(model)
        .where(
            model.id == item_id,
            model.contributor_hash == contributors.hash(user_id, kind),
            model.status != "withdrawn",
        )
        .with_for_update()
    )
    if row is None:
        raise Problem(404, "not-found", "Not found")
    return row  # type: ignore[no-any-return]


async def withdraw(
    session: AsyncSession, contributors: Contributors, *, user_id: str, item_id: str, kind: str
) -> None:
    row = await owned(session, contributors, user_id, item_id, kind)
    await supersede_pending(session, kind, item_id)
    await unpublish(session, row, status="withdrawn")
    await contributors.release(session, contributors.hash(user_id, "access"), row.id)


async def vote(
    session: AsyncSession,
    contributors: Contributors,
    *,
    user_id: str,
    target_type: str,
    target_id: str,
    employer_check: Any,
    on: bool = True,
) -> int:
    model: Any = Review if target_type == "review" else InterviewExperience
    item = await session.get(model, target_id)
    if item is None or item.status != "published":
        raise Problem(404, "not-found", "Not found")
    if item.contributor_hash == contributors.hash(user_id, target_type) or await employer_check(
        user_id, item.company_id
    ):
        raise Problem(
            403, "self-review-forbidden", "Authors and the company's representatives cannot vote"
        )
    voter = await contributors.ensure_link(session, user_id, "vote")
    existing = await session.get(ReviewVote, (target_type, target_id, voter))
    if on and existing is None:
        session.add(
            ReviewVote(
                target_type=target_type,
                target_id=target_id,
                voter_hash=voter,
                created_at=clock.now(),
                tenant_id="public",
            )
        )
        item.helpful_count += 1
    elif not on and existing is not None:
        await session.delete(existing)
        item.helpful_count = max(0, item.helpful_count - 1)
    await session.flush()
    return int(item.helpful_count)


# --- interview statistics (at least five experiences) --------------------------------------------------


async def interview_stats(
    session: AsyncSession, company_id: str, minimum: int = 5
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(InterviewExperience).where(
                InterviewExperience.company_id == company_id,
                InterviewExperience.status == "published",
            )
        )
    ).all()
    # Repeated applications by one person must not unlock employer-level aggregates.
    latest = {
        r.contributor_hash: r for r in sorted(rows, key=lambda r: r.published_at or clock.now())
    }
    rows = list(latest.values())
    if len(rows) < minimum:
        return {"count_bucket": count_bucket(len(rows)), "available": False}
    offers = sum(1 for r in rows if r.outcome == "offer")
    order = ["<1w", "1-2w", "2-4w", "1-2m", "2m+"]
    durations = sorted(order.index(r.duration_band) for r in rows)
    stage_counts: dict[str, int] = {}
    for r in rows:
        for stage in r.stages:
            stage_counts[stage] = stage_counts.get(stage, 0) + 1
    share = offers / len(rows)
    return {
        "available": True,
        "count_bucket": count_bucket(len(rows)),
        "offer_rate_band": "<25%"
        if share < 0.25
        else "25-50%"
        if share < 0.5
        else "50-75%"
        if share < 0.75
        else "75%+",
        "median_duration_band": order[durations[len(durations) // 2]],
        "difficulty": round(sum(r.difficulty for r in rows) / len(rows), 1),
        "common_stages": [
            s for s, c in sorted(stage_counts.items(), key=lambda kv: -kv[1]) if c >= len(rows) / 2
        ],
    }
