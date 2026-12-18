"""Monthly, five days after the usual publication: if the price index of the last month is not in, tell the moderators."""

from typing import Any

from shafaf_api import clock
from shafaf_api.db import SessionMaker, system_session
from shafaf_api.domain.seasons import month_index, month_key
from shafaf_api.jobs import run_cli
from shafaf_api.services import reference
from shafaf_api.services.common import audit
from shafaf_api.settings import Settings


async def check_index(sessionmaker: SessionMaker) -> dict[str, Any]:
    async with system_session(sessionmaker) as session:
        latest = await reference.latest_index_month(session)
        current = month_key(clock.now())
        gap = (month_index(current) - month_index(latest)) if latest else None
        missing = latest is None or (gap or 0) > 1
        if missing:
            audit(
                session,
                action="price_index.missing",
                actor="system",
                subject=current,
                meta={"latest": latest, "months_behind": gap},
            )
        return {"latest": latest, "missing": missing, "months_behind": gap}


async def body(
    sessionmaker: SessionMaker, settings: Settings
) -> dict[str, Any]:  # pragma: no cover
    return await check_index(sessionmaker)


if __name__ == "__main__":  # pragma: no cover
    run_cli("price_index_reminder", body)
