"""Daily 06:00: take a fresh snapshot of Core's labour-law pack. A new version invalidates cached calculations;
when Core is down the last snapshot keeps serving the calculators."""

from typing import Any

from shafaf_api import clock
from shafaf_api.db import SessionMaker, system_session
from shafaf_api.jobs import run_cli
from shafaf_api.platform import CoreError, CoreUnavailable, Platform
from shafaf_api.services import reference
from shafaf_api.settings import Settings
from shafaf_common.jalali import to_jalali


async def sync(sessionmaker: SessionMaker, platform: Platform) -> dict[str, Any]:
    year = to_jalali(clock.now().date()).year
    stored = 0
    try:
        for candidate in (year, year - 1):
            pack = await platform.labor_law_pack(candidate)
            if pack is None:
                continue
            async with system_session(sessionmaker) as session:
                stored += await reference.sync_pack(session, pack)
    except CoreUnavailable, CoreError:
        return {"stored": stored, "core": "unavailable", "serving": "last snapshot"}
    return {"stored": stored, "core": "ok"}


async def body(
    sessionmaker: SessionMaker, settings: Settings
) -> dict[str, Any]:  # pragma: no cover
    from shafaf_api.main import build_platform

    platform = build_platform(settings)
    try:
        return await sync(sessionmaker, platform)
    finally:
        await platform.aclose()


if __name__ == "__main__":  # pragma: no cover
    run_cli("reference_sync", body)
