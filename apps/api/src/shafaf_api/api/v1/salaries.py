"""Salary statistics: the public face. Reads published cells only; depth follows give-to-get."""

from typing import Annotated, Any

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import Field
from sqlalchemy import select

from shafaf_api import clock
from shafaf_api.deps import ContributorsDep, GuardDep, PublicDB, SettingsDep, StatsDB
from shafaf_api.domain import units
from shafaf_api.domain.seasons import jalali_today
from shafaf_api.errors import STANDARD_ERRORS, Problem, problem_responses
from shafaf_api.models.public import RoleRef
from shafaf_api.models.stats import AggregateCell
from shafaf_api.ratelimit import check, ip_hash
from shafaf_api.schemas.common import Basis, Pay, Strict
from shafaf_api.security import MaybePrincipal
from shafaf_api.services import reference, stats
from shafaf_api.services.contributors import Access
from shafaf_common.taxonomy import location_names

router = APIRouter(prefix="/salaries", tags=["salaries"])


async def read_limit(request: Request, response: Response, principal: MaybePrincipal) -> None:
    """60 reads a minute per IP without a token (burst 20), 120 a minute per user with one."""
    if principal is None:
        await check(request, response, "public_burst", ip_hash(request))
        await check(request, response, "public_read", ip_hash(request))
    else:
        await check(request, response, "full_read", principal.sub)


Limited = Annotated[None, Depends(read_limit)]


async def _role(session: PublicDB, value: str) -> RoleRef:
    role = await reference.resolve_role(session, value)
    if role is None:
        found = await reference.find_roles(session, value, 5)
        raise Problem(
            404,
            "role-not-found",
            "Role not found",
            candidates=[reference.view(r).as_dict() for r in found],
        )
    return role


async def _access(session: PublicDB, contributors: ContributorsDep, principal: Any) -> Access:
    return await contributors.access(session, principal.sub if principal is not None else None)


def _need_full(access: Access) -> None:
    if not access.full:
        raise Problem(
            403, "contribution-required", "The full data opens after one valid contribution"
        )


async def _charge(
    request: Request,
    guard: GuardDep,
    contributors: ContributorsDep,
    principal: Any,
    cell_key: str,
    cells: int = 1,
) -> int:
    return await guard.charge(
        request, contributors.hash(principal.sub, "access"), cell_key, cells=cells
    )


@router.get("", responses=problem_responses(*STANDARD_ERRORS), summary="Statistics of one cell")
async def get_salaries(
    request: Request,
    public: PublicDB,
    session: StatsDB,
    contributors: ContributorsDep,
    guard: GuardDep,
    principal: MaybePrincipal,
    settings: SettingsDep,
    _: Limited,
    role: str,
    location: str = "country:ir",
    experience: str = "all",
    industry: str | None = None,
    company: str | None = None,
    basis: Basis = "real",
    pay: Pay = "net",
    size_band: str | None = None,
) -> dict[str, Any]:
    """Without a contribution: a rounded median band. With full access: the percentiles. A cell below
    the threshold never answers with a number: the answer walks to the next coarser level."""
    stats.validate_query(location, experience, basis, pay)
    access = await _access(public, contributors, principal)
    if (industry or company or size_band) and not access.full:
        raise Problem(
            403, "contribution-required", "Fine filters open after one valid contribution"
        )
    role_row = await _role(public, role)
    company_id: str | None = None
    if company:
        from shafaf_api.models.public import Company

        found = (
            await public.scalars(
                select(Company).where((Company.id == company) | (Company.slug == company))
            )
        ).first()
        company_id = found.id if found else None
    query = stats.CellQuery(
        role_row, location, experience, basis, pay, "reported", company_id, industry, size_band
    )
    cell, fallback_from = await stats.find_cell(session, query)
    if cell is None:
        advertised, _from = await stats.find_cell(
            session, stats.CellQuery(role_row, location, experience, "nominal", "net", "advertised")
        )
        return {
            "status": "insufficient_data",
            "role": stats.role_block(role_row),
            "location": {"id": location, "name_fa": location_names(location)[0]},
            "experience_band": experience,
            "invite": "contribute",
            "advertised": stats.render_cell(
                advertised,
                role_row,
                Access("public", None),
                fallback_from=None,
                base_url=str(settings.public_url).rstrip("/"),
            )
            if advertised
            else None,
            "access": {"level": "full" if access.full else "public"},
        }
    remaining = None
    if access.full and principal is not None:
        remaining = await _charge(request, guard, contributors, principal, cell.cell_key)
    return {
        "status": "ok",
        **stats.render_cell(
            cell,
            role_row,
            access,
            fallback_from=fallback_from,
            views_remaining=remaining,
            base_url=str(settings.public_url).rstrip("/"),
        ),
    }


@router.get("/trends", responses=problem_responses(*STANDARD_ERRORS))
async def trends(
    request: Request,
    public: PublicDB,
    session: StatsDB,
    contributors: ContributorsDep,
    guard: GuardDep,
    principal: MaybePrincipal,
    _: Limited,
    role: str,
    location: str = "country:ir",
    experience: str = "all",
    pay: Pay = "net",
) -> dict[str, Any]:
    """Eight seasons, nominal and real; a season with too little data stays empty (no interpolation)."""
    stats.validate_query(location, experience, "real", pay)
    access = await _access(public, contributors, principal)
    _need_full(access)
    role_row = await _role(public, role)
    out: dict[str, Any] = {"role": stats.role_block(role_row), "series": {}}
    for basis in ("nominal", "real"):
        cell, fallback = await stats.find_cell(
            session, stats.CellQuery(role_row, location, experience, basis, pay)
        )
        if cell is None:
            raise Problem(422, "cell-below-threshold", "No publishable data for this cell")
        out["series"][basis] = cell.trend
        out["location"], out["level"], out["fallback_from"] = cell.location, cell.level, fallback
        out["cell_key"], out["cpi_base_month"] = cell.cell_key, cell.cpi_base_month
    out["annual_raise_months"] = [1]  # Farvardin: the yearly jump is marked, not smoothed
    out["views_remaining"] = await _charge(request, guard, contributors, principal, out["cell_key"])
    return out


@router.get("/distribution", responses=problem_responses(*STANDARD_ERRORS))
async def distribution(
    request: Request,
    public: PublicDB,
    session: StatsDB,
    contributors: ContributorsDep,
    guard: GuardDep,
    principal: MaybePrincipal,
    _: Limited,
    role: str,
    location: str = "country:ir",
    experience: str = "all",
    basis: Basis = "real",
    pay: Pay = "net",
) -> dict[str, Any]:
    stats.validate_query(location, experience, basis, pay)
    access = await _access(public, contributors, principal)
    _need_full(access)
    role_row = await _role(public, role)
    cell, fallback = await stats.find_cell(
        session, stats.CellQuery(role_row, location, experience, basis, pay)
    )
    if cell is None or not cell.histogram:
        raise Problem(422, "cell-below-threshold", "No publishable distribution for this cell")
    remaining = await _charge(request, guard, contributors, principal, cell.cell_key)
    return {
        "cell_key": cell.cell_key,
        "location": cell.location,
        "fallback_from": fallback,
        "currency": cell.currency,
        "bins": cell.histogram,
        "n_bucket": cell.n_bucket,
        "views_remaining": remaining,
    }


class CompareCell(Strict):
    role: str
    location: str = "country:ir"
    experience: str = "all"


class CompareIn(Strict):
    cells: list[CompareCell] = Field(min_length=2, max_length=3)
    basis: Basis = "real"
    pay: Pay = "net"


@router.post("/compare", responses=problem_responses(*STANDARD_ERRORS))
async def compare(
    request: Request,
    body: CompareIn,
    public: PublicDB,
    session: StatsDB,
    contributors: ContributorsDep,
    guard: GuardDep,
    principal: MaybePrincipal,
    settings: SettingsDep,
    _: Limited,
) -> dict[str, Any]:
    """Up to three cells side by side, under the same thresholds."""
    access = await _access(public, contributors, principal)
    _need_full(access)
    results: list[dict[str, Any]] = []
    keys: list[str] = []
    for index, spec in enumerate(body.cells):
        stats.validate_query(spec.location, spec.experience, body.basis, body.pay)
        role_row = await _role(public, spec.role)
        cell, fallback = await stats.find_cell(
            session, stats.CellQuery(role_row, spec.location, spec.experience, body.basis, body.pay)
        )
        if cell is None:
            raise Problem(
                422,
                "cell-below-threshold",
                "A cell of the comparison has no publishable data",
                cell=spec.model_dump(),
                cell_index=index,
            )
        if results and (
            results[0]["data_version"] != cell.data_version
            or results[0]["currency"] != cell.currency
            or (body.basis == "real" and results[0]["cpi_base_month"] != cell.cpi_base_month)
        ):
            raise Problem(
                409, "comparison-basis-mismatch", "Choose salaries published on the same basis"
            )
        keys.append(cell.cell_key)
        results.append(
            stats.render_cell(
                cell,
                role_row,
                access,
                fallback_from=fallback,
                base_url=str(settings.public_url).rstrip("/"),
            )
        )
        # Only disclose a season already available through the published trend.
        season = max(
            (
                (row["year"], row["season"])
                for row in cell.trend or []
                if isinstance(row.get("year"), int)
                and isinstance(row.get("season"), int)
                and 1 <= row["season"] <= 4
                and row.get("p50") is not None
            ),
            default=None,
        )
        results[-1]["latest_season"] = {"year": season[0], "season": season[1]} if season else None
    remaining = (
        await guard.charge(
            request, contributors.hash(principal.sub, "access"), "|".join(keys), cells=len(keys)
        )
        if principal
        else None
    )
    return {"items": results, "views_remaining": remaining}


@router.get("/position", responses=problem_responses(*STANDARD_ERRORS))
async def position(
    public: PublicDB,
    session: StatsDB,
    contributors: ContributorsDep,
    principal: MaybePrincipal,
    _: Limited,
    role: str,
    amount: Annotated[int, Query(ge=1, le=10**13)],
    location: str = "country:ir",
    experience: str = "all",
    period: Annotated[str, Query(pattern="^(monthly|annual|hourly)$")] = "monthly",
    pay: Pay = "net",
) -> dict[str, Any]:
    """Where an amount stands: below/near/above the median band for everyone, a quartile band with full access."""
    stats.validate_query(location, experience, "real", pay)
    access = await _access(public, contributors, principal)
    role_row = await _role(public, role)
    cell, fallback = await stats.find_cell(
        session, stats.CellQuery(role_row, location, experience, "real", pay)
    )
    if cell is None:
        raise Problem(422, "cell-below-threshold", "No publishable data for this cell")
    return {
        "cell_key": cell.cell_key,
        "fallback_from": fallback,
        "level": cell.level,
        "cpi_base_month": cell.cpi_base_month,
        **stats.position(cell, units.monthly(amount, period), access),
    }


@router.get("/advertised", responses=problem_responses(*STANDARD_ERRORS))
async def advertised(
    public: PublicDB,
    session: StatsDB,
    contributors: ContributorsDep,
    principal: MaybePrincipal,
    settings: SettingsDep,
    _: Limited,
    role: str,
    location: str = "country:ir",
    experience: str = "all",
) -> dict[str, Any]:
    """A separate series from job ads: never mixed with reported pay, always labelled."""
    stats.validate_query(location, experience, "nominal", "net")
    role_row = await _role(public, role)
    cell, fallback = await stats.find_cell(
        session, stats.CellQuery(role_row, location, experience, "nominal", "net", "advertised")
    )
    if cell is None:
        return {"status": "insufficient_data", "series": "advertised"}
    access = Access("public", None)
    return {
        "status": "ok",
        "label_fa": "حقوق آگهی‌شده (از آگهی‌های رسانا؛ جدا از حقوق گزارش‌شده)",
        **stats.render_cell(
            cell,
            role_row,
            access,
            fallback_from=fallback,
            base_url=str(settings.public_url).rstrip("/"),
        ),
    }


@router.get("/remote", responses=problem_responses(*STANDARD_ERRORS))
async def remote(
    public: PublicDB,
    session: StatsDB,
    contributors: ContributorsDep,
    principal: MaybePrincipal,
    settings: SettingsDep,
    _: Limited,
    role: str,
    currency: str = "USD",
) -> dict[str, Any]:
    """Dollar pay of remote work for a foreign employer: its own series, with the toman equivalent at a dated rate."""
    access = await _access(public, contributors, principal)
    role_row = await _role(public, role)
    cell, _fb = await stats.find_cell(
        session, stats.CellQuery(role_row, "remote_international", "all", "nominal", "net")
    )
    if cell is None or cell.currency != currency:
        return {"status": "insufficient_data", "currency": currency}
    body = stats.render_cell(
        cell, role_row, access, fallback_from=None, base_url=str(settings.public_url).rstrip("/")
    )
    try:
        rate = await reference.fx_lookup(
            public, f"{currency}/IRR", jalali_today(clock.now()), "market"
        )
        body["toman_equivalent"] = {
            "rate": float(rate.rate),
            "rate_date": rate.day.isoformat(),
            "source": rate.source,
            "kind": rate.kind,
            "p50_toman": round(cell.p50 / 100 * float(rate.rate) / 10),
        }
    except Problem:
        body["toman_equivalent"] = None
    return {"status": "ok", **body}


@router.get("/coverage", responses=problem_responses(*STANDARD_ERRORS))
async def coverage(public: PublicDB, session: StatsDB, _: Limited, role: str) -> dict[str, Any]:
    """Where data exists (so no empty page is ever linked)."""
    role_row = await _role(public, role)
    version = await stats.active_version(session)
    items: list[dict[str, Any]] = []
    if version is not None:
        rows = (
            await session.execute(
                select(
                    AggregateCell.location, AggregateCell.level, AggregateCell.experience_band
                ).where(
                    AggregateCell.data_version == version.version,
                    AggregateCell.role_id == role_row.id,
                    AggregateCell.series == "reported",
                    AggregateCell.basis == "real",
                    AggregateCell.pay == "net",
                    AggregateCell.company_id.is_(None),
                    AggregateCell.industry.is_(None),
                    AggregateCell.size_band.is_(None),
                )
            )
        ).all()
        items = [
            {
                "location": loc,
                "level": level,
                "experience_band": band,
                "name_fa": location_names(loc)[0],
            }
            for loc, level, band in rows
        ]
    return {"role": stats.role_block(role_row), "items": items}
