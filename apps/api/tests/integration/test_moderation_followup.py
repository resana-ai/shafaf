"""Publication, corrections and time-limited adjudication with synthetic parties and a local inbox."""

from datetime import timedelta

import pytest
from support import REVIEW, go_live, moderate

from shafaf_api import clock
from shafaf_api.db import system_session
from shafaf_api.jobs.retention import clean
from shafaf_api.models.content import Review
from shafaf_api.models.moderation import TakedownRequest
from shafaf_api.models.public import Company
from shafaf_api.services import takedown
from shafaf_api.settings import get_settings

pytestmark = [pytest.mark.anyio, pytest.mark.integration]
MOD = frozenset({"shafaf.moderation:write"})
REQUESTS = "/v1/takedown-requests"
QUEUE = "/v1/moderation/takedowns"


@pytest.fixture
async def public_review(client, ok, key, sessionmaker, world, platform):
    reviews = f"/v1/companies/{world['slugs']['DigiNow']}/reviews"
    original = ok(await client.post(reviews, json=REVIEW, headers=key()), 201)
    await moderate(client, ok)
    await go_live(sessionmaker, platform)
    (item,) = ok(await client.get(reviews))["items"]
    assert item["id"] == original["id"]
    return item["id"]


async def test_duplicate_company_page_moves_reviews_preserves_old_urls_and_is_searchable_by_alias(
    public_review, client, ok, as_user, world, sessionmaker
):
    queue = "/v1/moderation/company-suggestions"
    suggestions = []
    for n in range(3):
        data = {"name_fa": f"کارگاه گروه {n}", "name_en": f"Workshop {n}", "city": "shiraz"}
        suggestion = ok(await client.post("/v1/company-suggestions", json=data), 202)
        suggestions.append(suggestion["id"])
    assert (await client.get(queue)).status_code == 403
    as_user("usr_mod1", scopes=MOD)
    rows = ok(await client.get(queue))["items"]
    assert {r["id"] for r in rows} == set(suggestions)
    assert all("suggested_by_hash" not in r and "contributor_hash" not in r for r in rows)

    async def decide(index: int, decision: str, **extra: str):
        return await client.post(
            f"{queue}/{suggestions[index]}/decisions", json={"decision": decision, **extra}
        )

    assert (await decide(1, "merge", merge_into="cmp_missing")).status_code == 404
    new = ok(await decide(0, "approve", industry="software", size_band="20-49"))
    assert new["status"] == "approved"
    assert new["company_id"]
    assert ok(await decide(1, "merge", merge_into=new["company_id"]))["status"] == "merged"
    assert ok(await decide(2, "reject"))["status"] == "rejected"
    assert (await decide(2, "approve")).status_code == 404
    assert not ok(await client.get(queue))["items"]

    route = "/v1/moderation/companies/merge"
    source = world["companies"]["DigiNow"]
    target = new["company_id"]

    async def merge(src: str, dst: str):
        return await client.post(route, json={"source_id": src, "target_id": dst})

    assert (await merge(source, source)).status_code == 422
    assert (await merge("cmp_missing", target)).status_code == 404
    result = ok(await merge(source, target))
    assert result["company_id"] == target
    as_user(None)
    redirect = await client.get("/v1/companies/" + world["slugs"]["DigiNow"])
    assert redirect.status_code == 301
    assert redirect.headers["location"] == "/v1/companies/" + result["slug"]
    (fresh,) = ok(await client.get(redirect.headers["location"] + "/reviews"))["items"]
    assert fresh["id"] == public_review
    (match,) = ok(await client.get("/v1/companies", params={"q": "DigiNow", "city": "shiraz"}))[
        "items"
    ]
    assert match["id"] == target
    async with system_session(sessionmaker) as db:
        assert (await db.get(Company, source)).merged_into == target
        assert (await db.get(Review, public_review)).company_id == target


@pytest.fixture
async def complaint(client, as_user, public_review, ok):
    as_user(None)
    contact = "reporting@example.org"
    challenge = ok(await client.post(REQUESTS + "/contact", json={"contact": contact}), 202)
    result = ok(
        await client.post(
            REQUESTS,
            json={
                "target_type": "review",
                "target_id": public_review,
                "requester_type": "individual",
                "requester_name": "Example reporter",
                "contact": contact,
                "challenge": challenge["challenge"],
                "code": "123456",
                "legal_basis": "personal_data",
                "statement": "Please review the reference to a team contact.",
            },
        ),
        201,
    )
    return result["id"], {"X-Requester-Token": result["token"]}


async def test_unanswered_notice_deadlines_close_and_clear_the_contact_but_keep_the_outcome(
    client, ok, as_user, public_review, complaint, sessionmaker
):
    key, requester = complaint
    path = f"{REQUESTS}/{key}"
    action = f"{QUEUE}/{key}/decisions"

    async def tick() -> dict[str, int]:
        async with system_session(sessionmaker) as db:
            return await takedown.sla_tick(db)

    clock.travel(timedelta(hours=25))
    assert (await tick())["ack_overdue"] == 1
    as_user("usr_mod1", scopes=MOD)
    (request,) = ok(await client.get(QUEUE, params={"state": "received"}))["items"]
    assert request["id"] == key
    assert "requester_name" not in request
    assert "contact" not in request
    ack = {"action": "acknowledge", "interim_hide": True}
    assert ok(await client.post(action, json=ack))["state"] == "author_notified"
    assert (await client.post(action, json=ack)).status_code == 409
    as_user("usr_mod2", scopes=MOD)
    ruling = {
        "action": "decide",
        "decision": "edit_requested",
        "reason_code": "clarify",
        "text": "Clarify attribution.",
    }
    assert (await client.post(action, json={"action": "decide"})).status_code == 422
    assert (await client.post(action, json=ruling)).status_code == 409
    clock.travel(timedelta(days=7))
    assert (await tick())["changed"] == 1
    assert (await tick())["changed"] == 0
    as_user("usr_sara")
    response = {"explanation": "I can explain the original wording."}
    assert (await client.post(path + "/author-responses", json=response)).status_code == 409
    as_user("usr_mod2", scopes=MOD)
    decided = ok(await client.post(action, json=ruling))
    assert decided["state"] == "decided"
    assert decided["decision"] == "edit_requested"
    assert (await client.post(action, json=ruling)).status_code == 409
    async with system_session(sessionmaker) as db:
        assert (await db.get(Review, public_review)).status == "needs_changes"
        assert (await db.get(TakedownRequest, key)).requester_contact_enc
    assert not (await clean(sessionmaker, get_settings()))["requester_data_erased"]
    clock.travel(timedelta(days=31))
    assert (await tick())["changed"] == 1
    assert not ok(await client.get(QUEUE))["items"]
    as_user(None)
    assert (
        await client.post(path + "/appeals", json=response, headers=requester)
    ).status_code == 409
    for expected in (1, 0):
        assert (await clean(sessionmaker, get_settings()))["requester_data_erased"] == expected
    public = ok(await client.get(path, headers=requester))
    assert public["state"] == "closed"
    assert public["decision_text"] == ruling["text"]
    assert all(set(entry) == {"event", "at"} for entry in public["history"])
    assert [entry["event"] for entry in public["history"]][-2:] == [
        "closed",
        "requester_data_erased",
    ]
    async with system_session(sessionmaker) as db:
        row = await db.get(TakedownRequest, key)
        assert row.requester_contact_enc is None
        assert row.requester_name_enc is None


async def test_author_appeal_needs_a_third_reader_and_only_requested_categories_are_masked(
    client, ok, as_user, public_review, complaint, sessionmaker
):
    key, requester = complaint
    path = f"{REQUESTS}/{key}"
    action = f"{QUEUE}/{key}/decisions"
    async with system_session(sessionmaker) as db:
        target = await db.get(Review, public_review)
        target.pros = "Friendly team. Team address team@example.org."
    as_user("usr_mod1", scopes=MOD)
    ok(await client.post(action, json={"action": "acknowledge", "interim_hide": True}))
    explanation = {"explanation": "The team address can be removed."}
    as_user("usr_other")
    assert (await client.post(path + "/author-responses", json=explanation)).status_code == 404
    as_user("usr_sara")
    ok(await client.post(path + "/author-responses", json=explanation))
    as_user("usr_mod2", scopes=MOD)
    ruling = {
        "action": "decide",
        "decision": "partial_mask",
        "reason_code": "personal_data",
        "text": "Remove the email, keep the review.",
    }
    assert ok(await client.post(action, json=ruling))["state"] == "decided"
    async with system_session(sessionmaker) as db:
        review = await db.get(Review, public_review)
        assert review.status == "published"
        assert "Friendly team" in review.pros
        assert "team@example.org" not in review.pros
        assert "team@example.org" not in review.search_text
    as_user("usr_other")
    assert (await client.post(path + "/appeals", json=explanation)).status_code == 404
    as_user("usr_sara")
    assert ok(await client.post(path + "/appeals", json=explanation))["state"] == "appealed"
    for reader in ["usr_mod1", "usr_mod2"]:
        as_user(reader, scopes=MOD)
        assert (await client.post(action, json=ruling)).status_code == 403
    as_user("usr_mod3", scopes=MOD)
    verdict = {**ruling, "decision": "keep", "text": "Retain the redacted version."}
    assert ok(await client.post(action, json=verdict))["decision"] == "keep"
    as_user(None)
    result = ok(await client.get(path, headers=requester))
    assert "author_response" not in result
    assert "first_moderator" not in result
    assert result["decision_text"] == verdict["text"]
