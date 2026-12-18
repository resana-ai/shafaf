"""Consumers of Core events (spec §9). Each handler runs in the transaction that records the event id
in ``processed_events``, and its effect is idempotent on a natural key, so a redelivery changes nothing."""

import json
from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api import clock
from shafaf_api.errors import Problem
from shafaf_api.mcp import ToolDeps, ToolError
from shafaf_api.models.employer import ClaimRequest, OrgSettings
from shafaf_api.models.public import Company
from shafaf_api.models.reports import BenchmarkReport
from shafaf_api.platform import CoreError, CoreUnavailable, Platform
from shafaf_api.services import benchmarks, employer
from shafaf_api.services import companies as company_service
from shafaf_api.services.common import advisory_lock, audit, emit
from shafaf_api.services.contributors import Contributors
from shafaf_api.settings import Settings, get_settings
from shafaf_common.platform import valid_identifier

log = structlog.get_logger()

TOPICS = [
    "core.company",
    "core.org",
    "core.member",
    "core.invoice",
    "core.document",
    "core.entitlement",
    "core.consent",
    "core.dsr",
    "core.user",
    "core.approval",
]

type Handler = Callable[[AsyncSession, Platform, dict[str, Any]], Awaitable[None]]


def _data(event: dict[str, Any]) -> dict[str, Any]:
    data = event.get("data", {})
    return data if isinstance(data, dict) else {}


def _when(event: dict[str, Any]) -> datetime | None:
    try:
        return datetime.fromisoformat(str(event["time"]).replace("Z", "+00:00"))
    except KeyError, ValueError:
        return None


async def company_verified(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """Core verified an organisation as a company: a waiting claim by that organisation for its linked page is approved."""
    org_id = _data(event).get("org_id")
    if not org_id:
        return
    claims = (
        await session.scalars(
            select(ClaimRequest).where(
                ClaimRequest.org_id == org_id,
                ClaimRequest.status == "pending",
                ClaimRequest.method == "core_company",
            )
        )
    ).all()
    for claim in claims:
        company = await session.get(Company, claim.company_id)
        if company is not None and company.core_company_id == org_id:
            await employer.approve_claim(
                session, claim, decided_by="auto:core.company.verified", company=company
            )


async def company_updated(session: AsyncSession, platform: Platform, event: dict[str, Any]) -> None:
    """Name, logo and domain of a linked page follow Core; an older event than the one applied is ignored."""
    data = _data(event)
    core_id = data.get("company_id") or data.get("org_id")
    when = _when(event)
    if not core_id:
        return
    companies = (
        await session.scalars(select(Company).where(Company.core_company_id == core_id))
    ).all()
    if companies and "fields" in data:  # Core's event names what changed, not the new values
        profile = await platform.org(str(core_id))
        data = {k: profile.get(k) for k in ("name", "logo_url", "website")}
    for company in companies:
        if when is not None and company.core_event_at is not None and when <= company.core_event_at:
            continue
        if data.get("name"):
            company.name_fa = str(data["name"])
        if data.get("logo_url"):
            company.logo_url = str(data["logo_url"])
        if data.get("website"):
            company.website_domain = (
                company_service.domain_of(str(data["website"])) or company.website_domain
            )
        company.core_event_at, company.core_synced_at = when, clock.now()
        company_service.refresh_search_text(company)


async def member_removed(session: AsyncSession, platform: Platform, event: dict[str, Any]) -> None:
    data = _data(event)
    if data.get("org_id") and data.get("user_id"):
        count = await employer.revoke_user(session, str(data["org_id"]), str(data["user_id"]))
        if count:
            audit(
                session,
                action="employer.access_revoked",
                actor="core",
                subject=str(data["org_id"]),
                meta={"roles": count},
                org_id=str(data["org_id"]),
            )


async def org_closed(session: AsyncSession, platform: Platform, event: dict[str, Any]) -> None:
    org_id = _data(event).get("org_id")
    if org_id:
        counts = await employer.release_org(session, str(org_id))
        if any(counts.values()):
            audit(
                session,
                action="employer.org_closed",
                actor="core",
                subject=str(org_id),
                meta=counts,
                org_id=str(org_id),
            )


async def invoice_paid(session: AsyncSession, platform: Platform, event: dict[str, Any]) -> None:
    """Only Core's exact one-off item, tenant and amount can release a waiting report."""
    data = _data(event)
    org_id, payment = data.get("org_id"), data.get("payment_id")
    item, amount = data.get("item"), data.get("amount_irr")
    if (
        data.get("product") != "shafaf"
        or data.get("plan")
        or not isinstance(org_id, str)
        or not org_id
        or not isinstance(payment, str)
        or not payment.strip()
        or len(payment) > 80
        or not isinstance(item, str)
        or not item.startswith(benchmarks.PAID_ITEM)
        or not isinstance(amount, int)
        or isinstance(amount, bool)
        or amount <= 0
    ):
        return
    # Redelivery can use a new event id. Serialize both invoice reuse and concurrent
    # successful checkout attempts for the same order before enqueueing a job.
    await advisory_lock(session, "benchmark_payment", payment)
    report = await session.scalar(
        select(BenchmarkReport)
        .where(
            BenchmarkReport.id == item.removeprefix(benchmarks.PAID_ITEM),
            BenchmarkReport.org_id == org_id,
            BenchmarkReport.tenant_id == org_id,
            BenchmarkReport.status == "awaiting_payment",
        )
        .with_for_update()
    )
    if report is None or report.amount_irr != amount:
        return
    used = await session.scalar(
        select(BenchmarkReport.id).where(BenchmarkReport.invoice_ref == payment).limit(1)
    )
    if used:
        return
    benchmarks.mark_paid(session, report, via="checkout", ref=payment)


async def document_rendered(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """Core rendered a document for us: make sure the report that asked for it knows its file."""
    data = _data(event)
    if data.get("product") != "shafaf" or not data.get("file_id"):
        return
    report = (
        await session.scalars(
            select(BenchmarkReport).where(BenchmarkReport.file_key == data["file_id"])
        )
    ).first()
    if report is not None and report.status != "ready":
        report.status, report.ready_at = "ready", report.ready_at or clock.now()
        emit(
            session,
            type="shafaf.report.ready",
            subject=report.id,
            key=report.id,
            data={
                "report_id": report.id,
                "org_id": report.org_id,
                "data_version": report.data_version,
                "status": "ready",
                "expires_at": (report.expires_at.isoformat() if report.expires_at else None),
            },
        )


async def entitlement_changed(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    data = _data(event)
    if data.get("product") != "shafaf" or not data.get("org_id"):
        return
    row = await employer.settings_for(session, str(data["org_id"]))
    row.plan, row.entitlements_at = str(data.get("plan") or row.plan), clock.now()


async def consent_revoked(session: AsyncSession, platform: Platform, event: dict[str, Any]) -> None:
    """The permission to publish anonymously was withdrawn: that person's contributions are withdrawn too."""
    data = _data(event)
    if (
        data.get("product") not in {"shafaf", None}
        or not data.get("user_id")
        or "anonymous" not in str(data.get("purpose", ""))
    ):
        log.info("consent_revoked_ignored", purpose=data.get("purpose"))
        return
    await _erase(session, platform, str(data["user_id"]), dsr_id=None)


async def _erase(
    session: AsyncSession, platform: Platform, user_id: str, dsr_id: str | None
) -> dict[str, int]:
    contributors = Contributors(get_settings())
    counts, removed = await contributors.erase(session, user_id)
    from shafaf_api.models.public import Company

    for kind, item_id, company_id in removed:
        company = await session.get(Company, company_id)
        if company is not None:
            cache = await company_service.recompute_rating_cache(session, company)
            data = {
                "review_id": item_id,
                "kind": kind,
                "company_id": company_id,
                "rating_count": int(cache.get("review_count", 0) or 0),
            }
            if company.managed_by_org_id:
                data["org_id"] = company.managed_by_org_id
            if company.core_company_id:
                data["core_company_id"] = company.core_company_id
            emit(session, type="shafaf.review.removed", subject=item_id, data=data, key=company_id)
    audit(session, action="dsr.erased", actor="core", subject=dsr_id or "user", meta=counts)
    return counts


async def dsr_requested(session: AsyncSession, platform: Platform, event: dict[str, Any]) -> None:
    """Export or delete everything about a person: the link goes first. The result is reported to Core."""
    data = _data(event)
    products = data.get("products")
    if (
        not valid_identifier(data.get("dsr_id"))
        or not isinstance(products, list)
        or "shafaf" not in products
    ):
        return
    dsr_id, kind, subject = str(data["dsr_id"]), data.get("kind"), data.get("subject") or {}
    # contributions are kept under a pseudonym made from the account id alone: for a person without
    # an account (only an e-mail or a mobile) Shafaf holds nothing it could find
    user_id = subject.get("user_id")
    try:
        if kind not in {"access", "delete"}:
            log.error("dsr_kind_unknown", dsr_id=dsr_id, kind=kind)
            await platform.dsr_result(dsr_id, status="failed")
        elif not user_id:
            await platform.dsr_result(dsr_id, status="completed", summary={"items": {}})
        elif kind == "delete":
            counts = await _erase(session, platform, str(user_id), dsr_id)
            await platform.dsr_result(dsr_id, status="completed", summary={"deleted": counts})
        else:
            from shafaf_api.services.exporter import export_user

            document = await export_user(session, Contributors(get_settings()), str(user_id))
            file_id = await platform.upload_direct(
                name="shafaf-export.json",
                content=json.dumps(document, ensure_ascii=False).encode(),
                content_type="application/json",
                purpose="dsr_export",
            )
            await platform.dsr_result(
                dsr_id,
                status="completed",
                export_file_id=file_id,
                summary={"items": {k: len(v) for k, v in document.items() if isinstance(v, list)}},
            )
    except CoreUnavailable, CoreError:
        log.warning("dsr_result_not_reported", dsr_id=dsr_id)
        raise


async def user_deleted(session: AsyncSession, platform: Platform, event: dict[str, Any]) -> None:
    user_id = _data(event).get("user_id")
    if user_id:
        await _erase(session, platform, str(user_id), dsr_id=None)


async def approval_decided(
    session: AsyncSession, platform: Platform, event: dict[str, Any]
) -> None:
    """A person approved (or refused) what an agent proposed. ``submit_salary`` happens only now, and only if approved."""
    data = _data(event)
    if (
        data.get("product") != "shafaf"
        or str(data.get("action") or "").removeprefix("shafaf.") != "submit_salary"
    ):
        return
    if data.get("decision") != "approved":
        log.info("submit_salary_not_approved", approval=data.get("approval_id"))
        return
    from shafaf_api.mcp.tools import perform_submit, salary_from

    approval = await platform.approval(str(data["approval_id"]))
    asked = approval.get("payload") or {}
    # the tool's own arguments; the person may have corrected them before approving: approved_payload
    arguments = dict(approval.get("approved_payload") or asked)
    user_id = str(approval.get("subject") or "").removeprefix("user:")
    if not user_id or not arguments:
        return
    if str(approval.get("decided_by") or "").removeprefix("user:") != user_id:
        # a person's own salary: nobody else's yes counts, whatever Core allowed
        log.warning("submit_salary_decided_by_another", approval=data.get("approval_id"))
        return
    from shafaf_api.services.common import audit as _audit

    settings: Settings = get_settings()
    try:
        deps = ToolDeps(
            sessionmaker=session.info["sessionmaker"], platform=platform, settings=settings
        )
    except (
        KeyError
    ):  # handlers run inside the consumer's session; the submission needs its own transaction
        return
    try:
        payload, _ = await salary_from(deps, arguments)
        await perform_submit(deps, user_id, payload)
    except ToolError, Problem:
        _audit(
            session,
            action="mcp.submit_salary.failed",
            actor="agent",
            subject=str(data["approval_id"]),
            meta={},
        )
        return


HANDLERS: dict[str, Handler] = {
    "core.company.verified": company_verified,
    "core.company.updated": company_updated,
    "core.member.removed": member_removed,
    "core.org.closed": org_closed,
    "core.invoice.paid": invoice_paid,
    "core.document.rendered": document_rendered,
    "core.entitlement.changed": entitlement_changed,
    "core.consent.revoked": consent_revoked,
    "core.dsr.requested": dsr_requested,
    "core.user.deleted": user_deleted,
    "core.approval.decided": approval_decided,
}

_ = OrgSettings
