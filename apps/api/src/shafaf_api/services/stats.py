"""Salary statistics for the public path: reads ``aggregate_cells`` and nothing else.

Every function here takes a session opened with scope ``stats`` (see :mod:`shafaf_api.deps`):
PostgreSQL refuses it every individual-data table. The depth of an answer is the caller's access:
without a contribution only a coarse median band, with full access the percentiles, trend,
distribution and comparisons. A cell below the threshold never has a row, so there is nothing to
leak: the fallback walks to a coarser level that does.
"""

from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api.errors import Problem
from shafaf_api.models.public import RoleRef
from shafaf_api.models.stats import AggregateCell, AggregateVersion
from shafaf_api.services.contributors import Access
from shafaf_common.anonymity import EXPERIENCE_BANDS, public_range
from shafaf_common.taxonomy import location_exists, location_names, location_parent, location_path


@dataclass(frozen=True, slots=True)
class CellQuery:
    role: RoleRef
    location: str = "country:ir"
    experience: str = "all"
    basis: str = "real"
    pay: str = "net"
    series: str = "reported"
    company_id: str | None = None
    industry: str | None = None
    size_band: str | None = None


def validate_query(location: str, experience: str, basis: str, pay: str) -> None:
    errors = []
    if not location_exists(location):
        errors.append(
            {"loc": ["query", "location"], "msg": "unknown location", "type": "value_error"}
        )
    if experience != "all" and experience not in EXPERIENCE_BANDS:
        errors.append(
            {
                "loc": ["query", "experience"],
                "msg": "unknown experience band",
                "type": "value_error",
            }
        )
    if basis not in {"real", "nominal"}:
        errors.append(
            {"loc": ["query", "basis"], "msg": "basis is real or nominal", "type": "value_error"}
        )
    if pay not in {"net", "gross"}:
        errors.append(
            {"loc": ["query", "pay"], "msg": "pay is net or gross", "type": "value_error"}
        )
    if errors:
        raise Problem(422, "validation-error", "Invalid input", errors=errors)


async def active_version(session: AsyncSession) -> AggregateVersion | None:
    return (
        await session.scalars(
            select(AggregateVersion)
            .where(AggregateVersion.status == "active")
            .order_by(AggregateVersion.published_at.desc())
            .limit(1)
        )
    ).first()


def location_chain(location: str) -> list[str]:
    chain = [location]
    parent = location_parent(location)
    while parent:
        chain.append(parent)
        parent = location_parent(parent)
    return chain


async def _fetch(
    session: AsyncSession, version: str, query: CellQuery, location: str
) -> AggregateCell | None:
    stmt = select(AggregateCell).where(
        AggregateCell.data_version == version,
        AggregateCell.role_id == query.role.id,
        AggregateCell.location == location,
        AggregateCell.experience_band == query.experience,
        AggregateCell.basis == query.basis,
        AggregateCell.pay == query.pay,
        AggregateCell.series == query.series,
        AggregateCell.company_id.is_(None)
        if query.company_id is None
        else AggregateCell.company_id == query.company_id,
    )
    if query.company_id is None:
        stmt = stmt.where(
            AggregateCell.industry.is_(None)
            if query.industry is None
            else AggregateCell.industry == query.industry
        )
        stmt = stmt.where(
            AggregateCell.size_band.is_(None)
            if query.size_band is None
            else AggregateCell.size_band == query.size_band
        )
    return (await session.scalars(stmt.limit(1))).first()


async def find_cell(
    session: AsyncSession, query: CellQuery
) -> tuple[AggregateCell | None, str | None]:
    """The most specific publishable cell and the level it fell back from (``None``: no fallback)."""
    version = await active_version(session)
    if version is None:
        return None, None
    if query.company_id is not None:
        cell = await _fetch(session, version.version, query, query.location)
        if cell is not None:
            return cell, None
        # a company cell below its threshold falls back to industry x size x city (never to a number about the company)
        return None, "company"
    first = True
    for location in location_chain(query.location):
        cell = await _fetch(session, version.version, query, location)
        if cell is not None:
            return cell, None if first else query.location
        first = False
    return None, None


def role_block(role: RoleRef) -> dict[str, str]:
    return {"id": role.id, "slug": role.slug, "title_fa": role.title_fa, "title_en": role.title_en}


def money(amount: int | None, currency: str) -> dict[str, Any] | None:
    return None if amount is None else {"amount": amount, "currency": currency}


def render_cell(
    cell: AggregateCell,
    role: RoleRef,
    access: Access,
    *,
    fallback_from: str | None,
    views_remaining: int | None = None,
    base_url: str = "",
) -> dict[str, Any]:
    names = location_names(cell.location)
    body: dict[str, Any] = {
        "cell_key": cell.cell_key,
        "level": cell.level,
        "fallback_from": fallback_from,
        "series": cell.series,
        "role": role_block(role),
        "location": {"id": cell.location, "name_fa": names[0], "name_en": names[1]},
        "experience_band": cell.experience_band,
        "basis": cell.basis,
        "pay": cell.pay,
        "pay_period": "monthly",
        "currency": cell.currency,
        "n_bucket": cell.n_bucket,
        "confidence": cell.confidence,
        "cpi_base_month": cell.cpi_base_month,
        "data_version": cell.data_version,
        "published_at": cell.published_at.astimezone(UTC).isoformat().replace("+00:00", "Z"),
        "url": f"{base_url}/salaries/{role.slug}"
        + ("" if cell.location == "country:ir" else f"/{location_path(cell.location)}"),
    }
    if access.full:
        body["percentiles"] = {
            k: money(getattr(cell, k), cell.currency)
            for k in ("p25", "p50", "p75")
            if getattr(cell, k) is not None
        }
        body["companies_bucket"] = cell.companies_bucket
        body["access"] = {
            "level": "full",
            "unlock_until": _iso(access.unlock_until),
            "daily_views_remaining": views_remaining,
        }
    else:
        low, high = public_range(cell.p50)
        body["p50_range"] = {"min": low, "max": high, "currency": cell.currency}
        body["access"] = {"level": "public", "unlock_until": None}
    return body


def _iso(value: datetime | None) -> str | None:
    return None if value is None else value.astimezone(UTC).isoformat().replace("+00:00", "Z")


def position(cell: AggregateCell, amount_monthly: int, access: Access) -> dict[str, Any]:
    """Where an amount stands. Public: below/near/above the median band. Full: a percentile band
    (between the quartiles), never an exact percentile."""
    p50 = cell.p50
    if not access.full:
        low, high = public_range(p50)
        relation = (
            "below" if amount_monthly < low else "above" if amount_monthly >= high else "near"
        )
        return {"relation": relation, "granularity": "median_band"}
    edges = [
        (cell.p25, "below_p25", "پایین‌تر از صدک ۲۵"),
        (p50, "p25_p50", "بین صدک ۲۵ و ۵۰"),
        (cell.p75, "p50_p75", "بین صدک ۵۰ و ۷۵"),
    ]
    if cell.p25 is None or cell.p75 is None:
        relation = "below_median" if amount_monthly < p50 else "above_median"
        return {
            "relation": relation,
            "granularity": "median",
            "label_fa": "پایین‌تر از میانه" if relation == "below_median" else "بالاتر از میانه",
        }
    for edge, code, label in edges:
        if edge is not None and amount_monthly < edge:
            return {"relation": code, "granularity": "quartile_band", "label_fa": label}
    return {"relation": "above_p75", "granularity": "quartile_band", "label_fa": "بالاتر از صدک ۷۵"}
