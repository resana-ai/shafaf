"""Legal takedowns (spec §10): receipt within 24 hours, interim hiding only for clear cases, the author
told without the requester's identity, a decision by a second moderator in five business days, an
appeal for both sides. Nothing here removes lawful negative content because someone paid or asked.
"""

from datetime import timedelta
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api import clock
from shafaf_api.errors import Problem
from shafaf_api.ids import new_id
from shafaf_api.models.moderation import TakedownRequest
from shafaf_api.services import content as content_service
from shafaf_api.services.common import audit
from shafaf_api.services.contributors import Contributors
from shafaf_api.services.moderation import (
    AUTHOR_WINDOW,
    BUSINESS_DAYS,
    CLEAR_CASES,
    POLICY_VERSION,
    TAKEDOWN_ACK,
    business_days_after,
    model_for,
    new_case,
)
from shafaf_common.crypto import FieldCipher, token_hash

DECISIONS = {"keep", "edit_requested", "partial_mask", "remove"}
LEGAL_BASES = {
    "personal_data",
    "criminal_allegation",
    "defamation",
    "court_order",
    "copyright",
    "other",
}
APPEAL_DAYS = 30


def cipher(secret: bytes) -> FieldCipher:
    return FieldCipher(secret)


async def create(
    session: AsyncSession,
    secret: bytes,
    *,
    target_type: str,
    target_id: str,
    requester_type: str,
    name: str | None,
    contact: str | None,
    org_id: str | None,
    legal_basis: str,
    statement: str,
    evidence_refs: list[str],
    raw_token: str,
) -> TakedownRequest:
    if target_type not in {"review", "interview", "response"} or legal_basis not in LEGAL_BASES:
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {
                    "loc": ["body"],
                    "msg": "unknown target type or legal basis",
                    "type": "value_error",
                }
            ],
        )
    target = await session.get(model_for(target_type), target_id)
    if target is None or target.status in {"withdrawn", "rejected"}:
        raise Problem(404, "not-found", "Not found")
    crypt = cipher(secret)
    now = clock.now()
    row = TakedownRequest(
        id=new_id("tdr"),
        target_type=target_type,
        target_id=target_id,
        requester_type=requester_type,
        token_hash=token_hash(raw_token),
        requester_name_enc=crypt.encrypt("takedown", name) if name else None,
        requester_contact_enc=crypt.encrypt("takedown", contact) if contact else None,
        requester_org_id=org_id,
        legal_basis=f"{legal_basis}: {statement}"[:4000],
        evidence_refs=evidence_refs[:10],
        state="received",
        sla_ack_due_at=now + TAKEDOWN_ACK,
        history=[{"at": now.isoformat(), "event": "received"}],
        tenant_id="public",
    )
    session.add(row)
    await session.flush()
    return row


def push(row: TakedownRequest, event: str, **extra: Any) -> None:
    row.history = [*row.history, {"at": clock.now().isoformat(), "event": event, **extra}]


async def acknowledge(
    session: AsyncSession,
    contributors: Contributors,
    row: TakedownRequest,
    moderator: str,
    *,
    interim_hide: bool,
) -> TakedownRequest:
    """First moderator: receipt, and hiding for the clear cases only; the author is told next."""
    if row.state != "received":
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    target = await session.get(model_for(row.target_type), row.target_id)
    now = clock.now()
    row.first_moderator, row.acknowledged_at, row.state = moderator, now, "acknowledged"
    basis = row.legal_basis.split(":", 1)[0]
    if interim_hide:
        if basis not in CLEAR_CASES and basis != "court_order":
            raise Problem(
                422,
                "validation-error",
                "Invalid input",
                errors=[
                    {
                        "loc": ["body", "interim_hide"],
                        "msg": "interim hiding is only for personal data, criminal allegations and court orders",
                        "type": "value_error",
                    }
                ],
            )
        if target is not None and target.status == "published":
            await content_service.unpublish(
                session, target, status="hidden_interim", reason="takedown"
            )
        row.interim_action, row.state = "hidden", "interim_hidden"
    row.state = "author_notified"
    row.author_notified_at, row.author_deadline = now, now + AUTHOR_WINDOW
    push(row, "acknowledged", interim=bool(interim_hide), by=moderator)
    audit(
        session,
        action="takedown.acknowledged",
        actor=moderator,
        subject=row.id,
        meta={"interim": interim_hide, "basis": basis},
    )
    if target is not None and getattr(target, "contributor_hash", None) not in (None, "erased"):
        session.info.setdefault("notify", []).append(
            {
                "pseudonym": target.contributor_hash,
                "kind": "shafaf.takedown.author_notice",
                "reason": basis,
                "target": f"{row.target_type}:{row.target_id}",
                "extra": {"requester_type": row.requester_type, "days": 7},
            }
        )
    await session.flush()
    return row


async def author_respond(
    session: AsyncSession,
    contributors: Contributors,
    *,
    user_id: str,
    row: TakedownRequest,
    text: str,
) -> TakedownRequest:
    target = await session.get(model_for(row.target_type), row.target_id)
    kind = "review" if row.target_type == "review" else "interview"
    if target is None or getattr(target, "contributor_hash", None) != contributors.hash(
        user_id, kind
    ):
        raise Problem(404, "not-found", "Not found")
    if row.state != "author_notified":
        raise Problem(409, "invalid-transition", "The author window is closed")
    row.author_response = text[:3000]
    row.state = "under_review"
    row.sla_due_at = business_days_after(clock.now(), BUSINESS_DAYS)
    push(row, "author_responded")
    return row


async def decide(
    session: AsyncSession,
    contributors: Contributors,
    row: TakedownRequest,
    moderator: str,
    *,
    decision: str,
    reason_code: str,
    text: str,
    mask_kinds: set[str] | None = None,
) -> TakedownRequest:
    """The second moderator decides; the first (who acknowledged) cannot."""
    if decision not in DECISIONS:
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {"loc": ["body", "decision"], "msg": "unknown decision", "type": "value_error"}
            ],
        )
    if row.state not in {"under_review", "author_notified", "appealed"}:
        raise Problem(409, "invalid-transition", "Not allowed in the current status")
    taken = (
        {row.first_moderator, row.decided_by} if row.state == "appealed" else {row.first_moderator}
    )
    if moderator in taken:
        raise Problem(403, "two-person-rule", "A takedown is decided by another moderator")
    if row.state == "author_notified" and row.author_deadline and clock.now() < row.author_deadline:
        raise Problem(409, "invalid-transition", "The author still has time to respond")
    target = await session.get(model_for(row.target_type), row.target_id)
    now = clock.now()
    row.decision, row.reason_code, row.decision_text, row.decided_by, row.decided_at = (
        decision,
        reason_code,
        text,
        moderator,
        now,
    )
    row.state = "decided"
    row.appeal_deadline = now + timedelta(days=APPEAL_DAYS)
    push(row, "decided", decision=decision, by=moderator, reason=reason_code)
    if target is not None:
        if decision == "keep":
            if target.status == "hidden_interim":
                await _republish(session, target)
        elif decision == "edit_requested":
            target.status, target.status_reason = "needs_changes", reason_code
            await _drop_public(session, target)
        elif decision == "partial_mask":
            from shafaf_api.services.moderation import mask_spans

            mask_spans(target, mask_kinds)
            if target.status == "hidden_interim":
                await _republish(session, target)
        elif decision == "remove":
            await content_service.unpublish(session, target, status="removed", reason=reason_code)
        from shafaf_api.models.moderation import ModerationCase

        case = new_case(
            row,
            {"categories": [row.legal_basis.split(":", 1)[0]], "takedown": row.id},
            "high",
            queue="review",
            decision={
                "keep": "keep",
                "edit_requested": "needs_changes",
                "partial_mask": "publish_masked",
                "remove": "remove",
            }[decision],
            reason=reason_code,
            decided_by=moderator,
        )
        assert isinstance(case, ModerationCase)  # noqa: S101
        session.add(case)
    audit(
        session,
        action="takedown.decided",
        actor=moderator,
        subject=row.id,
        meta={"decision": decision, "reason_code": reason_code, "policy_version": POLICY_VERSION},
    )
    if target is not None and getattr(target, "contributor_hash", None) not in (None, "erased"):
        session.info.setdefault("notify", []).append(
            {
                "pseudonym": target.contributor_hash,
                "kind": "shafaf.takedown.decided",
                "reason": reason_code,
                "target": f"{row.target_type}:{row.target_id}",
                "extra": {"decision": decision},
            }
        )
    await session.flush()
    return row


async def _republish(session: AsyncSession, target: Any) -> None:
    target.status, target.status_reason = "published", None
    from shafaf_api.models.public import Company
    from shafaf_api.services import companies

    company = await session.get(Company, target.company_id)
    if company is not None:
        await companies.recompute_rating_cache(session, company)


async def _drop_public(session: AsyncSession, target: Any) -> None:
    from shafaf_api.models.public import Company
    from shafaf_api.services import companies

    company = await session.get(Company, target.company_id)
    if company is not None:
        await companies.recompute_rating_cache(session, company)


async def appeal(
    session: AsyncSession, row: TakedownRequest, *, by: str, explanation: str
) -> TakedownRequest:
    if row.state != "decided" or row.appeal_deadline is None or clock.now() > row.appeal_deadline:
        raise Problem(
            409, "appeal-window-closed", "Appeals are possible within 30 days of the decision"
        )
    row.state = "appealed"
    push(row, "appealed", by=by, chars=len(explanation))
    return row


def close_if_due(row: TakedownRequest) -> bool:
    """Automatic steps of the clock; returns True when the row changed."""
    now = clock.now()
    if row.state == "author_notified" and row.author_deadline and now >= row.author_deadline:
        row.state, row.sla_due_at = "under_review", business_days_after(now, BUSINESS_DAYS)
        push(row, "author_window_ended")
        return True
    if row.state == "decided" and row.appeal_deadline and now >= row.appeal_deadline:
        row.state, row.closed_at = "closed", now
        push(row, "closed")
        return True
    return False


async def sla_tick(session: AsyncSession) -> dict[str, int]:
    """Every 15 minutes: close lapsed windows and list what is close to a deadline for senior review."""
    rows = (
        await session.scalars(select(TakedownRequest).where(TakedownRequest.state != "closed"))
    ).all()
    now, closed, due_soon, ack_overdue = clock.now(), 0, 0, 0
    for row in rows:
        closed += close_if_due(row)
        if row.state == "received" and now > row.sla_ack_due_at:
            ack_overdue += 1
        elif (
            row.sla_due_at
            and row.state == "under_review"
            and row.sla_due_at - now < timedelta(hours=24)
        ):
            due_soon += 1
    return {"changed": closed, "ack_overdue": ack_overdue, "decision_due_within_24h": due_soon}


async def erase_requester_data(session: AsyncSession) -> int:
    """Individual requesters' contact and name go once the case has closed; the decision stays."""
    rows = (
        await session.scalars(
            select(TakedownRequest).where(
                TakedownRequest.state == "closed",
                TakedownRequest.requester_type == "individual",
                TakedownRequest.requester_contact_enc.is_not(None),
            )
        )
    ).all()
    for row in rows:
        row.requester_contact_enc = row.requester_name_enc = None
        push(row, "requester_data_erased")
    return len(rows)


def view(row: TakedownRequest, *, for_ops: bool = False) -> dict[str, Any]:
    body: dict[str, Any] = {
        "id": row.id,
        "target_type": row.target_type,
        "target_id": row.target_id,
        "state": row.state,
        "requester_type": row.requester_type,
        "decision": row.decision,
        "reason_code": row.reason_code,
        "acknowledged": row.acknowledged_at is not None,
        "interim_action": row.interim_action,
        "author_deadline": row.author_deadline.isoformat() if row.author_deadline else None,
        "decision_due": row.sla_due_at.isoformat() if row.sla_due_at else None,
        "appeal_deadline": row.appeal_deadline.isoformat() if row.appeal_deadline else None,
        "history": [{"at": h["at"], "event": h["event"]} for h in row.history],
    }
    if row.decision_text and row.state in {"decided", "appealed", "closed"}:
        body["decision_text"] = row.decision_text
    if for_ops:
        body.update(
            legal_basis=row.legal_basis,
            evidence_refs=row.evidence_refs,
            author_response=row.author_response,
            first_moderator=row.first_moderator,
            sla_ack_due_at=row.sla_ack_due_at.isoformat(),
        )
    return body
