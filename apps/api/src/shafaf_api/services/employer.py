"""The employer side: claiming a page, members, official replies, page statistics and settings.

The data of an employer account is tenant-scoped to its managing organisation (RLS); the public
content it answers is read through ``tenant_as``. An employer never sees who wrote a review: nothing
it can reach carries a pseudonym.
"""

import csv
import io
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api import clock
from shafaf_api.db import PUBLIC, tenant_as
from shafaf_api.errors import Problem
from shafaf_api.ids import new_id
from shafaf_api.models.content import EmployerResponse, InterviewExperience, Review
from shafaf_api.models.employer import ClaimRequest, CompanyDailyStats, EmployerAccount, OrgSettings
from shafaf_api.models.public import Company
from shafaf_api.platform import CoreError, CoreUnavailable, Platform
from shafaf_api.services import content, moderation
from shafaf_api.services.common import audit
from shafaf_api.services.salary import EMAIL, PUBLIC_EMAIL_DOMAINS, domain_matches
from shafaf_api.settings import Settings
from shafaf_common.anonymity import DEFAULT_POLICY, count_bucket

PLANS = {
    "shafaf-base": {"members": 3, "history_days": 90},
    "shafaf-brand": {"members": 10, "history_days": 730},
    "shafaf-benchmark": {"members": 10, "history_days": 90},
}


async def settings_for(session: AsyncSession, org_id: str) -> OrgSettings:
    row = await session.get(OrgSettings, org_id)
    if row is None:
        row = OrgSettings(org_id=org_id, tenant_id=org_id)
        session.add(row)
        await session.flush()
    return row


async def plan_limits(platform: Platform, org_id: str) -> dict[str, Any]:
    try:
        entitlements = await platform.entitlements(org_id)
    except CoreUnavailable, CoreError:
        return {"plan": "shafaf-base", **PLANS["shafaf-base"]}
    limits = entitlements.get("limits", {}) or {}
    # Core answers the plan without the product's name ("brand"), and the full id in plan_id
    plan = f"shafaf-{str(entitlements.get('plan') or 'base').removeprefix('shafaf-')}"
    base = PLANS.get(plan, PLANS["shafaf-base"])

    def count(
        value: Any,
    ) -> int:  # Core v2 writes a count without a cap as the manifest's unlimited_limit (-1); null and 0 mean none left to use
        return (
            10**6
            if value is None or (isinstance(value, int | float) and value < 0)
            else int(value) or 10**6
        )

    return {
        "plan": plan,
        "members": count(limits.get("members", base["members"])),
        "history_days": count(limits.get("stats_history_days", base["history_days"])),
        "benchmark_reports": limits.get("benchmark_reports", 0),
        "features": entitlements.get("features", []),
    }


# --- claims ------------------------------------------------------------------------------------------


async def start_claim(
    session: AsyncSession,
    platform: Platform,
    settings: Settings,
    *,
    user_id: str,
    org_id: str,
    company: Company,
    email: str | None,
) -> ClaimRequest:
    """Claim a page. Not a Core-verified company: a work email on the company's domain, then a
    moderator when anything is unusual (a competing claim, a page already claimed)."""
    taken = (
        await session.scalars(
            select(ClaimRequest).where(
                ClaimRequest.company_id == company.id,
                ClaimRequest.org_id == org_id,
                ClaimRequest.status.in_(("pending", "approved")),
            )
        )
    ).first()
    if taken is not None:
        raise Problem(409, "claim-exists", "A claim for this company already exists")
    claim = ClaimRequest(
        id=new_id("clm"),
        company_id=company.id,
        org_id=org_id,
        requested_by=user_id,
        method="domain_email",
        status="pending",
        tenant_id=org_id,
    )
    linked = company.core_company_id is not None and company.core_company_id == org_id
    if linked and company.claim_status != "claimed":
        # the company is a Core organisation and the requester belongs to it: automatic once Core says it is verified
        claim.method, claim.needs = "core_company", "core_verification"
        try:
            profile = await platform.org(org_id)
        except CoreUnavailable, CoreError:
            profile = {}
        session.add(claim)
        if profile.get("verified") or profile.get("verified_at"):
            await approve_claim(session, claim, decided_by="auto:core-verified", company=company)
            await session.flush()
            return claim
    elif email:
        domain = _check_domain(email, company)
        try:
            challenge = await platform.send_otp(
                destination=email.strip(), purpose="claim", bind_hash=claim.id, locale="fa"
            )
        except (CoreUnavailable, CoreError) as exc:
            raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
        claim.email_domain, claim.otp_id, claim.needs = (
            domain,
            str(challenge.get("otp_id") or challenge.get("id")),
            "email_code",
        )
    else:
        claim.method, claim.needs = "manual", "evidence"
    competing = (
        company.claim_status in {"claimed", "pending", "contested"}
        and company.managed_by_org_id != org_id
    )
    if competing:
        claim.status, claim.needs = "contested", "moderator"
    if claim not in session:
        session.add(claim)
    await session.flush()  # the claim is the organisation's row; the company page below is public
    if company.claim_status == "unclaimed" or (competing and company.claim_status == "pending"):
        async with tenant_as(session, PUBLIC):
            company.claim_status = "pending" if company.claim_status == "unclaimed" else "contested"
            await session.flush()
    return claim


def _check_domain(email: str, company: Company) -> str:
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
    if (
        domain in PUBLIC_EMAIL_DOMAINS
        or company.website_domain is None
        or not domain_matches(domain, company)
    ):
        raise Problem(
            422, "public-email-domain", "A work email on the company's domain is required"
        )
    return domain


async def confirm_claim_code(
    session: AsyncSession, platform: Platform, claim: ClaimRequest, code: str
) -> ClaimRequest:
    if claim.otp_id is None or claim.status not in {"pending"}:
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    try:
        ok = await platform.verify_otp(claim.otp_id, code)
    except (CoreUnavailable, CoreError) as exc:
        raise Problem(503, "upstream-unavailable", "Resana Core is unavailable") from exc
    if not ok:
        raise Problem(422, "verification-failed", "Wrong code")
    claim.otp_id, claim.needs = None, "moderator"
    await session.flush()
    async with tenant_as(session, PUBLIC):
        company = await session.get(Company, claim.company_id)
    # one organisation asking, nothing unusual: a verified work email is enough; anything else is a moderator's call
    if (
        company is not None
        and company.claim_status == "pending"
        and company.managed_by_org_id is None
    ):
        await approve_claim(session, claim, decided_by="auto:domain-email", company=company)
    return claim


async def approve_claim(
    session: AsyncSession, claim: ClaimRequest, decided_by: str, *, company: Company | None = None
) -> None:
    if company is None:
        async with tenant_as(session, PUBLIC):
            company = await session.get(Company, claim.company_id)
    assert company is not None  # noqa: S101
    if company.managed_by_org_id not in {None, claim.org_id}:
        raise Problem(409, "claim-exists", "Another organisation already manages this page")
    claim.status, claim.decided_by, claim.decided_at, claim.needs = (
        "approved",
        decided_by,
        clock.now(),
        None,
    )
    existing = (
        await session.scalars(
            select(EmployerAccount).where(
                EmployerAccount.company_id == company.id,
                EmployerAccount.org_id == claim.org_id,
                EmployerAccount.user_id == claim.requested_by,
            )
        )
    ).first()
    if existing is None:
        session.add(
            EmployerAccount(
                id=new_id("eac"),
                company_id=company.id,
                org_id=claim.org_id,
                user_id=claim.requested_by,
                role="owner",
                verification_method=claim.method,
                verified_at=clock.now(),
                tenant_id=claim.org_id,
            )
        )
    else:
        existing.status, existing.role = "active", "owner"
    await settings_for(session, claim.org_id)
    audit(
        session,
        action="employer.claim.approved",
        actor=decided_by,
        subject=claim.id,
        meta={"company_id": company.id, "method": claim.method},
        org_id=claim.org_id,
    )
    await session.flush()  # organisation rows first, then the public page they now manage
    async with tenant_as(session, PUBLIC):
        company.claim_status, company.managed_by_org_id = "claimed", claim.org_id
        await session.flush()


# --- roles and members ---------------------------------------------------------------------------------


async def account_for(
    session: AsyncSession, company_id: str, org_id: str, user_id: str
) -> EmployerAccount | None:
    return (
        await session.scalars(
            select(EmployerAccount).where(
                EmployerAccount.company_id == company_id,
                EmployerAccount.org_id == org_id,
                EmployerAccount.user_id == user_id,
                EmployerAccount.status == "active",
            )
        )
    ).first()


async def require_role(
    session: AsyncSession, company: Company, org_id: str, user_id: str, *roles: str
) -> EmployerAccount:
    if company.managed_by_org_id != org_id:
        raise Problem(
            403, "company-not-managed", "Your organisation does not manage this company page"
        )
    account = await account_for(session, company.id, org_id, user_id)
    if account is None or account.role not in roles:
        raise Problem(403, "forbidden", "Not allowed", required_role=list(roles))
    return account


async def set_member(
    session: AsyncSession,
    platform: Platform,
    company: Company,
    org_id: str,
    target: str,
    role: str,
    limit: int,
) -> EmployerAccount:
    members = {m.get("user_id") or m.get("id") for m in await platform.org_members(org_id)}
    if target not in members:
        raise Problem(422, "member-not-in-org", "The user is not a member of your organisation")
    account = (
        await session.scalars(
            select(EmployerAccount).where(
                EmployerAccount.company_id == company.id,
                EmployerAccount.org_id == org_id,
                EmployerAccount.user_id == target,
            )
        )
    ).first()
    active = await session.scalar(
        select(func.count())
        .select_from(EmployerAccount)
        .where(EmployerAccount.company_id == company.id, EmployerAccount.status == "active")
    )
    if (account is None or account.status != "active") and (active or 0) >= limit:
        raise Problem(402, "plan-required", "Your plan allows fewer members", limit=limit)
    if account is None:
        account = EmployerAccount(
            id=new_id("eac"),
            company_id=company.id,
            org_id=org_id,
            user_id=target,
            role=role,
            verification_method="org_member",
            verified_at=clock.now(),
            tenant_id=org_id,
        )
        session.add(account)
    else:
        account.role, account.status = role, "active"
    await session.flush()
    return account


async def remove_member(session: AsyncSession, company: Company, org_id: str, target: str) -> None:
    account = (
        await session.scalars(
            select(EmployerAccount).where(
                EmployerAccount.company_id == company.id,
                EmployerAccount.org_id == org_id,
                EmployerAccount.user_id == target,
            )
        )
    ).first()
    if account is None:
        raise Problem(404, "not-found", "Not found")
    owners = await session.scalar(
        select(func.count())
        .select_from(EmployerAccount)
        .where(
            EmployerAccount.company_id == company.id,
            EmployerAccount.role == "owner",
            EmployerAccount.status == "active",
        )
    )
    if account.role == "owner" and (owners or 0) <= 1:
        raise Problem(409, "invalid-transition", "A page needs at least one owner")
    account.status = "revoked"


async def revoke_user(session: AsyncSession, org_id: str, user_id: str) -> int:
    """``core.member.removed``: the person loses every role in that organisation at once."""
    rows = (
        await session.scalars(
            select(EmployerAccount).where(
                EmployerAccount.org_id == org_id,
                EmployerAccount.user_id == user_id,
                EmployerAccount.status == "active",
            )
        )
    ).all()
    for row in rows:
        row.status = "revoked"
    return len(rows)


async def release_org(session: AsyncSession, org_id: str) -> dict[str, int]:
    """``core.org.closed``: nobody of a closed organisation manages a page any more; the pages are
    free to be claimed again and what waits for a decision is refused. Published replies stay."""
    accounts = (
        await session.scalars(
            select(EmployerAccount).where(
                EmployerAccount.org_id == org_id, EmployerAccount.status == "active"
            )
        )
    ).all()
    for account in accounts:
        account.status = "revoked"
    claims = (
        await session.scalars(
            select(ClaimRequest).where(
                ClaimRequest.org_id == org_id, ClaimRequest.status.in_(("pending", "approved"))
            )
        )
    ).all()
    for claim in claims:
        claim.status, claim.decided_by, claim.decided_at, claim.needs = (
            "rejected",
            "auto:core.org.closed",
            clock.now(),
            None,
        )
    pages = (
        await session.scalars(select(Company).where(Company.managed_by_org_id == org_id))
    ).all()
    for company in pages:
        company.claim_status, company.managed_by_org_id = "unclaimed", None
    await session.flush()
    return {"roles": len(accounts), "claims": len(claims), "pages": len(pages)}


# --- official replies ---------------------------------------------------------------------------------


def _check_reply(body: str) -> None:
    from shafaf_common import pii

    if pii.has_blocking(pii.detect(body)):
        raise Problem(422, "pii-blocked", "The reply contains personal data")


async def reply(
    session: AsyncSession,
    company: Company,
    account: EmployerAccount,
    *,
    target_type: str,
    target_id: str,
    body: str,
    signature: str | None,
) -> EmployerResponse:
    model: Any = Review if target_type == "review" else InterviewExperience
    async with tenant_as(session, PUBLIC):
        item = await session.get(model, target_id)
    if item is None or item.company_id != company.id or item.status != "published":
        raise Problem(404, "not-found", "Not found")
    existing = (
        await session.scalars(
            select(EmployerResponse).where(
                EmployerResponse.target_type == target_type,
                EmployerResponse.target_id == target_id,
                EmployerResponse.status != "deleted",
            )
        )
    ).first()
    if existing is not None:
        raise Problem(409, "response-exists", "An official reply already exists for this text")
    _check_reply(body)
    default = (await settings_for(session, account.org_id)).response_signature
    response = EmployerResponse(
        id=new_id("rsp"),
        target_type=target_type,
        target_id=target_id,
        company_id=company.id,
        org_id=account.org_id,
        employer_account_id=account.id,
        body=body,
        signature=signature or default,
        status="pending_moderation",
        responded_to_version=item.version,
        tenant_id=account.org_id,
    )
    session.add(response)
    await session.flush()
    async with tenant_as(session, PUBLIC):
        moderation.enqueue(session, "response", response.id, "initial", priority=4)
        await session.flush()
    return response


async def edit_reply(
    session: AsyncSession,
    response: EmployerResponse,
    *,
    body: str,
    signature: str | None,
    if_match: int,
) -> EmployerResponse:
    if response.version != if_match:
        raise Problem(412, "version-conflict", "Resource changed", current_version=response.version)
    _check_reply(body)
    response.body, response.edited = body, True
    if signature is not None:
        response.signature = signature
    response.status, response.version = "pending_moderation", response.version + 1
    await session.flush()
    async with tenant_as(session, PUBLIC):
        await content.supersede_pending(session, "response", response.id)
        moderation.enqueue(session, "response", response.id, "edit", priority=4)
        await session.flush()
    return response


# --- statistics -------------------------------------------------------------------------------------


async def count_view(session: AsyncSession, company_id: str) -> None:
    day = datetime.combine(clock.now().date(), datetime.min.time(), tzinfo=UTC)
    row = await session.get(CompanyDailyStats, (company_id, day), with_for_update=True)
    if row is None:
        session.add(CompanyDailyStats(company_id=company_id, day=day, views=1, tenant_id=PUBLIC))
    else:
        row.views += 1


async def stats(
    session: AsyncSession,
    company: Company,
    *,
    history_days: int,
    start: datetime | None = None,
    end: datetime | None = None,
) -> dict[str, Any]:
    """Aggregate page statistics: views, ratings, replies. Nothing about readers or authors."""
    now = clock.now()
    start = max(start or now - timedelta(days=history_days), now - timedelta(days=history_days))
    end = end or now
    async with tenant_as(session, PUBLIC):
        views = (
            await session.execute(
                select(CompanyDailyStats.day, CompanyDailyStats.views)
                .where(
                    CompanyDailyStats.company_id == company.id,
                    CompanyDailyStats.day >= start,
                    CompanyDailyStats.day <= end,
                )
                .order_by(CompanyDailyStats.day)
            )
        ).all()
        reviews = (
            await session.execute(
                select(Review.id, Review.published_at, Review.contributor_hash).where(
                    Review.company_id == company.id, Review.status == "published"
                )
            )
        ).all()
    replies = (
        await session.execute(
            select(EmployerResponse.target_id, EmployerResponse.published_at).where(
                EmployerResponse.company_id == company.id, EmployerResponse.status == "published"
            )
        )
    ).all()
    replied = {t: at for t, at in replies if at is not None}
    published = {rid for rid, _, _ in reviews}
    replied = {rid: at for rid, at in replied.items() if rid in published}
    enough = len({author for _, _, author in reviews}) >= DEFAULT_POLICY.min_rating_reviews
    answered = (
        len({author for rid, _, author in reviews if rid in replied})
        >= DEFAULT_POLICY.min_rating_reviews
    )
    delays = sorted(
        (replied[rid] - at).total_seconds() / 3600
        for rid, at, _ in reviews
        if rid in replied and at and replied[rid]
    )
    cache = company.rating_cache or {}
    return {
        "range": {"from": start.date().isoformat(), "to": end.date().isoformat()},
        "views_total": sum(v for _, v in views),
        "views_by_day": [{"day": d.date().isoformat(), "views": v} for d, v in views],
        "review_count": len(reviews) if enough else None,
        "review_count_bucket": count_bucket(len(reviews)),
        "reply_count": len(replied) if answered else None,
        "reply_count_bucket": count_bucket(len(replied)),
        "reply_rate": round(len(replied) / len(reviews), 2) if answered else None,
        "median_reply_hours": round(delays[len(delays) // 2], 1) if answered and delays else None,
        "ratings": {
            k: v
            for k, v in cache.items()
            if enough
            and k
            in {
                "overall",
                "work_life",
                "management",
                "growth",
                "pay_fairness",
                "pay_timeliness",
                "job_security",
            }
        },
    }


def stats_csv(data: dict[str, Any]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(["day", "views"])
    for row in data["views_by_day"]:
        writer.writerow([row["day"], row["views"]])
    writer.writerow([])
    for key in (
        "views_total",
        "review_count_bucket",
        "reply_count_bucket",
        "reply_rate",
        "median_reply_hours",
    ):
        writer.writerow([key, data.get(key)])
    return out.getvalue()
