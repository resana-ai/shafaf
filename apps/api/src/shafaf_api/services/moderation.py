"""Content moderation: jobs for the moderation module, cases and decisions, reports, appeals and
legal takedowns.

Every decision carries a policy version, a reason code and the moderator; a moderator never sees
the author (nothing in a case points at one). Decisions that remove published content need two
people; an appeal is judged by someone other than the person who decided; a takedown is decided by
a second moderator. Each decision is queued for Core's tamper-evident audit log.
"""

from datetime import timedelta
from typing import Any, Literal

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api import clock
from shafaf_api.errors import Problem
from shafaf_api.ids import new_id
from shafaf_api.models.content import EmployerResponse, InterviewExperience, Review
from shafaf_api.models.moderation import (
    Appeal,
    ContentReport,
    ModerationCase,
    ModerationJob,
    TakedownRequest,
)
from shafaf_api.problems import invalid_transition
from shafaf_api.services import content as content_service
from shafaf_api.services.common import audit, content_text
from shafaf_api.services.contributors import Contributors
from shafaf_common import pii

POLICY_VERSION = content_service.POLICY_VERSION
DECISIONS = {"publish", "publish_masked", "needs_changes", "reject", "remove", "restore", "keep"}
REASON_CODES = {
    "ok",
    "personal_data",
    "defamation",
    "insult",
    "hate",
    "criminal_allegation",
    "spam",
    "duplicate",
    "conflict_of_interest",
    "fake",
    "off_topic",
    "identifying_detail",
    "legal_order",
    "author_request",
    "other",
}
RISK_RANK = {"low": 1, "medium": 2, "high": 3}
APPEAL_DAYS = 30
JOB_LEASE = timedelta(minutes=10)
TAKEDOWN_ACK = timedelta(hours=24)
AUTHOR_WINDOW = timedelta(days=7)
BUSINESS_DAYS = 5
CLEAR_CASES = {
    "personal_data",
    "criminal_allegation",
    "court_order",
}  # interim hiding is allowed for these only


def model_for(target_type: str) -> Any:
    return {"review": Review, "interview": InterviewExperience, "response": EmployerResponse}[
        target_type
    ]


def business_days_after(start: Any, days: int) -> Any:
    """Add business days (Saturday to Wednesday count; Thursday and Friday do not)."""
    current, left = start, days
    while left > 0:
        current += timedelta(days=1)
        if current.weekday() not in (3, 4):  # Thursday=3, Friday=4
            left -= 1
    return current


# --- the queue the moderation worker drains -----------------------------------------------------------


def enqueue(
    session: AsyncSession, target_type: str, target_id: str, kind: str, priority: int = 5
) -> ModerationJob:
    job = ModerationJob(
        id=new_id("mjb"),
        target_type=target_type,
        target_id=target_id,
        kind=kind,
        status="queued",
        priority=priority,
        tenant_id="public",
    )
    session.add(job)
    return job


async def claim_jobs(session: AsyncSession, limit: int) -> list[dict[str, Any]]:
    """Lease queued jobs with ``FOR UPDATE SKIP LOCKED``; a job whose lease ran out is offered again."""
    now = clock.now()
    rows = (
        await session.scalars(
            select(ModerationJob)
            .where(
                (ModerationJob.status == "queued")
                | ((ModerationJob.status == "locked") & (ModerationJob.locked_until < now))
            )
            .order_by(ModerationJob.priority, ModerationJob.created_at)
            .limit(limit)
            .with_for_update(skip_locked=True)
        )
    ).all()
    out: list[dict[str, Any]] = []
    for job in rows:
        job.status, job.locked_until, job.attempt = "locked", now + JOB_LEASE, job.attempt + 1
        out.append(await job_payload(session, job))
    return out


async def job_payload(session: AsyncSession, job: ModerationJob) -> dict[str, Any]:
    """What the worker needs to judge the text: the text, the kind and the company size; no author."""
    target = await session.get(model_for(job.target_type), job.target_id)
    base: dict[str, Any] = {
        "job_id": job.id,
        "target_type": job.target_type,
        "target_id": job.target_id,
        "kind": job.kind,
    }
    if target is None:
        return {**base, "missing": True}
    company_id = target.company_id
    from shafaf_api.models.public import Company

    company = await session.get(Company, company_id)
    base.update(company_id=company_id, company_size=company.size_band if company else None)
    if job.target_type == "review":
        base.update(
            texts={"pros": target.pros, "cons": target.cons, "advice": target.advice or ""},
            ratings=target.ratings,
        )
    elif job.target_type == "interview":
        base.update(
            texts={
                "questions": "\n".join(target.questions or []),
                "description": target.description or "",
            }
        )
    else:
        review: Any = await session.get(Review, target.target_id) or await session.get(
            InterviewExperience, target.target_id
        )
        base.update(
            texts={"body": target.body},
            context_text=(review.pros + "\n" + review.cons)
            if isinstance(review, Review) and review
            else "",
        )
    if job.kind == "edit":
        revision_text = await pending_revision_text(session, job.target_id)
        if revision_text:
            base["texts"] = revision_text
    return base


async def pending_revision_text(session: AsyncSession, target_id: str) -> dict[str, str] | None:
    from shafaf_api.models.content import ReviewRevision

    revision = (
        await session.scalars(
            select(ReviewRevision)
            .where(
                ReviewRevision.target_id == target_id, ReviewRevision.status == "pending_moderation"
            )
            .order_by(ReviewRevision.created_at.desc())
            .limit(1)
        )
    ).first()
    if revision is None:
        return None
    return {k: str(v) for k, v in revision.body.items() if k in {"pros", "cons", "advice"}}


async def record_result(
    session: AsyncSession, contributors: Contributors, job_id: str, result: dict[str, Any]
) -> ModerationCase | None:
    """The worker's verdict on a job (rules and, when it answered, the model).

    ``decision``: ``auto_publish`` (low risk, a model agreed), ``auto_reject`` (certain spam or a
    duplicate only) or ``human``. Without a model nothing is ever auto-published.
    """
    job = await session.get(ModerationJob, job_id)
    if job is None:
        raise Problem(404, "not-found", "Not found")
    if job.status == "done":
        return None
    # Use the same lock order as edits and withdrawals. While waiting for the
    # target, the author may have retired this job and queued different text.
    target = await session.get(
        model_for(job.target_type), job.target_id, with_for_update=True, populate_existing=True
    )
    job = await session.get(ModerationJob, job_id, with_for_update=True, populate_existing=True)
    if job is None or job.status == "done":
        return None
    job.status, job.result = "done", {k: v for k, v in result.items() if k != "texts"}
    if target is None or target.status in {"withdrawn", "removed", "deleted"}:
        return None
    verdict = result.get("decision", "human")
    risk = str(result.get("risk_level", "medium"))
    signals = {
        "categories": result.get("categories", []),
        "spans": result.get("spans", []),
        "reasons": result.get("reasons", []),
        "ai_used": bool(result.get("ai_used")),
        "ai_unavailable": not result.get("ai_used"),
        "similar": result.get("similar", []),
    }
    if (
        verdict == "auto_publish"
        and risk == "low"
        and result.get("ai_used")
        and not signals["spans"]
    ):
        case = new_case(job, signals, risk, decision="publish", reason="ok", decided_by="auto")
        await apply_decision(session, contributors, case, target, "publish", "ok", note=None)
        return case
    if (
        verdict == "auto_reject"
        and set(signals["categories"]) <= {"spam", "duplicate"}
        and signals["categories"]
    ):
        reason = "duplicate" if "duplicate" in signals["categories"] else "spam"
        case = new_case(job, signals, risk, decision="reject", reason=reason, decided_by="auto")
        await apply_decision(session, contributors, case, target, "reject", reason, note=None)
        return case
    case = new_case(
        job,
        signals,
        risk,
        queue={"edit": "edit", "report": "report", "appeal": "appeal", "wave": "wave"}.get(
            job.kind, "review"
        ),
    )
    session.add(case)
    await session.flush()
    return case


def new_case(
    job: ModerationJob | TakedownRequest,
    signals: dict[str, Any],
    risk: str,
    *,
    decision: str | None = None,
    reason: str | None = None,
    decided_by: str | None = None,
    queue: str = "review",
) -> ModerationCase:
    case = ModerationCase(
        id=new_id("case"),
        target_type=job.target_type,
        target_id=job.target_id,
        queue=queue,
        signals=signals,
        risk_level=risk,
        risk_rank=RISK_RANK.get(risk, 2),
        status="decided" if decision else "open",
        decision=decision,
        reason_code=reason,
        policy_version=POLICY_VERSION,
        decided_by=decided_by,
        decided_at=clock.now() if decision else None,
        tenant_id="public",
    )
    return case


# --- decisions ---------------------------------------------------------------------------------------


async def apply_decision(
    session: AsyncSession,
    contributors: Contributors,
    case: ModerationCase,
    target: Any,
    decision: str,
    reason: str | None,
    *,
    note: str | None,
    mask_kinds: set[str] | None = None,
) -> None:
    """Apply a decision to the content it is about and queue the notifications."""
    session.add(case) if case not in session else None
    is_response = case.target_type == "response"
    if decision in {"publish", "publish_masked"}:
        if decision == "publish_masked":
            mask_spans(target, mask_kinds)
        if is_response:
            target.status, target.published_at = "published", clock.now()
        elif target.pending_revision:
            await content_service.apply_revision(session, target)
        elif target.status in {"pending_moderation", "needs_changes"}:
            content_service.schedule(target)
            await grant_access_for(session, contributors, target)
        elif target.status in {"hidden_interim", "removed", "rejected"}:
            target.status = "published"
    elif decision == "needs_changes":
        target.status, target.status_reason = "needs_changes", reason
    elif decision == "reject":
        target.status, target.status_reason = "rejected", reason
        if not is_response:
            await release_access(session, contributors, target)
    elif decision == "remove":
        if is_response:
            target.status = "deleted"
        else:
            await content_service.unpublish(session, target, status="removed", reason=reason)
    elif decision == "restore":
        if is_response:
            target.status = "published"
        else:
            target.status, target.status_reason = "published", None
            await session.flush()
            from shafaf_api.models.public import Company
            from shafaf_api.services import companies

            company = await session.get(Company, target.company_id)
            if company is not None:
                await companies.recompute_rating_cache(session, company)
    elif decision == "keep" and target.status == "hidden_interim":
        target.status = "published"
    target.policy_version = POLICY_VERSION
    audit(
        session,
        action=f"moderation.{decision}",
        actor=case.decided_by or "auto",
        subject=f"{case.target_type}:{case.target_id}",
        meta={
            "case_id": case.id,
            "reason_code": reason,
            "policy_version": POLICY_VERSION,
            "queue": case.queue,
        },
    )
    await session.flush()
    await notify_decision(session, contributors, case, target, decision, reason)


def mask_spans(target: Any, kinds: set[str] | None) -> None:
    """A moderator may only mask personal data (never rewrite): the spans found by the rules."""
    for column in ("pros", "cons", "advice", "description", "body"):
        text = getattr(target, column, None)
        if text:
            setattr(target, column, pii.mask(text, pii.detect(text), kinds=kinds))
    if hasattr(target, "questions") and target.questions:
        target.questions = [pii.mask(q, pii.detect(q), kinds=kinds) for q in target.questions]
    if hasattr(target, "search_text"):
        target.search_text = content_text(
            *(getattr(target, c, None) for c in ("pros", "cons", "advice", "description"))
        )


async def grant_access_for(session: AsyncSession, contributors: Contributors, target: Any) -> None:
    """A contribution that passed moderation opens full access: reviews and interviews give it then."""
    user_id = await contributors.user_of(session, target.contributor_hash)
    if user_id is not None:
        kind = "review" if isinstance(target, Review) else "interview"
        await contributors.unlock(session, user_id, source=kind, basis_id=target.id)


async def release_access(session: AsyncSession, contributors: Contributors, target: Any) -> None:
    kind = "review" if isinstance(target, Review) else "interview"
    await contributors.release_by_hash(session, target.contributor_hash, kind, target.id)


async def notify_decision(
    session: AsyncSession,
    contributors: Contributors,
    case: ModerationCase,
    target: Any,
    decision: str,
    reason: str | None,
) -> None:
    """Queue the author's notification: policy code and the way to appeal, never the text or a name."""
    if (
        case.target_type == "response"
        or not getattr(target, "contributor_hash", None)
        or target.contributor_hash == "erased"
    ):
        return
    if decision in {"needs_changes", "reject", "remove", "publish_masked"}:
        pending = session.info.setdefault("notify", [])
        pending.append(
            {
                "pseudonym": target.contributor_hash,
                "kind": f"shafaf.content.{decision}",
                "reason": reason,
                "target": f"{case.target_type}:{target.id}",
            }
        )
    elif decision == "publish":
        session.info.setdefault("notify", []).append(
            {
                "pseudonym": target.contributor_hash,
                "kind": "shafaf.content.scheduled",
                "reason": None,
                "target": f"{case.target_type}:{target.id}",
            }
        )


async def review_access(
    session: AsyncSession, case: ModerationCase, moderator: str
) -> Literal["ready", "needs_other", "claimed_elsewhere"]:
    """Use the same eligibility rule for the detail screen, claims and decisions."""
    excluded = {v["by"] for v in case.signals.get("remove_votes", [])}
    if case.queue == "appeal" and case.appeal_of:
        original = await session.get(ModerationCase, case.appeal_of)
        if original is None:
            raise Problem(404, "not-found", "The original decision is unavailable")
        excluded.update(p for p in (original.decided_by, original.second_decider) if p)
    if moderator in excluded:
        return "needs_other"
    # An older case may still hold its first voter's claim. Only an ineligible
    # reviewer's lock is obsolete. A different eligible claimant keeps the case.
    if case.claimed_by and case.claimed_by != moderator and case.claimed_by not in excluded:
        return "claimed_elsewhere"
    return "ready"


async def _require_review_access(
    session: AsyncSession, case: ModerationCase, moderator: str
) -> None:
    access = await review_access(session, case, moderator)
    if access == "needs_other":
        raise Problem(403, "two-person-rule", "A different moderator must review this case")
    if access == "claimed_elsewhere":
        raise Problem(409, "invalid-transition", "Claimed by another moderator")


async def decide_case(
    session: AsyncSession,
    contributors: Contributors,
    *,
    case_id: str,
    moderator: str,
    decision: str,
    reason_code: str,
    note: str | None,
    mask_kinds: set[str] | None = None,
) -> dict[str, Any]:
    if decision not in DECISIONS or reason_code not in REASON_CODES:
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {
                    "loc": ["body", "decision"],
                    "msg": "unknown decision or reason code",
                    "type": "value_error",
                }
            ],
        )
    case = await session.get(ModerationCase, case_id)
    if case is None:
        raise Problem(404, "not-found", "Not found")
    # Lock the content first, then refresh the case in case it was retired
    # while the moderator was looking at the previous text.
    target = await session.get(
        model_for(case.target_type), case.target_id, with_for_update=True, populate_existing=True
    )
    case = await session.get(ModerationCase, case_id, with_for_update=True, populate_existing=True)
    if case is None:
        raise Problem(404, "not-found", "Not found")
    if case.status not in {"open", "claimed"}:
        raise invalid_transition(case.status, decision)
    await _require_review_access(session, case, moderator)
    if target is None:
        raise Problem(404, "not-found", "The content is gone")
    if target.status == "withdrawn":
        raise invalid_transition("withdrawn", decision)
    if target.status == "deleted" and case.queue in {"review", "edit"}:
        raise invalid_transition("deleted", decision)
    published = (
        getattr(target, "status", "") in {"published", "hidden_interim"}
        and case.target_type != "response"
    )
    if decision == "remove" and published:
        votes = case.signals.get("remove_votes", [])
        if not votes:
            case.signals = {
                **case.signals,
                "remove_votes": [{"by": moderator, "reason": reason_code}],
            }
            case.claimed_by, case.claimed_at, case.status = None, None, "open"
            await session.flush()
            return {"status": "awaiting_second_moderator", "case_id": case.id}
        case.second_decider = votes[0]["by"]
    case.decision, case.reason_code, case.decided_by, case.note = (
        decision,
        reason_code,
        moderator,
        note,
    )
    case.status, case.decided_at, case.policy_version = "decided", clock.now(), POLICY_VERSION
    await apply_decision(
        session, contributors, case, target, decision, reason_code, note=note, mask_kinds=mask_kinds
    )
    for report in (
        await session.scalars(
            select(ContentReport).where(
                ContentReport.target_type == case.target_type,
                ContentReport.target_id == case.target_id,
                ContentReport.status == "open",
            )
        )
    ).all():
        report.status = "actioned" if decision not in {"keep", "publish"} else "dismissed"
        report.case_id, report.outcome = case.id, f"{decision}:{reason_code}"
    return {"status": "decided", "case_id": case.id, "decision": decision}


async def claim_case(session: AsyncSession, case_id: str, moderator: str) -> ModerationCase:
    case = await session.get(ModerationCase, case_id, with_for_update=True)
    if case is None:
        raise Problem(404, "not-found", "Not found")
    if case.status not in {"open", "claimed"}:
        raise invalid_transition(case.status, "claimed")
    await _require_review_access(session, case, moderator)
    case.claimed_by, case.claimed_at, case.status = moderator, clock.now(), "claimed"
    return case


def case_view(case: ModerationCase, target: Any = None, *, detail: bool = False) -> dict[str, Any]:
    """A case as a moderator sees it: signals and highlighted spans, never an author."""
    body: dict[str, Any] = {
        "id": case.id,
        "queue": case.queue,
        "target_type": case.target_type,
        "target_id": case.target_id,
        "risk_level": case.risk_level,
        "status": case.status,
        "decision": case.decision,
        "reason_code": case.reason_code,
        "policy_version": case.policy_version,
        "claimed_by": case.claimed_by,
        "ai_unavailable": case.signals.get("ai_unavailable", False),
        "categories": case.signals.get("categories", []),
        "age_hours": int((clock.now() - case.created_at).total_seconds() // 3600),
        "awaiting_second": bool(case.signals.get("remove_votes")) and case.status != "decided",
    }
    if detail and target is not None:
        texts: dict[str, Any] = {}
        for column in ("pros", "cons", "advice", "description", "body"):
            value = getattr(target, column, None)
            if value:
                texts[column] = {"text": value, "spans": [s.as_dict() for s in pii.detect(value)]}
        if getattr(target, "questions", None):
            texts["questions"] = [
                {"text": q, "spans": [s.as_dict() for s in pii.detect(q)]} for q in target.questions
            ]
        body.update(
            texts=texts,
            signals={k: v for k, v in case.signals.items() if k != "remove_votes"},
            status_of_target=target.status,
        )
        if hasattr(target, "ratings"):
            body["ratings"] = target.ratings
    return body


# --- reports and appeals --------------------------------------------------------------------------------

REPORT_REASONS = {
    "personal_data",
    "harassment",
    "criminal_allegation",
    "spam",
    "conflict_of_interest",
    "fake",
    "other",
}


async def file_report(
    session: AsyncSession,
    contributors: Contributors,
    *,
    user_id: str,
    target_type: str,
    target_id: str,
    reason: str,
    note: str | None,
    employer_org: str | None = None,
    company_id_hint: str | None = None,
) -> ContentReport:
    if reason not in REPORT_REASONS:
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[{"loc": ["body", "reason"], "msg": "unknown reason", "type": "value_error"}],
        )
    model: Any = {
        "review": Review,
        "interview": InterviewExperience,
        "response": EmployerResponse,
    }.get(target_type)
    target = await session.get(model, target_id) if model else None
    if target is None or getattr(target, "status", "") not in {"published", "hidden_interim"}:
        raise Problem(404, "not-found", "Not found")
    company_id = target.company_id
    reporter = await contributors.ensure_link(session, user_id, "report")
    if await session.scalar(
        select(func.count())
        .select_from(ContentReport)
        .where(
            ContentReport.target_type == target_type,
            ContentReport.target_id == target_id,
            ContentReport.reporter_hash == reporter,
        )
    ):
        raise Problem(409, "duplicate-report", "You already reported this")
    if employer_org is not None:
        monthly = await session.scalar(
            select(func.count())
            .select_from(ContentReport)
            .where(
                ContentReport.reporter_org_id == employer_org,
                ContentReport.company_id == company_id,
                ContentReport.created_at > clock.now() - timedelta(days=30),
            )
        )
        if (
            monthly or 0
        ) >= 30:  # a cap that no plan raises (spec §3); beyond it only a legal takedown
            raise Problem(
                429,
                "rate-limited",
                "At most 30 reports a month for a company; use the legal takedown form",
                retry_after=86400,
            )
    report = ContentReport(
        id=new_id("crp"),
        target_type=target_type,
        target_id=target_id,
        reporter_hash=reporter,
        reporter_kind="employer" if employer_org else "user",
        reporter_org_id=employer_org,
        company_id=company_id,
        reason=reason,
        note=(note or "")[:1000] or None,
        status="open",
        tenant_id="public",
    )
    session.add(report)
    risk = "high" if reason in {"personal_data", "criminal_allegation"} else "medium"
    open_case = (
        await session.scalars(
            select(ModerationCase)
            .where(
                ModerationCase.target_type == target_type,
                ModerationCase.target_id == target_id,
                ModerationCase.status.in_(("open", "claimed")),
                ModerationCase.queue.in_(("report", "review", "wave")),
            )
            .limit(1)
        )
    ).first()
    if open_case is None:
        job = ModerationJob(
            id=new_id("mjb"),
            target_type=target_type,
            target_id=target_id,
            kind="report",
            status="done",
            priority=2,
            tenant_id="public",
        )
        session.add(job)
        open_case = new_case(
            job,
            {"categories": [reason], "reports": 1, "ai_unavailable": False},
            risk,
            queue="report",
        )
        session.add(open_case)
    else:
        open_case.signals = {
            **open_case.signals,
            "reports": int(open_case.signals.get("reports", 0)) + 1,
        }
        if RISK_RANK[risk] > open_case.risk_rank:
            open_case.risk_level, open_case.risk_rank = risk, RISK_RANK[risk]
    report.case_id = open_case.id
    await session.flush()
    return report


def appeal_window_open(case: ModerationCase) -> bool:
    return (
        case.appeal_of is None
        and case.queue != "appeal"
        and case.decided_at is not None
        and clock.now() - case.decided_at <= timedelta(days=APPEAL_DAYS)
    )


async def file_appeal(
    session: AsyncSession,
    contributors: Contributors,
    *,
    user_id: str,
    case_id: str,
    explanation: str,
) -> Appeal:
    # Serialize simultaneous submissions for this decision, including requests
    # from separate devices. The appeal membership check remains per person.
    case = await session.get(ModerationCase, case_id, with_for_update=True)
    if case is None or case.status != "decided" or case.decided_at is None:
        raise Problem(404, "not-found", "Not found")
    target = await session.get(model_for(case.target_type), case.target_id)
    kind = "review" if case.target_type == "review" else "interview"
    author_hash = contributors.hash(user_id, kind)
    reporter_hash = contributors.hash(user_id, "report")
    party = None
    if target is not None and getattr(target, "contributor_hash", None) == author_hash:
        party = "author"
    elif await session.scalar(
        select(func.count())
        .select_from(ContentReport)
        .where(ContentReport.case_id == case.id, ContentReport.reporter_hash == reporter_hash)
    ):
        party = "reporter"
    if party is None:
        raise Problem(404, "not-found", "Not found")
    if case.appeal_of is not None or case.queue == "appeal":
        raise Problem(409, "appeal-exists", "An appeal decision is final")
    if not appeal_window_open(case):
        raise Problem(409, "appeal-window-closed", "Appeals are possible within 30 days")
    if await session.scalar(
        select(func.count())
        .select_from(Appeal)
        .where(Appeal.case_id == case.id, Appeal.appellant_hash.in_((author_hash, reporter_hash)))
    ):
        raise Problem(409, "appeal-exists", "An appeal was already filed for this decision")
    appeal = Appeal(
        id=new_id("apl"),
        case_id=case.id,
        appellant_hash=author_hash if party == "author" else reporter_hash,
        appellant_kind=party,
        explanation=explanation[:2000],
        status="open",
        tenant_id="public",
    )
    session.add(appeal)
    job = ModerationJob(
        id=new_id("mjb"),
        target_type=case.target_type,
        target_id=case.target_id,
        kind="appeal",
        status="done",
        priority=3,
        tenant_id="public",
    )
    session.add(job)
    follow_up = new_case(
        job,
        {
            "categories": case.signals.get("categories", []),
            "appeal_by": party,
            "explanation_chars": len(explanation),
            "ai_unavailable": False,
        },
        "medium",
        queue="appeal",
    )
    follow_up.appeal_of = case.id
    session.add(follow_up)
    appeal.decision_case_id = follow_up.id
    await session.flush()
    return appeal


async def settle_appeal(session: AsyncSession, case: ModerationCase) -> None:
    """A follow-up case was decided: the appeal is upheld when the decision differs from the first."""
    appeal = (
        await session.scalars(select(Appeal).where(Appeal.decision_case_id == case.id))
    ).first()
    original = await session.get(ModerationCase, case.appeal_of) if case.appeal_of else None
    if appeal is None or original is None:
        return
    appeal.status = "upheld" if case.decision != original.decision else "rejected"
    appeal.decided_by = case.decided_by
