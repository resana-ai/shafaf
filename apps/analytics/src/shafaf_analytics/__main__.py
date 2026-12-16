"""``python -m shafaf_analytics nightly|hourly|fx|loop`` (CronJobs run one command; ``loop`` is the dev scheduler)."""

import argparse
from datetime import datetime
from zoneinfo import ZoneInfo

import anyio
import structlog
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from shafaf_analytics import fx, runner
from shafaf_analytics.api import InternalApi
from shafaf_analytics.settings import Settings, get_settings
from shafaf_analytics.store import ClickHouseStore, PostgresStore, Store
from shafaf_common.logs import configure_logging
from shafaf_common.platform import ServiceTokenProvider

log = structlog.get_logger()
TEHRAN = ZoneInfo("Asia/Tehran")


def build_api(settings: Settings) -> InternalApi:
    token = settings.internal_token.get_secret_value() if settings.internal_token else None
    tokens = None
    if token is None and settings.platform_token_url is not None:
        tokens = ServiceTokenProvider(
            str(settings.platform_token_url),
            settings.platform_client_id,
            settings.platform_client_secret.get_secret_value(),
        )
    return InternalApi(str(settings.api_internal_url), token=token, tokens=tokens)


async def open_store(settings: Settings) -> tuple[Store, object]:
    engine = create_async_engine(
        str(settings.database_url),
        connect_args={"server_settings": {"search_path": f"{settings.analytics_schema},public"}},
    )
    if settings.analytics_backend == "clickhouse" and settings.clickhouse_url:
        return ClickHouseStore(engine, str(settings.clickhouse_url)), engine
    return PostgresStore(engine), engine


async def lock(engine: object, name: str) -> bool:  # pragma: no cover - needs a live database
    async with engine.connect() as conn:  # type: ignore[attr-defined]
        return bool(
            (
                await conn.execute(
                    text("SELECT pg_try_advisory_lock(hashtext(:n))"),
                    {"n": f"shafaf-analytics:{name}"},
                )
            ).scalar_one()
        )


async def execute(command: str, force: bool = False) -> dict[str, object]:
    settings = get_settings()
    configure_logging(settings.log_level)
    store, engine = await open_store(settings)
    api = build_api(settings)
    try:
        if command == "fx":
            return await fx.run(settings, api)
        return await runner.run(settings, store, api, mode=command, force=force)
    finally:
        await api.aclose()
        await engine.dispose()  # type: ignore[attr-defined]


async def loop() -> None:  # pragma: no cover - the dev scheduler
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.metrics_port:
        from shafaf_analytics.health import serve

        serve(settings.metrics_port)
    last_nightly = None
    while True:
        now = datetime.now(TEHRAN)
        try:
            if now.hour == 2 and last_nightly != now.date():
                last_nightly = now.date()
                log.info("nightly", result=await execute("nightly"))
                log.info("fx", result=await execute("fx"))
            else:
                log.info("hourly", result=await execute("hourly"))
            delay = 3600
        except Exception:
            log.exception("run_failed")
            delay = 60  # a run that failed (the API was not up yet) is tried again soon
        await anyio.sleep(delay)


def main() -> None:
    parser = argparse.ArgumentParser(prog="shafaf_analytics")
    parser.add_argument("command", choices=["nightly", "hourly", "fx", "loop", "migrate"])
    parser.add_argument(
        "--force", action="store_true", help="publish a held run after a person reviewed it"
    )
    args = parser.parse_args()
    if args.command == "loop":
        anyio.run(loop)
    elif args.command == "migrate":
        from shafaf_analytics.migrate import main as migrate

        migrate()
    else:
        print(anyio.run(execute, args.command, args.force))


if __name__ == "__main__":
    main()
