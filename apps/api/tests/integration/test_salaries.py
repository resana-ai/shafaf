"""Salary contributions and statistics: give to get, unit checks, caps, depth by access."""

from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient

INTERNAL = {"Authorization": "Bearer internal-test-token"}

pytestmark = [pytest.mark.integration, pytest.mark.anyio]

BODY = {
    "location": "city:shiraz",
    "experience_band": "3-5",
    "employment_type": "full_time",
    "pay_period": "monthly",
    "base_net": {"amount": 420_000_000, "currency": "IRR"},
    "entered_unit": "toman",
    "pay_delay": "sometimes",
    "benefits": {"food_voucher": True, "loan": False},
}


async def test_submit_opens_full_access_at_once(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
) -> None:
    as_user("usr_sara")
    role = world["roles"]["frontend-developer"]
    before = ok(await client.get("/v1/me/access"))
    assert before["level"] == "public"
    created = ok(
        await client.post("/v1/salary-submissions", json={**BODY, "role_id": role}, headers=key()),
        202,
    )
    assert created["status"] == "received"
    assert created["effective_in"] == "next_batch"
    assert created["access"]["level"] == "full"
    assert created["id"].startswith("sub_")
    after = ok(await client.get("/v1/me/access"))
    assert after["level"] == "full"
    assert after["unlock_until"] > "2027-11-30"


async def test_public_sees_only_a_band_and_full_access_sees_percentiles(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    publish_cell: Callable[..., Any],
) -> None:
    role = world["roles"]["frontend-developer"]
    await publish_cell(role_id=role)
    as_user(None)
    public = ok(
        await client.get(
            "/v1/salaries",
            params={"role": "frontend-developer", "location": "city:shiraz", "experience": "3-5"},
        )
    )
    assert public["status"] == "ok"
    assert public["access"]["level"] == "public"
    assert "percentiles" not in public
    assert public["p50_range"] == {
        "min": 400_000_000,
        "max": 500_000_000,
        "currency": "IRR",
    }
    assert public["n_bucket"] == "25-49"
    denied = await client.get(
        "/v1/salaries/trends",
        params={"role": "frontend-developer", "location": "city:shiraz", "experience": "3-5"},
    )
    assert denied.status_code == 403
    assert denied.json()["type"].endswith("/contribution-required")
    as_user("usr_sara")
    ok(
        await client.post("/v1/salary-submissions", json={**BODY, "role_id": role}, headers=key()),
        202,
    )
    full = ok(
        await client.get(
            "/v1/salaries",
            params={"role": "frontend-developer", "location": "city:shiraz", "experience": "3-5"},
        )
    )
    assert full["percentiles"]["p50"] == {"amount": 450_000_000, "currency": "IRR"}
    assert full["access"]["daily_views_remaining"] == 299
    trends = ok(
        await client.get(
            "/v1/salaries/trends",
            params={"role": "frontend-developer", "location": "city:shiraz", "experience": "3-5"},
        )
    )
    assert set(trends["series"]) == {"nominal", "real"}


async def test_cell_below_threshold_falls_back_to_the_province(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    publish_cell: Callable[..., Any],
) -> None:
    role = world["roles"]["frontend-developer"]
    await publish_cell(role_id=role, location="province:fars", level="province", band="all")
    as_user(None)
    body = ok(
        await client.get(
            "/v1/salaries",
            params={"role": "frontend-developer", "location": "city:shiraz", "experience": "all"},
        )
    )
    assert body["level"] == "province"
    assert body["fallback_from"] == "city:shiraz"
    empty = ok(
        await client.get(
            "/v1/salaries", params={"role": "backend-developer", "location": "city:shiraz"}
        )
    )
    assert empty["status"] == "insufficient_data"
    assert empty["invite"] == "contribute"
    assert "p50_range" not in empty


async def test_unit_slip_must_be_confirmed(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    publish_cell: Callable[..., Any],
) -> None:
    role = world["roles"]["frontend-developer"]
    await publish_cell(role_id=role)
    as_user("usr_sara")
    slip = {
        **BODY,
        "role_id": role,
        "base_net": {"amount": 4_200_000_000, "currency": "IRR"},
    }  # ten times the market
    response = await client.post("/v1/salary-submissions", json=slip, headers=key())
    assert response.status_code == 422
    problem = response.json()
    assert problem["type"].endswith("/unit-confirmation-required")
    assert problem["question"] == "unit"
    assert {4_200_000_000, 420_000_000} <= {c["amount"] for c in problem["candidates"]}
    # nothing was stored, nothing unlocked
    assert ok(await client.get("/v1/me/access"))["level"] == "public"
    confirmed = await client.post(
        "/v1/salary-submissions", json={**slip, "unit_confirmed": True}, headers=key()
    )
    assert confirmed.status_code == 202


async def test_annual_entered_as_monthly_is_flagged(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    publish_cell: Callable[..., Any],
) -> None:
    role = world["roles"]["frontend-developer"]
    await publish_cell(role_id=role)
    as_user("usr_sara")
    annual_as_monthly = {
        **BODY,
        "role_id": role,
        "base_net": {"amount": 5_400_000_000, "currency": "IRR"},
    }  # 12 x 450M
    response = await client.post("/v1/salary-submissions", json=annual_as_monthly, headers=key())
    assert response.status_code == 422
    assert response.json()["question"] == "period"


async def test_one_report_per_company_and_three_in_three_years(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    key: Callable[[], dict[str, str]],
) -> None:
    role = world["roles"]["frontend-developer"]
    as_user("usr_sara")
    cid = world["companies"]["Acme"]
    first = await client.post(
        "/v1/salary-submissions", json={**BODY, "role_id": role, "company_id": cid}, headers=key()
    )
    assert first.status_code == 202
    again = await client.post(
        "/v1/salary-submissions", json={**BODY, "role_id": role, "company_id": cid}, headers=key()
    )
    assert again.status_code == 409
    assert again.json()["type"].endswith("/contribution-limit-reached")
    for name in ("DigiNow", "TinyStartup"):
        assert (
            await client.post(
                "/v1/salary-submissions",
                json={**BODY, "role_id": role, "company_id": world["companies"][name]},
                headers=key(),
            )
        ).status_code == 202
    fourth = await client.post(
        "/v1/salary-submissions", json={**BODY, "role_id": role}, headers=key()
    )
    assert fourth.status_code == 409


async def test_idempotency_key_replays_the_same_submission(
    client: AsyncClient, world: dict[str, Any], as_user: Callable[..., Any]
) -> None:
    role = world["roles"]["frontend-developer"]
    as_user("usr_sara")
    headers = {"Idempotency-Key": "same-key-1"}
    one = await client.post(
        "/v1/salary-submissions", json={**BODY, "role_id": role}, headers=headers
    )
    two = await client.post(
        "/v1/salary-submissions", json={**BODY, "role_id": role}, headers=headers
    )
    assert one.status_code == two.status_code == 202
    assert one.json()["id"] == two.json()["id"]
    assert two.headers["idempotent-replayed"] == "true"


async def test_contributions_need_the_users_own_token(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    key: Callable[[], dict[str, str]],
) -> None:
    role = world["roles"]["frontend-developer"]
    as_user("shafaf", kind="service")
    response = await client.post(
        "/v1/salary-submissions", json={**BODY, "role_id": role}, headers=key()
    )
    assert response.status_code == 403
    assert response.json()["type"].endswith("/not-on-behalf-of")


async def test_delete_withdraws_and_takes_the_access_back(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
) -> None:
    role = world["roles"]["frontend-developer"]
    as_user("usr_sara")
    created = ok(
        await client.post("/v1/salary-submissions", json={**BODY, "role_id": role}, headers=key()),
        202,
    )
    assert ok(await client.get("/v1/me/access"))["level"] == "full"
    assert (await client.delete(f"/v1/me/contributions/{created['id']}")).status_code == 204
    assert ok(await client.get("/v1/me/access"))["level"] == "public"
    assert (await client.get(f"/v1/salary-submissions/{created['id']}")).status_code == 404


@pytest.mark.parametrize(
    ("basis", "pay", "other_currency"),
    [
        ("real", "net", "IRR"),
        ("nominal", "gross", "IRR"),
        ("real", "net", "USD"),
    ],
)
async def test_compare_two_published_roles_on_one_basis(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    ok: Callable[..., Any],
    basis: str,
    pay: str,
    other_currency: str,
) -> None:
    as_user("usr_sara")
    names = ["frontend-developer", "backend-developer"]
    roles = [world["roles"][slug] for slug in names]
    where = {"location": "city:shiraz", "experience": "3-5"}
    specs = [{"role": name, **where} for name in names]
    payload = {"cells": specs, "basis": basis, "pay": pay}
    path = "/v1/salaries/compare"
    assert (await client.post(path, json=payload)).status_code == 403
    ok(
        await client.post(
            "/v1/salary-submissions", json={**BODY, "role_id": roles[0]}, headers=key()
        ),
        202,
    )
    cells = [
        {
            "cell_key": f"{role}|city:shiraz|3-5|all",
            "series": "reported",
            "basis": basis,
            "pay": pay,
            "currency": other_currency if index else "IRR",
            "level": "city",
            "role_id": role,
            "location": "city:shiraz",
            "experience_band": "3-5",
            "p25": None if index else 350_000_000,
            "p50": 450_000_000,
            "p75": None if index else 520_000_000,
            "n_bucket": "5-9" if index else "25-49",
            "companies_bucket": "5-9",
            "confidence": "low" if index else "medium",
            "cpi_base_month": "1405-06",
            "trend": []
            if index
            else [
                {"year": 1405, "season": 2, "p50": 450_000_000, "n_bucket": "25-49"},
                {"year": 1405, "season": 1, "p50": 430_000_000, "n_bucket": "25-49"},
            ],
        }
        for index, role in enumerate(roles)
    ]
    ok(
        await client.put(
            "/internal/v1/aggregates/dv_TESTCOMPARE01",
            json={"cells": cells, "cpi_base_month": "1405-06"},
            headers=INTERNAL,
        )
    )
    absent = await client.post(
        path, json={**payload, "cells": [specs[0], {"role": "product-manager", **where}]}
    )
    assert absent.status_code == 422
    assert absent.json()["cell_index"] == 1
    assert absent.json()["code"] == "cell_below_threshold"
    assert "percentiles" not in absent.text
    reply = await client.post(path, json=payload)
    if other_currency != "IRR":
        assert reply.status_code == 409
        assert "percentiles" not in reply.text
        return
    row1, row2 = ok(reply)["items"]
    for item, slug in zip((row1, row2), names, strict=True):
        assert item["role"]["slug"] == slug
        assert item["basis"] == basis
        assert item["pay"] == pay
        assert item["currency"] == "IRR"
        assert item["pay_period"] == "monthly"
        assert item["location"]["id"] == "city:shiraz"
        assert item["published_at"]
    assert row1["latest_season"] == {"year": 1405, "season": 2}
    assert row2["latest_season"] is None
    assert row2["n_bucket"] == "5-9"
    assert list(row2["percentiles"]) == ["p50"]
