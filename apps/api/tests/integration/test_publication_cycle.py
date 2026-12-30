"""Daily and incremental publication driven through the actual internal API."""

from collections.abc import AsyncIterator, Callable
from datetime import UTC, datetime
from typing import Any

import pytest
from alembic import command
from fastapi import FastAPI
from httpx import ASGITransport
from sqlalchemy import select, text, update
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from shafaf_analytics.api import InternalApi
from shafaf_analytics.migrate import config
from shafaf_analytics.runner import run
from shafaf_analytics.settings import Settings
from shafaf_analytics.store import PostgresStore
from shafaf_api import clock
from shafaf_api.db import system_session
from shafaf_api.models.contributions import SalarySubmission
from shafaf_api.models.stats import AggregateVersion

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.fixture(scope="module")
def migrated(database_urls: tuple[str, str]) -> str:
    owner = database_urls[0]
    command.upgrade(config(owner), "head")
    return owner


@pytest.fixture
async def analytics(
    migrated: str, app: FastAPI
) -> AsyncIterator[tuple[InternalApi, AsyncEngine, Settings]]:
    settings = Settings.model_validate({"database_url": migrated, "env": "test"})
    engine = create_async_engine(
        migrated, connect_args={"server_settings": {"search_path": "shafaf_analytics"}}
    )
    api = InternalApi("http://test", token="internal-test-token", transport=ASGITransport(app=app))
    try:
        async with engine.begin() as conn:
            assert await conn.scalar(text("select current_schema()")) == "shafaf_analytics"
            await conn.execute(text("TRUNCATE cell_state, facts, runs"))
        yield api, engine, settings
    finally:
        await api.aclose()
        await engine.dispose()


async def current_version(sessionmaker: Any) -> str:
    async with system_session(sessionmaker) as session:
        return str(
            (
                await session.scalars(
                    select(AggregateVersion.version).where(AggregateVersion.status == "active")
                )
            ).one()
        )


async def test_withdrawals_propagate_without_leaking_the_contributor(
    world: dict[str, Any],
    sessionmaker: Any,
    add_accepted: Callable[..., Any],
    analytics: tuple[InternalApi, AsyncEngine, Settings],
) -> None:
    api, engine, settings = analytics
    clock.freeze(datetime.now(UTC))
    ids = await add_accepted(world["roles"]["frontend-developer"], 10)
    store = PostgresStore(engine)
    assert await store.last_load() is None
    first = await run(settings, store, api)
    assert first["status"] == "published"
    assert first["facts"] == 10
    assert first["published_cells"] > 0
    assert await current_version(sessionmaker) == first["version"]
    saved = await store.load_state()
    rows = await store.facts()
    assert sorted(ids) == [r.id for r in rows]
    assert len({r.contributor for r in rows}) == 10
    assert all(not r.contributor.startswith("seed") and r.period == "1405-08" for r in rows)
    assert (await run(settings, store, api, mode="hourly"))["status"] == "unchanged"
    assert (await store.load_state()).cells == saved.cells
    async with system_session(sessionmaker) as session:
        await session.execute(
            update(SalarySubmission)
            .where(SalarySubmission.id.in_(ids[:7]))
            .values(status="withdrawn", withdrawn_at=clock.now(), updated_at=clock.now())
        )
    latest = await run(settings, store, api, mode="hourly")
    assert latest["status"] == "published"
    assert latest["facts"] == 3
    assert latest["cells"] == 0
    assert await current_version(sessionmaker) == latest["version"]
    assert [f.id for f in await store.facts()] == sorted(ids[7:])
    assert not any(v["members"] for v in (await store.load_state()).cells.values())
    assert (await run(settings, store, api, mode="hourly"))["status"] == "unchanged"
    async with engine.connect() as db:
        assert await db.scalar(text("select count(*) from runs")) == 4
    async with system_session(sessionmaker) as session:
        await session.execute(
            update(SalarySubmission).values(status="withdrawn", withdrawn_at=clock.now())
        )
    assert (await run(settings, store, api))["facts"] == 0
    assert await store.facts() == []


@pytest.mark.parametrize(("threshold", "outcome"), [(0.05, "held"), (0.2, "published")])
async def test_configured_movement_gate_keeps_previous_version_until_review(
    world: dict[str, Any],
    sessionmaker: Any,
    add_accepted: Callable[..., Any],
    analytics: tuple[InternalApi, AsyncEngine, Settings],
    threshold: float,
    outcome: str,
) -> None:
    api, engine, settings = analytics
    settings = settings.model_copy(update={"hold_moved_threshold": threshold})
    roles = list(world["roles"].values())[:10]
    for role in roles:
        await add_accepted(role, 10)
    store = PostgresStore(engine)
    first = await run(settings, store, api)
    assert first["status"] == "published"
    old = await store.load_state()
    async with system_session(sessionmaker) as session:
        for number, row in enumerate((await session.scalars(select(SalarySubmission))).all()):
            row.contributor_hash = f"new{number}"
            assert row.base_net is not None
            row.base_net = row.base_net * 11 // 10
    second = await run(settings, store, api)
    assert second["compared"] >= 20
    assert second["status"] == outcome
    if outcome == "held":
        assert (await store.load_state()).cells == old.cells
        assert await current_version(sessionmaker) == first["version"]
        assert second["moved_share"] > settings.hold_moved_share
        async with engine.connect() as db:
            assert await db.scalar(text("select count(*) from runs where status='held'")) == 1
    else:
        assert second["moved_share"] == 0
        assert await current_version(sessionmaker) == second["version"]
