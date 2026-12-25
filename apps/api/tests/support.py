"""Helpers the integration tests share: the moderation module's part, time travel to publication, event reading."""

import json
from collections.abc import Callable
from datetime import timedelta
from typing import Any

from httpx import AsyncClient
from sqlalchemy import select

from shafaf_api import clock
from shafaf_api.db import system_session
from shafaf_api.jobs.publish_reviews import publish_due
from shafaf_api.models.platform import OutboxEvent
from shafaf_api.platform.fake import FakePlatform
from shafaf_api.settings import get_settings

INTERNAL = {"Authorization": "Bearer internal-test-token"}
REVIEW = {
    "employment_status": "former",
    "role_family": "software",
    "tenure_band": "1-3",
    "ratings": {
        "overall": 4,
        "work_life": 3,
        "management": 4,
        "growth": 5,
        "pay_fairness": 3,
        "pay_timeliness": 2,
        "job_security": 4,
    },
    "pros": "محیط کار آرام و همکاران حرفه‌ای؛ یادگیری زیاد در پروژه‌های واقعی داشتیم.",
    "cons": "حقوق با تأخیر چند روزه پرداخت می‌شد و مرخصی‌ها سخت‌گیرانه بود در عمل.",
    "consent": {"terms": True, "anonymous_publication": True},
}


async def moderate(
    client: AsyncClient, ok: Callable[..., Any], decision: str = "auto_publish", **extra: Any
) -> dict[str, Any]:
    """What the moderation module does: claim the queued jobs and post a verdict for each."""
    jobs = ok(
        await client.post(
            "/internal/v1/moderation-jobs/claim", json={"limit": 10}, headers=INTERNAL
        )
    )["items"]
    results = []
    for job in jobs:
        body = {
            "decision": decision,
            "risk_level": "low" if decision == "auto_publish" else "medium",
            "categories": [],
            "spans": [],
            "reasons": [],
            "ai_used": decision == "auto_publish",
            "similar": [],
            **extra,
        }
        results.append(
            ok(
                await client.post(
                    f"/internal/v1/moderation-jobs/{job['job_id']}/result",
                    json=body,
                    headers=INTERNAL,
                )
            )
        )
    return {"jobs": jobs, "results": results}


async def go_live(sessionmaker: Any, platform: FakePlatform | None = None) -> None:
    clock.travel(timedelta(days=8))
    await publish_due(sessionmaker, get_settings(), platform)
    clock.travel(timedelta(0))


async def events(sessionmaker: Any, type_: str | None = None) -> list[dict[str, Any]]:

    async with system_session(sessionmaker) as session:
        rows = (await session.scalars(select(OutboxEvent).order_by(OutboxEvent.created_at))).all()
    parsed = [json.loads(r.payload) for r in rows]
    return [e for e in parsed if type_ is None or e["type"] == type_]
