"""Helpers every service uses: ids, the outbox, the audit queue, advisory locks, slugs."""

import random
import re
import unicodedata
from datetime import datetime, timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api import clock
from shafaf_api.ids import new_id
from shafaf_api.models.platform import AuditRecord, OutboxEvent
from shafaf_api.settings import get_settings
from shafaf_common.cloudevents import dumps, make_event, topic_of
from shafaf_common.persian import search_key


def emit(
    session: AsyncSession,
    *,
    type: str,
    subject: str,
    data: dict[str, Any],
    tenant_id: str | None = None,
    key: str | None = None,
) -> str:
    """Queue a public event (``shafaf.<entity>.<verb>``); the relay publishes it after commit.

    ``data`` carries ids and status enums only: never an amount, a user id, a pseudonym or a text.
    """
    # Core v2 requires `tenantid`: the org the event belongs to; content that belongs to no org is "public"
    event = make_event(
        type=type,
        source=get_settings().api_url,
        subject=subject,
        data=data,
        tenant_id=tenant_id or data.get("org_id") or "public",
    )
    session.add(
        OutboxEvent(id=event["id"], topic=topic_of(type), key=key or subject, payload=dumps(event))
    )
    return str(event["id"])


def audit(
    session: AsyncSession,
    *,
    action: str,
    actor: str,
    subject: str,
    meta: dict[str, Any] | None = None,
    org_id: str | None = None,
) -> None:
    session.add(
        AuditRecord(
            id=new_id("aud"),
            action=action,
            actor=actor,
            subject=subject,
            meta=meta or {},
            org_id=org_id,
        )
    )


async def advisory_lock(session: AsyncSession, *parts: str) -> None:
    """Serialise a check-then-write on a natural key inside this transaction (spec §5: the 12-month
    window cannot be a plain unique constraint)."""
    await session.execute(
        text("SELECT pg_advisory_xact_lock(hashtextextended(:k, 0))"), {"k": "\x1f".join(parts)}
    )


def slugify(*names: str | None) -> str:
    for name in names:
        if not name:
            continue
        ascii_part = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode()
        slug = re.sub(r"[^a-z0-9]+", "-", ascii_part.lower()).strip("-")
        if len(slug) >= 3:
            return slug[:80]
    base = search_key(names[0] or "company").replace(" ", "-")
    return re.sub(r"[^\w؀-ۿ-]+", "", base)[:80] or "company"


def publish_delay() -> timedelta:
    """A random delay of 1 to 7 days (spec §10), so the time of publication says nothing."""
    settings = get_settings()
    hours = random.SystemRandom().randint(
        settings.review_delay_min_hours, settings.review_delay_max_hours
    )
    return timedelta(hours=hours, minutes=random.SystemRandom().randint(0, 59))


def now() -> datetime:
    return clock.now()


def listify(value: Any) -> list[Any]:
    return value if isinstance(value, list) else [] if value is None else [value]


def content_text(*texts: str | None) -> str:
    """The normalised text of a piece of content, for search (Persian letters and digits unified)."""
    return " ".join(search_key(t) for t in texts if t)
