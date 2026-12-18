"""Publishing aggregate cells: the one write the public statistics depend on.

``shafaf-analytics`` calls ``PUT /internal/v1/aggregates/{version}`` with cells that already passed
the anonymity policy. The API does not trust that blindly: it refuses a cell that breaks a floor of
the policy (a median under five contributors, quartiles under ten, an exact count, an unrounded
amount), so a bug in analytics cannot publish a number the policy forbids.
"""

import re
from datetime import UTC, datetime
from typing import Any

import structlog
from sqlalchemy import delete, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api import clock
from shafaf_api.errors import Problem
from shafaf_api.ids import new_id
from shafaf_api.models.platform import OpsApproval
from shafaf_api.models.stats import AggregateCell, AggregateVersion
from shafaf_api.services.common import audit, emit
from shafaf_common.anonymity import ROUND_STEP

log = structlog.get_logger()

N_BUCKETS_OK = {"5-9", "10-24", "25-49", "50-99", "100-249", "250+"}
QUARTILE_BUCKETS = N_BUCKETS_OK - {"5-9"}
COMPANY_BUCKETS_OK = {"0", "1-2", "3-4", "5-9", "10-24", "25-49", "50+"}
CELL_FIELDS = {
    "cell_key",
    "series",
    "basis",
    "pay",
    "currency",
    "level",
    "role_id",
    "location",
    "experience_band",
    "company_id",
    "industry",
    "size_band",
    "p25",
    "p50",
    "p75",
    "n_bucket",
    "companies_bucket",
    "confidence",
    "cpi_base_month",
    "trend",
    "histogram",
}
VERSION_RE = re.compile(r"^dv_[A-Za-z0-9]{8,40}$")


def validate_cell(cell: dict[str, Any]) -> None:
    extra = set(cell) - CELL_FIELDS
    if extra:
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {
                    "loc": ["body", "cells"],
                    "msg": f"unknown fields: {sorted(extra)}",
                    "type": "value_error",
                }
            ],
        )
    problems = []
    if cell.get("n_bucket") not in N_BUCKETS_OK:
        problems.append("n_bucket must be a published range of five or more")
    if (cell.get("p25") is not None or cell.get("p75") is not None) and cell.get(
        "n_bucket"
    ) not in QUARTILE_BUCKETS:
        problems.append("quartiles need at least ten contributors")
    if cell.get("companies_bucket") not in COMPANY_BUCKETS_OK | {None}:
        problems.append("companies_bucket must be a range")
    step = ROUND_STEP.get(cell.get("currency", "IRR"), ROUND_STEP["IRR"])
    for key in ("p25", "p50", "p75"):
        value = cell.get(key)
        if value is not None and (
            not isinstance(value, int) or value <= 0 or (value < step * 100 and value % step)
        ):
            problems.append(f"{key} is not a rounded amount")
    if cell.get("basis") not in {"nominal", "real"} or cell.get("series") not in {
        "reported",
        "advertised",
    }:
        problems.append("unknown basis or series")
    if any(set(p) - {"year", "season", "p50", "n_bucket"} for p in cell.get("trend") or []):
        problems.append("trend points carry year, season, p50 and n_bucket only")
    if problems:
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {
                    "loc": ["body", "cells", cell.get("cell_key", "?")],
                    "msg": "; ".join(problems),
                    "type": "value_error",
                }
            ],
        )


async def publish(
    session: AsyncSession,
    version: str,
    cells: list[dict[str, Any]],
    *,
    reason: str = "nightly",
    cpi_base_month: str | None = None,
) -> dict[str, Any]:
    if not VERSION_RE.match(version):
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {
                    "loc": ["path", "version"],
                    "msg": "version must look like dv_…",
                    "type": "value_error",
                }
            ],
        )
    if await session.get(AggregateVersion, version) is not None:
        raise Problem(409, "invalid-transition", "This data version already exists")
    for cell in cells:
        validate_cell(cell)
    now = clock.now()
    previous = (
        await session.scalars(
            select(AggregateVersion).where(AggregateVersion.status == "active").limit(1)
        )
    ).first()
    old = await _index(session, previous.version) if previous else {}
    await session.execute(
        update(AggregateVersion)
        .where(AggregateVersion.status == "active")
        .values(status="superseded")
    )
    session.add(
        AggregateVersion(
            version=version,
            status="active",
            cell_count=len(cells),
            cpi_base_month=cpi_base_month,
            published_at=now,
            reason=reason,
        )
    )
    await session.flush()
    new: dict[tuple[str, str, str, str], dict[str, Any]] = {}
    for cell in cells:
        session.add(
            AggregateCell(
                cell_key=cell["cell_key"],
                data_version=version,
                series=cell["series"],
                basis=cell["basis"],
                pay=cell.get("pay", "net"),
                currency=cell.get("currency", "IRR"),
                level=cell["level"],
                role_id=cell["role_id"],
                location=cell["location"],
                experience_band=cell.get("experience_band", "all"),
                company_id=cell.get("company_id"),
                industry=cell.get("industry"),
                size_band=cell.get("size_band"),
                dimensions={
                    k: cell.get(k)
                    for k in (
                        "role_id",
                        "location",
                        "experience_band",
                        "company_id",
                        "industry",
                        "size_band",
                    )
                },
                p25=cell.get("p25"),
                p50=cell["p50"],
                p75=cell.get("p75"),
                n_bucket=cell["n_bucket"],
                companies_bucket=cell.get("companies_bucket"),
                confidence=cell["confidence"],
                cpi_base_month=cell.get("cpi_base_month"),
                trend=cell.get("trend") or [],
                histogram=cell.get("histogram") or [],
                published_at=now,
                tenant_id="public",
            )
        )
        new[(cell["cell_key"], cell["series"], cell["basis"], cell.get("pay", "net"))] = cell
    changed = _changed_cells(old, new)
    for cell in changed:
        emit(
            session,
            type="shafaf.benchmark.updated",
            subject=cell["cell_key"],
            key=cell["cell_key"],
            data={
                "cell_key": cell["cell_key"],
                "role_id": cell["role_id"],
                "location": cell["location"],
                "experience_band": cell.get("experience_band", "all"),
                "basis": cell["basis"],
                "n_bucket": cell["n_bucket"],
                "data_version": version,
            },
        )
    await session.flush()
    return {"version": version, "cells": len(cells), "changed_cells": len(changed)}


async def _index(
    session: AsyncSession, version: str
) -> dict[tuple[str, str, str, str], dict[str, Any]]:
    rows = (
        await session.scalars(select(AggregateCell).where(AggregateCell.data_version == version))
    ).all()
    return {
        (r.cell_key, r.series, r.basis, r.pay): {
            "p50": r.p50,
            "n_bucket": r.n_bucket,
            "p25": r.p25,
            "p75": r.p75,
        }
        for r in rows
    }


def _changed_cells(old: dict[Any, Any], new: dict[Any, Any]) -> list[dict[str, Any]]:
    """Cells whose published figures differ from the previous version (one event per cell and basis)."""
    out: dict[tuple[str, str], dict[str, Any]] = {}
    for key, cell in new.items():
        before = old.get(key)
        if cell["series"] != "reported" or cell.get("pay", "net") != "net":
            continue
        now = (cell["p50"], cell["n_bucket"], cell.get("p25"), cell.get("p75"))
        if before is None or now != tuple(before[k] for k in ("p50", "n_bucket", "p25", "p75")):
            out[(cell["cell_key"], cell["basis"])] = cell
    return list(out.values())


async def purge_old(session: AsyncSession, keep_months: int = 24) -> int:
    """Old versions are kept 24 months (spec §5): they are anonymous, so nothing personal goes."""
    cutoff = datetime.fromtimestamp(clock.now().timestamp() - keep_months * 30 * 86400, UTC)
    versions = (
        await session.scalars(
            select(AggregateVersion.version).where(
                AggregateVersion.status != "active", AggregateVersion.published_at < cutoff
            )
        )
    ).all()
    if not versions:
        return 0
    await session.execute(delete(AggregateCell).where(AggregateCell.data_version.in_(versions)))
    await session.execute(delete(AggregateVersion).where(AggregateVersion.version.in_(versions)))
    return len(versions)


async def two_person(
    session: AsyncSession, *, action: str, subject: str, moderator: str, reason: str
) -> tuple[bool, OpsApproval]:
    """First call: record the proposal. A call from a different moderator confirms it (returns True)."""
    pending = (
        await session.scalars(
            select(OpsApproval)
            .where(
                OpsApproval.action == action,
                OpsApproval.subject == subject,
                OpsApproval.status == "pending",
            )
            .with_for_update()
        )
    ).first()
    if pending is None:
        pending = OpsApproval(
            id=new_id("opa"),
            action=action,
            subject=subject,
            requested_by=moderator,
            reason=reason[:500],
        )
        session.add(pending)
        await session.flush()
        return False, pending
    if pending.requested_by == moderator:
        raise Problem(
            403,
            "two-person-rule",
            "A second person must confirm",
            detail="The proposer cannot confirm their own proposal",
        )
    pending.approved_by, pending.status, pending.decided_at = moderator, "done", clock.now()
    audit(
        session,
        action=f"ops.{action}",
        actor=moderator,
        subject=subject,
        meta={"proposed_by": pending.requested_by, "reason": pending.reason},
    )
    return True, pending


async def rollback(
    session: AsyncSession, version: str, moderator: str, reason: str
) -> dict[str, Any]:
    """Return to the previous data version (two moderators)."""
    target = await session.get(AggregateVersion, version)
    if target is None or target.status != "active":
        raise Problem(409, "invalid-transition", "Only the active version can be rolled back")
    done, approval = await two_person(
        session, action="aggregates.rollback", subject=version, moderator=moderator, reason=reason
    )
    if not done:
        return {"status": "awaiting_second_moderator", "approval_id": approval.id}
    earlier = (
        await session.scalars(
            select(AggregateVersion)
            .where(
                AggregateVersion.status == "superseded",
                AggregateVersion.published_at < target.published_at,
            )
            .order_by(AggregateVersion.published_at.desc())
            .limit(1)
        )
    ).first()
    if earlier is None:
        raise Problem(409, "invalid-transition", "There is no earlier version to return to")
    old, new = await _index(session, earlier.version), await _index(session, target.version)
    target.status, earlier.status = "rolled_back", "active"
    restored = (
        await session.scalars(
            select(AggregateCell).where(AggregateCell.data_version == earlier.version)
        )
    ).all()
    keyed = {(c.cell_key, c.series, c.basis, c.pay): c for c in restored}
    for cell in _changed_cells(
        new,
        {
            k: {
                "cell_key": v.cell_key,
                "series": v.series,
                "basis": v.basis,
                "pay": v.pay,
                "role_id": v.role_id,
                "location": v.location,
                "experience_band": v.experience_band,
                "p50": v.p50,
                "n_bucket": v.n_bucket,
                "p25": v.p25,
                "p75": v.p75,
            }
            for k, v in keyed.items()
        },
    ):
        emit(
            session,
            type="shafaf.benchmark.updated",
            subject=cell["cell_key"],
            key=cell["cell_key"],
            data={
                "cell_key": cell["cell_key"],
                "role_id": cell["role_id"],
                "location": cell["location"],
                "experience_band": cell["experience_band"],
                "basis": cell["basis"],
                "n_bucket": cell["n_bucket"],
                "data_version": earlier.version,
            },
        )
    _ = old
    return {"status": "rolled_back", "active_version": earlier.version}
