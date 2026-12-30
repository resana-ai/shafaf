"""Download and remove a synthetic account's own records and preserve the other account."""

import pytest
from sqlalchemy import select
from support import INTERNAL, REVIEW, events, go_live, moderate

from shafaf_api.db import system_session
from shafaf_api.models.contributions import SalarySubmission, SubmissionVerification
from shafaf_api.models.public import Company
from shafaf_api.services.companies import pay_timeliness

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
SETTINGS = "/v1/me/settings"
EXPORT = "/v1/me/export"


async def test_confirmed_erasure_also_forgets_verification_history_for_this_contributor(
    client, ok, key, world, sessionmaker, as_user, platform
):
    offer = {
        "role_id": world["roles"]["frontend-developer"],
        "location": "city:shiraz",
        "company_id": world["companies"]["Acme"],
        "experience_band": "3-5",
        "base_net": {"amount": 420_000_000, "currency": "IRR"},
        "entered_unit": "toman",
    }
    ids = {}
    for owner in ("usr_peer", "usr_sara"):
        as_user(owner)
        entry = ok(await client.post("/v1/salary-submissions", json=offer, headers=key()), 202)
        ids[owner] = entry["id"]
        start = f"/v1/salary-submissions/{entry['id']}/verifications"
        pending = ok(
            await client.post(
                start, json={"method": "work_email", "email": f"{owner}@acme.example"}
            ),
            201,
        )
        result = ok(
            await client.post(start + "/" + pending["id"] + "/confirm", json={"code": "123456"})
        )
        assert result["result"] == "verified"
    url = f"/v1/companies/{world['slugs']['Acme']}/reviews"
    review = ok(await client.post(url, json=REVIEW, headers=key()), 201)
    await moderate(client, ok)
    await go_live(sessionmaker, platform)
    assert (await client.patch(SETTINGS, json={"display_pay": "weekly"})).status_code == 422
    updates = {"language": "en", "display_pay": "gross", "low_data_mode": "on"}
    ok(await client.patch(SETTINGS, json=updates))
    mine = ok(await client.patch(SETTINGS, json={"display_unit": "rial"}))
    assert all(mine[k] == v for k, v in updates.items())
    receipt = ok(await client.get(EXPORT))
    assert receipt["settings"] == mine
    assert [r["id"] for r in receipt["salaries"]] == [ids["usr_sara"]]
    assert [r["id"] for r in receipt["reviews"]] == [review["id"]]
    assert "@acme.example" not in str(receipt)

    async def remove(confirm: str):
        return await client.request("DELETE", "/v1/me/contributions", json={"confirm": confirm})

    assert (await remove("cancel")).status_code == 422
    assert ok(await client.get(EXPORT)) == receipt
    async with system_session(sessionmaker) as db:
        proofs = (await db.scalars(select(SubmissionVerification))).all()
        assert {r.submission_id for r in proofs} == set(ids.values())

    removed = ok(await remove("DELETE"))
    assert removed["deleted"]["reviews"] == 1
    assert removed["deleted"]["salaries"] == 1
    assert removed["deleted"]["settings"] == 1
    assert removed["effect"] == "next_batch"
    after = ok(await client.get(EXPORT))
    assert after["reviews"] == []
    assert after["salaries"] == []
    assert after["settings"]["language"] == "fa"
    assert ok(await remove("DELETE"))["deleted"]["salaries"] == 0
    (event,) = await events(sessionmaker, "shafaf.review.removed")
    assert event["data"]["review_id"] == review["id"]
    as_user("usr_peer")
    (kept,) = ok(await client.get(EXPORT))["salaries"]
    assert kept["id"] == ids["usr_peer"]
    assert kept["verification"] == "work_email"
    async with system_session(sessionmaker) as db:
        proofs = (await db.scalars(select(SubmissionVerification))).all()
        assert [r.submission_id for r in proofs] == [ids["usr_peer"]]


async def test_company_page_shows_only_bands_and_an_industry_fallback_before_publication(
    client, world, ok, add_accepted, sessionmaker
):
    company = world["companies"]["Acme"]
    role = world["roles"]["frontend-developer"]
    route = f"/v1/companies/{world['slugs']['Acme']}/salaries"
    empty = ok(await client.get(route))
    assert empty["items"] == []
    assert empty["fallback"]["level"] == "industry_size_city"
    assert empty["fallback"]["industry"] == "software"

    reports = await add_accepted(role, 6)
    async with system_session(sessionmaker) as db:
        firm = await db.get(Company, company)
        assert firm is not None
        rows = [await db.get(SalarySubmission, item) for item in reports]
        for row in rows[:4]:
            row.company_id = company
            row.pay_delay = "never"
        await db.flush()
        assert await pay_timeliness(db, firm) is None
        rows[4].company_id = company
        rows[4].pay_delay = "sometimes"
        await db.flush()
        band = await pay_timeliness(db, firm)
        assert band == {"band": "sometimes_late", "reports_bucket": "5-9"}
        for label, suffix in [("on_time", "never"), ("often_late", "often")]:
            for row in rows[:5]:
                row.pay_delay = suffix
            await db.flush()
            band = await pay_timeliness(db, firm)
            assert band is not None
            assert band["band"] == label

    cell = {
        "cell_key": f"{role}|city:shiraz|3-5|{company}",
        "company_id": company,
        "role_id": role,
        "location": "city:shiraz",
        "experience_band": "3-5",
        "currency": "IRR",
        "basis": "real",
        "series": "reported",
        "level": "company",
        "pay": "net",
        "p50": 450_000_000,
        "companies_bucket": "1-2",
        "n_bucket": "5-9",
        "confidence": "low",
    }
    publish = "/internal/v1/aggregates/dv_FIRMTEST01"

    async def submit(**changes: object):
        return await client.put(
            publish,
            json={"cells": [{**cell, **changes}], "cpi_base_month": "1405-06"},
            headers=INTERNAL,
        )

    unpublished: list[dict[str, object]] = [
        {"n_bucket": "1-4"},
        {"companies_bucket": "exact"},
        {"p25": 350_000_000},
        {"basis": "other"},
        {"p50": -1},
        {"trend": [{"contributor": "example"}]},
    ]
    for wrong in unpublished:
        assert (await submit(**wrong)).status_code == 422
    assert ok(await client.get(route)) == empty
    ok(await submit())
    assert (await submit()).status_code == 409
    public = ok(await client.get(route))
    assert public["fallback"] is None
    (published,) = public["items"]
    assert published["role"]["slug"] == "frontend-developer"
    assert published["n_bucket"] == "5-9"
    assert "p50" not in published
    bounds = published["p50_range"]
    assert bounds["min"] <= cell["p50"] <= bounds["max"]
    assert bounds["min"] < bounds["max"]
