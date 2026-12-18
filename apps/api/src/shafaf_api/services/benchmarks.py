"""Market pay reports for employers (the ``shafaf-reports`` module of the API).

The coverage preview and the report are produced by the same function over the same pinned data
version, so what the buyer is shown for free is what they pay for. A report is idempotent on
(``report_id``, ``data_version``); its PDF is rendered by Core's document service, kept 90 days and
linked with a signed 7-day link that can be renewed.
"""

import csv
import html
import io
from dataclasses import dataclass
from datetime import timedelta
from itertools import product
from typing import Any

import structlog
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api import clock
from shafaf_api.db import PUBLIC, scoped, tenant_as
from shafaf_api.errors import Problem
from shafaf_api.ids import new_id
from shafaf_api.models.reports import BenchmarkReport, ReportJob
from shafaf_api.models.stats import AggregateCell
from shafaf_api.platform import CoreError, CoreUnavailable, Platform
from shafaf_api.services import reference, stats
from shafaf_api.services.common import audit, emit
from shafaf_common.anonymity import EXPERIENCE_BANDS
from shafaf_common.persian import to_persian_digits
from shafaf_common.taxonomy import location_exists, location_names

log = structlog.get_logger()

SINGLE_ROLES, SINGLE_LOCATIONS = 5, 2
ANNUAL_ROLES, ANNUAL_LOCATIONS = 50, 10
SINGLE_PRICE_IRR = 60_000_000  # 6 million toman
MAX_ATTEMPTS = 3
ONLINE_DAYS, PDF_LINK_DAYS = 90, 7


def check_spec(spec: dict[str, Any], *, annual: bool) -> dict[str, Any]:
    roles, locations = list(spec.get("roles") or []), list(spec.get("locations") or [])
    bands = list(spec.get("experience_bands") or ["all"])
    max_roles, max_locations = (
        (ANNUAL_ROLES, ANNUAL_LOCATIONS) if annual else (SINGLE_ROLES, SINGLE_LOCATIONS)
    )
    problems = []
    if not roles or len(roles) > max_roles:
        problems.append(f"roles: 1 to {max_roles}")
    if not locations or len(locations) > max_locations:
        problems.append(f"locations: 1 to {max_locations}")
    if any(not location_exists(loc) for loc in locations):
        problems.append("unknown location")
    if any(b != "all" and b not in EXPERIENCE_BANDS for b in bands):
        problems.append("unknown experience band")
    if problems:
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[{"loc": ["body", "spec"], "msg": "; ".join(problems), "type": "value_error"}],
        )
    return {
        "roles": roles,
        "locations": locations,
        "experience_bands": bands,
        "basis": spec.get("basis", "real"),
        "pay": spec.get("pay", "net"),
        "currency": spec.get("currency", "IRR"),
    }


async def build_cells(
    session: AsyncSession, spec: dict[str, Any], version: str
) -> list[dict[str, Any]]:
    """One row per role x location x experience band: the number it may show and the level it
    comes from, or ``empty``. Used for the free preview and for the report itself."""
    out: list[dict[str, Any]] = []
    for role_ref, location, band in product(
        spec["roles"], spec["locations"], spec["experience_bands"]
    ):
        role = await reference.resolve_role(session, role_ref)
        if role is None:
            raise Problem(404, "role-not-found", "Role not found", role=role_ref)
        query = stats.CellQuery(role, location, band, spec["basis"], spec["pay"])
        version_row = await stats.active_version(session)
        cell, fallback_from = await _cell_at(
            session, query, version, version_row.version if version_row else version
        )
        row: dict[str, Any] = {
            "role": stats.role_block(role),
            "location": location,
            "experience_band": band,
            "status": "empty",
        }
        if cell is not None:
            row.update(
                status="fallback" if fallback_from else "number",
                level=cell.level,
                fallback_from=fallback_from,
                cell_key=cell.cell_key,
                p25=cell.p25,
                p50=cell.p50,
                p75=cell.p75,
                n_bucket=cell.n_bucket,
                confidence=cell.confidence,
                currency=cell.currency,
                cpi_base_month=cell.cpi_base_month,
                cell_location=cell.location,
            )
        out.append(row)
    return out


async def _cell_at(
    session: AsyncSession, query: stats.CellQuery, version: str, _active: str
) -> tuple[AggregateCell | None, str | None]:
    first = True
    for location in stats.location_chain(query.location):
        cell = await stats._fetch(session, version, query, location)
        if cell is not None:
            return cell, None if first else query.location
        first = False
    return None, None


def summarize_coverage(cells: list[dict[str, Any]]) -> dict[str, int]:
    return {
        "total": len(cells),
        "numbers": sum(1 for c in cells if c["status"] == "number"),
        "fallbacks": sum(1 for c in cells if c["status"] == "fallback"),
        "empty": sum(1 for c in cells if c["status"] == "empty"),
    }


async def coverage(session: AsyncSession, spec: dict[str, Any]) -> dict[str, Any]:
    version = await stats.active_version(session)
    if version is None:
        raise Problem(422, "coverage-insufficient", "No cell has publishable data yet")
    cells = await build_cells(session, spec, version.version)
    summary = summarize_coverage(cells)
    if summary["numbers"] + summary["fallbacks"] == 0:
        raise Problem(
            422, "coverage-insufficient", "No cell of this selection has publishable data"
        )
    return {
        "data_version": version.version,
        "summary": summary,
        "cells": [
            {
                k: v
                for k, v in c.items()
                if k in {"role", "location", "experience_band", "status", "level", "fallback_from"}
            }
            for c in cells
        ],
    }


@dataclass(frozen=True, slots=True)
class Prepared:
    spec: dict[str, Any]
    data_version: str
    unlimited: bool


async def _annual(platform: Platform, org_id: str) -> bool:
    """An unavailable subscription lookup must never turn a covered report into a charge."""
    try:
        entitlements = await platform.entitlements(org_id)
    except (CoreUnavailable, CoreError) as exc:
        raise Problem(503, "upstream-unavailable", "Could not verify the current plan") from exc
    limits = entitlements.get("limits", {}) or {}
    return limits.get("benchmark_reports") in (None, -1) and "benchmark_reports" in limits


async def prepare(
    session: AsyncSession, platform: Platform, org_id: str, spec: dict[str, Any]
) -> Prepared:
    """Validate the current plan and coverage before the buyer can place an order."""
    unlimited = await _annual(platform, org_id)
    checked = check_spec(spec, annual=unlimited)
    async with tenant_as(session, PUBLIC), scoped(session, "stats"):
        preview = await coverage(session, checked)
    return Prepared(checked, preview["data_version"], unlimited)


async def order(
    session: AsyncSession,
    settings: Any,
    prepared: Prepared,
    *,
    org_id: str,
    user_id: str,
    buyer_name: str,
) -> BenchmarkReport:
    """Create the report row (paid by the plan, in dev mode, or waiting for the payment)."""
    if not prepared.unlimited and settings.billing_mode == "entitlement":
        # single reports are not sold here: never leave an order nobody can pay
        raise Problem(
            402, "plan-required", "Market pay reports are included in the annual subscription"
        )
    report = BenchmarkReport(
        id=new_id("rpt"),
        org_id=org_id,
        buyer_user_id=user_id,
        buyer_name=buyer_name[:200],
        spec=prepared.spec,
        data_version=prepared.data_version,
        status="awaiting_payment",
        tenant_id=org_id,
        amount_irr=0 if prepared.unlimited else SINGLE_PRICE_IRR,
    )
    session.add(report)
    await session.flush()
    if prepared.unlimited:
        mark_paid(session, report, via="entitlement", ref=None)
    elif settings.billing_mode == "dev" and settings.env in {"dev", "test"}:
        mark_paid(session, report, via="dev", ref=f"dev-{report.id}")
    return report


PAID_ITEM = (
    "benchmark_report:"  # Core repeats the item in core.invoice.paid, so a payment names its report
)


async def checkout(platform: Platform, settings: Any, report: BenchmarkReport) -> dict[str, Any]:
    """The payment page for one report. Asking again within half an hour answers the same page."""
    if report.status != "awaiting_payment":
        raise Problem(409, "invalid-transition", "This report does not wait for a payment")
    if settings.billing_mode != "checkout":
        raise Problem(
            402, "plan-required", "Market pay reports are included in the annual subscription"
        )
    try:
        session = await platform.checkout_session(
            item=f"{PAID_ITEM}{report.id}",
            amount_irr=report.amount_irr,
            org_id=report.org_id,
            return_url=f"{str(settings.public_url).rstrip('/')}/employer/benchmarks/{report.id}",
            key=f"report:{report.id}:{int(clock.now().timestamp() // 1800)}",
        )
    except (CoreUnavailable, CoreError) as exc:
        raise Problem(503, "upstream-unavailable", "Online payment is not available now") from exc
    return {"url": session["url"], "amount_irr": report.amount_irr}


def mark_paid(session: AsyncSession, report: BenchmarkReport, *, via: str, ref: str | None) -> None:
    report.status, report.paid_via = "queued", via
    if ref:
        report.invoice_ref = ref
    session.add(
        ReportJob(
            id=new_id("rjb"),
            report_id=report.id,
            data_version=report.data_version,
            status="queued",
            run_after=clock.now(),
            tenant_id=report.org_id,
        )
    )


async def refresh(
    session: AsyncSession, report: BenchmarkReport, platform: Platform
) -> BenchmarkReport:
    """A new report over the latest data (free for the annual subscription)."""
    if report.paid_via != "entitlement" or not await _annual(platform, report.org_id):
        raise Problem(402, "plan-required", "Refreshing is included in the annual subscription")
    if report.status != "ready":
        raise Problem(409, "invalid-transition", "The current report is not ready")
    async with tenant_as(session, PUBLIC), scoped(session, "stats"):
        version = await stats.active_version(session)
    if version is None or version.version == report.data_version:
        raise Problem(409, "invalid-transition", "No newer data version")
    fresh = BenchmarkReport(
        id=new_id("rpt"),
        org_id=report.org_id,
        buyer_user_id=report.buyer_user_id,
        buyer_name=report.buyer_name,
        spec=report.spec,
        data_version=version.version,
        status="awaiting_payment",
        tenant_id=report.org_id,
        parent_report_id=report.id,
    )
    session.add(fresh)
    await session.flush()
    mark_paid(session, fresh, via="entitlement", ref=None)
    return fresh


# --- the worker -------------------------------------------------------------------------------------


async def claim_job(session: AsyncSession) -> ReportJob | None:
    now = clock.now()
    return (
        await session.scalars(
            select(ReportJob)
            .where(ReportJob.status == "queued", ReportJob.run_after <= now)
            .order_by(ReportJob.run_after)
            .limit(1)
            .with_for_update(skip_locked=True)
        )
    ).first()


def render_html(
    report: BenchmarkReport,
    cells: list[dict[str, Any]],
    version_info: dict[str, Any],
    rules: dict[str, Any],
) -> str:
    def digits(value: Any) -> str:
        return to_persian_digits(str(value))

    def toman(amount: int | None, currency: str) -> str:
        if amount is None:
            return "—"
        return digits(f"{amount // 10:,}") if currency == "IRR" else digits(f"{amount / 100:,.0f}")

    rows = []
    for c in cells:
        names = location_names(c["location"])
        if c["status"] == "empty":
            rows.append(
                f"<tr><td>{html.escape(c['role']['title_fa'])}</td><td>{html.escape(names[0])}</td><td>{digits(c['experience_band'])}</td><td colspan='5'>گزارش کافی ندارد</td></tr>"
            )
            continue
        level_note = ""
        if c.get("fallback_from"):
            level_note = (
                f" <small>(سطح {html.escape(location_names(c['cell_location'])[0])})</small>"
            )
        rows.append(
            f"<tr><td>{html.escape(c['role']['title_fa'])}</td><td>{html.escape(names[0])}{level_note}</td><td>{digits(c['experience_band'])}</td>"
            f"<td>{toman(c['p25'], c['currency'])}</td><td><b>{toman(c['p50'], c['currency'])}</b></td><td>{toman(c['p75'], c['currency'])}</td>"
            f"<td>{digits(c['n_bucket'])}</td><td>{html.escape(c['confidence'])}</td></tr>"
        )
    unit = "میلیون تومان" if report.spec.get("currency", "IRR") == "IRR" else "دلار"
    return (
        "<html dir='rtl' lang='fa'><head><meta charset='utf-8'><style>"
        "body{direction:rtl} .wm{position:fixed;top:45%;left:5%;opacity:.07;font-size:60pt;transform:rotate(-20deg)}"
        "table{font-size:9pt} th{background:#F4EFE6} small{color:#8A8FA3}</style></head><body>"
        f"<div class='wm'>{html.escape(report.buyer_name)}</div>"
        f"<h1>گزارش حقوق بازار شفاف</h1><p>تهیه‌شده برای {html.escape(report.buyer_name)} · نسخه‌ی آمار {html.escape(version_info['version'])}"
        f" · تورم تا ماه {digits(version_info.get('cpi_base_month') or '—')}</p>"
        f"<h2>حقوق ماهانه ({'خالص' if report.spec.get('pay') == 'net' else 'ناخالص'}، {'به پول امروز' if report.spec.get('basis') == 'real' else 'مبلغ همان زمان'}، مبلغ‌ها گرد شده‌اند)</h2>"
        f"<table><thead><tr><th>نقش</th><th>مکان</th><th>سابقه</th><th>صدک ۲۵</th><th>میانه</th><th>صدک ۷۵</th><th>حجم نمونه</th><th>اطمینان</th></tr></thead><tbody>{''.join(rows)}</tbody></table>"
        f"<p><small>واحد: {unit}. هر جا مشارکت‌کننده کافی نباشد، عدد محدوده‌ی بزرگ‌تری را می‌آوریم.</small></p>"
        "<h2>روش محاسبه</h2><ul>"
        "<li>هر عدد از حداقل ۵ مشارکت‌کننده‌ی مختلف و ۳ شرکت مختلف به دست می‌آید؛ صدک‌های ۲۵ و ۷۵ از ۱۰ مشارکت‌کننده.</li>"
        "<li>اعداد گرد می‌شوند و حجم نمونه فقط به‌صورت بازه می‌آید؛ هر عدد فقط بعد از حداقل ۳ مشارکت جدید به‌روز می‌شود.</li>"
        f"<li>تعدیل تورم با شاخص قیمت مصرف‌کننده‌ی ثبت‌شده در شفاف؛ ماه پایه {digits(version_info.get('cpi_base_month') or '—')}.</li>"
        f"<li>قواعد مالیات و بیمه‌ی مبنای خالص/ناخالص: سال {digits(rules.get('year', ''))}، نسخه‌ی {digits(rules.get('version', ''))}.</li>"
        "<li>حقوق آگهی‌ها جدا حساب می‌شود و هیچ‌وقت با حقوق گزارش‌شده مخلوط نمی‌شود.</li></ul></body></html>"
    )


async def run_job(
    session: AsyncSession, platform: Platform, job: ReportJob
) -> BenchmarkReport | None:
    """Render one report. Idempotent: a report that is already ready is left alone."""
    report = await session.get(BenchmarkReport, job.report_id)
    if report is None or report.status == "ready":
        job.status = "done"
        return report
    job.status, job.attempt, report.status = "rendering", job.attempt + 1, "rendering"
    try:
        cells = await build_cells(session, report.spec, report.data_version)
        from shafaf_api.models.stats import AggregateVersion

        version = await session.get(AggregateVersion, report.data_version)
        year, month = (clock.now().year - 621, 1)
        rules = (await reference.ruleset_for(session, year, month)).summary()
        html_text = render_html(
            report,
            cells,
            {
                "version": report.data_version,
                "cpi_base_month": version.cpi_base_month if version else None,
            },
            rules,
        )
        rendered = await platform.render_pdf(
            html=html_text,
            title=f"shafaf-benchmark-{report.id}",
            org_id=report.org_id,
            key=f"{report.id}:{report.data_version}",
        )
    except (CoreUnavailable, CoreError, Problem) as exc:
        job.error_code = type(exc).__name__[:40]
        if job.attempt >= MAX_ATTEMPTS:
            job.status, report.status, report.error_code = "failed", "failed", job.error_code
            emit(
                session,
                type="shafaf.report.ready",
                subject=report.id,
                data={
                    "report_id": report.id,
                    "org_id": report.org_id,
                    "data_version": report.data_version,
                    "status": "failed",
                },
                key=report.id,
            )
        else:
            job.status, report.status = "queued", "queued"
            job.run_after = clock.now() + timedelta(minutes=2**job.attempt)
        return report
    now = clock.now()
    report.file_key = str(rendered.get("file_id") or rendered.get("document_id"))
    report.content = {"cells": cells, "summary": summarize_coverage(cells)}
    report.status, report.ready_at = "ready", now
    report.online_expires_at = now + timedelta(days=ONLINE_DAYS)
    report.expires_at = now + timedelta(days=ONLINE_DAYS)
    job.status = "done"
    emit(
        session,
        type="shafaf.report.ready",
        subject=report.id,
        data={
            "report_id": report.id,
            "org_id": report.org_id,
            "data_version": report.data_version,
            "status": "ready",
            "expires_at": report.expires_at.isoformat(),
        },
        key=report.id,
    )
    audit(
        session,
        action="report.ready",
        actor="system",
        subject=report.id,
        meta={"data_version": report.data_version},
        org_id=report.org_id,
    )
    return report


async def download_link(
    platform: Platform, report: BenchmarkReport, fmt: str, *, annual: bool
) -> dict[str, Any]:
    if report.status != "ready" or report.file_key is None:
        raise Problem(409, "report-not-ready", "The report is not ready")
    if fmt == "pdf":
        url = await platform.file_url(report.file_key, ttl=PDF_LINK_DAYS * 86400)
        return {
            "format": "pdf",
            "url": url,
            "expires_in_seconds": PDF_LINK_DAYS * 86400,
            "watermark": report.buyer_name,
        }
    if fmt == "csv":
        if not annual:
            raise Problem(402, "plan-required", "CSV export is part of the annual subscription")
        return {"format": "csv", "content": cells_csv(report.content.get("cells", []))}
    raise Problem(
        422,
        "validation-error",
        "Invalid input",
        errors=[{"loc": ["query", "format"], "msg": "pdf or csv", "type": "value_error"}],
    )


def cells_csv(cells: list[dict[str, Any]]) -> str:
    out = io.StringIO()
    writer = csv.writer(out)
    writer.writerow(
        [
            "role",
            "location",
            "experience",
            "status",
            "p25",
            "p50",
            "p75",
            "n_bucket",
            "confidence",
            "currency",
        ]
    )
    for c in cells:
        writer.writerow(
            [
                c["role"]["slug"],
                c["location"],
                c["experience_band"],
                c["status"],
                c.get("p25"),
                c.get("p50"),
                c.get("p75"),
                c.get("n_bucket"),
                c.get("confidence"),
                c.get("currency"),
            ]
        )
    return out.getvalue()


def view(report: BenchmarkReport, *, with_content: bool = False) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": report.id,
        "status": report.status,
        "data_version": report.data_version,
        "spec": report.spec,
        "amount_irr": report.amount_irr,
        "paid_via": report.paid_via,
        "error_code": report.error_code,
        "ready": report.status == "ready",
        "online_expires_at": report.online_expires_at.isoformat()
        if report.online_expires_at
        else None,
        "parent_report_id": report.parent_report_id,
    }
    if (
        with_content
        and report.status == "ready"
        and (report.online_expires_at is None or report.online_expires_at > clock.now())
    ):
        body["content"] = report.content
    return body
