"""Reporting content, appeals and legal takedowns (people), and the moderators' console (staff)."""

from datetime import timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Header, Query, Request
from pydantic import Field
from sqlalchemy import func, select

from shafaf_api import clock
from shafaf_api.deps import ContributorsDep, OpsDB, PlatformDep, PublicDB, SettingsDep
from shafaf_api.errors import STANDARD_ERRORS, Problem, problem_responses
from shafaf_api.idempotency import IdempotentRoute
from shafaf_api.models.moderation import Appeal, ModerationCase, TakedownRequest
from shafaf_api.models.public import Company, CompanySuggestion
from shafaf_api.ratelimit import check, client_ip, ip_hash
from shafaf_api.schemas.common import Strict
from shafaf_api.security import MaybePrincipal, Principal, require_ops, require_org, require_user
from shafaf_api.services import aggregates, companies, reference, takedown
from shafaf_api.services import moderation as moderation_service
from shafaf_api.services.common import audit
from shafaf_api.services.notify import deliver
from shafaf_common.crypto import token_hash
from shafaf_common.signing import InvalidTokenError, sign, unsign

router = APIRouter(tags=["moderation"], route_class=IdempotentRoute)
Reporter = Annotated[Principal, Depends(require_user("shafaf.reviews:write"))]
Ops = Annotated[Principal, Depends(require_ops("shafaf.moderation:write"))]
Reference = Annotated[Principal, Depends(require_ops("shafaf.reference:write"))]


class ReportIn(Strict):
    target_type: Literal["review", "interview", "response"]
    target_id: str = Field(max_length=40)
    reason: Literal[
        "personal_data",
        "harassment",
        "criminal_allegation",
        "spam",
        "conflict_of_interest",
        "fake",
        "other",
    ]
    note: str | None = Field(default=None, max_length=1000)


@router.post("/content-reports", status_code=201, responses=problem_responses(*STANDARD_ERRORS))
async def report_content(
    request: Request,
    body: ReportIn,
    session: PublicDB,
    contributors: ContributorsDep,
    principal: Reporter,
) -> dict[str, Any]:
    """One report per person and text; an employer's reports are capped at 30 a month for a company."""
    await check(request, None, "report_content", principal.sub)
    employer_org = (
        principal.org_id
        if principal.org_id and "shafaf.employer:write" in principal.scopes
        else None
    )
    report = await moderation_service.file_report(
        session,
        contributors,
        user_id=principal.sub,
        target_type=body.target_type,
        target_id=body.target_id,
        reason=body.reason,
        note=body.note,
        employer_org=employer_org,
    )
    return {"id": report.id, "status": report.status}


class AppealIn(Strict):
    case_id: str = Field(max_length=40)
    explanation: str = Field(min_length=10, max_length=2000)


@router.post("/appeals", status_code=201, responses=problem_responses(*STANDARD_ERRORS))
async def file_appeal(
    body: AppealIn, session: PublicDB, contributors: ContributorsDep, principal: Reporter
) -> dict[str, Any]:
    appeal = await moderation_service.file_appeal(
        session,
        contributors,
        user_id=principal.sub,
        case_id=body.case_id,
        explanation=body.explanation,
    )
    return {"id": appeal.id, "status": appeal.status}


@router.get("/appeals/{appeal_id}", responses=problem_responses(*STANDARD_ERRORS))
async def get_appeal(
    appeal_id: str, session: PublicDB, contributors: ContributorsDep, principal: Reporter
) -> dict[str, Any]:
    appeal = await session.get(Appeal, appeal_id)
    allowed = {
        contributors.hash(principal.sub, "review"),
        contributors.hash(principal.sub, "interview"),
        contributors.hash(principal.sub, "report"),
    }
    if appeal is None or appeal.appellant_hash not in allowed:
        raise Problem(404, "not-found", "Not found")
    return {
        "id": appeal.id,
        "status": appeal.status,
        "case_id": appeal.case_id,
        "kind": appeal.appellant_kind,
    }


# --- legal takedown --------------------------------------------------------------------------------------


class ContactChallengeIn(Strict):
    contact: str = Field(
        min_length=5, max_length=200, description="e-mail address of the requester"
    )


@router.post(
    "/takedown-requests/contact", status_code=202, responses=problem_responses(*STANDARD_ERRORS)
)
async def takedown_contact(
    request: Request, body: ContactChallengeIn, platform: PlatformDep, settings: SettingsDep
) -> dict[str, Any]:
    """Step 1 of the public form: a one-time code to the requester's contact (the address is not stored)."""
    await check(request, None, "takedown", ip_hash(request) + body.contact.lower()[:40])
    from shafaf_common.platform import CoreError, CoreUnavailable

    try:
        challenge = await platform.send_otp(
            destination=body.contact.strip(),
            purpose="takedown-contact",
            bind_hash=ip_hash(request),
            locale="fa",
        )
    except (CoreUnavailable, CoreError) as exc:
        raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
    from shafaf_common.crypto import fingerprint

    signed = sign(
        settings.secret_bytes,
        "takedown-challenge",
        {
            "otp": challenge.get("otp_id") or challenge.get("id"),
            "c": fingerprint(settings.secret_bytes, "contact", body.contact.strip().lower()),
        },
        900,
    )
    return {"challenge": signed, "expires_in": 900}


class TakedownIn(Strict):
    target_type: Literal["review", "interview", "response"]
    target_id: str = Field(max_length=40)
    requester_type: Literal["company", "individual", "authority"]
    requester_name: str | None = Field(default=None, max_length=200)
    contact: str | None = Field(default=None, max_length=200)
    challenge: str | None = None
    code: str | None = Field(default=None, pattern=r"^\d{6}$")
    legal_basis: Literal[
        "personal_data", "criminal_allegation", "defamation", "court_order", "copyright", "other"
    ]
    statement: str = Field(min_length=20, max_length=4000)
    evidence_refs: list[str] = Field(default_factory=list, max_length=10)


@router.post("/takedown-requests", status_code=201, responses=problem_responses(*STANDARD_ERRORS))
async def create_takedown(
    request: Request,
    body: TakedownIn,
    session: PublicDB,
    platform: PlatformDep,
    settings: SettingsDep,
    principal: MaybePrincipal,
) -> dict[str, Any]:
    """Public with a verified contact, or an owner of the organisation concerned. 5 a day per IP and contact."""
    from shafaf_common.crypto import fingerprint
    from shafaf_common.platform import CoreError, CoreUnavailable

    await check(request, None, "takedown", ip_hash(request))
    org_id = None
    if principal is not None and principal.org_id and "shafaf.employer:write" in principal.scopes:
        org_id = principal.org_id
    elif body.contact:
        if not body.challenge or not body.code:
            raise Problem(
                422, "verification-failed", "The contact must be verified with a one-time code"
            )
        try:
            data = unsign(settings.secret_bytes, "takedown-challenge", body.challenge)
            ok = data["c"] == fingerprint(
                settings.secret_bytes, "contact", body.contact.strip().lower()
            ) and await platform.verify_otp(str(data["otp"]), body.code)
        except (InvalidTokenError, CoreUnavailable, CoreError) as exc:
            raise Problem(422, "verification-failed", "The code is wrong or expired") from exc
        if not ok:
            raise Problem(422, "verification-failed", "The code is wrong or expired")
    else:
        raise Problem(422, "verification-failed", "A verified contact is required")
    import secrets

    raw_token = secrets.token_urlsafe(32)
    row = await takedown.create(
        session,
        settings.secret_bytes,
        target_type=body.target_type,
        target_id=body.target_id,
        requester_type=body.requester_type,
        name=body.requester_name,
        contact=body.contact,
        org_id=org_id,
        legal_basis=body.legal_basis,
        statement=body.statement,
        evidence_refs=body.evidence_refs,
        raw_token=raw_token,
    )
    return {
        "id": row.id,
        "state": row.state,
        "token": raw_token,
        "acknowledgement_within_hours": 24,
        "note": "این آدرس را نگه دارید؛ وضعیت پرونده را فقط با آن می‌بینید.",
    }


async def _requester_row(
    session: PublicDB,
    request: Request,
    takedown_id: str,
    principal: Principal | None,
    token: str | None,
) -> TakedownRequest:
    row = await session.get(TakedownRequest, takedown_id)
    if row is None:
        raise Problem(404, "not-found", "Not found")
    if token and token_hash(token) == row.token_hash:
        return row
    if principal is not None and principal.org_id and row.requester_org_id == principal.org_id:
        return row
    raise Problem(404, "not-found", "Not found")


@router.get("/takedown-requests/{takedown_id}", responses=problem_responses(*STANDARD_ERRORS))
async def get_takedown(
    takedown_id: str,
    request: Request,
    session: PublicDB,
    principal: MaybePrincipal,
    x_requester_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    return takedown.view(
        await _requester_row(session, request, takedown_id, principal, x_requester_token)
    )


class AuthorResponseIn(Strict):
    explanation: str = Field(min_length=10, max_length=3000)


@router.post(
    "/takedown-requests/{takedown_id}/author-responses",
    responses=problem_responses(*STANDARD_ERRORS),
)
async def author_response(
    takedown_id: str,
    body: AuthorResponseIn,
    session: PublicDB,
    contributors: ContributorsDep,
    principal: Reporter,
) -> dict[str, Any]:
    """The author answers within 7 days; the requester never learns who they are."""
    row = await session.get(TakedownRequest, takedown_id)
    if row is None:
        raise Problem(404, "not-found", "Not found")
    row = await takedown.author_respond(
        session, contributors, user_id=principal.sub, row=row, text=body.explanation
    )
    return takedown.view(row)


@router.post(
    "/takedown-requests/{takedown_id}/appeals", responses=problem_responses(*STANDARD_ERRORS)
)
async def takedown_appeal(
    takedown_id: str,
    body: AuthorResponseIn,
    request: Request,
    session: PublicDB,
    contributors: ContributorsDep,
    principal: MaybePrincipal,
    x_requester_token: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    row = await session.get(TakedownRequest, takedown_id)
    if row is None:
        raise Problem(404, "not-found", "Not found")
    party = None
    if x_requester_token and token_hash(x_requester_token) == row.token_hash:
        party = "requester"
    elif principal is not None:
        from shafaf_api.services.moderation import model_for

        target = await session.get(model_for(row.target_type), row.target_id)
        kind = "review" if row.target_type == "review" else "interview"
        if target is not None and getattr(target, "contributor_hash", None) == contributors.hash(
            principal.sub, kind
        ):
            party = "author"
    if party is None:
        raise Problem(404, "not-found", "Not found")
    return takedown.view(
        await takedown.appeal(session, row, by=party, explanation=body.explanation)
    )


# --- moderators' console --------------------------------------------------------------------------------


@router.get("/moderation/cases", responses=problem_responses(*STANDARD_ERRORS))
async def list_cases(
    session: OpsDB,
    principal: Ops,
    queue: str | None = None,
    risk: str | None = None,
    status: str = "open",
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, Any]:
    """Open cases, highest risk and oldest first. No author appears anywhere."""
    stmt = select(ModerationCase).where(
        ModerationCase.status.in_(status.split(",")), ModerationCase.status != "superseded"
    )
    if queue:
        stmt = stmt.where(ModerationCase.queue == queue)
    if risk:
        stmt = stmt.where(ModerationCase.risk_level == risk)
    rows = (
        await session.scalars(
            stmt.order_by(ModerationCase.risk_rank.desc(), ModerationCase.created_at).limit(limit)
        )
    ).all()
    return {
        "items": [moderation_service.case_view(c) for c in rows],
        "open_total": await session.scalar(
            select(func.count())
            .select_from(ModerationCase)
            .where(ModerationCase.status.in_(("open", "claimed")))
        ),
    }


@router.get("/moderation/cases/{case_id}", responses=problem_responses(*STANDARD_ERRORS))
async def get_case(case_id: str, session: OpsDB, principal: Ops) -> dict[str, Any]:
    """Read a case, including the current moderator's eligibility on open cases.

    `review_access` is `ready`, `needs_other` for a prior participant, or `claimed_elsewhere`
    while a different eligible moderator holds the case. The decision route rechecks eligibility.
    """
    case = await session.get(ModerationCase, case_id, with_for_update={"read": True})
    if case is None or case.status == "superseded":
        raise Problem(404, "not-found", "Not found")
    target = await session.get(moderation_service.model_for(case.target_type), case.target_id)
    view = moderation_service.case_view(case, target, detail=True)
    if case.status != "decided":
        view["review_access"] = await moderation_service.review_access(session, case, principal.sub)
    return view


@router.post("/moderation/cases/{case_id}/claim", responses=problem_responses(*STANDARD_ERRORS))
async def claim_case(case_id: str, session: OpsDB, principal: Ops) -> dict[str, Any]:
    return moderation_service.case_view(
        await moderation_service.claim_case(session, case_id, principal.sub)
    )


class DecisionIn(Strict):
    decision: Literal[
        "publish", "publish_masked", "needs_changes", "reject", "remove", "restore", "keep"
    ]
    reason_code: str = Field(max_length=40)
    note: str | None = Field(default=None, max_length=1000)
    mask_kinds: list[str] | None = None


@router.post("/moderation/cases/{case_id}/decisions", responses=problem_responses(*STANDARD_ERRORS))
async def decide_case(
    case_id: str,
    body: DecisionIn,
    session: OpsDB,
    platform: PlatformDep,
    contributors: ContributorsDep,
    settings: SettingsDep,
    principal: Ops,
) -> dict[str, Any]:
    """Record a moderator decision.

    The first removal vote on published content returns `awaiting_second_moderator` and
    releases the claim. Only a different eligible moderator can complete the review.
    """
    result = await moderation_service.decide_case(
        session,
        contributors,
        case_id=case_id,
        moderator=principal.sub,
        decision=body.decision,
        reason_code=body.reason_code,
        note=body.note,
        mask_kinds=set(body.mask_kinds) if body.mask_kinds else None,
    )
    case = await session.get(ModerationCase, case_id)
    if case is not None and case.status == "decided" and case.queue == "appeal":
        await moderation_service.settle_appeal(session, case)
    await deliver(session, platform, contributors, settings)
    return result


@router.get("/moderation/takedowns", responses=problem_responses(*STANDARD_ERRORS))
async def list_takedowns(
    session: OpsDB, principal: Ops, state: str | None = None
) -> dict[str, Any]:
    stmt = select(TakedownRequest).where(TakedownRequest.state != "closed")
    if state:
        stmt = stmt.where(TakedownRequest.state == state)
    rows = (await session.scalars(stmt.order_by(TakedownRequest.sla_ack_due_at))).all()
    return {"items": [takedown.view(r, for_ops=True) for r in rows]}


class TakedownDecisionIn(Strict):
    action: Literal["acknowledge", "decide"]
    interim_hide: bool = False
    decision: Literal["keep", "edit_requested", "partial_mask", "remove"] | None = None
    reason_code: str | None = Field(default=None, max_length=40)
    text: str | None = Field(default=None, max_length=3000)
    mask_kinds: list[str] | None = None


@router.post(
    "/moderation/takedowns/{takedown_id}/decisions", responses=problem_responses(*STANDARD_ERRORS)
)
async def takedown_decision(
    takedown_id: str,
    body: TakedownDecisionIn,
    session: OpsDB,
    platform: PlatformDep,
    contributors: ContributorsDep,
    settings: SettingsDep,
    principal: Ops,
) -> dict[str, Any]:
    row = await session.get(TakedownRequest, takedown_id, with_for_update=True)
    if row is None:
        raise Problem(404, "not-found", "Not found")
    if body.action == "acknowledge":
        row = await takedown.acknowledge(
            session, contributors, row, principal.sub, interim_hide=body.interim_hide
        )
    else:
        if not body.decision or not body.reason_code or not body.text:
            raise Problem(
                422,
                "validation-error",
                "Invalid input",
                errors=[
                    {
                        "loc": ["body"],
                        "msg": "decision, reason_code and text are required",
                        "type": "value_error",
                    }
                ],
            )
        row = await takedown.decide(
            session,
            contributors,
            row,
            principal.sub,
            decision=body.decision,
            reason_code=body.reason_code,
            text=body.text,
            mask_kinds=set(body.mask_kinds) if body.mask_kinds else None,
        )
    await deliver(session, platform, contributors, settings)
    await _email_requester(platform, settings, row)
    return takedown.view(row, for_ops=True)


async def _email_requester(platform: Any, settings: Any, row: TakedownRequest) -> None:
    """Receipt and decision go to the requester's contact (decrypted only here, never logged)."""
    if not row.requester_contact_enc:
        return
    from shafaf_common.platform import CoreError, CoreUnavailable

    contact = takedown.cipher(settings.secret_bytes).decrypt("takedown", row.requester_contact_enc)
    subject = "شفاف: درخواست حذف شما " + {
        "author_notified": "دریافت شد",
        "decided": "بررسی شد",
    }.get(row.state, "به‌روز شد")
    try:
        await platform.send_email(
            to=contact,
            subject=subject,
            body=f"وضعیت پرونده‌ی {row.id}: {row.state}. جزئیات با آدرس پرونده در دسترس است.",
        )
    except CoreUnavailable, CoreError:
        return


@router.get("/moderation/company-suggestions", responses=problem_responses(*STANDARD_ERRORS))
async def list_suggestions(
    session: OpsDB, principal: Ops, status: str = "pending"
) -> dict[str, Any]:
    """Companies people asked for; nothing names who asked."""
    rows = (
        await session.scalars(
            select(CompanySuggestion)
            .where(CompanySuggestion.status.in_(status.split(",")))
            .order_by(CompanySuggestion.created_at)
            .limit(100)
        )
    ).all()
    return {
        "items": [
            {
                "id": r.id,
                "name_fa": r.name_fa,
                "name_en": r.name_en,
                "city": r.city,
                "website": r.website,
                "status": r.status,
                "waiting_reviews": len(r.pending_review_ids or []),
            }
            for r in rows
        ]
    }


@router.get("/moderation/claims", responses=problem_responses(*STANDARD_ERRORS))
async def list_claims(
    session: OpsDB, principal: Ops, status: str = "pending,contested"
) -> dict[str, Any]:
    from shafaf_api.models.employer import ClaimRequest

    rows = (
        await session.scalars(
            select(ClaimRequest)
            .where(ClaimRequest.status.in_(status.split(",")))
            .order_by(ClaimRequest.created_at)
            .limit(100)
        )
    ).all()
    return {
        "items": [
            {
                "id": r.id,
                "company_id": r.company_id,
                "org_id": r.org_id,
                "method": r.method,
                "email_domain": r.email_domain,
                "status": r.status,
                "needs": r.needs,
                "evidence_count": len(r.evidence_refs or []),
            }
            for r in rows
        ]
    }


class SuggestionDecisionIn(Strict):
    decision: Literal["approve", "merge", "reject"]
    merge_into: str | None = None
    name_fa: str | None = None
    industry: str | None = None
    size_band: str | None = None
    website: str | None = None


@router.post(
    "/moderation/company-suggestions/{suggestion_id}/decisions",
    responses=problem_responses(*STANDARD_ERRORS),
)
async def decide_suggestion(
    suggestion_id: str, body: SuggestionDecisionIn, session: OpsDB, principal: Ops
) -> dict[str, Any]:
    row = await session.get(CompanySuggestion, suggestion_id)
    if row is None or row.status != "pending":
        raise Problem(404, "not-found", "Not found")
    row.decided_by = principal.sub
    if body.decision == "reject":
        row.status = "rejected"
    elif body.decision == "merge":
        target = await session.get(Company, body.merge_into or "")
        if target is None:
            raise Problem(404, "company-not-found", "Company not found")
        row.status, row.company_id = "merged", target.id
    else:
        company = await companies.create(
            session,
            name_fa=body.name_fa or row.name_fa,
            name_en=row.name_en,
            website=body.website or row.website,
            industry=body.industry,
            size_band=body.size_band,
            cities=[row.city] if row.city else [],
        )
        row.status, row.company_id = "approved", company.id
    audit(
        session,
        action=f"company.suggestion.{body.decision}",
        actor=principal.sub,
        subject=row.id,
        meta={"company_id": row.company_id},
    )
    return {"id": row.id, "status": row.status, "company_id": row.company_id}


class MergeIn(Strict):
    source_id: str
    target_id: str


@router.post("/moderation/companies/merge", responses=problem_responses(*STANDARD_ERRORS))
async def merge_companies(body: MergeIn, session: OpsDB, principal: Ops) -> dict[str, Any]:
    """Two pages are one company: contributions and replies move, the old slug answers 301."""
    target = await companies.merge(session, source_id=body.source_id, target_id=body.target_id)
    audit(
        session,
        action="company.merged",
        actor=principal.sub,
        subject=target.id,
        meta={"source": body.source_id},
    )
    return {"company_id": target.id, "slug": target.slug}


class ClaimDecisionIn(Strict):
    decision: Literal["approve", "reject", "needs_evidence"]


@router.post(
    "/moderation/claims/{claim_id}/decisions", responses=problem_responses(*STANDARD_ERRORS)
)
async def decide_claim(
    claim_id: str,
    body: ClaimDecisionIn,
    request: Request,
    platform: PlatformDep,
    settings: SettingsDep,
    principal: Ops,
) -> dict[str, Any]:
    from shafaf_api.db import system_session
    from shafaf_api.models.employer import ClaimRequest
    from shafaf_api.services import employer as employer_service
    from shafaf_api.services.notify import to_users

    async with system_session(request.app.state.sessionmaker) as session:
        claim = await session.get(ClaimRequest, claim_id, with_for_update=True)
        if claim is None:
            raise Problem(404, "not-found", "Not found")
        if body.decision == "approve":
            await employer_service.approve_claim(session, claim, principal.sub)
        else:
            claim.status = "rejected" if body.decision == "reject" else "pending"
            claim.needs = None if body.decision == "reject" else "evidence"
            claim.decided_by, claim.decided_at = principal.sub, clock.now()
            company = await session.get(Company, claim.company_id)
            if (
                company is not None
                and company.claim_status == "pending"
                and body.decision == "reject"
            ):
                company.claim_status = "unclaimed"
        requester, status = claim.requested_by, claim.status
    await to_users(
        platform,
        settings,
        [requester],
        "shafaf.claim.result",
        path="/employer",
        org_id=claim.org_id,
    )
    return {"id": claim_id, "status": status}


@router.get("/ops/price-index", responses=problem_responses(*STANDARD_ERRORS))
async def list_price_index(
    session: OpsDB, principal: Reference, limit: Annotated[int, Query(ge=1, le=120)] = 24
) -> dict[str, Any]:
    """List up to 120 months, newest first, with each month's approval state. The default is 24.

    وضعیت تأیید شاخص را از جدیدترین ماه ببینید. پیش‌فرض ۲۴ ماه و حداکثر ۱۲۰ ماه است.
    """
    from shafaf_api.models.stats import PriceIndex

    rows = (
        await session.scalars(select(PriceIndex).order_by(PriceIndex.month.desc()).limit(limit))
    ).all()
    return {
        "items": [
            {
                "month": r.month,
                "value": float(r.value),
                "source": r.source,
                "status": r.status,
                "version": r.version,
                "entered_by_me": r.entered_by == principal.sub,
            }
            for r in rows
        ]
    }


@router.get("/ops/aggregates", responses=problem_responses(*STANDARD_ERRORS))
async def list_aggregate_versions(
    session: OpsDB, principal: Reference, limit: Annotated[int, Query(ge=1, le=100)] = 20
) -> dict[str, Any]:
    """List up to 100 aggregate versions, newest first. The default is 20.

    نسخه‌های آمار تجمیعی را از جدیدترین نسخه ببینید. پیش‌فرض ۲۰ نسخه و حداکثر ۱۰۰ نسخه است.
    """
    from shafaf_api.models.stats import AggregateVersion

    rows = (
        await session.scalars(
            select(AggregateVersion)
            .order_by(AggregateVersion.published_at.desc(), AggregateVersion.version.desc())
            .limit(limit)
        )
    ).all()
    return {
        "items": [
            {
                "version": r.version,
                "status": r.status,
                "cell_count": r.cell_count,
                "published_at": r.published_at.isoformat(),
                "reason": r.reason,
                "note": r.note,
            }
            for r in rows
        ]
    }


class PriceIndexIn(Strict):
    month: str = Field(pattern=r"^1[34]\d{2}-(0[1-9]|1[0-2])$")
    value: float = Field(gt=0, le=10**9)
    source: str = Field(min_length=3, max_length=200)


@router.post("/ops/price-index", status_code=201, responses=problem_responses(*STANDARD_ERRORS))
async def enter_price_index(
    body: PriceIndexIn, session: OpsDB, principal: Reference
) -> dict[str, Any]:
    row = await reference.enter_index(
        session, month=body.month, value=body.value, source=body.source, by=principal.sub
    )
    return {"month": row.month, "status": row.status, "version": row.version}


@router.post("/ops/price-index/{month}/approve", responses=problem_responses(*STANDARD_ERRORS))
async def approve_price_index(month: str, session: OpsDB, principal: Reference) -> dict[str, Any]:
    row = await reference.approve_index(session, month, principal.sub)
    audit(
        session,
        action="price_index.approved",
        actor=principal.sub,
        subject=month,
        meta={"version": row.version},
    )
    return {"month": row.month, "status": row.status}


class RollbackIn(Strict):
    reason: str = Field(min_length=5, max_length=500)


@router.post("/ops/aggregates/{version}/rollback", responses=problem_responses(*STANDARD_ERRORS))
async def rollback(
    version: str, body: RollbackIn, session: OpsDB, principal: Reference
) -> dict[str, Any]:
    return await aggregates.rollback(session, version, principal.sub, body.reason)


class LinkAccessIn(Strict):
    reason: str = Field(min_length=10, max_length=500)


@router.post(
    "/ops/contributor-links/{pseudonym}/access", responses=problem_responses(*STANDARD_ERRORS)
)
async def link_access(
    pseudonym: str,
    body: LinkAccessIn,
    session: OpsDB,
    contributors: ContributorsDep,
    principal: Reference,
) -> dict[str, Any]:
    """Exceptional access to the person behind a pseudonym: a reason, two moderators, an audit record.
    The answer is a yes/no handle for the abuse check; the user id never travels in the response."""
    done, approval = await aggregates.two_person(
        session,
        action="contributor_link.access",
        subject=pseudonym,
        moderator=principal.sub,
        reason=body.reason,
    )
    if not done:
        return {"status": "awaiting_second_moderator", "approval_id": approval.id}
    exists = await contributors.user_of(session, pseudonym) is not None
    return {
        "status": "approved",
        "link_exists": exists,
        "audited": True,
        "approval_id": approval.id,
    }


_ = (timedelta, client_ip, require_org, SettingsDep)
