"""``python -m shafaf_ingest worker|consume|moderate|waves|sla|purge|migrate`` (CronJobs run one command)."""

import argparse
import asyncio
import signal

import anyio
import structlog
from sqlalchemy.ext.asyncio import create_async_engine

from shafaf_common import prompts
from shafaf_common.logs import configure_logging
from shafaf_common.platform import CoreClient, ServiceTokenProvider
from shafaf_ingest import consumer as consumers
from shafaf_ingest.api import InternalApi
from shafaf_ingest.moderation import worker
from shafaf_ingest.settings import Settings, get_settings
from shafaf_ingest.store import Store

log = structlog.get_logger()


def build(settings: Settings) -> tuple[InternalApi, CoreClient | None]:
    token = settings.internal_token.get_secret_value() if settings.internal_token else None
    tokens = (
        ServiceTokenProvider(
            str(settings.platform_token_url),
            settings.platform_client_id,
            settings.platform_client_secret.get_secret_value(),
        )
        if settings.platform_token_url
        else None
    )
    api = InternalApi(str(settings.api_internal_url), token=token, tokens=tokens)
    core = (
        CoreClient(str(settings.platform_api_url), tokens, timeout=6, ai_timeout=12)
        if tokens
        else None
    )
    return api, core


async def run(command: str) -> None:
    settings = get_settings()
    configure_logging(settings.log_level)
    engine = create_async_engine(
        str(settings.database_url),
        connect_args={"server_settings": {"search_path": f"{settings.ingest_schema},public"}},
    )
    store = Store(engine)
    api, core = build(settings)
    stop = asyncio.Event()
    loop = asyncio.get_running_loop()
    for sig in (signal.SIGTERM, signal.SIGINT):
        loop.add_signal_handler(sig, stop.set)
    if settings.metrics_port:
        from shafaf_ingest.health import serve

        serve(settings.metrics_port)
    try:
        if (
            core is not None
            and settings.ai_enabled
            and command in {"worker", "moderate", "consume"}
        ):
            await prompts.register(
                core, ["moderate-review", "moderate-response", "extract-ad-salary"]
            )
        tasks: list[asyncio.Task[None]] = []
        if command in {"worker", "consume"} and settings.kafka_bootstrap:
            handlers = consumers.Handlers(api, store, core, ai_enabled=settings.ai_enabled)
            tasks.append(
                asyncio.create_task(
                    consumers.run(handlers, settings.kafka_bootstrap, settings.kafka_group, stop)
                )
            )
        if command in {"worker", "moderate"}:
            tasks.append(
                asyncio.create_task(
                    worker.loop(
                        api,
                        store,
                        core,
                        ai_enabled=settings.ai_enabled,
                        poll=settings.moderation_poll_seconds,
                        batch=settings.moderation_batch,
                        stop=stop,
                    )
                )
            )
        if tasks:
            await asyncio.gather(*tasks)
        elif command == "waves":
            log.info("waves", result=await worker.detect_waves(api))
        elif command == "sla":
            log.info("sla", result=await api.sla_tick())
        elif command == "purge":
            log.info("purge", api=await api.purge_signals(90), local=await store.purge(60))
        elif command in {"worker", "consume"}:
            log.warning("consumer_disabled", reason="SHAFAF_KAFKA_BOOTSTRAP is not set")
            await stop.wait()
    finally:
        await api.aclose()
        if core is not None:
            await core.aclose()
        await engine.dispose()


def main() -> None:
    parser = argparse.ArgumentParser(prog="shafaf_ingest")
    parser.add_argument(
        "command", choices=["worker", "consume", "moderate", "waves", "sla", "purge", "migrate"]
    )
    args = parser.parse_args()
    if args.command == "migrate":
        from shafaf_ingest.migrate import main as migrate

        migrate()
        return
    anyio.run(run, args.command)


if __name__ == "__main__":
    main()
