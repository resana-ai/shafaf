"""The salary check and submission must use the same Jalali month in Tehran."""

from collections.abc import Callable
from datetime import UTC, datetime, time
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api import clock
from shafaf_api.domain.seasons import TEHRAN, month_start
from shafaf_api.services import reference
from shafaf_common.payroll import RuleSet

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
PATH = "/v1/salary-submissions"


def payload(world: dict[str, Any], period: str | None) -> dict[str, Any]:
    # Local midnight on the first of Dey is still the previous day in UTC.
    midnight = datetime.combine(month_start("1405-10"), time.min, tzinfo=TEHRAN)
    clock.freeze(midnight.astimezone(UTC))
    return {
        "role_id": world["roles"]["frontend-developer"],
        "location": "city:shiraz",
        "experience_band": "3-5",
        "entered_unit": "toman",
        "base_net": {"amount": 420_000_000, "currency": "IRR"},
        "period": period,
    }


@pytest.mark.parametrize(
    ("period", "effective"),
    [(None, "1405-10"), ("1404-03", "1404-03"), ("1402-10", "1402-10")],
)
async def test_checked_month_is_the_month_actually_saved(
    client: AsyncClient,
    world: dict[str, Any],
    key: Callable[[], dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
    period: str | None,
    effective: str,
) -> None:
    data = payload(world, period)
    months: list[str] = []
    original = reference.ruleset_for

    async def observe(session: AsyncSession, year: int, month: int) -> RuleSet:
        months.append(f"{year:04d}-{month:02d}")
        return await original(session, year, month)

    monkeypatch.setattr(reference, "ruleset_for", observe)
    checked = await client.post(PATH + "/preflight", json=data)
    assert checked.status_code == 200
    assert months == [effective]
    assert (await client.get("/v1/me/contributions")).json()["salaries"] == []
    saved = await client.post(PATH, json=data, headers=key())
    assert saved.status_code == 202
    assert months == [effective, effective]
    latest = await client.get(f"{PATH}/{saved.json()['id']}")
    assert latest.json()["period"] == effective


@pytest.mark.parametrize("period", ["1402-09", "1405-11"])
async def test_preflight_rejects_the_same_out_of_range_month_as_save(
    client: AsyncClient,
    world: dict[str, Any],
    key: Callable[[], dict[str, str]],
    period: str,
) -> None:
    data = payload(world, period)
    checked = await client.post(PATH + "/preflight", json=data)
    saved = await client.post(PATH, json=data, headers=key())
    assert checked.status_code == saved.status_code == 422
    assert checked.json()["errors"] == saved.json()["errors"]
    assert checked.json()["errors"][0]["loc"] == ["body", "period"]
    assert (await client.get("/v1/me/contributions")).json()["salaries"] == []
