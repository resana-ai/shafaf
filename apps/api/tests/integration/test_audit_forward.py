"""The audit trail with the real client against a stand-in Core: an entry waits while Core is away,
one that Core refuses for good stays visible, and none is sent twice."""

import json
from typing import Any

import anyio
import asyncpg
import httpx
import pytest
from alembic import command
from sqlalchemy import select

from shafaf_api.db import create_sessionmaker, system_session
from shafaf_api.jobs.audit_forward import forward
from shafaf_api.migrate import config
from shafaf_api.models.platform import AuditRecord, OutboxEvent
from shafaf_api.services.common import audit
from shafaf_common.platform import CoreClient, StaticTokenProvider

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


class Core:
    """Answers as Core does: 403 for an organisation that removed the product."""

    def __init__(self) -> None:
        self.status = 202
        self.taken: list[tuple[str | None, str]] = []
        self.keys: list[str | None] = []

    def __call__(self, request: httpx.Request) -> httpx.Response:
        if self.status != 202:
            return httpx.Response(self.status, json={})
        body, org = json.loads(request.content), request.headers.get("X-Resana-Org")
        self.keys.append(request.headers.get("Idempotency-Key"))
        if org == "org_gone":
            return httpx.Response(403, json={"code": "org_not_installed"})
        self.taken.append((org, str(body["action"])))
        return httpx.Response(202, json={"accepted": True})

    def client(self) -> CoreClient:
        return CoreClient(
            "http://core/platform/v1",
            StaticTokenProvider("t"),
            transport=httpx.MockTransport(self),
        )


async def test_entries_wait_for_core_and_a_refused_one_stays_visible(
    client: httpx.AsyncClient, sessionmaker: Any
) -> None:
    core = Core()
    async with system_session(sessionmaker) as session:
        for org, action in (
            ("org_gone", "employer.approved"),
            ("org_gone", "dsr.erased"),
            ("org_here", "review.removed"),
            (None, "company.merged"),
        ):
            audit(session, action=action, actor="usr_1", subject="x_1", org_id=org)
        session.add(OutboxEvent(id="evt_1", topic="shafaf.thing", key="k", payload=b"{}"))
    for status in (503, 401, 429):  # away, our own sign-in, busy: nothing about the entries
        core.status = status
        assert await forward(sessionmaker, core.client()) == {"forwarded": 0, "failed": 1}
    numbers = (await client.get("/metrics")).text
    assert 'shafaf_audit_entries_refused{kind="entry"} 0.0' in numbers
    for name in ("audit", "outbox"):
        line = next(x for x in numbers.splitlines() if x.startswith(f"shafaf_{name}_oldest"))
        assert float(line.split()[-1]) > 0

    core.status = 202
    assert await forward(sessionmaker, core.client()) == {"forwarded": 2, "failed": 2}
    assert sorted(core.taken, key=lambda one: one[0] or "") == [
        (None, "company.merged"),
        ("org_here", "review.removed"),
    ]
    numbers = (await client.get("/metrics")).text
    assert 'shafaf_audit_entries_refused{kind="entry"} 1.0' in numbers
    assert 'shafaf_audit_entries_refused{kind="deletion"} 1.0' in numbers
    assert "shafaf_audit_oldest_waiting_seconds 0.0" in numbers
    assert await forward(sessionmaker, core.client()) == {"forwarded": 0, "failed": 0}
    async with system_session(sessionmaker) as session:
        ids = set((await session.scalars(select(AuditRecord.id))).all())
    assert set(core.keys) == ids
    assert len(core.keys) == 4


async def test_entries_that_waited_in_the_version_before_are_sent_once(
    database_urls: tuple[str, str],
) -> None:
    """The step before "refused" existed, with an entry still waiting: up, sent once, down, up."""
    core = Core()

    async def move(step: Any, target: str) -> None:
        await anyio.to_thread.run_sync(step, config(database_urls[0]), target)

    async def send() -> dict[str, Any]:
        engine, db = create_sessionmaker(database_urls[1])
        try:
            return await forward(db, core.client())
        finally:
            await engine.dispose()

    owner = await asyncpg.connect(database_urls[0].replace("+asyncpg", ""))
    try:
        await move(command.downgrade, "0001")
        await owner.execute(
            "INSERT INTO shafaf_api.audit_records (id, action, actor, subject, meta, org_id) "
            "VALUES ('aud_old', 'old.entry', 'usr_1', 'x_1', '{}', 'org_here')"
        )
        await move(command.upgrade, "head")
        assert await send() == {"forwarded": 1, "failed": 0}
        assert await send() == {"forwarded": 0, "failed": 0}
        await move(command.downgrade, "0001")
        kept = await owner.fetch("SELECT id, forwarded_at FROM shafaf_api.audit_records")
        assert [(row["id"], row["forwarded_at"] is not None) for row in kept] == [("aud_old", True)]
        await move(command.upgrade, "head")
        assert await send() == {"forwarded": 0, "failed": 0}
    finally:
        await move(command.upgrade, "head")
        await owner.close()
    assert core.taken == [("org_here", "old.entry")]
    assert core.keys == ["aud_old"]
