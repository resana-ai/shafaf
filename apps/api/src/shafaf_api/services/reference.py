"""Reference data: the role directory, payroll rulesets, the price index and exchange rates.

The calculators run on the local snapshots in these tables, so they answer while Core is down
(SLO: independent of Core availability). The seed rulesets are illustrative; the daily
``reference_sync`` job overlays Core's labour-law pack when Core publishes one.
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta
from fractions import Fraction
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api import clock
from shafaf_api.errors import Problem
from shafaf_api.ids import new_id
from shafaf_api.models.public import RoleRef
from shafaf_api.models.stats import FxRate, PayrollRuleRow, PriceIndex
from shafaf_common.payroll import (
    SEED_RULESETS,
    RuleSet,
    RulesetUnavailableError,
    pick_ruleset,
    ruleset_from_pack,
)
from shafaf_common.taxonomy import ROLES, TAXONOMY_VERSION, Role, best_role, role_keys, search_roles


@dataclass(frozen=True, slots=True)
class RoleView:
    id: str
    slug: str
    title_fa: str
    title_en: str
    family: str

    def as_dict(self) -> dict[str, str]:
        return {
            "id": self.id,
            "slug": self.slug,
            "title_fa": self.title_fa,
            "title_en": self.title_en,
            "family": self.family,
        }


def view(row: RoleRef) -> RoleView:
    return RoleView(row.id, row.slug, row.title_fa, row.title_en, row.family)


async def seed_roles(session: AsyncSession) -> int:
    """Load the seed taxonomy into ``role_refs`` (idempotent; Core's taxonomy replaces it later)."""
    existing = set((await session.scalars(select(RoleRef.slug))).all())
    added = 0
    for role in ROLES:
        if role.slug in existing:
            continue
        session.add(
            RoleRef(
                id=new_id("role"),
                slug=role.slug,
                title_fa=role.title_fa,
                title_en=role.title_en,
                family=role.family,
                isco_code=role.isco,
                aliases=list(role.aliases),
                search_keys=sorted(role_keys(role)),
                taxonomy_version=TAXONOMY_VERSION,
            )
        )
        added += 1
    await session.flush()
    return added


async def all_roles(session: AsyncSession) -> list[RoleRef]:
    return list((await session.scalars(select(RoleRef).order_by(RoleRef.slug))).all())


async def find_roles(session: AsyncSession, query: str, limit: int = 8) -> list[RoleRef]:
    rows = await all_roles(session)
    by_slug = {row.slug: row for row in rows}
    roles = [
        Role(r.slug, r.title_fa, r.title_en, r.family, r.isco_code or "", tuple(r.aliases))
        for r in rows
    ]
    return [by_slug[role.slug] for role in search_roles(query, limit, roles)]


async def resolve_role(session: AsyncSession, value: str) -> RoleRef | None:
    """A role by id, slug or free text; free text must clearly mean one role (else the caller asks the person)."""
    row = (
        await session.scalars(
            select(RoleRef).where((RoleRef.id == value) | (RoleRef.slug == value))
        )
    ).first()
    if row is not None:
        return row
    rows = await all_roles(session)
    roles = [
        Role(r.slug, r.title_fa, r.title_en, r.family, r.isco_code or "", tuple(r.aliases))
        for r in rows
    ]
    best = best_role(value, roles)
    return next((r for r in rows if best is not None and r.slug == best.slug), None)


# --- payroll -----------------------------------------------------------------------------------------


def _seed_pack(rules: RuleSet) -> dict[str, Any]:
    return {
        "year": rules.year,
        "version": rules.version,
        "effective_from": rules.effective_from.isoformat(),
        "source_ref": rules.source_ref,
        "revision": 1,
        "values": {
            "min_monthly_wage": rules.min_monthly_wage,
            "housing_allowance": rules.housing_allowance,
            "grocery_allowance": rules.grocery_allowance,
            "child_allowance_per_child": rules.child_allowance_per_child,
            "insurance_employee_rate": float(rules.insurance_employee_rate * 100),
            "insurance_employer_rate": float(rules.insurance_employer_rate * 100),
            "tax_brackets": [
                {"upper": b.upper, "rate_percent": b.rate_percent} for b in rules.tax_brackets
            ],
        },
    }


async def seed_rulesets(session: AsyncSession) -> int:
    existing = set((await session.scalars(select(PayrollRuleRow.id))).all())
    added = 0
    for rules in SEED_RULESETS:
        row_id = f"seed-{rules.version}"
        if row_id in existing:
            continue
        session.add(
            PayrollRuleRow(
                id=row_id,
                year=rules.year,
                version=rules.version,
                pack_version=None,
                effective_from=rules.effective_from,
                body=_seed_pack(rules),
                source_ref=rules.source_ref,
                reviewed=False,
                is_seed=True,
                synced_at=clock.now(),
            )
        )
        added += 1
    await session.flush()
    return added


async def sync_pack(session: AsyncSession, pack: dict[str, Any]) -> bool:
    """Store a pack from Core as a new snapshot (a new ``version`` invalidates cached calculations)."""
    row_id = f"pack-{pack['version']}"
    if await session.get(PayrollRuleRow, row_id) is not None:
        return False
    rules = ruleset_from_pack(pack)
    session.add(
        PayrollRuleRow(
            id=row_id,
            year=rules.year,
            version=rules.version,
            pack_version=rules.pack_version,
            effective_from=rules.effective_from,
            body=pack,
            source_ref=rules.source_ref,
            reviewed=rules.reviewed,
            is_seed=False,
            synced_at=clock.now(),
        )
    )
    await session.flush()
    return True


async def load_rulesets(session: AsyncSession) -> list[RuleSet]:
    rows = list((await session.scalars(select(PayrollRuleRow))).all())
    real = {(r.year, r.effective_from) for r in rows if not r.is_seed}
    return [
        ruleset_from_pack(r.body)
        for r in rows
        if not (r.is_seed and (r.year, r.effective_from) in real)
    ]


async def ruleset_for(session: AsyncSession, year: int, month: int) -> RuleSet:
    try:
        return pick_ruleset(await load_rulesets(session), year, month)
    except RulesetUnavailableError as exc:
        raise Problem(
            404, "ruleset-unavailable", "No payroll ruleset for this year", year=year
        ) from exc


# --- price index -------------------------------------------------------------------------------------


async def price_series(
    session: AsyncSession, start: str | None = None, end: str | None = None
) -> list[PriceIndex]:
    stmt = select(PriceIndex).where(PriceIndex.status == "approved").order_by(PriceIndex.month)
    if start:
        stmt = stmt.where(PriceIndex.month >= start)
    if end:
        stmt = stmt.where(PriceIndex.month <= end)
    return list((await session.scalars(stmt)).all())


async def latest_index_month(session: AsyncSession) -> str | None:
    return (
        await session.scalars(
            select(PriceIndex.month)
            .where(PriceIndex.status == "approved")
            .order_by(PriceIndex.month.desc())
            .limit(1)
        )
    ).first()


async def real_value(
    session: AsyncSession, amount: int, from_month: str, to_month: str
) -> dict[str, Any]:
    """The same purchasing power in another month: ``amount × index(to) / index(from)``.

    When the target month has no published index the latest month with one is used and the answer
    says so (``to_month_used``, ``fallback``).
    """
    series = {row.month: Fraction(str(row.value)) for row in await price_series(session)}
    if from_month not in series:
        raise Problem(
            404, "index-unavailable", "No price index for the starting month", month=from_month
        )
    used, fallback = to_month, False
    if to_month not in series:
        later = [m for m in series if m <= to_month]
        if not later:
            raise Problem(
                404, "index-unavailable", "No price index for the target month", month=to_month
            )
        used, fallback = max(later), True
    value = Fraction(amount) * series[used] / series[from_month]
    return {
        "amount": int(value + Fraction(1, 2)),
        "from_month": from_month,
        "to_month": to_month,
        "to_month_used": used,
        "fallback": fallback,
        "index_from": float(series[from_month]),
        "index_to": float(series[used]),
    }


def future_value(
    amount: int, annual_inflation_percent: float, months: int, language: str = "fa"
) -> dict[str, Any]:
    """What an amount buys after ``months`` at an inflation the *user* chose (Shafaf forecasts nothing)."""
    factor = (1 + annual_inflation_percent / 100) ** (months / 12)
    return {
        "amount": amount,
        "months": months,
        "annual_inflation_percent": annual_inflation_percent,
        "real_value": round(amount / factor),
        "purchasing_power_loss_percent": round((1 - 1 / factor) * 100, 1),
        "note": "You chose the inflation rate; Shafaf does not forecast inflation."
        if language == "en"
        else "نرخ تورم را خود شما انتخاب کرده‌اید؛ شفاف تورم را پیش‌بینی نمی‌کند.",
    }


async def enter_index(
    session: AsyncSession, *, month: str, value: float, source: str, by: str
) -> PriceIndex:
    row = await session.get(PriceIndex, month, with_for_update=True)
    if row is not None and row.status == "approved":
        row.version += 1  # a correction: re-enter, needs a second approval again
        row.status, row.approved_by = "pending", None
        row.value, row.source, row.entered_by = value, source, by
    elif row is None:
        row = PriceIndex(month=month, value=value, source=source, entered_by=by, status="pending")
        session.add(row)
    else:
        row.value, row.source, row.entered_by = value, source, by
    await session.flush()
    return row


async def approve_index(session: AsyncSession, month: str, by: str) -> PriceIndex:
    row = await session.get(PriceIndex, month, with_for_update=True)
    if row is None:
        raise Problem(404, "not-found", "No such index entry")
    if row.entered_by == by:
        raise Problem(
            403,
            "two-person-rule",
            "A second person must approve",
            detail="The entering moderator cannot approve",
        )
    row.status, row.approved_by = "approved", by
    await session.flush()
    return row


# --- exchange rates ----------------------------------------------------------------------------------


async def fx_lookup(session: AsyncSession, pair: str, day: date, kind: str = "market") -> FxRate:
    """The latest rate on or before ``day`` (at most 7 days stale), with its source and date."""
    stmt = (
        select(FxRate)
        .where(
            FxRate.pair == pair,
            FxRate.kind == kind,
            FxRate.day <= day,
            FxRate.day >= day - timedelta(days=7),
        )
        .order_by(FxRate.day.desc())
        .limit(1)
    )
    row = (await session.scalars(stmt)).first()
    if row is None:
        raise Problem(
            404,
            "rate-unavailable",
            "No exchange rate for this date",
            pair=pair,
            kind=kind,
            date=day.isoformat(),
        )
    return row


async def put_fx(
    session: AsyncSession,
    *,
    day: date,
    pair: str,
    kind: str,
    rate: float,
    source: str,
    retrieved_at: datetime,
) -> None:
    row = await session.get(FxRate, (day, pair, kind))
    if row is None:
        session.add(
            FxRate(
                day=day, pair=pair, kind=kind, rate=rate, source=source, retrieved_at=retrieved_at
            )
        )
    else:
        row.rate, row.source, row.retrieved_at = rate, source, retrieved_at
