"""``/internal/v1``: the endpoints of the shafaf services (mTLS in the cluster; a service token elsewhere).

- analytics: the accepted contributions of the batch (pseudonymous, no user id, no text) and the
  published cells it sends back;
- ingest: the details of a submission to validate, the verdict, advertised salaries, anti-fraud
  signals; and the moderation worker's queue.
"""

import hashlib
import hmac
from datetime import datetime, timedelta
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Query, Request
from pydantic import Field
from sqlalchemy import delete, select, update

from shafaf_api import clock
from shafaf_api.db import PUBLIC, system_session
from shafaf_api.deps import ContributorsDep, PlatformDep, SettingsDep
from shafaf_api.errors import Problem
from shafaf_api.models.content import InterviewExperience, Review
from shafaf_api.models.contributions import SalarySubmission
from shafaf_api.models.moderation import ModerationCase, ModerationJob, TakedownRequest
from shafaf_api.models.public import Company, RoleRef
from shafaf_api.models.stats import (
    AdvertisedSalary,
    AggregateCell,
    AggregateVersion,
    FxRate,
    PayrollRuleRow,
    PriceIndex,
)
from shafaf_api.schemas.common import Strict
from shafaf_api.security import Internal
from shafaf_api.services import aggregates, moderation, reference, takedown
from shafaf_api.services.common import advisory_lock, audit, emit
from shafaf_api.services.notify import deliver
from shafaf_common.crypto import derive_key

router = APIRouter(prefix="/internal/v1", tags=["internal"], include_in_schema=False)
EXPORT_PAGE = 5000


def export_id(settings: Any, pseudonym: str) -> str:
    """Analytics gets a second, export-only pseudonym: it can count distinct people but cannot be
    joined back to the API's own pseudonyms."""
    return hmac.new(
        derive_key(settings.contributor_bytes, "export"), pseudonym.encode(), hashlib.sha256
    ).hexdigest()[:24]


def sessions(request: Request) -> Any:
    return system_session(request.app.state.sessionmaker)


# --- analytics ---------------------------------------------------------------------------------------


@router.get("/exports/accepted")
async def exports_accepted(
    request: Request,
    _: Internal,
    settings: SettingsDep,
    since: datetime | None = None,
    cursor: str = "",
    limit: Annotated[int, Query(ge=1, le=EXPORT_PAGE)] = EXPORT_PAGE,
) -> dict[str, Any]:
    """Accepted submissions, pseudonymous and minimal: no user id, no pseudonym of the API, no free text.
    Rows changed since ``since`` include tombstones (``deleted``) for withdrawn ones."""
    async with sessions(request) as session:
        stmt = select(SalarySubmission).where(SalarySubmission.id > cursor)
        if since is not None:
            stmt = stmt.where(SalarySubmission.updated_at > since)
        else:
            stmt = stmt.where(SalarySubmission.status == "accepted")
        rows = (await session.scalars(stmt.order_by(SalarySubmission.id).limit(limit))).all()
        companies = {
            c.id: c
            for c in (
                await session.scalars(
                    select(Company).where(
                        Company.id.in_({r.company_id for r in rows if r.company_id} or {"-"})
                    )
                )
            ).all()
        }
        items: list[dict[str, Any]] = []
        for row in rows:
            if row.status != "accepted":
                items.append({"id": row.id, "deleted": True})
                continue
            company = companies.get(row.company_id or "")
            items.append(
                {
                    "id": row.id,
                    "contributor": export_id(settings, row.contributor_hash),
                    "role_id": row.role_id,
                    "company_id": row.company_id,
                    "industry": company.industry if company else None,
                    "size_band": company.size_band if company else None,
                    "location": row.location,
                    "experience_band": row.experience_band,
                    "period": row.period,
                    "currency": row.currency,
                    "base_net": row.base_net,
                    "base_gross": row.base_gross,
                    "verification": row.verification,
                    "employment_type": row.employment_type,
                }
            )
        return {
            "items": items,
            "next_cursor": rows[-1].id if len(rows) == limit else None,
            "exported_at": clock.now().isoformat(),
        }


@router.get("/exports/advertised")
async def exports_advertised(
    request: Request, _: Internal, limit: Annotated[int, Query(ge=1, le=EXPORT_PAGE)] = EXPORT_PAGE
) -> dict[str, Any]:
    async with sessions(request) as session:
        rows = (
            await session.scalars(
                select(AdvertisedSalary)
                .where(AdvertisedSalary.counted.is_(True), AdvertisedSalary.role_id.is_not(None))
                .limit(limit)
            )
        ).all()
        return {
            "items": [
                {
                    "job_ref": r.job_ref,
                    "role_id": r.role_id,
                    "location": r.location,
                    "min": r.min_amount,
                    "max": r.max_amount,
                    "currency": r.currency,
                    "pay_period": r.pay_period,
                    "net_or_gross": r.net_or_gross,
                    "posted_month": r.posted_month,
                    "company_ref": r.company_ref,
                    "confidence": float(r.extraction_confidence),
                }
                for r in rows
            ]
        }


@router.get("/exports/reference")
async def exports_reference(request: Request, _: Internal) -> dict[str, Any]:
    """The price index and exchange rates analytics adjusts with, and the roles it labels cells by."""
    async with sessions(request) as session:
        index = (
            await session.scalars(
                select(PriceIndex).where(PriceIndex.status == "approved").order_by(PriceIndex.month)
            )
        ).all()
        roles = (await session.scalars(select(RoleRef))).all()
        fx = (await session.scalars(select(FxRate).order_by(FxRate.day.desc()).limit(400))).all()
        return {
            "price_index": [{"month": r.month, "value": float(r.value)} for r in index],
            "fx": [
                {
                    "day": r.day.isoformat(),
                    "pair": r.pair,
                    "kind": r.kind,
                    "rate": float(r.rate),
                    "source": r.source,
                }
                for r in fx
            ],
            "roles": [{"id": r.id, "slug": r.slug, "family": r.family} for r in roles],
        }


@router.put("/fx-rates")
async def put_fx_rates(request: Request, body: dict[str, Any], _: Internal) -> dict[str, Any]:
    """Analytics fetches the daily rate from the licensed source and records it with its source and time."""
    async with sessions(request) as session:
        for item in body.get("rates", []):
            await reference.put_fx(
                session,
                day=datetime.fromisoformat(item["day"]).date()
                if "T" in item["day"]
                else __import__("datetime").date.fromisoformat(item["day"]),
                pair=item["pair"],
                kind=item["kind"],
                rate=float(item["rate"]),
                source=str(item["source"])[:120],
                retrieved_at=clock.now(),
            )
        return {"stored": len(body.get("rates", []))}


class AggregatesIn(Strict):
    cells: list[dict[str, Any]]
    reason: str = "nightly"
    cpi_base_month: str | None = None


@router.put("/aggregates/{version}")
async def put_aggregates(
    version: str, body: AggregatesIn, request: Request, _: Internal
) -> dict[str, Any]:
    async with sessions(request) as session:
        return await aggregates.publish(
            session, version, body.cells, reason=body.reason, cpi_base_month=body.cpi_base_month
        )


@router.post("/aggregates/held")
async def aggregates_held(request: Request, body: dict[str, Any], _: Internal) -> dict[str, Any]:
    """Analytics held a publication back (the quality gate): moderators are told, nothing is published."""
    async with sessions(request) as session:
        audit(
            session,
            action="aggregates.held",
            actor="analytics",
            subject=str(body.get("version", "?")),
            meta={"moved_share": body.get("moved_share"), "threshold": body.get("threshold")},
        )
        return {"recorded": True}


# --- ingest: salary validation ----------------------------------------------------------------------------


@router.get("/submissions/{submission_id}")
async def get_submission(
    submission_id: str, request: Request, _: Internal, settings: SettingsDep
) -> dict[str, Any]:
    """What validation needs: the figures, the cell they belong to, peers' values (no ids) and signals."""
    async with sessions(request) as session:
        row = await session.get(SalarySubmission, submission_id)
        if row is None:
            raise Problem(404, "not-found", "Not found")
        peers = (
            await session.scalars(
                select(SalarySubmission.base_net)
                .where(
                    SalarySubmission.role_id == row.role_id,
                    SalarySubmission.experience_band == row.experience_band,
                    SalarySubmission.currency == row.currency,
                    SalarySubmission.status == "accepted",
                    SalarySubmission.id != row.id,
                    SalarySubmission.base_net.is_not(None),
                )
                .limit(400)
            )
        ).all()
        same_net = await session.scalar(
            select(__import__("sqlalchemy").func.count())
            .select_from(SalarySubmission)
            .where(
                SalarySubmission.net_hash == row.net_hash,
                SalarySubmission.net_hash.is_not(None),
                SalarySubmission.created_at > clock.now() - timedelta(days=1),
            )
        )
        company = await session.get(Company, row.company_id) if row.company_id else None
        return {
            "id": row.id,
            "status": row.status,
            "role_id": row.role_id,
            "company_id": row.company_id,
            "company_size_band": company.size_band if company else None,
            "location": row.location,
            "experience_band": row.experience_band,
            "period": row.period,
            "currency": row.currency,
            "base_net": row.base_net,
            "base_gross": row.base_gross,
            "verification": row.verification,
            "entered_unit": row.entered_unit,
            "contributor": export_id(settings, row.contributor_hash),
            "peers": [int(p) for p in peers if p],
            "signals": {
                "same_network_last_day": int(same_net or 0),
                "device_hash": row.device_hash,
            },
            "created_at": row.created_at.isoformat(),
        }


class ValidationIn(Strict):
    status: Literal["accepted", "needs_review", "rejected"]
    reason: str | None = Field(default=None, max_length=40)
    rules_version: str = Field(max_length=20)
    rule_results: dict[str, Any] = Field(default_factory=dict)


@router.post("/submissions/{submission_id}/validation")
async def post_validation(
    submission_id: str,
    body: ValidationIn,
    request: Request,
    _: Internal,
    platform: PlatformDep,
    contributors: ContributorsDep,
    settings: SettingsDep,
) -> dict[str, Any]:
    async with sessions(request) as session:
        row = await session.get(SalarySubmission, submission_id, with_for_update=True)
        if row is None:
            raise Problem(404, "not-found", "Not found")
        if row.status == "withdrawn":
            return {"id": row.id, "status": row.status}
        previous = row.status
        row.status, row.status_reason, row.rules_version = (
            body.status,
            body.reason,
            body.rules_version,
        )
        if body.status == "rejected" and previous != "rejected":
            await contributors.release_by_hash(
                session, row.contributor_hash, "salary", row.id
            )  # the access it paid for goes
        session.info.setdefault("notify", []).append(
            {
                "pseudonym": row.contributor_hash,
                "kind": f"shafaf.salary.{body.status}",
                "reason": None,
                "target": row.id,
            }
        )
        await deliver(session, platform, contributors, settings)
        audit(
            session,
            action="salary.validated",
            actor="ingest",
            subject=row.id,
            meta={
                "status": body.status,
                "rules_version": body.rules_version,
                "reason": body.reason,
            },
        )
        return {"id": row.id, "status": row.status}


@router.get("/submissions-needing-review")
async def needs_review(
    request: Request, _: Internal, cell_role: str | None = None
) -> dict[str, Any]:
    """Ids of ``needs_review`` submissions (optionally of one role) for re-evaluation after a cell moved."""
    async with sessions(request) as session:
        stmt = select(SalarySubmission.id).where(SalarySubmission.status == "needs_review")
        if cell_role:
            stmt = stmt.where(SalarySubmission.role_id == cell_role)
        return {"ids": list((await session.scalars(stmt.limit(500))).all())}


class AdvertisedIn(Strict):
    job_ref: str = Field(max_length=100)
    version: int = 1
    role_id: str | None = None
    location: str | None = None
    company_ref: str | None = None
    min: int | None = Field(default=None, ge=0)
    max: int | None = Field(default=None, ge=0)
    currency: Literal["IRR", "USD"] = "IRR"
    pay_period: Literal["monthly", "annual", "hourly"] = "monthly"
    net_or_gross: Literal["net", "gross"] | None = None
    posted_month: str = Field(pattern=r"^1[34]\d{2}-(0[1-9]|1[0-2])$")
    extraction_confidence: float = Field(ge=0, le=1)
    dedupe_key: str = Field(max_length=64)


@router.put("/advertised-salaries/{job_ref}")
async def put_advertised(
    job_ref: str, body: AdvertisedIn, request: Request, _: Internal
) -> dict[str, Any]:
    """One row per job; the same company, role and range within 30 days counts once."""
    async with sessions(request) as session:
        await advisory_lock(session, "advertised-job", job_ref)
        existing = await session.get(AdvertisedSalary, job_ref)
        if existing is not None and body.version < existing.version:
            return {"job_ref": job_ref, "counted": existing.counted}
        keys = {body.dedupe_key}
        if existing is not None:
            keys.add(existing.dedupe_key)
        for key in sorted(keys):
            await advisory_lock(session, "advertised-range", key)
        values = dict(
            role_id=body.role_id,
            location=body.location,
            company_ref=body.company_ref,
            min_amount=body.min,
            max_amount=body.max,
            currency=body.currency,
            pay_period=body.pay_period,
            net_or_gross=body.net_or_gross,
            posted_month=body.posted_month,
            extraction_confidence=body.extraction_confidence,
            dedupe_key=body.dedupe_key,
            version=body.version,
        )
        if existing is None:
            duplicate = await session.scalar(
                select(AdvertisedSalary.job_ref)
                .where(
                    AdvertisedSalary.dedupe_key == body.dedupe_key,
                    AdvertisedSalary.counted.is_(True),
                    AdvertisedSalary.created_at > clock.now() - timedelta(days=30),
                )
                .limit(1)
            )
            existing = AdvertisedSalary(job_ref=job_ref, counted=duplicate is None, **values)
            session.add(existing)
        else:
            # Another job can have changed the representative while we waited for its group.
            await session.refresh(existing)
            for key, value in values.items():
                setattr(existing, key, value)
            if len(keys) > 1:
                # If the representative moves, its former duplicate can now stand on its own.
                # Reapply the posting-date rule to both groups, including older windows.
                await session.flush()
                for key in keys:
                    rows = await session.scalars(
                        select(AdvertisedSalary)
                        .where(AdvertisedSalary.dedupe_key == key)
                        .order_by(
                            AdvertisedSalary.created_at,
                            # Keep the incumbent ahead of a revised job with the same timestamp.
                            AdvertisedSalary.job_ref == job_ref,
                            AdvertisedSalary.counted.desc(),
                            AdvertisedSalary.job_ref,
                        )
                    )
                    next_start = None
                    for row in rows:
                        row.counted = next_start is None or row.created_at >= next_start
                        if row.counted:
                            next_start = row.created_at + timedelta(days=30)
        return {"job_ref": job_ref, "counted": existing.counted}


@router.post("/advertised-salaries/{job_ref}/closed")
async def advertised_closed(job_ref: str, request: Request, _: Internal) -> dict[str, Any]:
    async with sessions(request) as session:
        row = await session.get(AdvertisedSalary, job_ref)
        if row is not None and row.closed_at is None:
            row.closed_at = clock.now()
        return {"job_ref": job_ref, "known": row is not None}


@router.post("/signals/purge")
async def purge_signals(request: Request, _: Internal, older_than_days: int = 90) -> dict[str, int]:
    """Anti-fraud hashes are kept 90 days, then nulled (the daily clean-up of ``shafaf-ingest``)."""
    cutoff = clock.now() - timedelta(days=older_than_days)
    out = 0
    async with sessions(request) as session:
        for model in (SalarySubmission, Review, InterviewExperience):
            result: Any = await session.execute(
                update(model)
                .where(model.signals_at < cutoff)
                .values(net_hash=None, device_hash=None, signals_at=None)
            )
            out += result.rowcount or 0
    return {"purged": out}


# --- ingest: the moderation worker ---------------------------------------------------------------------------


class ClaimIn(Strict):
    limit: int = Field(default=10, ge=1, le=50)


@router.post("/moderation-jobs/claim")
async def claim_jobs(body: ClaimIn, request: Request, _: Internal) -> dict[str, Any]:
    async with sessions(request) as session:
        return {"items": await moderation.claim_jobs(session, body.limit)}


@router.post("/moderation-jobs/{job_id}/result")
async def job_result(
    job_id: str,
    body: dict[str, Any],
    request: Request,
    _: Internal,
    platform: PlatformDep,
    contributors: ContributorsDep,
    settings: SettingsDep,
) -> dict[str, Any]:
    async with sessions(request) as session:
        case = await moderation.record_result(session, contributors, job_id, body)
        await deliver(session, platform, contributors, settings)
        return {
            "job_id": job_id,
            "case_id": case.id if case else None,
            "case_status": case.status if case else None,
        }


@router.get("/moderation/recent")
async def recent_content(request: Request, _: Internal, hours: int = 72) -> dict[str, Any]:
    """The last days' reviews per company, for the hourly wave check (ratings, shingles source text, a network hash)."""
    since = clock.now() - timedelta(hours=hours)
    async with sessions(request) as session:
        rows = (
            await session.scalars(
                select(Review).where(
                    Review.tenant_id == PUBLIC,
                    Review.created_at >= since,
                    Review.status.in_(("pending_moderation", "scheduled", "published")),
                )
            )
        ).all()
        return {
            "items": [
                {
                    "id": r.id,
                    "company_id": r.company_id,
                    "overall": r.ratings.get("overall"),
                    "text": f"{r.pros}\n{r.cons}",
                    "net_hash": r.net_hash,
                    "status": r.status,
                    "age_hours": int((clock.now() - r.created_at).total_seconds() // 3600),
                }
                for r in rows
            ]
        }


class WaveIn(Strict):
    company_id: str
    review_ids: list[str] = Field(min_length=2, max_length=200)
    signals: dict[str, Any] = Field(default_factory=dict)


@router.post("/moderation/waves")
async def report_wave(body: WaveIn, request: Request, _: Internal) -> dict[str, Any]:
    """A coordinated wave: every review of it goes back to the human queue together."""
    ids = sorted(set(body.review_ids))
    if len(ids) < 2:
        raise Problem(422, "validation-error", "At least two different reviews are required")
    async with sessions(request) as session:
        # Scans overlap for up to 72 hours. Lock in a stable order so simultaneous
        # reports for the same group see the first transaction's decision.
        reviews = (
            await session.scalars(
                select(Review)
                .where(
                    Review.tenant_id == PUBLIC,
                    Review.company_id == body.company_id,
                    Review.id.in_(ids),
                )
                .order_by(Review.id)
                .with_for_update()
            )
        ).all()
        if len(reviews) != len(ids):
            raise Problem(404, "not-found", "Review group not found")
        versions = {review.id: review.version for review in reviews}
        previous = await session.scalars(
            select(ModerationCase)
            .where(
                ModerationCase.tenant_id == PUBLIC,
                ModerationCase.target_type == "review",
                ModerationCase.target_id.in_(ids),
                ModerationCase.queue == "wave",
                ModerationCase.signals.contains({"wave_review_ids": ids}),
            )
            .order_by(ModerationCase.created_at.desc(), ModerationCase.id.desc())
        )
        for prior in previous:
            if set(prior.signals["wave_review_ids"]) != set(ids):
                continue
            # Before the worker sent revision information only the IDs were available.
            old = prior.signals.get("wave_versions", dict.fromkeys(ids, 1))
            if (
                old == versions
                and prior.signals.get("wave_company_id", body.company_id) == body.company_id
            ):
                return {"case_id": prior.id, "held": 0}
        if any(
            review.status not in {"scheduled", "pending_moderation", "published"}
            for review in reviews
        ):
            raise Problem(409, "invalid-transition", "Review group is no longer available")
        job = ModerationJob(
            id=__import__("shafaf_api.ids", fromlist=["new_id"]).new_id("mjb"),
            target_type="review",
            target_id=ids[0],
            kind="wave",
            status="done",
            priority=1,
            tenant_id=PUBLIC,
        )
        session.add(job)
        case = moderation.new_case(
            job,
            {
                **body.signals,
                "categories": ["wave"],
                "wave_review_ids": ids,
                "wave_company_id": body.company_id,
                "wave_versions": versions,
                "ai_unavailable": False,
            },
            "high",
            queue="wave",
        )
        session.add(case)
        moved = 0
        for review in reviews:
            if review.status in {"scheduled", "pending_moderation"}:
                review.status = "pending_moderation"
                moved += 1
        audit(
            session,
            action="moderation.wave_detected",
            actor="moderation",
            subject=body.company_id,
            meta={"reviews": len(ids), "held": moved},
        )
        return {"case_id": case.id, "held": moved}


@router.post("/moderation/sla-tick")
async def sla_tick(request: Request, _: Internal) -> dict[str, int]:
    async with sessions(request) as session:
        return await takedown.sla_tick(session)


@router.get("/moderation/summary")
async def moderation_summary(request: Request, _: Internal) -> dict[str, Any]:
    """Counts for the quarterly transparency report: what was received, decided and removed, by reason."""
    from sqlalchemy import func

    async with sessions(request) as session:
        decided = (
            await session.execute(
                select(ModerationCase.decision, ModerationCase.reason_code, func.count())
                .where(ModerationCase.status == "decided")
                .group_by(ModerationCase.decision, ModerationCase.reason_code)
            )
        ).all()
        takedowns = (
            await session.execute(
                select(
                    TakedownRequest.requester_type, TakedownRequest.decision, func.count()
                ).group_by(TakedownRequest.requester_type, TakedownRequest.decision)
            )
        ).all()
        return {
            "decisions": [{"decision": d, "reason": r, "count": c} for d, r, c in decided],
            "takedowns": [
                {"requester_type": t, "decision": d, "count": c} for t, d, c in takedowns
            ],
        }


_ = (delete, AggregateVersion, AggregateCell, PayrollRuleRow, emit)
