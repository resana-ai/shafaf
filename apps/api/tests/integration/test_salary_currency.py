"""One salary record has one currency for both bases and its annual bonus."""

import asyncio
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api.models.contributions import SalarySubmission
from shafaf_api.services import salary
from shafaf_api.services.contributors import Contributors

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
PATH = "/v1/salary-submissions"


def foreign_pay(world: dict[str, Any]) -> dict[str, Any]:
    return {
        "role_id": world["roles"]["frontend-developer"],
        "location": "remote_international",
        "experience_band": "3-5",
        "entered_unit": "usd",
        "base_net": {"amount": 220_055, "currency": "USD"},
        "base_gross": {"amount": 290_010, "currency": "USD"},
        "bonus_annual": {"amount": 25_009, "currency": "USD"},
    }


@pytest.mark.parametrize("field", ["base_gross", "bonus_annual"])
@pytest.mark.parametrize("endpoint", [PATH + "/preflight", PATH])
async def test_one_currency_per_submission(
    client: AsyncClient,
    world: dict[str, Any],
    key: Callable[[], dict[str, str]],
    field: str,
    endpoint: str,
) -> None:
    payload = foreign_pay(world)
    payload[field] = {"amount": 50_000_000, "currency": "IRR"}
    payload["unit_confirmed"] = True
    result = await client.post(endpoint, json=payload, headers=key())
    assert result.status_code == 422
    assert result.json()["errors"][0]["loc"] == ["body", field]
    assert (await client.get("/v1/me/contributions")).json()["salaries"] == []


@pytest.mark.parametrize("field", ["base_gross", "bonus_annual"])
async def test_an_edit_cannot_relabel_money_even_when_no_base_is_resent(
    client: AsyncClient,
    world: dict[str, Any],
    key: Callable[[], dict[str, str]],
    field: str,
) -> None:
    payload = foreign_pay(world)
    created = await client.post(PATH, json=payload, headers=key())
    assert created.status_code == 202
    record = created.json()["id"]
    original = await client.get(f"{PATH}/{record}")
    assert original.status_code == 200
    headers = {"If-Match": original.headers["etag"]}
    url = f"/v1/me/contributions/{record}"
    patch = {field: {"amount": 335_041, "currency": "EUR"}}
    if field == "base_gross":
        patch["base_net"] = payload["base_net"]
    result = await client.patch(url, json=patch, headers=headers)
    assert result.status_code == 422
    assert result.json()["errors"][0]["loc"] == ["body", field]
    assert (await client.get(f"{PATH}/{record}")).json() == original.json()

    patch[field]["currency"] = "USD"
    corrected = await client.patch(url, json=patch, headers=headers)
    assert corrected.status_code == 200
    reread = await client.get(f"{PATH}/{record}")
    assert reread.json() == corrected.json()
    for name in ("base_net", "base_gross", "bonus_annual"):
        assert reread.json()[name] == patch.get(name, payload[name])
    assert reread.json()["version"] == original.json()["version"] + 1


async def test_two_corrections_from_the_same_screen_revision_cannot_both_win(
    client: AsyncClient,
    world: dict[str, Any],
    key: Callable[[], dict[str, str]],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    created = await client.post(PATH, json=foreign_pay(world), headers=key())
    assert created.status_code == 202
    record = created.json()["id"]
    original = await client.get(f"{PATH}/{record}")
    headers = {"If-Match": original.headers["etag"]}
    url = f"/v1/me/contributions/{record}"
    read = salary.get_owned
    sessions: set[AsyncSession] = set()
    ready = asyncio.Barrier(2)

    async def concurrent_read(
        session: AsyncSession,
        contributors: Contributors,
        user_id: str,
        submission_id: str,
        *,
        for_update: bool = False,
    ) -> SalarySubmission:
        # Align both initial reads. A locking read must be free to finish the
        # transaction while the other request waits for its row.
        first = session not in sessions
        sessions.add(session)
        if first and for_update:
            await asyncio.wait_for(ready.wait(), timeout=5)
        row = await read(session, contributors, user_id, submission_id, for_update=for_update)
        if first and not for_update:
            await asyncio.wait_for(ready.wait(), timeout=5)
        return row

    with monkeypatch.context() as patch:
        patch.setattr(salary, "get_owned", concurrent_read)
        responses = await asyncio.gather(
            *(
                client.patch(
                    url,
                    json={"base_net": {"amount": amount, "currency": "USD"}},
                    headers=headers,
                )
                for amount in (231_039, 277_011)
            )
        )
    assert sorted(result.status_code for result in responses) == [200, 412]
    winner = next(result for result in responses if result.status_code == 200)
    saved = await client.get(f"{PATH}/{record}")
    assert saved.json() == winner.json()
    assert saved.json()["base_net"]["amount"] in {231_039, 277_011}
    assert saved.json()["version"] == original.json()["version"] + 1
