"""What readers and authorised editors see when directory data changes."""

from datetime import timedelta

import pytest
from support import REVIEW, events

from shafaf_api import clock
from shafaf_api.db import system_session
from shafaf_api.events.consumer import handle
from shafaf_api.events.handlers import HANDLERS
from shafaf_api.models.platform import OpsApproval
from shafaf_api.models.public import Company
from shafaf_common.cloudevents import dumps, make_event

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_two_editors_restore_previous_location_once_and_the_public_page_follows(
    client, world, sessionmaker, as_user, ok, publish_cell
):
    permissions = frozenset({"shafaf.reference:write"})
    role = world["roles"]["frontend-developer"]
    first = "dv_SHIRAZ01"
    latest = "dv_TEHRAN02"
    path = f"/v1/roles/{role}"

    async def cities() -> list[str]:
        page = ok(await client.get(path))
        return list(page["locations_with_data"])

    assert (await client.get("/v1/roles/unknown-role")).status_code == 404
    assert await cities() == []
    await publish_cell(role_id=role, version=first)
    assert await cities() == ["city:shiraz"]
    clock.travel(timedelta(days=1))
    await publish_cell(role_id=role, location="city:tehran", version=latest)
    assert await cities() == ["city:tehran"]
    prior = await events(sessionmaker, "shafaf.benchmark.updated")

    async def restore(version: str):
        return await client.post(
            f"/v1/ops/aggregates/{version}/rollback",
            json={"reason": "Restore the previous directory snapshot"},
        )

    as_user("usr_sara")
    assert (await restore(latest)).status_code == 403
    as_user("usr_mod1", scopes=permissions)
    assert (await restore(first)).status_code == 409
    decision = ok(await restore(latest))
    assert decision["status"] == "awaiting_second_moderator"
    assert (await restore(latest)).status_code == 403
    assert await cities() == ["city:tehran"]
    assert await events(sessionmaker, "shafaf.benchmark.updated") == prior
    as_user("usr_mod2", scopes=permissions)
    assert ok(await restore(latest)) == {"active_version": first, "status": "rolled_back"}
    assert await cities() == ["city:shiraz"]
    async with system_session(sessionmaker) as db:
        request = await db.get(OpsApproval, decision["approval_id"])
        assert request is not None
        assert (request.requested_by, request.approved_by, request.status) == (
            "usr_mod1",
            "usr_mod2",
            "done",
        )
    restored = await events(sessionmaker, "shafaf.benchmark.updated")
    new = [e["data"] for e in restored if e not in prior]
    assert new
    assert all(e["data_version"] == first for e in new)
    assert (await restore(latest)).status_code == 409
    assert await events(sessionmaker, "shafaf.benchmark.updated") == restored


async def test_profile_event_for_linked_page_does_not_overwrite_newer_data_on_delivery_delay(
    world, sessionmaker, ok, as_user, platform, client
):
    company = world["companies"]["Acme"]
    org = "org_acme"
    scopes = frozenset({"shafaf.employer:read", "shafaf.employer:write"})
    as_user("usr_hr", org=org, scopes=scopes)
    async with system_session(sessionmaker) as db:
        page = await db.get(Company, company)
        assert page is not None
        page.core_company_id = org
    directory = "/v1/employer/companies"
    members = f"{directory}/{company}/members"
    create = "/v1/employer/claims"
    claim = ok(await client.post(create, json={"company_id": company}), 201)
    assert claim["needs"] == "core_verification"
    assert (await client.post(create, json={"company_id": company})).status_code == 409

    async def deliver(kind: str, data: dict[str, str], offset: int) -> None:
        raw = dumps(
            make_event(
                type=f"core.company.{kind}",
                subject=org,
                source="https://core.test",
                data=data,
                time=clock.now() + timedelta(seconds=offset),
            )
        )
        assert await handle(sessionmaker, platform, HANDLERS, raw)
        assert not await handle(sessionmaker, platform, HANDLERS, raw)

    await deliver("verified", {"org_id": "org_rival"}, 1)
    assert not ok(await client.get(directory))["items"]
    await deliver("verified", {"org_id": org}, 2)
    (mine,) = ok(await client.get(directory))["items"]
    assert mine["id"] == company
    assert mine["role"] == "owner"
    await deliver(
        "updated",
        {
            "org_id": org,
            "name": "New name",
            "logo_url": "https://acme.example/icon.png",
            "website": "https://portal.acme.example",
        },
        4,
    )
    await deliver(
        "updated",
        {"org_id": org, "name": "Previous name", "website": "https://old.acme.example"},
        3,
    )
    async with system_session(sessionmaker) as db:
        original = await db.get(Company, company)
        assert original is not None
        assert original.name_fa == "New name"
        assert original.website_domain == "portal.acme.example"
        assert original.logo_url == "https://acme.example/icon.png"
    assert (await client.delete(members + "/usr_hr")).status_code == 409
    assert (await client.delete(members + "/usr_unknown")).status_code == 404
    ok(await client.put(members + "/usr_hr2", json={"role": "editor"}))
    assert (await client.delete(members + "/usr_hr2")).status_code == 204
    as_user("usr_hr2", org=org, scopes=scopes)
    assert not ok(await client.get(directory))["items"]


async def test_transparency_counts_disclose_neither_contributor_nor_review_text(
    client, world, as_user, ok, key
):
    as_user("usr_sara")
    target = f"/v1/companies/{world['slugs']['Acme']}/reviews"
    before = ok(await client.get("/v1/transparency"))
    review = ok(await client.post(target, json=REVIEW, headers=key()), 201)
    counts = ok(await client.get("/v1/transparency"))
    assert counts["received"]["reviews"] == before["received"]["reviews"] + 1
    assert counts["received"]["interviews"] == before["received"]["interviews"]
    assert sum(counts["review_status"].values()) == counts["received"]["reviews"]
    assert "usr_sara" not in str(counts)
    assert review["id"] not in str(counts)
    assert REVIEW["pros"] not in str(counts)
