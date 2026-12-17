"""The daily exchange rate, from a source licensed for commercial use (spec §8), recorded with its source and time.

The licensed source is a deployment decision (open question in the spec); this module speaks to any HTTP
endpoint that returns ``{"rates": [{"pair": "USD/IRR", "kind": "market", "rate": 1000000, "date": "2026-12-06"}]}``.
Without a configured source it records nothing and says so: a rate is never invented.
"""

from typing import Any

import httpx
import structlog

from shafaf_analytics.api import InternalApi
from shafaf_analytics.settings import Settings

log = structlog.get_logger()


async def fetch(
    settings: Settings, client: httpx.AsyncClient | None = None
) -> list[dict[str, Any]]:
    if settings.fx_source_url is None:
        return []
    headers = (
        {"Authorization": f"Bearer {settings.fx_source_key.get_secret_value()}"}
        if settings.fx_source_key
        else {}
    )
    async with client or httpx.AsyncClient(timeout=20) as http:
        response = await http.get(str(settings.fx_source_url), headers=headers)
        response.raise_for_status()
        rows = response.json().get("rates", [])
    return [
        {
            "day": r["date"],
            "pair": r["pair"],
            "kind": r.get("kind", "market"),
            "rate": float(r["rate"]),
            "source": settings.fx_source_name,
        }
        for r in rows
        if float(r["rate"]) > 0
    ]


async def run(
    settings: Settings, api: InternalApi, client: httpx.AsyncClient | None = None
) -> dict[str, Any]:
    rates = await fetch(settings, client)
    if not rates:
        log.info(
            "fx_not_configured", reason="no licensed FX source configured: no rate was recorded"
        )
        return {"stored": 0, "source": None}
    stored = await api.put_fx(rates)
    return {"stored": stored["stored"], "source": settings.fx_source_name}
