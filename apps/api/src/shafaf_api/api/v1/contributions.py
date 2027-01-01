"""Contributing salaries, verifying them, and managing your own contributions (``/me``)."""

import json
from typing import Annotated, Any

from fastapi import APIRouter, Depends, File, Form, Header, Request, Response, UploadFile
from sqlalchemy import select

from shafaf_api import clock
from shafaf_api.concurrency import set_etag
from shafaf_api.db import scoped
from shafaf_api.deps import ContributorsDep, PlatformDep, PublicDB, SettingsDep
from shafaf_api.errors import STANDARD_ERRORS, Problem, problem_responses
from shafaf_api.idempotency import IdempotentRoute
from shafaf_api.models.content import InterviewExperience, Review
from shafaf_api.models.contributions import SalarySubmission, SubmissionVerification, UnlockGrant
from shafaf_api.models.employer import UserSettings
from shafaf_api.models.moderation import Appeal, ContentReport, ModerationCase
from shafaf_api.ratelimit import check
from shafaf_api.schemas.common import Strict
from shafaf_api.schemas.salary import ConfirmIn, PreflightOut, SalaryIn, SalaryPatch, VerificationIn
from shafaf_api.security import Principal, require_user
from shafaf_api.services import content as content_service
from shafaf_api.services import moderation, salary
from shafaf_api.services.notify import deliver
from shafaf_common.persian import to_latin_digits

router = APIRouter(tags=["contributions"], route_class=IdempotentRoute)
UserWrite = Annotated[Principal, Depends(require_user("shafaf.contributions:write"))]
UserRead = Annotated[Principal, Depends(require_user("shafaf.contributions:read"))]


async def _contribution_limits(request: Request, response: Response, principal: UserWrite) -> None:
    await check(request, response, "contribute", principal.sub)
    await check(request, response, "contribute_day", principal.sub)


Limited = Annotated[None, Depends(_contribution_limits)]


def _signals(request: Request, settings: Any) -> dict[str, str]:
    """Anti-fraud signals are kept hashed and for 90 days only (never an address, never a raw user agent)."""
    from shafaf_api.ratelimit import ip_hash
    from shafaf_common.crypto import fingerprint

    return {
        "net_hash": ip_hash(request),
        "device_hash": fingerprint(
            settings.secret_bytes, "ua", request.headers.get("user-agent", "")
        ),
    }


@router.post(
    "/salary-submissions/preflight",
    response_model=PreflightOut,
    responses=problem_responses(*STANDARD_ERRORS),
)
async def preflight(body: SalaryIn, session: PublicDB, principal: UserWrite) -> PreflightOut:
    """The unit and period questions before saving; nothing is stored."""
    warnings = await salary.preflight(session, body)
    return PreflightOut(ok=not warnings, warnings=warnings)


@router.post(
    "/salary-submissions", status_code=202, responses=problem_responses(*STANDARD_ERRORS, 402)
)
async def create_salary(
    request: Request,
    response: Response,
    body: SalaryIn,
    session: PublicDB,
    platform: PlatformDep,
    contributors: ContributorsDep,
    settings: SettingsDep,
    principal: UserWrite,
    _: Limited,
) -> dict[str, Any]:
    """Anonymous submission. Full access opens at once; the number joins the statistics at the next batch."""
    row, grant = await salary.submit(
        session, platform, contributors, settings, user_id=principal.sub, body=body
    )
    for key, value in _signals(request, settings).items():
        setattr(row, key, value)
    row.signals_at = clock.now()
    set_etag(response, row.version)
    return {
        "id": row.id,
        "status": row.status,
        "verification": row.verification,
        "access": {"level": "full", "unlock_until": grant.unlock_until.isoformat()},
        "effective_in": "next_batch",
        "links": {"verify": f"/v1/salary-submissions/{row.id}/verifications"},
    }


@router.get("/salary-submissions/{submission_id}", responses=problem_responses(*STANDARD_ERRORS))
async def get_salary(
    submission_id: str,
    response: Response,
    session: PublicDB,
    contributors: ContributorsDep,
    principal: UserRead,
) -> dict[str, Any]:
    row = await salary.get_owned(session, contributors, principal.sub, submission_id)
    set_etag(response, row.version)
    return salary.view(row)


@router.post(
    "/salary-submissions/{submission_id}/verifications",
    status_code=201,
    responses=problem_responses(*STANDARD_ERRORS),
)
async def start_verification(
    request: Request,
    submission_id: str,
    session: PublicDB,
    platform: PlatformDep,
    contributors: ContributorsDep,
    settings: SettingsDep,
    principal: UserWrite,
) -> dict[str, Any]:
    """``work_email`` (JSON: method and email) starts a one-time code; ``payslip`` (multipart: method and
    file) is parsed in this call and nothing of it is kept."""
    row = await salary.get_owned(
        session, contributors, principal.sub, submission_id, for_update=True
    )
    content_type = request.headers.get("content-type", "")
    if content_type.startswith("multipart/"):
        async with request.form() as form:
            upload = form.get("file")
            if form.get("method") != "payslip" or not hasattr(upload, "read"):
                raise Problem(
                    422,
                    "validation-error",
                    "Invalid input",
                    errors=[
                        {
                            "loc": ["body"],
                            "msg": "method=payslip and a file are required",
                            "type": "value_error",
                        }
                    ],
                )
            content = await upload.read(settings.payslip_max_bytes + 1)  # type: ignore[union-attr]
            media_type = getattr(upload, "content_type", None) or "application/octet-stream"
        verification = await salary.verify_payslip(
            session,
            platform,
            settings,
            row,
            name="payslip",
            content=content,
            content_type=media_type,
        )
        del content
        return {
            "id": verification.id,
            "method": "payslip",
            "result": verification.result,
            "mismatch_fields": verification.mismatch_fields,
            "verification": row.verification,
            "retained": False,
        }
    body = VerificationIn.model_validate(json.loads((await request.body()) or b"{}"))
    if body.method != "work_email" or not body.email:
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {
                    "loc": ["body", "email"],
                    "msg": "email is required for work_email",
                    "type": "value_error",
                }
            ],
        )
    verification = await salary.start_work_email(session, platform, settings, row, body.email)
    return {
        "id": verification.id,
        "method": "work_email",
        "result": verification.result,
        "expires_at": verification.expires_at.isoformat(),
        "attempts_left": settings.otp_max_attempts,
        "email_domain": verification.email_domain,
    }


@router.post(
    "/salary-submissions/{submission_id}/verifications/{verification_id}/confirm",
    responses=problem_responses(*STANDARD_ERRORS),
)
async def confirm_verification(
    submission_id: str,
    verification_id: str,
    body: ConfirmIn,
    session: PublicDB,
    platform: PlatformDep,
    contributors: ContributorsDep,
    settings: SettingsDep,
    principal: UserWrite,
) -> dict[str, Any]:
    row = await salary.get_owned(
        session, contributors, principal.sub, submission_id, for_update=True
    )
    verification = await session.get(SubmissionVerification, verification_id)
    if verification is None or verification.submission_id != row.id:
        raise Problem(404, "not-found", "Not found")
    result = await salary.confirm_work_email(
        session, platform, settings, row, verification, to_latin_digits(body.code)
    )
    return {"id": result.id, "result": result.result, "verification": row.verification}


# --- /me ---------------------------------------------------------------------------------------------


@router.get("/me/contributions", responses=problem_responses(*STANDARD_ERRORS))
async def my_contributions(
    session: PublicDB, contributors: ContributorsDep, principal: UserRead
) -> dict[str, Any]:
    """Read this person's contributions and when full access ends.

    Each review and interview includes `case_id`, `can_appeal` and `appeal_pending`
    for this person's latest decision. A pending appeal never includes its explanation.
    The author's `can_edit` and `can_delete` reflect their current review write scope.
    Interview edits use `version` and can change difficulty, questions, description
    or `experience_rating`. An appeal decision is final.
    """
    hashes = {p: contributors.hash(principal.sub, p) for p in ("salary", "review", "interview")}
    salaries = (
        await session.scalars(
            select(SalarySubmission)
            .where(
                SalarySubmission.contributor_hash == hashes["salary"],
                SalarySubmission.status != "withdrawn",
            )
            .order_by(SalarySubmission.created_at.desc())
        )
    ).all()
    reviews = (
        await session.scalars(
            select(Review)
            .where(Review.contributor_hash == hashes["review"], Review.status != "withdrawn")
            .order_by(Review.created_at.desc())
        )
    ).all()
    interviews = (
        await session.scalars(
            select(InterviewExperience)
            .where(
                InterviewExperience.contributor_hash == hashes["interview"],
                InterviewExperience.status != "withdrawn",
            )
            .order_by(InterviewExperience.created_at.desc())
        )
    ).all()
    access = await contributors.access(session, principal.sub)
    own: list[Review | InterviewExperience] = [*reviews, *interviews]
    cases: dict[str, ModerationCase] = {}
    if own:  # the latest decision about each text, so a refused or removed text can be appealed (within 30 days)
        for case in (
            await session.scalars(
                select(ModerationCase)
                .where(
                    ModerationCase.target_id.in_([i.id for i in own]),
                    ModerationCase.status == "decided",
                )
                .order_by(ModerationCase.decided_at, ModerationCase.created_at, ModerationCase.id)
            )
        ).all():
            cases[case.target_id] = case
    appeals: dict[str, str] = {}
    if cases:
        caller_hashes = [
            hashes["review"],
            hashes["interview"],
            contributors.hash(principal.sub, "report"),
        ]
        filed = await session.execute(
            select(Appeal.case_id, Appeal.status).where(
                Appeal.case_id.in_([case.id for case in cases.values()]),
                Appeal.appellant_hash.in_(caller_hashes),
            )
        )
        appeals = {case_id: status for case_id, status in filed}

    def own_text(item: Review | InterviewExperience) -> dict[str, Any]:
        latest = cases.get(item.id)
        receipt = appeals.get(latest.id) if latest else None
        writable = "shafaf.reviews:write" in principal.scopes
        return {
            **content_service.own_view(item),
            "case_id": latest.id if latest else None,
            "can_edit": writable and content_service.editable(item),
            "can_delete": writable,
            "can_appeal": (
                latest is not None
                and receipt is None
                and writable
                and item.status in {"removed", "rejected", "needs_changes"}
                and moderation.appeal_window_open(latest)
            ),
            "appeal_pending": receipt == "open",
        }

    waiting = {
        r.target_id: r.body
        for r in await content_service.waiting_edits(session, [r.id for r in reviews])
    }
    return {
        "access": {
            "level": access.level,
            "unlock_until": access.unlock_until.isoformat() if access.unlock_until else None,
            "first_job_available": access.first_job_available,
        },
        "salaries": [{**salary.view(r), "kind": "salary"} for r in salaries],
        "reviews": [
            {
                **own_text(r),
                "waiting_edit": waiting.get(r.id),  # what the author changed and nobody decided yet
            }
            for r in reviews
        ],
        "interviews": [own_text(r) for r in interviews],
    }


@router.patch("/me/contributions/{contribution_id}", responses=problem_responses(*STANDARD_ERRORS))
async def edit_contribution(
    contribution_id: str,
    body: SalaryPatch,
    response: Response,
    session: PublicDB,
    contributors: ContributorsDep,
    principal: UserWrite,
    if_match: Annotated[str | None, Header()] = None,
) -> dict[str, Any]:
    """Salaries can be edited for 30 days (and are validated again); reviews use PATCH /v1/reviews/{id}."""
    if not contribution_id.startswith("sub_"):
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {
                    "loc": ["path"],
                    "msg": "only salary submissions are edited here",
                    "type": "value_error",
                }
            ],
        )
    row = await salary.get_owned(
        session, contributors, principal.sub, contribution_id, for_update=True
    )
    if if_match is not None and if_match.strip('"') != str(row.version):
        raise Problem(412, "version-conflict", "Resource changed", current_version=row.version)
    row = await salary.edit(
        session, contributors, user_id=principal.sub, submission_id=contribution_id, body=body
    )
    set_etag(response, row.version)
    return salary.view(row)


@router.delete(
    "/me/contributions/{contribution_id}",
    status_code=204,
    responses=problem_responses(*STANDARD_ERRORS),
)
async def delete_contribution(
    contribution_id: str,
    session: PublicDB,
    platform: PlatformDep,
    contributors: ContributorsDep,
    settings: SettingsDep,
    principal: UserWrite,
) -> Response:
    if contribution_id.startswith("sub_"):
        await salary.withdraw(
            session, contributors, user_id=principal.sub, submission_id=contribution_id
        )
    elif contribution_id.startswith("rev_"):
        await content_service.withdraw(
            session, contributors, user_id=principal.sub, item_id=contribution_id, kind="review"
        )
    elif contribution_id.startswith("int_"):
        await content_service.withdraw(
            session, contributors, user_id=principal.sub, item_id=contribution_id, kind="interview"
        )
    else:
        raise Problem(404, "not-found", "Not found")
    return Response(status_code=204)


class DeleteAllIn(Strict):
    confirm: str


@router.delete("/me/contributions", responses=problem_responses(*STANDARD_ERRORS))
async def delete_all(
    body: DeleteAllIn, session: PublicDB, contributors: ContributorsDep, principal: UserWrite
) -> dict[str, Any]:
    """Delete everything you contributed (confirmed twice): the link goes first, then the contributions."""
    if body.confirm != "DELETE":
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {"loc": ["body", "confirm"], "msg": "send confirm=DELETE", "type": "value_error"}
            ],
        )
    counts, removed = await contributors.erase(session, principal.sub)
    from shafaf_api.models.public import Company
    from shafaf_api.services import companies
    from shafaf_api.services.common import emit

    for kind, item_id, company_id in removed:
        company = await session.get(Company, company_id)
        if company is not None:
            cache = await companies.recompute_rating_cache(session, company)
            data = {
                "review_id": item_id,
                "kind": kind,
                "company_id": company_id,
                "rating_count": int(cache.get("review_count", 0) or 0),
            }
            if company.managed_by_org_id:
                data["org_id"] = company.managed_by_org_id
            emit(session, type="shafaf.review.removed", subject=item_id, data=data, key=company_id)
    return {"deleted": counts, "effect": "next_batch"}


@router.get("/me/access", responses=problem_responses(*STANDARD_ERRORS))
async def my_access(
    session: PublicDB, contributors: ContributorsDep, request: Request, principal: UserRead
) -> dict[str, Any]:
    """Full access state, when it ends and what is left of today's cell views."""
    access = await contributors.access(session, principal.sub)
    remaining = await request.app.state.guard.remaining(contributors.hash(principal.sub, "access"))
    return {
        "level": access.level,
        "unlock_until": access.unlock_until.isoformat() if access.unlock_until else None,
        "daily_views_remaining": remaining,
        "first_job_available": access.first_job_available,
    }


@router.post("/me/access/first-job", status_code=201, responses=problem_responses(*STANDARD_ERRORS))
async def first_job(
    session: PublicDB, contributors: ContributorsDep, principal: UserWrite
) -> dict[str, Any]:
    """30 days of full access, once a year, for someone who has not worked yet."""
    grant = await contributors.first_job(session, principal.sub)
    return {
        "access": {
            "level": "full",
            "unlock_until": grant.unlock_until.isoformat(),
            "source": "first_job",
        }
    }


@router.get("/me/export", responses=problem_responses(*STANDARD_ERRORS))
async def export(
    session: PublicDB, contributors: ContributorsDep, principal: UserRead
) -> dict[str, Any]:
    """JSON of your contributions, settings and access (also served for DSR through Core ``consent``)."""
    mine = await my_contributions(session, contributors, principal)
    settings = await session.get(UserSettings, principal.sub)
    return {"exported_at": clock.now().isoformat(), **mine, "settings": _settings_view(settings)}


@router.get("/me/content-reports", responses=problem_responses(*STANDARD_ERRORS))
async def my_reports(
    session: PublicDB, contributors: ContributorsDep, principal: UserRead
) -> dict[str, Any]:
    rows = (
        await session.scalars(
            select(ContentReport)
            .where(ContentReport.reporter_hash == contributors.hash(principal.sub, "report"))
            .order_by(ContentReport.created_at.desc())
        )
    ).all()
    return {
        "items": [
            {
                "id": r.id,
                "target_type": r.target_type,
                "target_id": r.target_id,
                "reason": r.reason,
                "status": r.status,
                "outcome": r.outcome,
            }
            for r in rows
        ]
    }


def _settings_view(row: UserSettings | None) -> dict[str, Any]:
    defaults = UserSettings(
        user_id="",
        language="fa",
        display_basis="real",
        display_pay="net",
        display_unit="toman",
        low_data_mode="auto",
        notify={
            "contribution_status": ["in_app"],
            "employer_response": ["in_app", "email"],
            "access_expiry": ["in_app", "email"],
        },
    )
    row = row or defaults
    return {
        "language": row.language,
        "display_basis": row.display_basis,
        "display_pay": row.display_pay,
        "display_unit": row.display_unit,
        "low_data_mode": row.low_data_mode,
        "notify": row.notify,
    }


class SettingsPatch(Strict):
    language: str | None = None
    display_basis: str | None = None
    display_pay: str | None = None
    display_unit: str | None = None
    low_data_mode: str | None = None
    notify: dict[str, list[str]] | None = None


@router.get("/me/settings", responses=problem_responses(*STANDARD_ERRORS))
async def get_settings(session: PublicDB, principal: UserRead) -> dict[str, Any]:
    return _settings_view(await session.get(UserSettings, principal.sub))


@router.patch("/me/settings", responses=problem_responses(*STANDARD_ERRORS))
async def patch_settings(
    body: SettingsPatch, session: PublicDB, principal: UserWrite
) -> dict[str, Any]:
    allowed = {
        "language": {"fa", "en"},
        "display_basis": {"real", "nominal"},
        "display_pay": {"net", "gross"},
        "display_unit": {"toman", "rial"},
        "low_data_mode": {"auto", "on", "off"},
    }
    changes = body.model_dump(exclude_none=True)
    for key, value in changes.items():
        if key in allowed and value not in allowed[key]:
            raise Problem(
                422,
                "validation-error",
                "Invalid input",
                errors=[
                    {
                        "loc": ["body", key],
                        "msg": f"one of {sorted(allowed[key])}",
                        "type": "value_error",
                    }
                ],
            )
    row = await session.get(UserSettings, principal.sub)
    if row is None:
        row = UserSettings(user_id=principal.sub, tenant_id="public")
        session.add(row)
    for key, value in changes.items():
        setattr(row, key, value)
    await session.flush()
    return _settings_view(row)


_ = (File, Form, UploadFile, deliver, scoped, UnlockGrant)
