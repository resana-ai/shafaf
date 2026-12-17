"""Where the pseudonymous facts and the batching state live, behind one interface.

``PostgresStore`` (the default) keeps them in the ``shafaf_analytics`` schema; ``ClickHouseStore``
speaks ClickHouse's HTTP interface for the facts and keeps the small state table in Postgres too.
Both implement :class:`Store`; the engine never knows which one it is talking to.
"""

import json
from collections.abc import Iterable
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncEngine, AsyncSession, async_sessionmaker

from shafaf_analytics.engine import Fact, State


class Store(Protocol):
    async def replace_facts(self, facts: Iterable[Fact]) -> int: ...
    async def apply_changes(self, upserts: Iterable[Fact], deleted_ids: Iterable[str]) -> int: ...
    async def facts(self) -> list[Fact]: ...
    async def last_load(self) -> datetime | None: ...
    async def load_state(self) -> State: ...
    async def save_state(self, state: State, version: str) -> None: ...
    async def record_run(self, kind: str, status: str, **fields: Any) -> str: ...


COLUMNS = (
    "id",
    "contributor",
    "role_id",
    "location",
    "experience_band",
    "period",
    "currency",
    "base_net",
    "base_gross",
    "company_id",
    "industry",
    "size_band",
    "verification",
)


def _row(fact: Fact) -> dict[str, Any]:
    return {c: getattr(fact, c) for c in COLUMNS}


class PostgresStore:
    def __init__(self, engine: AsyncEngine) -> None:
        self._sessions = async_sessionmaker(engine, expire_on_commit=False)

    async def _insert(self, session: AsyncSession, facts: Iterable[Fact]) -> int:
        rows = [_row(f) for f in facts]
        if not rows:
            return 0
        columns = ", ".join(COLUMNS)
        values = ", ".join(f":{c}" for c in COLUMNS)
        updates = ", ".join(f"{c} = EXCLUDED.{c}" for c in COLUMNS if c != "id")
        await session.execute(
            text(
                f"INSERT INTO facts ({columns}, loaded_at) SELECT {values}, now() ON CONFLICT (id) DO UPDATE SET {updates}, loaded_at = now()"
            ),
            rows,
        )
        return len(rows)

    async def replace_facts(self, facts: Iterable[Fact]) -> int:
        """The nightly load: the table is rebuilt from the export, so a withdrawn contribution is gone."""
        async with self._sessions() as session, session.begin():
            await session.execute(text("TRUNCATE facts"))
            return await self._insert(session, facts)

    async def apply_changes(self, upserts: Iterable[Fact], deleted_ids: Iterable[str]) -> int:
        async with self._sessions() as session, session.begin():
            ids = list(deleted_ids)
            if ids:
                await session.execute(text("DELETE FROM facts WHERE id = ANY(:ids)"), {"ids": ids})
            return await self._insert(session, upserts)

    async def facts(self) -> list[Fact]:
        async with self._sessions() as session:
            rows = (
                (await session.execute(text(f"SELECT {', '.join(COLUMNS)} FROM facts ORDER BY id")))
                .mappings()
                .all()
            )
        return [Fact(**dict(r)) for r in rows]

    async def last_load(self) -> datetime | None:
        async with self._sessions() as session:
            value = (await session.execute(text("SELECT max(loaded_at) FROM facts"))).scalar()
        return value

    async def load_state(self) -> State:
        async with self._sessions() as session:
            rows = (
                await session.execute(
                    text("SELECT state_key, members, payloads, cpi_base_month FROM cell_state")
                )
            ).all()
        return State({k: {"members": m, "payloads": p, "cpi_base_month": c} for k, m, p, c in rows})

    async def save_state(self, state: State, version: str) -> None:
        async with self._sessions() as session, session.begin():
            await session.execute(text("TRUNCATE cell_state"))
            for key, value in state.cells.items():
                await session.execute(
                    text(
                        "INSERT INTO cell_state (state_key, members, payloads, cpi_base_month, published_version, updated_at) "
                        "VALUES (:k, CAST(:m AS jsonb), CAST(:p AS jsonb), :c, :v, now())"
                    ),
                    {
                        "k": key,
                        "m": json.dumps(value["members"]),
                        "p": json.dumps(value["payloads"]),
                        "c": value.get("cpi_base_month"),
                        "v": version,
                    },
                )

    async def record_run(self, kind: str, status: str, **fields: Any) -> str:
        from shafaf_common.ids import new_id

        run_id = new_id("run")
        async with self._sessions() as session, session.begin():
            await session.execute(
                text(
                    "INSERT INTO runs (id, kind, status, version, published, held, dropped, facts, cells, moved_share, note, finished_at) "
                    "VALUES (:id, :kind, :status, :version, :published, :held, :dropped, :facts, :cells, :moved_share, :note, now())"
                ),
                {
                    "id": run_id,
                    "kind": kind,
                    "status": status,
                    "version": fields.get("version"),
                    "published": fields.get("published", 0),
                    "held": fields.get("held", 0),
                    "dropped": fields.get("dropped", 0),
                    "facts": fields.get("facts", 0),
                    "cells": fields.get("cells", 0),
                    "moved_share": fields.get("moved_share"),
                    "note": fields.get("note"),
                },
            )
        return run_id


class ClickHouseStore(PostgresStore):
    """Facts in ClickHouse through its HTTP interface (``SHAFAF_ANALYTICS_BACKEND=clickhouse``); the
    batching state and the run log stay in PostgreSQL, which is where transactions are."""

    def __init__(
        self, engine: AsyncEngine, url: str, client: httpx.AsyncClient | None = None
    ) -> None:
        super().__init__(engine)
        self._url = url.rstrip("/")
        self._http = client or httpx.AsyncClient(timeout=30)

    async def _query(self, sql: str, body: str | None = None) -> str:
        response = await self._http.post(self._url, params={"query": sql}, content=body)
        response.raise_for_status()
        return response.text

    async def replace_facts(self, facts: Iterable[Fact]) -> int:
        rows = [_row(f) for f in facts]
        await self._query("TRUNCATE TABLE IF EXISTS shafaf_facts")
        if rows:
            await self._query(
                "INSERT INTO shafaf_facts FORMAT JSONEachRow",
                "\n".join(json.dumps(r) for r in rows),
            )
        return len(rows)

    async def apply_changes(self, upserts: Iterable[Fact], deleted_ids: Iterable[str]) -> int:
        ids = list(deleted_ids)
        if ids:
            quoted = ",".join("'" + i.replace("'", "") + "'" for i in ids)
            await self._query(f"ALTER TABLE shafaf_facts DELETE WHERE id IN ({quoted})")
        rows = [_row(f) for f in upserts]
        if rows:
            await self._query(
                "INSERT INTO shafaf_facts FORMAT JSONEachRow",
                "\n".join(json.dumps(r) for r in rows),
            )
        return len(rows)

    async def facts(self) -> list[Fact]:
        body = await self._query(
            f"SELECT {', '.join(COLUMNS)} FROM shafaf_facts ORDER BY id FORMAT JSONEachRow"
        )
        return [Fact(**json.loads(line)) for line in body.splitlines() if line.strip()]


def now() -> datetime:
    return datetime.now(UTC)
