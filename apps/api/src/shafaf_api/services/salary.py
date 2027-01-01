"""Salary contributions: submit, check, edit, withdraw and verify, without ever storing who.

A submission is stored under the pseudonym of purpose ``salary``; the person is reachable only
through the sealed link. Amounts are normalised once (monthly, minor unit). The rules that need
numbers from other people (is this figure ten times the market?) read published cells only.
"""

import re
from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api import clock
from shafaf_api.domain import units
from shafaf_api.domain.seasons import jalali_today, month_index, month_key, month_start
from shafaf_api.errors import Problem
from shafaf_api.ids import new_id
from shafaf_api.models.contributions import SalarySubmission, SubmissionVerification
from shafaf_api.models.public import Company, RoleRef
from shafaf_api.platform import CoreError, CoreUnavailable, Platform
from shafaf_api.schemas.salary import SalaryIn, SalaryPatch
from shafaf_api.services import reference, stats
from shafaf_api.services.common import advisory_lock, emit
from shafaf_api.services.contributors import Contributors
from shafaf_api.settings import Settings
from shafaf_common.persian import normalize_text, to_latin_digits
from shafaf_common.taxonomy import INDUSTRIES, location_exists, location_parent

log = structlog.get_logger()

MAX_REPORTS = 3  # the current job and two earlier ones in three years
EDIT_DAYS = 30
PUBLIC_EMAIL_DOMAINS = frozenset(
    {
        "gmail.com",
        "googlemail.com",
        "yahoo.com",
        "ymail.com",
        "outlook.com",
        "hotmail.com",
        "live.com",
        "msn.com",
        "icloud.com",
        "me.com",
        "proton.me",
        "protonmail.com",
        "aol.com",
        "mail.com",
        "gmx.com",
        "zoho.com",
        "chmail.ir",
        "chaparmail.ir",
        "yahoo.co.uk",
        "mail.ru",
        "yandex.com",
        "yandex.ru",
        "tutanota.com",
    }
)
EMAIL = re.compile(r"^[A-Za-z0-9._%+\-]+@([A-Za-z0-9.\-]+\.[A-Za-z]{2,})$")


def _validate_shape(body: SalaryIn) -> None:
    if body.base_net is None and body.base_gross is None:
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {
                    "loc": ["body", "base_net"],
                    "msg": "base_net or base_gross is required",
                    "type": "value_error",
                }
            ],
        )
    if not location_exists(body.location):
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {"loc": ["body", "location"], "msg": "unknown location", "type": "value_error"}
            ],
        )
    if body.pay_period == "hourly" and body.employment_type not in {
        "hourly",
        "part_time",
        "contract",
    }:
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {
                    "loc": ["body", "pay_period"],
                    "msg": "hourly pay needs an hourly, part-time or contract engagement",
                    "type": "value_error",
                }
            ],
        )


def _currency(body: SalaryIn | SalaryPatch, current: str | None = None) -> str:
    # These three integers are stored with one currency and read back in it.
    for field, money in (
        ("base_net", body.base_net),
        ("base_gross", body.base_gross),
        ("bonus_annual", body.bonus_annual),
    ):
        if money is None:
            continue
        if current is None:
            current = money.currency
        elif current != money.currency:
            raise Problem(
                422,
                "validation-error",
                "Invalid input",
                errors=[
                    {
                        "loc": ["body", field],
                        "msg": f"this report is in {current}",
                        "type": "value_error",
                    }
                ],
            )
    return current or "IRR"


def normalise(body: SalaryIn | SalaryPatch, pay_period: str) -> dict[str, int | None]:
    def one(money: Any) -> int | None:
        return None if money is None else units.monthly(money.amount, pay_period)

    bonus = None if body.bonus_annual is None else body.bonus_annual.amount
    return {
        "base_net": one(body.base_net),
        "base_gross": one(body.base_gross),
        "bonus_annual": bonus,
    }


async def _reference_monthly(
    session: AsyncSession, role: RoleRef, location: str, band: str
) -> int | None:
    """The median of the nearest published cell, to judge whether a figure is a unit slip."""
    from shafaf_api.services.stats import CellQuery, find_cell

    for experience in (band, "all"):
        cell, _ = await find_cell(session, CellQuery(role, location, experience, "nominal", "net"))
        if cell is not None:
            return cell.p50
    return None


async def preflight(
    session: AsyncSession, body: SalaryIn, now_month: str | None = None
) -> list[dict[str, Any]]:
    """The questions to ask before saving: nothing is stored and nothing identifies the caller."""
    _validate_shape(body)
    role = await reference.resolve_role(session, body.role_id)
    if role is None:
        return [{"code": "role-not-found", "question": "role"}]
    warnings: list[dict[str, Any]] = []
    values = normalise(body, body.pay_period)
    amount = values["base_net"] or values["base_gross"] or 0
    currency = _currency(body)
    year, month = (1405, 1) if now_month is None else map(int, now_month.split("-"))
    rules = await reference.ruleset_for(session, year, month)
    reference_value = await _reference_monthly(session, role, body.location, body.experience_band)
    if values["base_net"] and values["base_gross"] and values["base_net"] > values["base_gross"]:
        warnings.append(
            {
                "code": "net-above-gross",
                "question": "net_gross",
                "message_fa": "خالص بیشتر از ناخالص است؛ جابه‌جا وارد نکرده‌اید؟",
            }
        )
    if body.location != "remote_international":
        question = units.check(
            monthly_rial_or_minor=amount,
            currency=currency,
            reference_monthly=reference_value,
            entered_pay_period=body.pay_period,
            min_monthly_wage=rules.min_monthly_wage,
        )
        if question is not None:
            warnings.append({"code": "unit-confirmation-required", **question.as_problem_extra()})
    return warnings


async def _check_caps(
    session: AsyncSession, contributor: str, company_id: str | None, exclude: str | None = None
) -> None:
    now = clock.now()
    live = (
        SalarySubmission.contributor_hash == contributor,
        SalarySubmission.status.notin_(("withdrawn", "rejected")),
    )
    total = await session.scalar(
        select(func.count())
        .select_from(SalarySubmission)
        .where(
            *live,
            SalarySubmission.created_at > now - timedelta(days=3 * 365),
            SalarySubmission.id != (exclude or ""),
        )
    )
    if (total or 0) >= MAX_REPORTS:
        raise Problem(409, "contribution-limit-reached", "At most 3 salary reports in 3 years")
    same = await session.scalar(
        select(func.count())
        .select_from(SalarySubmission)
        .where(
            *live,
            SalarySubmission.created_at > now - timedelta(days=365),
            SalarySubmission.id != (exclude or ""),
            SalarySubmission.company_id.is_(None)
            if company_id is None
            else SalarySubmission.company_id == company_id,
        )
    )
    if (same or 0) >= 1:
        raise Problem(409, "contribution-limit-reached", "One report per company in 12 months")


async def submit(
    session: AsyncSession,
    platform: Platform,
    contributors: Contributors,
    settings: Settings,
    *,
    user_id: str,
    body: SalaryIn,
) -> tuple[SalarySubmission, Any]:
    _validate_shape(body)
    role = await reference.resolve_role(session, body.role_id)
    if role is None:
        found = await reference.find_roles(session, body.role_id, 5)
        raise Problem(
            404,
            "role-not-found",
            "Role not found",
            candidates=[reference.view(r).as_dict() for r in found],
        )
    company = None
    if body.company_id:
        company = await session.get(Company, body.company_id)
        if company is None or company.status != "active":
            raise Problem(404, "company-not-found", "Company not found")
    now = clock.now()
    period = body.period or month_key(now)
    if month_index(period) > month_index(month_key(now)):
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {
                    "loc": ["body", "period"],
                    "msg": "the month is in the future",
                    "type": "value_error",
                }
            ],
        )
    if month_index(month_key(now)) - month_index(period) > 36:
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {"loc": ["body", "period"], "msg": "older than three years", "type": "value_error"}
            ],
        )
    warnings = await preflight(session, body, period)
    unit_slips = [w for w in warnings if w["code"] == "unit-confirmation-required"]
    if unit_slips and not body.unit_confirmed:
        slip = unit_slips[0]
        raise Problem(
            422,
            "unit-confirmation-required",
            "The unit of the amount is unclear",
            slip["detail_fa"],
            candidates=slip["candidates"],
            question=slip["question"],
        )
    contributor = await contributors.ensure_link(session, user_id, "salary")
    await advisory_lock(session, "salary", contributor, body.company_id or "-")
    await _check_caps(session, contributor, body.company_id)
    values = normalise(body, body.pay_period)
    row = SalarySubmission(
        id=new_id("sub"),
        contributor_hash=contributor,
        role_id=role.id,
        company_id=body.company_id,
        location=body.location,
        experience_band=body.experience_band,
        employment_type=body.employment_type,
        entered_pay_period=body.pay_period,
        entered_unit=body.entered_unit,
        currency=_currency(body),
        base_net=values["base_net"],
        base_gross=values["base_gross"],
        bonus_annual=values["bonus_annual"],
        benefits=body.benefits,
        pay_delay=body.pay_delay,
        period=period,
        verification="none",
        status="received",
        submitted_on=jalali_today_gregorian(),
        created_at=now,
        updated_at=now,
    )
    if company is not None:
        row.tenant_id = "public"
    session.add(row)
    await session.flush()
    grant = await contributors.unlock(session, user_id, source="salary", basis_id=row.id)
    emit(
        session,
        type="shafaf.salary.submitted",
        subject=row.id,
        data={
            "submission_id": row.id,
            "verification": row.verification,
            "submitted_on": row.submitted_on.isoformat(),
        },
    )
    return row, grant


def jalali_today_gregorian() -> Any:
    return jalali_today(clock.now())


async def get_owned(
    session: AsyncSession,
    contributors: Contributors,
    user_id: str,
    submission_id: str,
    *,
    for_update: bool = False,
) -> SalarySubmission:
    row = await session.get(SalarySubmission, submission_id, with_for_update=for_update)
    if (
        row is None
        or row.contributor_hash != contributors.hash(user_id, "salary")
        or row.status == "withdrawn"
    ):
        raise Problem(404, "not-found", "Not found")
    return row


async def edit(
    session: AsyncSession,
    contributors: Contributors,
    *,
    user_id: str,
    submission_id: str,
    body: SalaryPatch,
) -> SalarySubmission:
    row = await get_owned(session, contributors, user_id, submission_id)
    if clock.now() - row.created_at > timedelta(days=EDIT_DAYS):
        raise Problem(409, "edit-window-closed", "The edit window of 30 days has closed")
    _currency(body, row.currency)
    pay_period = row.entered_pay_period
    values = normalise(body, pay_period)
    if body.base_net is not None:
        row.base_net = values["base_net"]
    if body.base_gross is not None:
        row.base_gross = values["base_gross"]
    if body.bonus_annual is not None:
        row.bonus_annual = values["bonus_annual"]
    if body.benefits is not None:
        row.benefits = body.benefits
    if body.pay_delay is not None:
        row.pay_delay = body.pay_delay
    role = await session.get(RoleRef, row.role_id)
    if role is not None and (body.base_net or body.base_gross) and not body.unit_confirmed:
        amount = row.base_net or row.base_gross or 0
        rules = await reference.ruleset_for(session, *map(int, row.period.split("-")))
        question = units.check(
            monthly_rial_or_minor=amount,
            currency=row.currency,
            reference_monthly=await _reference_monthly(
                session, role, row.location, row.experience_band
            ),
            entered_pay_period=pay_period,
            min_monthly_wage=rules.min_monthly_wage,
        )
        if question is not None:
            raise Problem(
                422,
                "unit-confirmation-required",
                "The unit of the amount is unclear",
                question.message_fa,
                candidates=question.candidates,
                question=question.code,
            )
    row.status = "received"  # edits are validated again
    row.version += 1
    emit(
        session,
        type="shafaf.salary.submitted",
        subject=row.id,
        data={
            "submission_id": row.id,
            "verification": row.verification,
            "submitted_on": jalali_today_gregorian().isoformat(),
        },
    )
    return row


async def withdraw(
    session: AsyncSession, contributors: Contributors, *, user_id: str, submission_id: str
) -> None:
    row = await get_owned(session, contributors, user_id, submission_id)
    row.status = "withdrawn"
    row.withdrawn_at = clock.now()
    await contributors.release(session, contributors.hash(user_id, "access"), row.id)


# --- verification ------------------------------------------------------------------------------------


def domain_matches(domain: str, company: Company | None) -> bool:
    if company is None:
        return (
            True  # nothing to match against: the flag says "verified work email", not which company
        )
    allowed = {d.lower() for d in [company.website_domain, *company.extra_domains] if d}
    domain = domain.lower().removeprefix("www.")
    return any(
        domain == d.removeprefix("www.") or domain.endswith("." + d.removeprefix("www."))
        for d in allowed
    )


async def start_work_email(
    session: AsyncSession, platform: Platform, settings: Settings, row: SalarySubmission, email: str
) -> SubmissionVerification:
    started = await session.scalar(
        select(func.count())
        .select_from(SubmissionVerification)
        .where(
            SubmissionVerification.contributor_hash == row.contributor_hash,
            SubmissionVerification.created_at > clock.now() - timedelta(days=1),
        )
    )
    if (started or 0) >= 10:
        raise Problem(
            429,
            "verification-attempts-exceeded",
            "Too many verification starts today",
            retry_after=3600,
        )
    match = EMAIL.match(email.strip())
    if match is None:
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {"loc": ["body", "email"], "msg": "not an email address", "type": "value_error"}
            ],
        )
    domain = match.group(1).lower()
    company = await session.get(Company, row.company_id) if row.company_id else None
    if domain in PUBLIC_EMAIL_DOMAINS or not domain_matches(domain, company):
        raise Problem(
            422, "public-email-domain", "A work email on the company's domain is required"
        )
    try:
        challenge = await platform.send_otp(
            destination=email.strip(), purpose="work-email", bind_hash=row.id, locale="fa"
        )
    except (CoreUnavailable, CoreError) as exc:
        raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
    # the address is gone after this call: only the domain stays
    verification = SubmissionVerification(
        id=new_id("ver"),
        submission_id=row.id,
        contributor_hash=row.contributor_hash,
        method="work_email",
        email_domain=domain,
        otp_id=str(challenge.get("otp_id") or challenge.get("id")),
        attempts=0,
        expires_at=clock.now() + timedelta(seconds=settings.otp_ttl_seconds),
        result="pending",
    )
    session.add(verification)
    await session.flush()
    return verification


async def confirm_work_email(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    row: SalarySubmission,
    verification: SubmissionVerification,
    code: str,
) -> SubmissionVerification:
    if verification.result != "pending":
        raise Problem(422, "verification-failed", "This verification is closed")
    if verification.attempts >= settings.otp_max_attempts:
        raise Problem(
            429,
            "verification-attempts-exceeded",
            "Too many attempts for this code",
            retry_after=600,
        )
    if clock.now() > verification.expires_at:
        verification.result = "expired"
        raise Problem(422, "verification-failed", "The code expired")
    verification.attempts += 1
    try:
        ok = await platform.verify_otp(verification.otp_id or "", code)
    except (CoreUnavailable, CoreError) as exc:
        raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
    if not ok:
        if verification.attempts >= settings.otp_max_attempts:
            verification.result = "failed"
        await session.flush()
        raise Problem(
            422,
            "verification-failed",
            "Wrong code",
            attempts_left=max(0, settings.otp_max_attempts - verification.attempts),
        )
    verification.result = "verified"
    verification.otp_id = None
    row.verification = "work_email"
    row.email_domain = verification.email_domain
    row.version += 1
    await session.flush()
    return verification


# --- payslip: parsed in memory, kept nowhere ---------------------------------------------------------

_AMOUNT = re.compile(r"(?<![\d.,])\d{1,3}(?:[,٬]\d{3})+(?![\d])|(?<![\d.,])\d{7,13}(?![\d])")
_MONTH = re.compile(r"(1[34]\d{2})\s*[/\-.]\s*(0?[1-9]|1[0-2])")
_MONTHS_FA = (
    "فروردین",
    "اردیبهشت",
    "خرداد",
    "تیر",
    "مرداد",
    "شهریور",
    "مهر",
    "آبان",
    "آذر",
    "دی",
    "بهمن",
    "اسفند",
)


def payslip_facts(pages: list[str]) -> dict[str, Any]:
    text = normalize_text("\n".join(pages))
    amounts = sorted(
        {int(re.sub(r"[,٬]", "", m.group())) for m in _AMOUNT.finditer(to_latin_digits(text))}
    )
    months: set[str] = {
        f"{int(y):04d}-{int(m):02d}" for y, m in _MONTH.findall(to_latin_digits(text))
    }
    for index, name in enumerate(_MONTHS_FA, start=1):
        for year in re.findall(rf"{name}\s*(?:ماه)?\s*(1[34]\d{{2}})", to_latin_digits(text)):
            months.add(f"{int(year):04d}-{index:02d}")
    return {"amounts": amounts, "months": months, "text": text}


def payslip_matches(
    facts: dict[str, Any], row: SalarySubmission, company: Company | None, tolerance: float = 0.02
) -> list[str]:
    """What does not match the submission (field names only; the payslip is never kept)."""
    mismatches: list[str] = []
    if row.period not in facts["months"]:
        mismatches.append("period")
    expected = [v for v in (row.base_net, row.base_gross) if v]
    ok = False
    for amount in facts["amounts"]:
        for target in expected:
            if any(
                abs(amount * factor - target) <= target * tolerance for factor in (1, 10)
            ):  # rials or toman
                ok = True
    if not ok:
        mismatches.append("amount")
    if company is not None:
        names = [
            normalize_text(n).replace(" ", "")
            for n in [company.name_fa, company.name_en or "", *company.aliases]
            if n
        ]
        if not any(n and n.casefold() in facts["text"].replace(" ", "").casefold() for n in names):
            mismatches.append("employer")
    return mismatches


async def verify_payslip(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    row: SalarySubmission,
    *,
    name: str,
    content: bytes,
    content_type: str,
) -> SubmissionVerification:
    """Parse a payslip in the call: it goes to Core's document service and is deleted there
    (``retain=false``); nothing of it, not even the text, is written by this product."""
    if len(content) > settings.payslip_max_bytes:
        raise Problem(413, "validation-error", "The file is larger than 10 MB")
    if content_type not in {
        "application/pdf",
        "image/jpeg",
        "image/png",
    } and not content_type.startswith("text/"):
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {"loc": ["body", "file"], "msg": "PDF, JPEG or PNG only", "type": "value_error"}
            ],
        )
    verification = SubmissionVerification(
        id=new_id("ver"),
        submission_id=row.id,
        contributor_hash=row.contributor_hash,
        method="payslip",
        attempts=1,
        expires_at=clock.now() + timedelta(hours=1),
        result="pending",
    )
    session.add(verification)
    file_id: str | None = None
    try:
        file_id = await platform.upload_direct(
            name="payslip", content=content, content_type=content_type
        )
        parsed = await platform.parse_document(file_id)
        facts = payslip_facts([str(p) for p in parsed.get("pages", [])])
        company = await session.get(Company, row.company_id) if row.company_id else None
        mismatches = (
            payslip_matches(facts, row, company)
            if parsed.get("status") != "failed"
            else ["unreadable"]
        )
    except CoreUnavailable, CoreError:
        mismatches = ["unreadable"]
        if file_id is not None:
            try:
                await platform.delete_file(file_id)
            except CoreUnavailable, CoreError:
                log.warning("payslip_cleanup_failed")
    verification.mismatch_fields = mismatches
    verification.result = "verified" if not mismatches else "failed"
    if not mismatches:
        row.verification = "payslip"
        row.version += 1
    await session.flush()
    return verification


def view(row: SalarySubmission) -> dict[str, Any]:
    """What the author sees: the status and a reason in general words, never the rule that fired."""
    reasons = {
        "outlier": "با حقوق معمول این شغل خیلی فرق دارد",
        "duplicate": "تکراری است",
        "fraud": "نیاز به بررسی دارد",
    }
    return {
        "id": row.id,
        "status": row.status,
        "verification": row.verification,
        "reason": reasons.get(row.status_reason or "")
        if row.status in {"needs_review", "rejected"}
        else None,
        "role_id": row.role_id,
        "company_id": row.company_id,
        "location": row.location,
        "experience_band": row.experience_band,
        "period": row.period,
        "currency": row.currency,
        "pay_period": "monthly",
        "entered_pay_period": row.entered_pay_period,  # an edited amount is read in this period
        "entered_unit": row.entered_unit,
        "employment_type": row.employment_type,
        "bonus_annual": None
        if row.bonus_annual is None
        else {"amount": row.bonus_annual, "currency": row.currency},
        "benefits": row.benefits,
        "pay_delay": row.pay_delay,
        "version": row.version,
        "base_net": None
        if row.base_net is None
        else {"amount": row.base_net, "currency": row.currency},
        "base_gross": None
        if row.base_gross is None
        else {"amount": row.base_gross, "currency": row.currency},
        "edit_until": (row.created_at + timedelta(days=EDIT_DAYS)).isoformat(),
        "links": {"verify": f"/v1/salary-submissions/{row.id}/verifications"},
    }


__all__ = ["INDUSTRIES", "location_parent", "month_start", "stats"]
