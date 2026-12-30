"""Company pages, reviews and interview experiences: public reading, anonymous writing."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import JSONResponse
from pydantic import Field, field_validator
from sqlalchemy import any_, func, or_, select, update

from shafaf_api import clock
from shafaf_api.concurrency import set_etag
from shafaf_api.deps import ContributorsDep, PlatformDep, PublicDB, SearchDep, SettingsDep
from shafaf_api.errors import STANDARD_ERRORS, Problem, problem_responses
from shafaf_api.idempotency import IdempotentRoute
from shafaf_api.listing import count
from shafaf_api.models.content import EmployerResponse, InterviewExperience, Review
from shafaf_api.models.employer import SummaryText
from shafaf_api.models.public import Company
from shafaf_api.pagination import Cursor, Limit, Page, decode_keyset, encode_keyset
from shafaf_api.ratelimit import check, ip_hash
from shafaf_api.schemas.common import Strict
from shafaf_api.security import MaybePrincipal, Principal, require_user
from shafaf_api.services import companies as company_service
from shafaf_api.services import content as content_service
from shafaf_api.services import employer as employer_service
from shafaf_api.services.common import content_text
from shafaf_api.services.notify import deliver
from shafaf_common.anonymity import DEFAULT_POLICY
from shafaf_common.persian import search_key
from shafaf_common.taxonomy import location_exists

router = APIRouter(tags=["companies"], route_class=IdempotentRoute)
Writer = Annotated[Principal, Depends(require_user("shafaf.reviews:write"))]


async def read_limit(request: Request, response: Response, principal: MaybePrincipal) -> None:
    if principal is None:
        await check(request, response, "public_burst", ip_hash(request))
        await check(request, response, "public_read", ip_hash(request))
    else:
        await check(request, response, "full_read", principal.sub)


async def write_limit(request: Request, response: Response, principal: Writer) -> None:
    await check(request, response, "contribute", principal.sub)
    await check(request, response, "contribute_day", principal.sub)


Limited = Annotated[None, Depends(read_limit)]
WriteLimited = Annotated[None, Depends(write_limit)]


def moved(slug: str, target: str, path: str = "") -> JSONResponse:
    return JSONResponse(
        {"slug": target, "moved_from": slug},
        status_code=301,
        headers={"Location": f"/v1/companies/{target}{path}"},
    )


async def _company(session: PublicDB, slug: str) -> tuple[Company | None, JSONResponse | None]:
    resolved = await company_service.by_slug(session, slug)
    if resolved.redirect_to:
        return None, moved(slug, resolved.redirect_to)
    if resolved.company is None:
        raise Problem(404, "company-not-found", "Company not found")
    return resolved.company, None


@router.get("/companies", responses=problem_responses(*STANDARD_ERRORS))
async def list_companies(
    session: PublicDB,
    search: SearchDep,
    settings: SettingsDep,
    _: Limited,
    q: Annotated[str | None, Query(max_length=80)] = None,
    industry: Annotated[str | None, Query(max_length=40)] = None,
    size: Annotated[
        Literal["1-9", "10-19", "20-49", "50-199", "200-999", "1000+"] | None, Query()
    ] = None,
    city: Annotated[str | None, Query(max_length=60)] = None,
    rated: bool | None = None,
    limit: Limit = 20,
    cursor: Cursor = None,
) -> dict[str, Any]:
    """Search by Persian or English name, alias or domain (Persian normalisation and Finglish), or browse."""
    base = str(settings.public_url).rstrip("/")
    stmt = select(Company).where(Company.status == "active")
    if industry:
        stmt = stmt.where(Company.industry == industry)
    if size:
        stmt = stmt.where(Company.size_band == size)
    if city:
        stmt = stmt.where(any_(Company.cities) == city)
    if rated is not None:
        has = Company.rating_cache.has_key("overall")
        stmt = stmt.where(has if rated else ~has)
    if q:  # best match first, together with the filters
        start = _place(cursor)
        ranked = await search.ranked_companies(session, q, stmt)
        total = await count(session, ranked)
        page = (await session.scalars(ranked.offset(start).limit(limit))).all()
        return {
            "items": [company_service.public_view(c, base_url=base) for c in page],
            "next_cursor": str(start + limit) if total > start + limit else None,
            "previous_cursor": str(start - limit) if start > limit else None,
            "has_previous": start > 0,
            "total": total,
        }
    total = await count(session, stmt)
    previous = None
    if cursor:
        value, _last_id = decode_keyset(cursor)
        # The incoming cursor ends the previous page. Its predecessor is one filtered page back.
        boundary = await session.scalar(
            stmt.where(Company.slug <= value).order_by(Company.slug.desc()).offset(limit).limit(1)
        )
        if boundary is not None:
            previous = encode_keyset(boundary.slug, boundary.id)
        stmt = stmt.where(Company.slug > value)
    rows = list((await session.scalars(stmt.order_by(Company.slug).limit(limit + 1))).all())
    nxt = encode_keyset(rows[limit - 1].slug, rows[limit - 1].id) if len(rows) > limit else None
    return {
        "items": [company_service.public_view(c, base_url=base) for c in rows[:limit]],
        "next_cursor": nxt,
        "previous_cursor": previous,
        "has_previous": cursor is not None,
        "total": total,
    }


def _place(cursor: str | None) -> int:
    if not cursor:
        return 0
    if not cursor.isascii() or not cursor.isdigit() or len(cursor) > 9:
        raise Problem(400, "invalid-cursor", "Invalid cursor")
    return int(cursor)


@router.get("/companies/{slug}", responses=problem_responses(*STANDARD_ERRORS, 301))
async def get_company(
    slug: str, request: Request, session: PublicDB, settings: SettingsDep, _: Limited
) -> Any:
    company, redirect = await _company(session, slug)
    if redirect is not None:
        return redirect
    assert company is not None  # noqa: S101
    await employer_service.count_view(session, company.id)
    summary = await company_service.current_summary(session, company.id)
    return company_service.public_view(company, summary, str(settings.public_url).rstrip("/"))


@router.get("/companies/{slug}/ratings", responses=problem_responses(*STANDARD_ERRORS, 301))
async def ratings(slug: str, session: PublicDB, _: Limited) -> Any:
    company, redirect = await _company(session, slug)
    if redirect is not None:
        return redirect
    assert company is not None  # noqa: S101
    cache = dict(company.rating_cache or {})
    count = int(cache.pop("review_count", 0) or 0)
    return {
        "company_id": company.id,
        "ratings": {
            k: v for k, v in cache.items() if k not in {"interview_count", "pay_timeliness"}
        },
        "review_count_bucket": __import__(
            "shafaf_common.anonymity", fromlist=["count_bucket"]
        ).count_bucket(count),
        "pay_timeliness": cache.get("pay_timeliness"),
    }


@router.get("/companies/{slug}/summary", responses=problem_responses(*STANDARD_ERRORS, 301))
async def summary(slug: str, session: PublicDB, _: Limited) -> Any:
    company, redirect = await _company(session, slug)
    if redirect is not None:
        return redirect
    assert company is not None  # noqa: S101
    row = await company_service.current_summary(session, company.id)
    if row is None:
        return {"available": False, "reason": "not_enough_reviews_or_ai_unavailable"}
    return {
        "available": True,
        "generated_with_ai": row.method == "ai",
        "pros": row.pros,
        "cons": row.cons,
        "report_error": "POST /v1/companies/{slug}/summary/report",
        "prompt_version": row.prompt_version,
    }


@router.post(
    "/companies/{slug}/summary/report",
    status_code=202,
    responses=problem_responses(*STANDARD_ERRORS),
)
async def report_summary_error(slug: str, session: PublicDB, principal: Writer) -> dict[str, str]:
    """Report an error in the current public summary. If it is no longer visible, the response is 404.

    خطای خلاصه‌ی عمومی شرکت را گزارش کنید. اگر خلاصه دیگر قابل نمایش نباشد، درخواست با پاسخ ۴۰۴ رد می‌شود.
    """
    company, _redirect = await _company(session, slug)
    row = await company_service.current_summary(session, company.id) if company else None
    if row is not None:
        # Increment in the database so two reports cannot overwrite each other.
        reported = await session.scalar(
            update(SummaryText)
            .where(
                SummaryText.id == row.id,
                SummaryText.company_id == row.company_id,
                SummaryText.status == "current",
            )
            .values(error_reports=SummaryText.error_reports + 1)
            .returning(SummaryText.id)
        )
        if reported is not None:
            return {"status": "received"}
    raise Problem(404, "summary-not-found", "No public summary for this company")


@router.get("/companies/{slug}/salaries", responses=problem_responses(*STANDARD_ERRORS, 301))
async def company_salaries(slug: str, session: PublicDB, _: Limited) -> Any:
    """Published cells of this company, else the link to the industry x size x city level."""
    from shafaf_api.models.stats import AggregateCell
    from shafaf_api.services.stats import active_version

    company, redirect = await _company(session, slug)
    if redirect is not None:
        return redirect
    assert company is not None  # noqa: S101
    version = await active_version(session)
    items = []
    if version is not None:
        cells = (
            await session.scalars(
                select(AggregateCell).where(
                    AggregateCell.data_version == version.version,
                    AggregateCell.company_id == company.id,
                    AggregateCell.series == "reported",
                    AggregateCell.basis == "real",
                    AggregateCell.pay == "net",
                )
            )
        ).all()
        from shafaf_api.models.public import RoleRef
        from shafaf_common.anonymity import public_range

        for cell in cells:
            role = await session.get(RoleRef, cell.role_id)
            low, high = public_range(cell.p50)
            items.append(
                {
                    "role": {"slug": role.slug, "title_fa": role.title_fa} if role else None,
                    "p50_range": {"min": low, "max": high, "currency": cell.currency},
                    "n_bucket": cell.n_bucket,
                    "confidence": cell.confidence,
                }
            )
    fallback = None
    if not items and company.industry:
        fallback = {
            "level": "industry_size_city",
            "industry": company.industry,
            "size_band": company.size_band,
            "cities": company.cities[:3],
        }
    return {"company_id": company.id, "items": items, "fallback": fallback}


class SuggestionIn(Strict):
    name_fa: str = Field(min_length=2, max_length=200)
    name_en: str | None = Field(default=None, max_length=200)
    city: str | None = Field(default=None, max_length=80)
    website: str | None = Field(default=None, max_length=300)


@router.post("/company-suggestions", status_code=202, responses=problem_responses(*STANDARD_ERRORS))
async def suggest_company(
    body: SuggestionIn, session: PublicDB, contributors: ContributorsDep, principal: Writer
) -> dict[str, Any]:
    row = await company_service.suggest(
        session,
        name_fa=body.name_fa,
        name_en=body.name_en,
        city=body.city,
        website=body.website,
        by_hash=await contributors.ensure_link(session, principal.sub, "suggestion"),
    )
    return {
        "id": row.id,
        "status": "pending",
        "note": "پس از بررسی ناظر ساخته می‌شود؛ نظر روی آن تا آن زمان منتظر می‌ماند.",
    }


# --- reviews ------------------------------------------------------------------------------------------

REVIEW_SORTS = Literal["newest", "helpful", "rating_high", "rating_low"]


@router.get("/companies/{slug}/reviews", responses=problem_responses(*STANDARD_ERRORS, 301))
async def list_reviews(
    slug: str,
    session: PublicDB,
    search: SearchDep,
    _: Limited,
    sort: REVIEW_SORTS = "newest",
    employment_status: Literal["current", "former"] | None = None,
    role_family: str | None = None,
    season: Annotated[str | None, Query(pattern=r"^1[34]\d{2}-[1-4]$")] = None,
    q: Annotated[str | None, Query(max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: Cursor = None,
) -> Any:
    """Published reviews, twenty at a time. Times are seasons only; helpful votes are ranges."""
    company, redirect = await _company(session, slug)
    if redirect is not None:
        return redirect
    assert company is not None  # noqa: S101
    context = Review.id.in_(content_service.contextual_review_ids(company))
    stmt = select(Review, context).where(
        Review.company_id == company.id, Review.status == "published"
    )
    if employment_status or role_family:
        stmt = stmt.where(context)
    if employment_status:
        stmt = stmt.where(Review.employment_status == employment_status)
    if role_family:
        stmt = stmt.where(Review.role_family == role_family)
    if season:
        year, number = season.split("-")
        stmt = stmt.where(
            Review.published_year == int(year), Review.published_season == int(number)
        )
    if q:
        ids = await search.review_ids(session, company.id, q)
        stmt = stmt.where(Review.id.in_(ids or ["-"]))
    order = {
        "newest": [Review.publish_at.desc(), Review.id.desc()],
        "helpful": [Review.helpful_count.desc(), Review.id.desc()],
        "rating_high": [Review.ratings["overall"].as_integer().desc(), Review.id.desc()],
        "rating_low": [Review.ratings["overall"].as_integer().asc(), Review.id.desc()],
    }[sort]
    offset = int(decode_keyset(cursor)[0]) if cursor else 0
    rows = (await session.execute(stmt.order_by(*order).offset(offset).limit(limit + 1))).all()
    responses = {
        r.target_id: r
        for r in (
            await session.scalars(
                select(EmployerResponse).where(
                    EmployerResponse.target_id.in_([r.id for r, _visible in rows] or ["-"]),
                    EmployerResponse.status == "published",
                )
            )
        ).all()
    }
    items = [
        content_service.public_review(r, company, responses.get(r.id), context_visible=visible)
        for r, visible in rows[:limit]
    ]
    return {
        "items": items,
        "next_cursor": encode_keyset(str(offset + limit), "o") if len(rows) > limit else None,
    }


class PreviewIn(Strict):
    pros: str = Field(default="", max_length=3000)
    cons: str = Field(default="", max_length=3000)
    advice: str | None = Field(default=None, max_length=3000)
    questions: list[str] = Field(default_factory=list, max_length=10)
    rewrite: bool = False


@router.post("/reviews/preview", responses=problem_responses(*STANDARD_ERRORS))
async def preview(
    body: PreviewIn,
    platform: PlatformDep,
    settings: SettingsDep,
    principal: Writer,
    request: Request,
) -> dict[str, Any]:
    """Exactly what a reader would see, with personal data found by the rules; nothing is stored. An AI rewrite
    is a suggestion the author may accept: it is only offered when a model answers."""
    from shafaf_api.models.platform import AuditRecord  # noqa: F401
    from shafaf_common.platform import CoreError, CoreUnavailable

    text = "\n".join([body.pros, body.cons, body.advice or "", *body.questions])
    result = content_service.preview(text)
    result["rewrite"] = None
    result["ai_available"] = False
    if body.rewrite and result["needs_review"] and settings.ai_enabled:
        try:
            answer = await platform.ai_chat(
                "prompts/shafaf/anonymize-rewrite",
                {"text": result["masked_preview"], "spans": result["spans"]},
            )
            result["rewrite"], result["ai_available"] = answer["output"], True
        except CoreUnavailable, CoreError:
            result["ai_available"] = False
    return result


@router.post(
    "/companies/{slug}/reviews", status_code=201, responses=problem_responses(*STANDARD_ERRORS, 301)
)
async def create_review(
    slug: str,
    body: content_service.ReviewIn,
    response: Response,
    request: Request,
    session: PublicDB,
    platform: PlatformDep,
    contributors: ContributorsDep,
    settings: SettingsDep,
    principal: Writer,
    _: WriteLimited,
) -> Any:
    from shafaf_api.ratelimit import ip_hash as _ip
    from shafaf_common.crypto import fingerprint

    company, redirect = await _company(session, slug)
    if redirect is not None:
        return redirect
    assert company is not None  # noqa: S101

    async def employer_check(user_id: str, company_id: str) -> bool:
        return await _is_employer(request, user_id, company_id)

    review = await content_service.create_review(
        session,
        contributors,
        user_id=principal.sub,
        company_id=company.id,
        body=body,
        employer_check=employer_check,
    )
    review.net_hash, review.signals_at = _ip(request), clock.now()
    review.device_hash = fingerprint(
        settings.secret_bytes, "ua", request.headers.get("user-agent", "")
    )
    set_etag(response, review.version)
    response.headers["Location"] = f"/v1/reviews/{review.id}"
    return {
        "id": review.id,
        "status": review.status,
        "note": "پس از بررسی با تأخیر تصادفی ۱ تا ۷ روز منتشر می‌شود.",
    }


async def _is_employer(request: Request, user_id: str, company_id: str) -> bool:
    from shafaf_api.db import system_session

    async with system_session(request.app.state.sessionmaker) as session:
        return await content_service.is_employer_of(session, user_id, company_id)


@router.get("/reviews/{review_id}", responses=problem_responses(*STANDARD_ERRORS))
async def get_review(review_id: str, session: PublicDB, _: Limited) -> dict[str, Any]:
    review = await session.get(Review, review_id)
    if review is None or review.status != "published":
        raise Problem(404, "not-found", "Not found")
    company = await session.get(Company, review.company_id)
    assert company is not None  # noqa: S101
    response = (
        await session.scalars(
            select(EmployerResponse).where(
                EmployerResponse.target_id == review.id, EmployerResponse.status == "published"
            )
        )
    ).first()
    visible = await session.scalar(
        content_service.contextual_review_ids(company).where(Review.id == review.id)
    )
    return {
        **content_service.public_review(
            review, company, response, context_visible=visible is not None
        ),
        "company": {"slug": company.slug, "name_fa": company.name_fa},
    }


@router.patch("/reviews/{review_id}", responses=problem_responses(*STANDARD_ERRORS, 412, 428))
async def edit_review(
    review_id: str,
    body: content_service.ReviewPatch,
    response: Response,
    session: PublicDB,
    contributors: ContributorsDep,
    principal: Writer,
    if_match: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Edit within 90 days of publication. The earlier text stays public until approval.

    Send the current version in `If-Match`. A missing header returns 428 and a stale version returns 412.

    تا ۹۰ روز پس از انتشار می‌توانید نظر را ویرایش کنید. نسخه‌ی فعلی را در `If-Match` بفرستید.
    اگر این سرآیند را نفرستید پاسخ ۴۲۸ و اگر نسخه قدیمی باشد پاسخ ۴۱۲ است.
    """
    if if_match is None:
        raise Problem(428, "precondition-required", "If-Match header required")
    review = await content_service.edit_review(
        session,
        contributors,
        user_id=principal.sub,
        review_id=review_id,
        body=body,
        if_match=if_match,
    )
    set_etag(response, review.version)
    return content_service.own_view(review)


@router.delete(
    "/reviews/{review_id}", status_code=204, responses=problem_responses(*STANDARD_ERRORS)
)
async def delete_review(
    review_id: str, session: PublicDB, contributors: ContributorsDep, principal: Writer
) -> Response:
    await content_service.withdraw(
        session, contributors, user_id=principal.sub, item_id=review_id, kind="review"
    )
    return Response(status_code=204)


@router.put("/reviews/{review_id}/vote", responses=problem_responses(*STANDARD_ERRORS))
async def vote_review(
    review_id: str,
    request: Request,
    session: PublicDB,
    contributors: ContributorsDep,
    principal: Writer,
) -> dict[str, str]:
    async def employer_check(user_id: str, company_id: str) -> bool:
        return await _is_employer(request, user_id, company_id)

    await content_service.vote(
        session,
        contributors,
        user_id=principal.sub,
        target_type="review",
        target_id=review_id,
        employer_check=employer_check,
        on=True,
    )
    return {"status": "voted"}


@router.delete(
    "/reviews/{review_id}/vote", status_code=204, responses=problem_responses(*STANDARD_ERRORS)
)
async def unvote_review(
    review_id: str,
    request: Request,
    session: PublicDB,
    contributors: ContributorsDep,
    principal: Writer,
) -> Response:
    async def employer_check(user_id: str, company_id: str) -> bool:
        return False

    await content_service.vote(
        session,
        contributors,
        user_id=principal.sub,
        target_type="review",
        target_id=review_id,
        employer_check=employer_check,
        on=False,
    )
    return Response(status_code=204)


# --- interviews ---------------------------------------------------------------------------------------


@router.get("/companies/{slug}/interviews", responses=problem_responses(*STANDARD_ERRORS, 301))
async def list_interviews(
    slug: str,
    session: PublicDB,
    _: Limited,
    limit: Annotated[int, Query(ge=1, le=100)] = 20,
    cursor: Cursor = None,
) -> Any:
    company, redirect = await _company(session, slug)
    if redirect is not None:
        return redirect
    assert company is not None  # noqa: S101
    offset = int(decode_keyset(cursor)[0]) if cursor else 0
    rows = list(
        (
            await session.scalars(
                select(InterviewExperience)
                .where(
                    InterviewExperience.company_id == company.id,
                    InterviewExperience.status == "published",
                )
                .order_by(InterviewExperience.publish_at.desc(), InterviewExperience.id.desc())
                .offset(offset)
                .limit(limit + 1)
            )
        ).all()
    )
    responses = {
        r.target_id: r
        for r in (
            await session.scalars(
                select(EmployerResponse).where(
                    EmployerResponse.target_id.in_([r.id for r in rows] or ["-"]),
                    EmployerResponse.status == "published",
                )
            )
        ).all()
    }
    return {
        "items": [
            content_service.public_interview(r, company, responses.get(r.id)) for r in rows[:limit]
        ],
        "next_cursor": encode_keyset(str(offset + limit), "o") if len(rows) > limit else None,
    }


@router.get(
    "/companies/{slug}/interviews/stats", responses=problem_responses(*STANDARD_ERRORS, 301)
)
async def interview_stats(slug: str, session: PublicDB, _: Limited) -> Any:
    company, redirect = await _company(session, slug)
    if redirect is not None:
        return redirect
    assert company is not None  # noqa: S101
    return await content_service.interview_stats(
        session, company.id, DEFAULT_POLICY.min_interview_stats
    )


@router.post(
    "/companies/{slug}/interviews",
    status_code=201,
    responses=problem_responses(*STANDARD_ERRORS, 301),
)
async def create_interview(
    slug: str,
    body: content_service.InterviewIn,
    request: Request,
    session: PublicDB,
    contributors: ContributorsDep,
    settings: SettingsDep,
    principal: Writer,
    _: WriteLimited,
) -> Any:
    from shafaf_api.ratelimit import ip_hash as _ip

    company, redirect = await _company(session, slug)
    if redirect is not None:
        return redirect
    assert company is not None  # noqa: S101

    async def employer_check(user_id: str, company_id: str) -> bool:
        return await _is_employer(request, user_id, company_id)

    item = await content_service.create_interview(
        session,
        contributors,
        user_id=principal.sub,
        company_id=company.id,
        body=body,
        employer_check=employer_check,
    )
    item.net_hash, item.signals_at = _ip(request), clock.now()
    return {"id": item.id, "status": item.status}


@router.get("/interviews/{interview_id}", responses=problem_responses(*STANDARD_ERRORS))
async def get_interview(interview_id: str, session: PublicDB, _: Limited) -> dict[str, Any]:
    item = await session.get(InterviewExperience, interview_id)
    if item is None or item.status != "published":
        raise Problem(404, "not-found", "Not found")
    company = await session.get(Company, item.company_id)
    assert company is not None  # noqa: S101
    response = (
        await session.scalars(
            select(EmployerResponse).where(
                EmployerResponse.target_id == item.id, EmployerResponse.status == "published"
            )
        )
    ).first()
    return {
        **content_service.public_interview(item, company, response),
        "company": {"slug": company.slug, "name_fa": company.name_fa},
    }


class InterviewPatch(Strict):
    difficulty: int | None = Field(default=None, ge=1, le=5)
    questions: list[str] | None = Field(default=None, max_length=10)
    description: str | None = Field(default=None, max_length=3000)
    experience_rating: int | None = Field(default=None, ge=1, le=5)

    @field_validator("questions")
    @classmethod
    def _questions(cls, value: list[str] | None) -> list[str] | None:
        return None if value is None else content_service.validate_questions(value)


@router.patch("/interviews/{interview_id}", responses=problem_responses(*STANDARD_ERRORS, 412, 428))
async def edit_interview(
    interview_id: str,
    body: InterviewPatch,
    response: Response,
    session: PublicDB,
    contributors: ContributorsDep,
    principal: Writer,
    if_match: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Edit an interview you own with `If-Match`. The entry returns to private review.

    Read the version from `GET /v1/me/contributions`. A missing header returns 428 and a stale version returns 412.
    Submit up to ten questions of 5–600 characters each, without personal details.

    نسخه‌ی فعلی تجربه‌ی مصاحبه را در `If-Match` بفرستید. اگر این سرآیند را نفرستید پاسخ ۴۲۸ و اگر نسخه قدیمی باشد پاسخ ۴۱۲ است.
    """
    if if_match is None:
        raise Problem(428, "precondition-required", "If-Match header required")
    item = await content_service.owned(
        session, contributors, principal.sub, interview_id, "interview"
    )
    if str(item.version) != if_match.strip('"'):
        raise Problem(412, "version-conflict", "Resource changed", current_version=item.version)
    if not isinstance(item, InterviewExperience) or not content_service.editable(item):
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    content_service.block_if_personal(*(body.questions or []), body.description)
    changes = body.model_dump(exclude_none=True)
    if not changes or all(getattr(item, key) == value for key, value in changes.items()):
        set_etag(response, item.version)
        return content_service.own_view(item)
    await content_service.supersede_pending(session, "interview", item.id)
    for key, value in changes.items():
        setattr(item, key, value)
    item.search_text = content_text(*item.questions, item.description)
    item.version += 1
    item.status = "pending_moderation"
    item.status_reason = None
    item.publish_at = None
    from shafaf_api.services import moderation

    moderation.enqueue(session, "interview", item.id, "edit")
    set_etag(response, item.version)
    return content_service.own_view(item)


@router.delete(
    "/interviews/{interview_id}", status_code=204, responses=problem_responses(*STANDARD_ERRORS)
)
async def delete_interview(
    interview_id: str, session: PublicDB, contributors: ContributorsDep, principal: Writer
) -> Response:
    await content_service.withdraw(
        session, contributors, user_id=principal.sub, item_id=interview_id, kind="interview"
    )
    return Response(status_code=204)


@router.put("/interviews/{interview_id}/vote", responses=problem_responses(*STANDARD_ERRORS))
async def vote_interview(
    interview_id: str,
    request: Request,
    session: PublicDB,
    contributors: ContributorsDep,
    principal: Writer,
) -> dict[str, str]:
    async def employer_check(user_id: str, company_id: str) -> bool:
        return await _is_employer(request, user_id, company_id)

    await content_service.vote(
        session,
        contributors,
        user_id=principal.sub,
        target_type="interview",
        target_id=interview_id,
        employer_check=employer_check,
        on=True,
    )
    return {"status": "voted"}


_ = (Page, deliver, func, or_, location_exists, search_key)
