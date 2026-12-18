"""Outbox relay: publish committed events to Kafka in order, then mark them (``python -m
shafaf_api.events.relay``).
"""

import signal
from typing import Protocol

import anyio
import structlog
from sqlalchemy import func, select

from shafaf_api.db import SessionMaker, create_sessionmaker, system_session
from shafaf_api.models.platform import OutboxEvent
from shafaf_api.observability import EVENTS_PUBLISHED
from shafaf_api.settings import get_settings
from shafaf_common.logs import configure_logging

log = structlog.get_logger()


class Producer(Protocol):
    async def send_and_wait(
        self, topic: str, value: bytes, key: bytes, headers: list[tuple[str, bytes]]
    ) -> object: ...


async def relay_once(sessionmaker: SessionMaker, producer: Producer, batch: int = 200) -> int:
    async with system_session(sessionmaker) as session:
        rows = (
            await session.scalars(
                select(OutboxEvent)
                .where(OutboxEvent.published_at.is_(None))
                .order_by(OutboxEvent.created_at, OutboxEvent.id)
                .limit(batch)
                .with_for_update(skip_locked=True)
            )
        ).all()
        for event in rows:
            await producer.send_and_wait(
                event.topic,
                value=event.payload,
                key=event.key.encode(),
                headers=[("content-type", b"application/cloudevents+json")],
            )
            event.published_at = func.now()
            EVENTS_PUBLISHED.labels(event.topic).inc()
    return len(rows)


async def main() -> None:  # pragma: no cover - exercised against Kafka in the compose e2e stack
    settings = get_settings()
    configure_logging(settings.log_level)
    if settings.kafka_bootstrap is None:
        log.warning("relay_disabled", reason="SHAFAF_KAFKA_BOOTSTRAP is not set")
        return
    from aiokafka import AIOKafkaProducer

    engine, sessionmaker = create_sessionmaker(str(settings.database_url), settings.db_schema)
    producer = AIOKafkaProducer(
        bootstrap_servers=settings.kafka_bootstrap, enable_idempotence=True, acks="all"
    )
    stop = anyio.Event()
    await producer.start()
    try:
        async with anyio.create_task_group() as tg:

            async def watch_signals() -> None:
                with anyio.open_signal_receiver(signal.SIGTERM, signal.SIGINT) as signals:
                    async for _ in signals:
                        stop.set()
                        return

            tg.start_soon(watch_signals)
            while not stop.is_set():
                sent = await relay_once(sessionmaker, producer)
                if sent == 0:
                    with anyio.move_on_after(0.5):
                        await stop.wait()
            tg.cancel_scope.cancel()
    finally:
        await producer.stop()
        await engine.dispose()


if __name__ == "__main__":
    anyio.run(main)
