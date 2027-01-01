"""Editing a claimed company and respecting the writer's publication decision."""

import asyncio
from typing import Any

import pytest
from support import INTERNAL, REVIEW, events, go_live, moderate

from shafaf_api.db import system_session
from shafaf_api.events.consumer import handle
from shafaf_api.events.handlers import HANDLERS
from shafaf_api.models.public import Company
from shafaf_common.cloudevents import dumps, make_event

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
ORG = "org_acme"
SETTINGS = "/v1/employer/settings"


@pytest.fixture
async def owned(client, as_user, ok, world):
    as_user("usr_hr", org=ORG)
    claims = "/v1/employer/claims"
    cid = world["companies"]["Acme"]
    created = ok(
        await client.post(claims, json={"company_id": cid, "email": "editor@acme.example"}), 201
    )
    status = claims + "/" + created["id"]
    assert ok(await client.get(status))["needs"] == "email_code"
    ok(await client.post(status + "/confirm", json={"code": "123456"}))
    assert ok(await client.get(status))["status"] == "approved"
    as_user("usr_rival", org="org_rival")
    assert (await client.get(status)).status_code == 404
    as_user("usr_hr", org=ORG)
    return f"/v1/employer/companies/{cid}"


async def test_owner_sees_current_profile_after_conflicting_edit_and_link_to_core(
    owned, client, ok, world, sessionmaker
):
    (page,) = ok(await client.get("/v1/employer/companies"))["items"]
    changes = {
        "website": "https://www.workshop.example/catalog",
        "cities": ["shiraz", "yazd"],
        "size_band": "20-49",
    }
    assert (await client.patch(owned, json=changes)).status_code == 428
    tag = {"If-Match": f'"{page["version"]}"'}
    saved = await client.patch(owned, json=changes, headers=tag)
    result = ok(saved)
    assert result["website_domain"] == "workshop.example"
    assert result["cities"] == changes["cities"]
    assert saved.headers["etag"] != tag["If-Match"]
    assert (await client.patch(owned, json={"cities": ["tehran"]}, headers=tag)).status_code == 412
    async with system_session(sessionmaker) as db:
        row = await db.get(Company, world["companies"]["Acme"])
        assert row.cities == changes["cities"]
        assert row.size_band == "20-49"
        row.core_company_id = ORG
    linked = await client.patch(
        owned, json={"cities": []}, headers={"If-Match": saved.headers["etag"]}
    )
    assert linked.status_code == 409
    (current,) = ok(await client.get("/v1/employer/companies"))["items"]
    assert current["core_linked"]
    assert current["cities"] == changes["cities"]


async def test_org_preferences_remain_private_when_core_refreshes_the_plan(
    owned, client, ok, as_user, sessionmaker, platform
):
    original = ok(await client.get(SETTINGS))
    prefs = {
        "notify_new_review": "off",
        "weekly_digest": False,
        "response_signature": "Workshop team",
        "report_defaults": {"city": "yazd"},
    }
    saved = ok(await client.patch(SETTINGS, json=prefs))
    assert saved == {**original, **prefs}
    as_user("usr_rival", org="org_rival")
    assert ok(await client.get(SETTINGS))["response_signature"] != "Workshop team"
    as_user("usr_hr", org=ORG)
    for product, plan in (("other", "not_applicable"), ("shafaf", "team")):
        raw = dumps(
            make_event(
                type="core.entitlement.changed",
                source="https://core.test",
                subject=ORG,
                data={"org_id": ORG, "product": product, "plan": plan},
            )
        )
        assert await handle(sessionmaker, platform, HANDLERS, raw)
        if product == "other":
            assert ok(await client.get(SETTINGS)) == saved
    assert ok(await client.get(SETTINGS)) == {**saved, "plan": "team"}


@pytest.fixture
async def article(owned, client, ok, as_user, world, key, sessionmaker, platform):
    as_user("usr_sara")
    path = f"/v1/companies/{world['slugs']['Acme']}/reviews"
    created = ok(await client.post(path, json=REVIEW, headers=key()), 201)
    await moderate(client, ok)
    await go_live(sessionmaker, platform)
    (row,) = ok(await client.get(path))["items"]
    assert row["id"] == created["id"]
    as_user("usr_hr", org=ORG)
    return row["id"]


async def test_queue_filters_before_limit_and_orders_reviews_and_interviews_together(
    client, as_user, key, ok, owned, article, world, sessionmaker, platform
):
    company = f"/v1/companies/{world['slugs']['Acme']}"
    interview = {
        "stages": ["technical"],
        "duration_band": "1-2w",
        "difficulty": 3,
        "experience_rating": 4,
        "outcome": "no_offer",
        "questions": ["How did you support a new colleague?"],
        "description": "We discussed how the team works across locations.",
        "consent": REVIEW["consent"],
    }

    async def publish(author: str, collection: str, body: dict[str, Any]) -> str:
        as_user(author)
        item = ok(await client.post(f"{company}/{collection}", json=body, headers=key()), 201)
        await moderate(client, ok)
        await go_live(sessionmaker, platform)
        return str(item["id"])

    first = await publish("usr_sara", "interviews", interview)
    second = await publish("usr_other", "reviews", REVIEW)
    latest = await publish("usr_other", "interviews", interview)
    as_user("usr_hr", org=ORG)

    async def top(kind: str = "all", status: str = "unanswered") -> dict[str, Any]:
        params = {"limit": 1, "kind": kind, "status": status}
        (row,) = ok(await client.get(owned + "/reviews", params=params))["items"]
        assert {"publish_at", "published_at", "contributor_hash"}.isdisjoint(row)
        return dict(row)

    assert (await top())["id"] == latest
    assert (await top("review"))["id"] == second
    replies = []
    for field, target in [("interview_id", latest), ("review_id", second)]:
        body = {field: target, "body": "Thank you for sharing your experience with our team."}
        reply = ok(await client.post(owned + "/responses", json=body, headers=key()), 201)
        replies.append(reply["id"])
    assert (await top())["id"] == first
    assert (await top("review"))["id"] == article
    assert (await top("interview"))["id"] == first
    newest = await top(status="all")
    assert newest["id"] == latest
    assert newest["answered"] is True
    assert newest["reply"]["id"] == replies[0]
    assert (await client.delete("/v1/employer/responses/" + replies[0])).status_code == 204
    reopened = await top()
    assert reopened["id"] == latest
    assert reopened["answered"] is False
    assert reopened["reply"] is None


async def test_unpublished_reply_can_be_retracted_by_its_org_and_never_appears_publicly(
    client, as_user, key, ok, owned, article, sessionmaker, platform
):
    post = owned + "/responses"
    body = {"body": "Thanks. The new roster is available to everyone."}
    assert (await client.post(post, json=body, headers=key())).status_code == 422
    assert (
        await client.post(post, json={**body, "review_id": "rev_missing"}, headers=key())
    ).status_code == 404
    reply = ok(await client.post(post, json={**body, "review_id": article}, headers=key()), 201)
    path = "/v1/employer/responses/" + reply["id"]
    assert ok(await client.get(path))["status"] == "pending_moderation"
    assert (await client.patch(path, json=body)).status_code == 428
    assert (await client.patch(path, json=body, headers={"If-Match": '"0"'})).status_code == 412
    as_user("usr_rival", org="org_rival")
    assert (await client.get(path)).status_code == 404
    assert (await client.patch(path, json=body)).status_code == 404
    assert (await client.delete(path)).status_code == 404
    as_user("usr_hr", org=ORG)
    assert (await client.delete(path)).status_code == 204
    assert (await client.get(path)).status_code == 404
    assert (await client.patch(path, json=body)).status_code == 404
    queue = await moderate(client, ok)
    assert not queue["jobs"]
    as_user(None)
    assert ok(await client.get("/v1/reviews/" + article))["response"] is None


@pytest.mark.parametrize("action", ["edit", "delete"])
@pytest.mark.parametrize("leased", [True, False], ids=["worker", "human"])
async def test_old_decision_never_releases_edited_or_deleted_official_reply(
    client, ok, owned, article, as_user, key, action, leased
):
    original = "Thank you. We will publish an update next week."
    replacement = "Updated schedule is available in the shared calendar."
    reply = ok(
        await client.post(
            owned + "/responses", json={"review_id": article, "body": original}, headers=key()
        ),
        201,
    )
    path = "/v1/employer/responses/" + reply["id"]
    tag = (await client.get(path)).headers["etag"]
    work = "/internal/v1/moderation-jobs"
    (job,) = ok(await client.post(work + "/claim", json={"limit": 1}, headers=INTERNAL))["items"]
    assert job["texts"]["body"] == original
    result = work + "/" + job["job_id"] + "/result"
    if not leased:
        pending = ok(await client.post(result, json={"decision": "human"}, headers=INTERNAL))
        case = "/v1/moderation/cases/" + pending["case_id"]
        as_user("usr_mod1", scopes=frozenset({"shafaf.moderation:write"}))
        ok(await client.post(case + "/claim"))
        as_user("usr_hr", org=ORG)
    if action == "delete":
        assert (await client.delete(path)).status_code == 204
    else:
        draft = ok(await client.patch(path, json={"body": replacement}, headers={"If-Match": tag}))
        assert draft["status"] == "pending_moderation"
    if leased:
        receipt = ok(
            await client.post(
                result,
                json={"decision": "auto_publish", "risk_level": "low", "ai_used": True},
                headers=INTERNAL,
            )
        )
        assert receipt["case_id"] is None
    else:
        as_user("usr_mod1", scopes=frozenset({"shafaf.moderation:write"}))
        assert (await client.get(case)).status_code == 404
        assert (
            await client.post(
                case + "/decisions", json={"decision": "publish", "reason_code": "ok"}
            )
        ).status_code == 409
        assert not ok(await client.get("/v1/moderation/cases"))["items"]
    as_user(None)
    public = "/v1/reviews/" + article
    assert ok(await client.get(public))["response"] is None
    next_batch = await moderate(client, ok)
    if action == "edit":
        (check,) = next_batch["jobs"]
        assert check["texts"]["body"] == replacement
        assert ok(await client.get(public))["response"]["body"] == replacement
    else:
        assert not next_batch["jobs"]
        assert ok(await client.get(public))["response"] is None


async def test_concurrent_updates_to_one_reply_leave_a_single_reviewable_version(
    client, ok, owned, article, key
):
    reply = ok(
        await client.post(
            owned + "/responses",
            json={"review_id": article, "body": "The initial roster will be posted later."},
            headers=key(),
        ),
        201,
    )
    path = "/v1/employer/responses/" + reply["id"]
    before = await client.get(path)
    headers = {"If-Match": before.headers["etag"]}
    updates = await asyncio.gather(
        client.patch(
            path, json={"body": "The changed roster will be ready Tuesday."}, headers=headers
        ),
        client.patch(path, json={"body": "The updated roster is now available."}, headers=headers),
    )
    assert sorted(r.status_code for r in updates) == [200, 412]
    (winner,) = [ok(r) for r in updates if r.status_code == 200]
    assert winner["version"] == ok(before)["version"] + 1
    assert winner["status"] == "pending_moderation"
    assert ok(await client.get(path)) == winner
    (job,) = (await moderate(client, ok))["jobs"]
    assert job["texts"]["body"] == winner["body"]
    assert ok(await client.get("/v1/reviews/" + article))["response"]["body"] == winner["body"]


@pytest.mark.parametrize("stale", [False, True], ids=["contact-in-body", "outdated-tag"])
async def test_refused_edit_keeps_original_moderation_and_original_text(
    client, ok, owned, article, key, stale
):
    post = owned + "/responses"
    private = "Please contact the team at example@workshop.example for details."
    blocked = await client.post(post, json={"body": private, "review_id": article}, headers=key())
    assert blocked.status_code == 422
    original = "A new schedule will be posted during the team meeting."
    reply = ok(
        await client.post(post, json={"review_id": article, "body": original}, headers=key()), 201
    )
    path = "/v1/employer/responses/" + reply["id"]
    current = await client.get(path)
    value = '"draft"' if stale else current.headers["etag"]
    candidate = "Please use the revised public schedule." if stale else private
    refused = await client.patch(path, json={"body": candidate}, headers={"If-Match": value})
    assert refused.status_code == (412 if stale else 422)
    assert ok(await client.get(path)) == ok(current)
    (job,) = (await moderate(client, ok))["jobs"]
    assert job["texts"]["body"] == original
    assert ok(await client.get("/v1/reviews/" + article))["response"]["body"] == original


async def test_withdrawn_publication_consent_removes_only_the_writers_review_once(
    client, ok, as_user, sessionmaker, platform, article, world
):
    as_user(None)
    path = "/v1/reviews/" + article
    for owner, product, purpose in [
        ("usr_sara", "other", "anonymous_publication"),
        ("usr_sara", "shafaf", "unrelated"),
        ("usr_elsewhere", "shafaf", "anonymous_publication"),
        ("usr_sara", "shafaf", "anonymous_publication"),
    ]:
        assert ok(await client.get(path))["id"] == article
        raw = dumps(
            make_event(
                type="core.consent.revoked",
                source="https://core.test",
                subject=owner,
                data={"user_id": owner, "product": product, "purpose": purpose},
            )
        )
        assert await handle(sessionmaker, platform, HANDLERS, raw)
        assert not await handle(sessionmaker, platform, HANDLERS, raw)
    assert (await client.get(path)).status_code == 404
    (message,) = await events(sessionmaker, "shafaf.review.removed")
    payload = message["data"]
    assert payload["org_id"] == ORG
    assert payload["company_id"] == world["companies"]["Acme"]
    assert payload["review_id"] == article
    assert payload["rating_count"] == 0
    assert "usr_sara" not in str(message)
    assert REVIEW["pros"] not in str(payload)
