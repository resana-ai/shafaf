"""The ingest worker's own tables (schema ``shafaf_ingest``): processed events and seen texts."""

from datetime import timedelta
from typing import Any

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, async_sessionmaker


class Store:
    def __init__(self, engine: AsyncEngine) -> None:
        self._sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def first_time(self, event_id: str, consumer: str) -> bool:
        """Record a CloudEvents id; ``False`` when it was already processed (idempotent consumption)."""
        async with self._sessions() as session, session.begin():
            result: Any = await session.execute(
                text(
                    "INSERT INTO processed_events (id, consumer) VALUES (:i, :c) ON CONFLICT DO NOTHING"
                ),
                {"i": event_id, "c": consumer},
            )
            return bool(result.rowcount)

    async def forget(self, event_id: str, consumer: str) -> None:
        async with self._sessions() as session, session.begin():
            await session.execute(
                text("DELETE FROM processed_events WHERE id = :i AND consumer = :c"),
                {"i": event_id, "c": consumer},
            )

    async def seen_hashes(self, company_id: str) -> dict[str, str]:
        async with self._sessions() as session:
            rows = (
                await session.execute(
                    text(
                        "SELECT text_hash, target_id FROM seen_texts WHERE company_id = :c AND seen_at > now() - interval '30 days'"
                    ),
                    {"c": company_id},
                )
            ).all()
        return {h: t for h, t in rows}

    async def remember(self, digest: str, company_id: str, target_id: str) -> None:
        async with self._sessions() as session, session.begin():
            await session.execute(
                text(
                    "INSERT INTO seen_texts (text_hash, company_id, target_id) VALUES (:h, :c, :t) ON CONFLICT (text_hash, company_id) DO NOTHING"
                ),
                {"h": digest, "c": company_id, "t": target_id},
            )

    async def purge(self, days: int = 60) -> dict[str, int]:
        async with self._sessions() as session, session.begin():
            texts: Any = await session.execute(
                text("DELETE FROM seen_texts WHERE seen_at < now() - make_interval(days => :d)"),
                {"d": days},
            )
            events: Any = await session.execute(
                text("DELETE FROM processed_events WHERE processed_at < now() - interval '7 days'")
            )
        return {"seen_texts": texts.rowcount or 0, "processed_events": events.rowcount or 0}


_ = timedelta
