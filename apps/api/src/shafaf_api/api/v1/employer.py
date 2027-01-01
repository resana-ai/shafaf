"""The employer's console API: claim a page, answer reviews, see page statistics, buy benchmark reports."""

from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request, Response
from fastapi.responses import PlainTextResponse
from pydantic import Field
from sqlalchemy import ARRAY, String, all_, literal, select

from shafaf_api import clock
from shafaf_api.concurrency import set_etag
from shafaf_api.db import PUBLIC, scoped, tenant_as
from shafaf_api.deps import OrgDB, PlatformDep, SettingsDep
from shafaf_api.errors import STANDARD_ERRORS, Problem, problem_responses
from shafaf_api.idempotency import IdempotentRoute
from shafaf_api.models.content import EmployerResponse, InterviewExperience, Review
from shafaf_api.models.employer import ClaimRequest, EmployerAccount
from shafaf_api.models.public import Company
from shafaf_api.models.reports import BenchmarkReport
from shafaf_api.ratelimit import check
from shafaf_api.schemas.common import Strict
from shafaf_api.security import Principal, require_org
from shafaf_api.services import benchmarks
from shafaf_api.services import companies as company_service
from shafaf_api.services import content as content_service
from shafaf_api.services import employer as employer_service
from shafaf_api.services.notify import to_users
from shafaf_common.platform import CoreError

router = APIRouter(prefix="/employer", tags=["employer"], route_class=IdempotentRoute)
Reader = Annotated[Principal, Depends(require_org("shafaf.employer:read"))]
Writer = Annotated[Principal, Depends(require_org("shafaf.employer:write"))]
BenchReader = Annotated[Principal, Depends(require_org("shafaf.benchmarks:read"))]
BenchWriter = Annotated[Principal, Depends(require_org("shafaf.benchmarks:write"))]


async def _limit(request: Request, response: Response, principal: Reader) -> None:
    await check(request, response, "employer_api", principal.org_id or principal.sub)


Limited = Annotated[None, Depends(_limit)]


async def _company(session: OrgDB, company_id: str) -> Company:
    async with tenant_as(session, PUBLIC):
        company = await session.get(Company, company_id)
    if company is None or company.status != "active":
        raise Problem(404, "company-not-found", "Company not found")
    return company


class ClaimIn(Strict):
    company_id: str = Field(max_length=40)
    email: str | None = Field(
        default=None, max_length=200, description="a work email on the company's domain"
    )


@router.post("/claims", status_code=201, responses=problem_responses(*STANDARD_ERRORS))
async def create_claim(
    body: ClaimIn, session: OrgDB, platform: PlatformDep, settings: SettingsDep, principal: Writer
) -> dict[str, Any]:
    """Claim a page: Core-verified companies are automatic; otherwise a work-email code, then a moderator when anything is unusual."""
    company = await _company(session, body.company_id)
    claim = await employer_service.start_claim(
        session,
        platform,
        settings,
        user_id=principal.sub,
        org_id=principal.org_id or "",
        company=company,
        email=body.email,
    )
    return {"id": claim.id, "status": claim.status, "method": claim.method, "needs": claim.needs}


class CodeIn(Strict):
    code: str = Field(pattern=r"^\d{6}$")


@router.post("/claims/{claim_id}/confirm", responses=problem_responses(*STANDARD_ERRORS))
async def confirm_claim(
    claim_id: str, body: CodeIn, session: OrgDB, platform: PlatformDep, principal: Writer
) -> dict[str, Any]:
    claim = await session.get(ClaimRequest, claim_id)
    if claim is None or claim.requested_by != principal.sub:
        raise Problem(404, "not-found", "Not found")
    claim = await employer_service.confirm_claim_code(session, platform, claim, body.code)
    return {"id": claim.id, "status": claim.status, "needs": claim.needs}


@router.get("/claims/{claim_id}", responses=problem_responses(*STANDARD_ERRORS))
async def get_claim(claim_id: str, session: OrgDB, principal: Reader) -> dict[str, Any]:
    claim = await session.get(ClaimRequest, claim_id)
    if claim is None:
        raise Problem(404, "not-found", "Not found")
    return {
        "id": claim.id,
        "company_id": claim.company_id,
        "status": claim.status,
        "method": claim.method,
        "needs": claim.needs,
    }


@router.get("/companies", responses=problem_responses(*STANDARD_ERRORS))
async def my_companies(session: OrgDB, principal: Reader, _: Limited) -> dict[str, Any]:
    accounts = (
        await session.scalars(
            select(EmployerAccount).where(
                EmployerAccount.org_id == principal.org_id,
                EmployerAccount.user_id == principal.sub,
                EmployerAccount.status == "active",
            )
        )
    ).all()
    items = []
    for account in accounts:
        company = await _company(session, account.company_id)
        items.append(
            {
                **company_service.public_view(company),
                "role": account.role,
                "core_linked": company.core_company_id is not None,
                "version": company.version,
            }
        )
    claims = (
        await session.scalars(
            select(ClaimRequest).where(
                ClaimRequest.org_id == principal.org_id,
                ClaimRequest.requested_by == principal.sub,
                ClaimRequest.status.in_(("pending", "contested")),
            )
        )
    ).all()
    return {
        "items": items,
        "pending_claims": [
            {
                "id": c.id,
                "company_id": c.company_id,
                "company": {"name_fa": named.name_fa, "name_en": named.name_en},
                "status": c.status,
                "needs": c.needs,
            }
            for c in claims
            for named in (await _company(session, c.company_id),)
        ],
    }


class CompanyPatch(Strict):
    website: str | None = Field(default=None, max_length=300)
    size_band: Literal["1-9", "10-19", "20-49", "50-199", "200-999", "1000+"] | None = None
    cities: list[str] | None = Field(default=None, max_length=20)
    logo_url: str | None = Field(default=None, max_length=500, pattern=r"^https://")


@router.patch("/companies/{company_id}", responses=problem_responses(*STANDARD_ERRORS))
async def patch_company(
    company_id: str,
    body: CompanyPatch,
    response: Response,
    session: OrgDB,
    principal: Writer,
    if_match: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Logo, website, size and cities, only while the page is not linked to Core (then Core is the source)."""
    company = await _company(session, company_id)
    await employer_service.require_role(
        session, company, principal.org_id or "", principal.sub, "owner"
    )
    if company.core_company_id:
        raise Problem(
            409, "invalid-transition", "This page is linked to a Core company: edit it there"
        )
    if if_match is None:
        raise Problem(428, "precondition-required", "If-Match header required")
    async with tenant_as(session, PUBLIC):
        company = await session.get(Company, company_id, with_for_update=True)  # type: ignore[assignment]
        assert company is not None  # noqa: S101
        if str(company.version) != if_match.strip('"'):
            raise Problem(
                412, "version-conflict", "Resource changed", current_version=company.version
            )
        changes = body.model_dump(exclude_none=True)
        if "website" in changes:
            company.website_domain = company_service.domain_of(changes.pop("website"))
        for key, value in changes.items():
            setattr(company, key, value)
        company.version += 1
        company_service.refresh_search_text(company)
        await session.flush()
    set_etag(response, company.version)
    return company_service.public_view(company)


@router.get("/companies/{company_id}/members", responses=problem_responses(*STANDARD_ERRORS))
async def members(
    company_id: str, session: OrgDB, platform: PlatformDep, principal: Writer, _: Limited
) -> dict[str, Any]:
    """Who runs this page, and the other members of the organisation, by name, who can be added."""
    company = await _company(session, company_id)
    await employer_service.require_role(
        session, company, principal.org_id or "", principal.sub, "owner"
    )
    rows = (
        await session.scalars(
            select(EmployerAccount).where(
                EmployerAccount.company_id == company.id,
                EmployerAccount.org_id == principal.org_id,
                EmployerAccount.status == "active",
            )
        )
    ).all()
    try:
        people = await platform.org_members(principal.org_id or "")
    except CoreError:  # the names are a help: without them the page still works
        people = []
    names = {
        str(m.get("user_id") or m.get("id")): m.get("name")
        for m in people
        if m.get("status", "active") == "active" and (m.get("user_id") or m.get("id"))
    }
    here = {r.user_id for r in rows}
    return {
        "items": [
            {
                "user_id": r.user_id,
                "name": names.get(r.user_id),
                "role": r.role,
                "verification_method": r.verification_method,
            }
            for r in rows
        ],
        "candidates": [
            {"user_id": user_id, "name": name}
            for user_id, name in names.items()
            if user_id not in here
        ],
    }


class MemberIn(Strict):
    role: Literal["owner", "editor"]


@router.put(
    "/companies/{company_id}/members/{user_id}", responses=problem_responses(*STANDARD_ERRORS)
)
async def put_member(
    company_id: str,
    user_id: str,
    body: MemberIn,
    session: OrgDB,
    platform: PlatformDep,
    principal: Writer,
) -> dict[str, Any]:
    company = await _company(session, company_id)
    await employer_service.require_role(
        session, company, principal.org_id or "", principal.sub, "owner"
    )
    limits = await employer_service.plan_limits(platform, principal.org_id or "")
    account = await employer_service.set_member(
        session,
        platform,
        company,
        principal.org_id or "",
        user_id,
        body.role,
        int(limits["members"]),
    )
    return {"user_id": account.user_id, "role": account.role}


@router.delete(
    "/companies/{company_id}/members/{user_id}",
    status_code=204,
    responses=problem_responses(*STANDARD_ERRORS),
)
async def delete_member(
    company_id: str, user_id: str, session: OrgDB, principal: Writer
) -> Response:
    company = await _company(session, company_id)
    await employer_service.require_role(
        session, company, principal.org_id or "", principal.sub, "owner"
    )
    await employer_service.remove_member(session, company, principal.org_id or "", user_id)
    return Response(status_code=204)


class OrgSettingsPatch(Strict):
    notify_new_review: Literal["instant", "daily", "off"] | None = None
    weekly_digest: bool | None = None
    response_signature: str | None = Field(default=None, max_length=120)
    report_defaults: dict[str, str] | None = None


def _settings_view(row: Any) -> dict[str, Any]:
    return {
        "notify_new_review": row.notify_new_review,
        "weekly_digest": row.weekly_digest,
        "response_signature": row.response_signature,
        "report_defaults": row.report_defaults,
        "plan": row.plan,
    }


@router.get("/settings", responses=problem_responses(*STANDARD_ERRORS))
async def get_org_settings(session: OrgDB, principal: Writer) -> dict[str, Any]:
    return _settings_view(await employer_service.settings_for(session, principal.org_id or ""))


@router.patch("/settings", responses=problem_responses(*STANDARD_ERRORS))
async def patch_org_settings(
    body: OrgSettingsPatch, session: OrgDB, principal: Writer
) -> dict[str, Any]:
    row = await employer_service.settings_for(session, principal.org_id or "")
    for key, value in body.model_dump(exclude_none=True).items():
        setattr(row, key, value)
    return _settings_view(row)


@router.get("/companies/{company_id}/reviews", responses=problem_responses(*STANDARD_ERRORS))
async def review_queue(
    company_id: str,
    session: OrgDB,
    principal: Reader,
    _: Limited,
    status: Literal["all", "unanswered"] = "unanswered",
    kind: Literal["review", "interview", "all"] = "all",
    limit: Annotated[int, Query(ge=1, le=100)] = 30,
) -> dict[str, Any]:
    """Published reviews and interviews of the page, to answer. Nothing identifies an author."""
    company = await _company(session, company_id)
    await employer_service.require_role(
        session, company, principal.org_id or "", principal.sub, "owner", "editor"
    )
    # Replies belong to the employer tenant. Carry only their target IDs into
    # the public queries so answered posts cannot consume the unanswered limit.
    replies = (
        EmployerResponse.company_id == company.id,
        EmployerResponse.org_id == principal.org_id,
        EmployerResponse.status != "deleted",
    )
    excluded = (
        list(await session.scalars(select(EmployerResponse.target_id).where(*replies)))
        if status == "unanswered"
        else []
    )
    # A single array parameter also works for employers with many past replies.
    answered_ids = all_(literal(excluded, type_=ARRAY(String(40))))
    async with tenant_as(session, PUBLIC):
        reviews = (
            (
                await session.execute(
                    select(Review, Review.id.in_(content_service.contextual_review_ids(company)))
                    .where(
                        Review.company_id == company.id,
                        Review.status == "published",
                        Review.id != answered_ids,
                    )
                    .order_by(Review.publish_at.desc().nulls_last(), Review.id.desc())
                    .limit(limit)
                )
            ).all()
            if kind in {"review", "all"}
            else []
        )
        interviews = (
            (
                await session.scalars(
                    select(InterviewExperience)
                    .where(
                        InterviewExperience.company_id == company.id,
                        InterviewExperience.status == "published",
                        InterviewExperience.id != answered_ids,
                    )
                    .order_by(
                        InterviewExperience.publish_at.desc().nulls_last(),
                        InterviewExperience.id.desc(),
                    )
                    .limit(limit)
                )
            ).all()
            if kind in {"interview", "all"}
            else []
        )
    # Both kinds share the same queue. Sort by the publication schedule without
    # serializing a timestamp or using a person's original submission time.
    schedule = {review.id: review.publish_at for review, _visible in reviews}
    schedule.update({interview.id: interview.publish_at for interview in interviews})
    answered: dict[str, EmployerResponse] = {}
    if status == "all" and schedule:
        rows = await session.scalars(
            select(EmployerResponse).where(*replies, EmployerResponse.target_id.in_(list(schedule)))
        )
        answered = {row.target_id: row for row in rows}
    items: list[dict[str, Any]] = [
        {
            "kind": "review",
            **content_service.public_review(review, company, context_visible=visible),
            "reply": _reply(answered.get(review.id)),
            "answered": review.id in answered,
        }
        for review, visible in reviews
    ]
    items += [
        {
            "kind": "interview",
            **content_service.public_interview(interview, company),
            "reply": _reply(answered.get(interview.id)),
            "answered": interview.id in answered,
        }
        for interview in interviews
    ]
    items.sort(
        key=lambda i: (schedule[i["id"]] is not None, schedule[i["id"]], i["id"]),
        reverse=True,
    )
    return {"items": items[:limit]}


def _reply(row: EmployerResponse | None) -> dict[str, Any] | None:
    return (
        None
        if row is None
        else {
            "id": row.id,
            "status": row.status,
            "body": row.body,
            "signature": row.signature,
            "edited": row.edited,
            "version": row.version,
        }
    )


class ReplyIn(Strict):
    review_id: str | None = Field(default=None, max_length=40)
    interview_id: str | None = Field(default=None, max_length=40)
    body: str = Field(min_length=10, max_length=3000)
    signature: str | None = Field(default=None, max_length=120)


@router.post(
    "/companies/{company_id}/responses",
    status_code=201,
    responses=problem_responses(*STANDARD_ERRORS),
)
async def post_response(
    company_id: str, body: ReplyIn, session: OrgDB, principal: Writer, _: Limited
) -> dict[str, Any]:
    """One official reply per text, up to 3000 characters; it passes content review before it shows."""
    company = await _company(session, company_id)
    account = await employer_service.require_role(
        session, company, principal.org_id or "", principal.sub, "owner", "editor"
    )
    if bool(body.review_id) == bool(body.interview_id):
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {"loc": ["body"], "msg": "send review_id or interview_id", "type": "value_error"}
            ],
        )
    target_type, target_id = (
        ("review", body.review_id) if body.review_id else ("interview", body.interview_id)
    )
    reply = await employer_service.reply(
        session,
        company,
        account,
        target_type=target_type,
        target_id=target_id or "",
        body=body.body,
        signature=body.signature,
    )
    return {
        "id": reply.id,
        "review_id": target_id,
        "status": reply.status,
        "created_at": reply.created_at.isoformat(),
    }


class ReplyPatch(Strict):
    body: str = Field(min_length=10, max_length=3000)
    signature: str | None = Field(default=None, max_length=120)


@router.get("/responses/{response_id}", responses=problem_responses(*STANDARD_ERRORS))
async def read_response(
    response_id: str, response: Response, session: OrgDB, principal: Reader
) -> dict[str, Any]:
    """One answer with its version: an edit sends that version in If-Match."""
    row = await session.get(EmployerResponse, response_id)
    if row is None or row.org_id != principal.org_id or row.status == "deleted":
        raise Problem(404, "not-found", "Not found")
    company = await _company(session, row.company_id)
    await employer_service.require_role(
        session, company, principal.org_id or "", principal.sub, "owner", "editor"
    )
    set_etag(response, row.version)
    return _reply(row) or {}


@router.patch("/responses/{response_id}", responses=problem_responses(*STANDARD_ERRORS))
async def patch_response(
    response_id: str,
    body: ReplyPatch,
    response: Response,
    session: OrgDB,
    principal: Writer,
    if_match: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    row = await session.get(EmployerResponse, response_id, with_for_update=True)
    if row is None or row.org_id != principal.org_id or row.status == "deleted":
        raise Problem(404, "not-found", "Not found")
    if if_match is None:
        raise Problem(428, "precondition-required", "If-Match header required")
    company = await _company(session, row.company_id)
    await employer_service.require_role(
        session, company, principal.org_id or "", principal.sub, "owner", "editor"
    )
    try:
        version = int(if_match.strip('"'))
    except ValueError as exc:
        raise Problem(
            412, "version-conflict", "Resource changed", current_version=row.version
        ) from exc
    row = await employer_service.edit_reply(
        session,
        row,
        body=body.body,
        signature=body.signature,
        if_match=version,
    )
    set_etag(response, row.version)
    return _reply(row) or {}


@router.delete(
    "/responses/{response_id}", status_code=204, responses=problem_responses(*STANDARD_ERRORS)
)
async def delete_response(response_id: str, session: OrgDB, principal: Writer) -> Response:
    row = await session.get(EmployerResponse, response_id, with_for_update=True)
    if row is None or row.org_id != principal.org_id:
        raise Problem(404, "not-found", "Not found")
    company = await _company(session, row.company_id)
    await employer_service.require_role(
        session, company, principal.org_id or "", principal.sub, "owner", "editor"
    )
    row.status = "deleted"
    await session.flush()
    async with tenant_as(session, PUBLIC):
        await content_service.supersede_pending(session, "response", row.id)
    return Response(status_code=204)


@router.get("/companies/{company_id}/stats", responses=problem_responses(*STANDARD_ERRORS))
async def company_stats(
    company_id: str, session: OrgDB, platform: PlatformDep, principal: Reader, _: Limited
) -> dict[str, Any]:
    company = await _company(session, company_id)
    await employer_service.require_role(
        session, company, principal.org_id or "", principal.sub, "owner", "editor"
    )
    limits = await employer_service.plan_limits(platform, principal.org_id or "")
    return await employer_service.stats(session, company, history_days=int(limits["history_days"]))


@router.get("/companies/{company_id}/stats/export", responses=problem_responses(*STANDARD_ERRORS))
async def stats_export(
    company_id: str,
    session: OrgDB,
    platform: PlatformDep,
    principal: Writer,
    format: Literal["csv"] = "csv",
) -> Response:
    company = await _company(session, company_id)
    await employer_service.require_role(
        session, company, principal.org_id or "", principal.sub, "owner"
    )
    limits = await employer_service.plan_limits(platform, principal.org_id or "")
    data = await employer_service.stats(session, company, history_days=int(limits["history_days"]))
    return PlainTextResponse(
        employer_service.stats_csv(data),
        media_type="text/csv; charset=utf-8",
        headers={"Content-Disposition": f'attachment; filename="shafaf-{company.slug}-stats.csv"'},
    )


# --- benchmark reports ------------------------------------------------------------------------------------


class ReportSpec(Strict):
    roles: list[str] = Field(min_length=1, max_length=50)
    locations: list[str] = Field(min_length=1, max_length=10)
    experience_bands: list[str] = Field(default_factory=lambda: ["all"], max_length=7)
    basis: Literal["real", "nominal"] = "real"
    pay: Literal["net", "gross"] = "net"
    currency: Literal["IRR"] = "IRR"


@router.post("/benchmark-reports/coverage", responses=problem_responses(*STANDARD_ERRORS))
async def report_coverage(
    request: Request, response: Response, body: ReportSpec, session: OrgDB, principal: BenchWriter
) -> dict[str, Any]:
    """Free: which cells have a number and which fall back, before paying for an empty report."""
    await check(request, response, "coverage_preview", principal.org_id or principal.sub)
    spec = benchmarks.check_spec(body.model_dump(), annual=True)
    async with tenant_as(session, PUBLIC), scoped(session, "stats"):
        return await benchmarks.coverage(session, spec)


@router.post(
    "/benchmark-reports", status_code=201, responses=problem_responses(*STANDARD_ERRORS, 402)
)
async def order_report(
    request: Request,
    body: ReportSpec,
    session: OrgDB,
    platform: PlatformDep,
    settings: SettingsDep,
    principal: BenchWriter,
) -> dict[str, Any]:
    """Order a report; an annual subscription starts it at once, otherwise payment through Core billing comes first."""
    org = await platform.org(principal.org_id or "")
    prepared = await benchmarks.prepare(
        session, platform, principal.org_id or "", body.model_dump()
    )
    if request.headers.get("if-match") not in (None, f'"{prepared.data_version}"'):
        raise Problem(412, "version-conflict", "The salary data changed. Preview coverage again.")
    report = await benchmarks.order(
        session,
        settings,
        prepared,
        org_id=principal.org_id or "",
        user_id=principal.sub,
        buyer_name=str(org.get("name") or principal.org_id),
    )
    result = benchmarks.view(report)
    if report.status == "awaiting_payment":
        result["checkout"] = {
            "mode": settings.billing_mode,
            "amount_irr": report.amount_irr,
            "note": "بعد از پرداخت در رسانا، گزارش ساخته می‌شود.",
        }
    return result


@router.get("/benchmark-reports", responses=problem_responses(*STANDARD_ERRORS))
async def list_reports(session: OrgDB, principal: BenchReader) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(BenchmarkReport)
            .where(BenchmarkReport.org_id == principal.org_id)
            .order_by(BenchmarkReport.created_at.desc())
        )
    ).all()
    return {"items": [benchmarks.view(r) for r in rows]}


async def _report(session: OrgDB, report_id: str, principal: Principal) -> BenchmarkReport:
    report = await session.get(BenchmarkReport, report_id)
    if report is None or report.org_id != principal.org_id:
        raise Problem(404, "not-found", "Not found")
    return report


@router.get("/benchmark-reports/{report_id}", responses=problem_responses(*STANDARD_ERRORS))
async def get_report(report_id: str, session: OrgDB, principal: BenchReader) -> dict[str, Any]:
    return benchmarks.view(await _report(session, report_id, principal), with_content=True)


@router.post(
    "/benchmark-reports/{report_id}/checkout", responses=problem_responses(*STANDARD_ERRORS, 402)
)
async def pay_report(
    report_id: str,
    session: OrgDB,
    platform: PlatformDep,
    settings: SettingsDep,
    principal: BenchWriter,
) -> dict[str, Any]:
    """The payment page of Core billing for one waiting report."""
    return await benchmarks.checkout(
        platform, settings, await _report(session, report_id, principal)
    )


@router.post(
    "/benchmark-reports/{report_id}/refresh",
    status_code=201,
    responses=problem_responses(*STANDARD_ERRORS),
)
async def refresh_report(
    report_id: str, session: OrgDB, principal: BenchWriter, platform: PlatformDep
) -> dict[str, Any]:
    return benchmarks.view(
        await benchmarks.refresh(session, await _report(session, report_id, principal), platform)
    )


@router.get(
    "/benchmark-reports/{report_id}/download", responses=problem_responses(*STANDARD_ERRORS)
)
async def download_report(
    report_id: str,
    session: OrgDB,
    platform: PlatformDep,
    principal: BenchReader,
    format: str = "pdf",
) -> dict[str, Any]:
    report = await _report(session, report_id, principal)
    return await benchmarks.download_link(
        platform, report, format, annual=report.paid_via == "entitlement"
    )


_ = (clock, to_users)
