"""Helpers for the integration tests: a clean database per test and a small published world."""

import asyncio
import uuid
from collections.abc import Callable
from typing import Any

import asyncpg
import pytest
from httpx import AsyncClient

from shafaf_api import clock
from shafaf_api.db import PUBLIC, system_session
from shafaf_api.ids import new_id
from shafaf_api.models.contributions import SalarySubmission
from shafaf_api.models.public import Company
from shafaf_api.services import aggregates, companies, reference

INTERNAL = {"Authorization": "Bearer internal-test-token"}


async def _truncate(owner_url: str) -> None:
    connection = await asyncpg.connect(owner_url.replace("+asyncpg", ""))
    try:
        tables = await connection.fetch(
            "SELECT tablename FROM pg_tables WHERE schemaname = 'shafaf_api' AND tablename <> 'alembic_version'"
        )
        names = ", ".join(f'shafaf_api."{row["tablename"]}"' for row in tables)
        await connection.execute(f"TRUNCATE {names} RESTART IDENTITY CASCADE")
    finally:
        await connection.close()


@pytest.fixture(autouse=True)
def clean_database(database_urls: tuple[str, str]) -> None:
    asyncio.run(_truncate(database_urls[0]))


@pytest.fixture
def key() -> Callable[[], dict[str, str]]:
    return lambda: {"Idempotency-Key": str(uuid.uuid4())}


@pytest.fixture
def ok() -> Callable[..., Any]:
    def check(response: Any, status: int = 200) -> Any:
        assert response.status_code == status, response.text
        return response.json() if response.content else None

    return check


@pytest.fixture
async def world(sessionmaker: Any) -> dict[str, Any]:
    """Roles, payroll rulesets, a price index, an exchange rate and three companies."""
    from datetime import date

    async with system_session(sessionmaker) as session:
        await reference.seed_roles(session)
        await reference.seed_rulesets(session)
        for month in range(1, 13):
            for year, base in ((1404, 100.0), (1405, 140.0)):
                session.add(
                    __import__("shafaf_api.models.stats", fromlist=["PriceIndex"]).PriceIndex(
                        month=f"{year}-{month:02d}",
                        value=base + month * 1.5,
                        source="test",
                        entered_by="a",
                        approved_by="b",
                        status="approved",
                    )
                )
        await reference.put_fx(
            session,
            day=date(2026, 12, 6),
            pair="USD/IRR",
            kind="market",
            rate=1_000_000.0,
            source="test-source",
            retrieved_at=clock.now(),
        )
        made = {}
        for name_fa, name_en, domain, size in (
            ("دیجی‌نو", "DigiNow", "diginow.example", "200-999"),
            ("آکمه", "Acme", "acme.example", "50-199"),
            ("استارتاپ کوچک", "TinyStartup", "tiny.example", "10-19"),
        ):
            made[name_en] = await companies.create(
                session,
                name_fa=name_fa,
                name_en=name_en,
                website=f"https://{domain}",
                industry="software",
                size_band=size,
            )
        roles = {r.slug: r for r in await reference.all_roles(session)}
        return {
            "companies": {k: v.id for k, v in made.items()},
            "slugs": {k: v.slug for k, v in made.items()},
            "roles": {k: v.id for k, v in roles.items()},
        }


async def _publish_cell(
    client: AsyncClient,
    *,
    role_id: str,
    location: str = "city:shiraz",
    band: str = "3-5",
    p50: int = 450_000_000,
    level: str = "city",
    version: str = "dv_TESTVERSION01",
    n: str = "25-49",
    full: bool = True,
) -> None:
    """Publish a cell through the internal endpoint exactly as analytics would."""
    cells = [
        {
            "cell_key": f"{role_id}|{location}|{band}|all",
            "series": "reported",
            "basis": basis,
            "pay": "net",
            "currency": "IRR",
            "level": level,
            "role_id": role_id,
            "location": location,
            "experience_band": band,
            "p25": p50 - 70_000_000 if full else None,
            "p50": p50,
            "p75": p50 + 90_000_000 if full else None,
            "n_bucket": n,
            "companies_bucket": "10-24",
            "confidence": "medium",
            "cpi_base_month": "1405-06",
            "trend": [{"year": 1405, "season": 2, "p50": p50, "n_bucket": n}],
            "histogram": [
                {"from": p50 - 100_000_000, "to": p50, "share_percent": 50},
                {"from": p50, "to": p50 + 100_000_000, "share_percent": 50},
            ],
        }
        for basis in ("real", "nominal")
    ]
    response = await client.put(
        f"/internal/v1/aggregates/{version}",
        json={"cells": cells, "cpi_base_month": "1405-06"},
        headers=INTERNAL,
    )
    assert response.status_code == 200, response.text


async def _add_accepted(
    sessionmaker: Any,
    role_id: str,
    count: int,
    *,
    location: str = "city:shiraz",
    band: str = "3-5",
    base: int = 400_000_000,
) -> list[str]:
    ids = []
    async with system_session(sessionmaker) as session:
        for i in range(count):
            row = SalarySubmission(
                id=new_id("sub"),
                contributor_hash=f"seed{i:04d}",
                role_id=role_id,
                company_id=None,
                location=location,
                experience_band=band,
                employment_type="full_time",
                entered_pay_period="monthly",
                entered_unit="toman",
                currency="IRR",
                base_net=base + i * 5_000_000,
                period="1405-08",
                status="accepted",
                submitted_on=clock.now().date(),
                tenant_id=PUBLIC,
            )
            session.add(row)
            ids.append(row.id)
    return ids


@pytest.fixture
def publish_cell(client: AsyncClient) -> Callable[..., Any]:
    async def run(**kwargs: Any) -> None:
        await _publish_cell(client, **kwargs)

    return run


@pytest.fixture
def add_accepted(sessionmaker: Any) -> Callable[..., Any]:
    async def run(role_id: str, count: int, **kwargs: Any) -> list[str]:
        return await _add_accepted(sessionmaker, role_id, count, **kwargs)

    return run


_ = (Company, aggregates)
