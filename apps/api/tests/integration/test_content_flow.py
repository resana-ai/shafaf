"""Reviews and interviews end to end: write, moderate, publish later, read anonymously, answer, edit, delete."""

import asyncio
import re
from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from support import INTERNAL, REVIEW, events, go_live, moderate

from shafaf_api import clock
from shafaf_api.db import system_session
from shafaf_api.models.content import Review
from shafaf_api.platform.fake import FakePlatform
from shafaf_api.settings import get_settings  # noqa: F401

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


@pytest.mark.parametrize("collection", ["interviews", "reviews"])
@pytest.mark.parametrize("work", ["queued", "leased", "claimed"])
async def test_author_replacement_retires_older_moderation(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    collection: str,
    work: str,
) -> None:
    slug = world["slugs"]["DigiNow"]
    as_user("usr_sara")
    body = (
        REVIEW
        if collection == "reviews"
        else {
            "stages": ["technical"],
            "duration_band": "1-2w",
            "difficulty": 3,
            "experience_rating": 4,
            "outcome": "no_offer",
            "questions": ["How did you support a new colleague?"],
            "description": "We discussed how the team works across locations.",
            "consent": {"terms": True, "anonymous_publication": True},
        }
    )
    created = ok(
        await client.post(f"/v1/companies/{slug}/{collection}", json=body, headers=key()), 201
    )
    path = f"/v1/{collection}/{created['id']}"
    case_url = "/v1/moderation/cases/"
    worker = "/internal/v1/moderation-jobs"
    field = "pros" if collection == "reviews" else "description"
    scopes = frozenset({"shafaf.moderation:write"})
    publish = {"decision": "publish", "reason_code": "ok"}
    if work == "leased":
        [old] = ok(await client.post(f"{worker}/claim", json={"limit": 1}, headers=INTERNAL))[
            "items"
        ]
    if work == "claimed":
        previous = await moderate(client, ok, decision="human")
        old_case = case_url + previous["results"][0]["case_id"]
        as_user("usr_mod1", scopes=scopes)
        ok(await client.post(old_case + "/claim"))
        as_user("usr_sara")
    replacement = "Our team wrote a detailed handover guide for every new colleague."
    ok(await client.patch(path, headers={"If-Match": '"1"'}, json={field: replacement}))
    if work == "leased":
        for _ in range(2):
            receipt = ok(
                await client.post(
                    f"{worker}/{old['job_id']}/result",
                    headers=INTERNAL,
                    json={"decision": "auto_publish", "risk_level": "low", "ai_used": True},
                )
            )
            assert receipt["case_id"] is None
    if work == "claimed":
        as_user("usr_mod1", scopes=scopes)
        assert (await client.get(old_case)).status_code == 404
        assert (await client.post(old_case + "/claim")).status_code == 409
        assert (await client.post(old_case + "/decisions", json=publish)).status_code == 409
        as_user("usr_sara")
    [entry] = ok(await client.get("/v1/me/contributions"))[collection]
    assert entry["status"] == "pending_moderation"
    assert entry[field] == replacement
    current = await moderate(client, ok, decision="human")
    [job] = current["jobs"]
    assert job["kind"] == "edit"
    assert job["texts"][field] == replacement
    active = case_url + current["results"][0]["case_id"]
    as_user("usr_mod1", scopes=scopes)
    assert ok(await client.get(case_url.rstrip("/")))["open_total"] == 1
    ok(await client.post(active + "/claim"))
    as_user("usr_sara")
    assert (await client.delete(path)).status_code == 204
    as_user("usr_mod1", scopes=scopes)
    assert (await client.post(active + "/decisions", json=publish)).status_code == 409
    assert ok(await client.get(case_url.rstrip("/")))["open_total"] == 0
    as_user(None)
    assert (await client.get(path)).status_code == 404


async def test_interview_edit_is_private_versioned_and_keeps_its_original_consent(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
) -> None:
    slug = world["slugs"]["DigiNow"]
    as_user("usr_sara")
    body = {
        "stages": ["technical"],
        "duration_band": "1-2w",
        "difficulty": 3,
        "experience_rating": 4,
        "outcome": "no_offer",
        "questions": ["How did you support a new colleague?"],
        "description": "We discussed how the team works across locations.",
        "consent": {"terms": True, "anonymous_publication": True},
    }
    created = ok(
        await client.post(f"/v1/companies/{slug}/interviews", json=body, headers=key()), 201
    )
    path = f"/v1/interviews/{created['id']}"

    async def mine() -> list[dict[str, Any]]:
        return list(ok(await client.get("/v1/me/contributions"))["interviews"])

    first = (await mine())[0]
    assert first["id"] == created["id"]
    assert first["can_edit"] is True
    assert first["experience_rating"] == 4
    version = {"If-Match": f'"{first["version"]}"'}
    patch = {"description": "We worked through the handoff in pairs.", "difficulty": 2}
    assert (await client.patch(path, json=patch)).status_code == 428
    as_user("usr_other")
    assert await mine() == []
    assert (await client.patch(path, json=patch, headers=version)).status_code == 404
    as_user("usr_sara", scopes=frozenset({"shafaf.contributions:read"}))
    assert (await mine())[0]["can_edit"] is False
    assert (await client.patch(path, json=patch, headers=version)).status_code == 403
    as_user("usr_sara")
    for invalid in ({"questions": ["why"]}, {"questions": ["x" * 601]}, {"outcome": "offer"}):
        assert (await client.patch(path, json=invalid, headers=version)).status_code == 422
    assert (await mine())[0] == first
    edits = await asyncio.gather(
        client.patch(path, json=patch, headers=version),
        client.patch(path, json={**patch, "difficulty": 5}, headers=version),
    )
    assert sorted(r.status_code for r in edits) == [200, 412]
    accepted = ok(next(r for r in edits if r.status_code == 200))
    assert (await client.patch(path, json={"difficulty": 1}, headers=version)).status_code == 412
    saved = (await mine())[0]
    assert saved["version"] == first["version"] + 1
    assert saved["description"] == patch["description"]
    assert saved["difficulty"] == accepted["difficulty"]
    assert saved["questions"] == body["questions"]
    assert saved["status"] == "pending_moderation"
    assert saved["outcome"] == body["outcome"]
    assert (await client.get(path)).status_code == 404


async def test_replacing_scheduled_review_waits_for_a_new_decision_and_delay(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    sessionmaker: Any,
) -> None:
    slug = world["slugs"]["DigiNow"]
    as_user("usr_sara")
    created = ok(
        await client.post(f"/v1/companies/{slug}/reviews", json=REVIEW, headers=key()), 201
    )
    path = f"/v1/reviews/{created['id']}"
    await moderate(client, ok)
    [scheduled] = ok(await client.get("/v1/me/contributions"))["reviews"]
    assert scheduled["status"] == "scheduled"
    replacement = "We practised a new release checklist together at every handover."
    ok(await client.patch(path, headers={"If-Match": '"1"'}, json={"pros": replacement}))
    await go_live(sessionmaker)
    as_user(None)
    assert (await client.get(path)).status_code == 404
    assert await events(sessionmaker, "shafaf.review.published") == []
    as_user("usr_sara")
    [updated] = ok(await client.get("/v1/me/contributions"))["reviews"]
    assert updated["status"] == "pending_moderation"
    assert updated["version"] == 2
    no_change = ok(
        await client.patch(path, headers={"If-Match": '"2"'}, json={"pros": replacement})
    )
    assert no_change["version"] == 2
    [job] = (await moderate(client, ok))["jobs"]
    assert job["texts"]["pros"] == replacement
    as_user(None)
    assert (await client.get(path)).status_code == 404
    await go_live(sessionmaker)
    assert ok(await client.get(path))["pros"] == replacement
    assert len(await events(sessionmaker, "shafaf.review.published")) == 1


def _assert_public_review(item: dict[str, Any], expected_id: str) -> None:
    # The opaque ID may contain T0 or a four-digit year. Check it against the
    # receipt, then inspect all other fields (including nested values).
    assert item["id"] == expected_id
    text = str({key: value for key, value in item.items() if key != "id"})
    assert not re.search(r"\d{4}-\d{2}-\d{2}|\d{8}[Tt ]\d{2}", text)
    for forbidden in (
        "contributor",
        "created_at",
        "updated_at",
        "publish_at",
        "published_at",
        "user_id",
        "usr_sara",
        "hash",
        "2026",
    ):
        assert forbidden not in text, forbidden


def test_public_review_time_check_distinguishes_the_receipt_from_private_values() -> None:
    receipt = "rev_DX8T0M2026"
    item = {"id": receipt, "season": "زمستان ۱۴۰۵"}
    _assert_public_review(item, receipt)
    with pytest.raises(AssertionError):
        _assert_public_review(item, "rev_other")
    for leak in (
        "2001-01-02T01:25:00Z",
        "2099-12-30T23:59:59+03:30",
        "20271230T110000",
        "usr_sara",
    ):
        with pytest.raises(AssertionError):
            _assert_public_review({**item, "notes": [{"value": leak}]}, receipt)


async def test_review_is_scheduled_then_published_with_a_season_and_no_author_or_time(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    sessionmaker: Any,
    platform: FakePlatform,
) -> None:
    slug = world["slugs"]["DigiNow"]
    as_user("usr_sara")
    created = ok(
        await client.post(f"/v1/companies/{slug}/reviews", json=REVIEW, headers=key()), 201
    )
    assert created["status"] == "pending_moderation"
    as_user(None)
    assert (
        ok(await client.get(f"/v1/companies/{slug}/reviews"))["items"] == []
    )  # nothing is public before moderation and the delay
    as_user("usr_sara")
    verdict = await moderate(client, ok)
    assert verdict["results"][0]["case_status"] == "decided"
    mine = ok(await client.get("/v1/me/contributions"))["reviews"][0]
    assert mine["status"] == "scheduled"
    assert (
        ok(await client.get("/v1/me/access"))["level"] == "full"
    )  # a review that passed moderation opens full access
    await go_live(sessionmaker, platform)
    as_user(None)
    page = ok(await client.get(f"/v1/companies/{slug}/reviews"))["items"]
    assert len(page) == 1
    _assert_public_review(page[0], created["id"])
    assert re.search(r"[آ-ی]+ ۱۴۰۵", page[0]["season"] or "")
    assert page[0]["season"].endswith("۱۴۰۵")
    published = await events(sessionmaker, "shafaf.review.published")
    assert len(published) == 1
    assert published[0]["data"]["company_id"] == world["companies"]["DigiNow"]
    assert set(published[0]["data"]) == {"review_id", "kind", "company_id", "rating_count"}


async def test_small_company_reviews_drop_role_and_tenure(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    sessionmaker: Any,
) -> None:
    slug = world["slugs"]["TinyStartup"]  # 10-19 people
    as_user("usr_sara")
    ok(await client.post(f"/v1/companies/{slug}/reviews", json=REVIEW, headers=key()), 201)
    await moderate(client, ok)
    await go_live(sessionmaker)
    as_user(None)
    item = ok(await client.get(f"/v1/companies/{slug}/reviews"))["items"][0]
    assert item["role_family"] is None
    assert item["tenure_band"] is None


async def test_hidden_review_context_cannot_be_reconstructed_by_filter_or_export(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    sessionmaker: Any,
) -> None:
    import csv
    import io

    slug, cid = world["slugs"]["Acme"], world["companies"]["Acme"]
    path = f"/v1/companies/{slug}/reviews"
    as_user("usr_sara")
    item = ok(await client.post(path, json=REVIEW, headers=key()), 201)
    await moderate(client, ok)
    await go_live(sessionmaker)
    as_user(None)
    detail = ok(await client.get(f"/v1/reviews/{item['id']}"))
    assert detail["employment_status"] is None
    assert detail["role_family"] is None
    assert detail["tenure_band"] is None
    assert detail["pros"] == REVIEW["pros"]
    for query in (
        {"employment_status": "former"},
        {"role_family": "software"},
        {"employment_status": "current"},
    ):
        page = ok(await client.get(path, params=query))
        assert not page["items"]
        assert page["next_cursor"] is None
    scopes = frozenset({"shafaf.employer:read", "shafaf.employer:write"})
    as_user("usr_hr", org="org_acme", scopes=scopes)
    claim = ok(
        await client.post(
            "/v1/employer/claims", json={"company_id": cid, "email": "hr@acme.example"}
        ),
        201,
    )
    ok(await client.post(f"/v1/employer/claims/{claim['id']}/confirm", json={"code": "123456"}))
    employer = f"/v1/employer/companies/{cid}"
    visible = ok(await client.get(f"{employer}/reviews"))["items"]
    assert len(visible) == 1
    assert visible[0]["employment_status"] is None
    assert visible[0]["role_family"] is None
    assert visible[0]["tenure_band"] is None
    data = ok(await client.get(f"{employer}/stats"))
    assert data["review_count"] is None
    assert data["ratings"] == {}
    assert data["reply_rate"] is None
    assert data["median_reply_hours"] is None
    export = await client.get(f"{employer}/stats/export")
    assert export.status_code == 200
    rows = dict(row for row in csv.reader(io.StringIO(export.text)) if row)
    assert rows["review_count_bucket"] == "1-2"
    assert "review_count" not in rows
    assert all(
        value not in export.text
        for value in ("usr_sara", item["id"], "software", "former", REVIEW["pros"])
    )


async def test_matching_context_threshold_counts_people_before_pagination_and_rechecks_withdrawal(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    sessionmaker: Any,
) -> None:
    path = f"/v1/companies/{world['slugs']['DigiNow']}/reviews"
    ids = []
    for index in range(4):
        as_user(f"usr_review_{index}")
        body = {**REVIEW, "tenure_band": "5+" if index == 3 else None}
        ids.append(ok(await client.post(path, json=body, headers=key()), 201)["id"])
    await moderate(client, ok)
    await go_live(sessionmaker)
    as_user(None)
    query = {"role_family": "software", "employment_status": "former"}
    page = ok(await client.get(path, params={**query, "limit": 1}))
    assert page["next_cursor"]
    assert page["items"][0]["role_family"] == "software"
    assert {row["id"] for row in ok(await client.get(path, params=query))["items"]} == set(ids[:3])
    singleton = ok(await client.get(f"/v1/reviews/{ids[3]}"))
    assert singleton["employment_status"] is None
    async with system_session(sessionmaker) as session:
        source = await session.get(Review, ids[2])
        source.status = "withdrawn"
    assert not ok(await client.get(path, params=query))["items"]
    assert ok(await client.get(f"/v1/reviews/{ids[0]}"))["role_family"] is None


async def test_without_a_model_the_review_waits_for_a_person_and_the_author_is_told_the_code(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    platform: FakePlatform,
    sessionmaker: Any,
) -> None:
    slug = world["slugs"]["DigiNow"]
    as_user("usr_sara")
    created = ok(
        await client.post(f"/v1/companies/{slug}/reviews", json=REVIEW, headers=key()), 201
    )
    await moderate(client, ok, decision="human", ai_used=False, categories=[])
    assert (
        ok(await client.get("/v1/me/contributions"))["reviews"][0]["status"] == "pending_moderation"
    )
    as_user("usr_mod1", scopes=frozenset({"shafaf.moderation:write"}))
    cases = ok(await client.get("/v1/moderation/cases"))["items"]
    assert len(cases) == 1
    assert cases[0]["ai_unavailable"] is True
    assert "contributor" not in str(cases[0])
    detail = ok(await client.get(f"/v1/moderation/cases/{cases[0]['id']}"))
    assert "contributor" not in str(detail)
    assert detail["texts"]["pros"]["text"].startswith("محیط کار")
    # a moderator asks for a change: the author is told the policy code, never the text
    ok(
        await client.post(
            f"/v1/moderation/cases/{cases[0]['id']}/decisions",
            json={"decision": "needs_changes", "reason_code": "identifying_detail"},
        )
    )
    as_user("usr_sara")
    assert ok(await client.get("/v1/me/contributions"))["reviews"][0]["status"] == "needs_changes"
    note = platform.notifications[-1]
    assert note["kind"] == "shafaf.content.needs_changes"
    assert "identifying_detail" in note["body"]["fa"]
    assert "محیط" not in str(note)
    # the author edits and resubmits; a person approves
    edited = await client.patch(
        f"/v1/reviews/{created['id']}",
        json={"cons": "حقوق گاهی چند روز دیرتر پرداخت می‌شد و مرخصی‌ها سخت‌گیرانه بود."},
        headers={"If-Match": '"1"'},
    )
    assert edited.status_code == 200, edited.text
    await moderate(client, ok, decision="human", ai_used=False)
    as_user("usr_mod1", scopes=frozenset({"shafaf.moderation:write"}))
    case = ok(await client.get("/v1/moderation/cases"))["items"][0]
    ok(
        await client.post(
            f"/v1/moderation/cases/{case['id']}/decisions",
            json={"decision": "publish", "reason_code": "ok"},
        )
    )
    await go_live(sessionmaker, platform)
    as_user(None)
    assert len(ok(await client.get(f"/v1/companies/{slug}/reviews"))["items"]) == 1


async def test_personal_data_is_refused_at_write_and_a_moderator_can_only_mask_it(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
) -> None:
    slug = world["slugs"]["DigiNow"]
    as_user("usr_sara")
    leaky = {
        **REVIEW,
        "pros": "با آقای رضا احمدی تماس بگیرید ۰۹۱۲۳۴۵۶۷۸۹ تا توضیح بدهد؛ همکاران خوب و حرفه‌ای بودند.",
    }
    refused = await client.post(f"/v1/companies/{slug}/reviews", json=leaky, headers=key())
    assert refused.status_code == 422
    assert refused.json()["type"].endswith("/pii-blocked")
    preview = ok(
        await client.post(
            "/v1/reviews/preview", json={"pros": leaky["pros"], "cons": REVIEW["cons"]}
        )
    )
    assert preview["blocking"]
    assert "09123456789" not in preview["masked_preview"]
    assert "۰۹۱۲۳۴۵۶۷۸۹" not in preview["masked_preview"]
    assert preview["rewrite"] is None
    assert preview["ai_available"] is False


async def test_employer_members_cannot_review_or_vote_for_their_own_company_and_one_review_per_year(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    sessionmaker: Any,
    platform: FakePlatform,
) -> None:
    from shafaf_api.ids import new_id
    from shafaf_api.models.employer import EmployerAccount

    slug, cid = world["slugs"]["Acme"], world["companies"]["Acme"]
    async with system_session(sessionmaker) as session:
        session.add(
            EmployerAccount(
                id=new_id("eac"),
                company_id=cid,
                org_id="org_acme",
                user_id="usr_hr",
                role="owner",
                verification_method="manual",
                verified_at=clock.now(),
                tenant_id="org_acme",
            )
        )
    as_user("usr_hr")
    blocked = await client.post(f"/v1/companies/{slug}/reviews", json=REVIEW, headers=key())
    assert blocked.status_code == 403
    assert blocked.json()["type"].endswith("/self-review-forbidden")
    as_user("usr_sara")
    ok(await client.post(f"/v1/companies/{slug}/reviews", json=REVIEW, headers=key()), 201)
    second = await client.post(f"/v1/companies/{slug}/reviews", json=REVIEW, headers=key())
    assert second.status_code == 409
    assert second.json()["type"].endswith("/contribution-limit-reached")
    await moderate(client, ok)
    await go_live(sessionmaker, platform)
    review_id = (await events(sessionmaker, "shafaf.review.published"))[0]["data"]["review_id"]
    as_user("usr_hr")
    vote = await client.put(f"/v1/reviews/{review_id}/vote")
    assert vote.status_code == 403
    assert vote.json()["type"].endswith("/self-review-forbidden")
    as_user("usr_other")
    assert ok(await client.put(f"/v1/reviews/{review_id}/vote"))["status"] == "voted"
    as_user(None)
    assert (
        ok(await client.get(f"/v1/reviews/{review_id}"))["helpful"] == "1-2"
    )  # a range, never a count
    as_user("usr_other")
    assert (await client.delete(f"/v1/reviews/{review_id}/vote")).status_code == 204
    as_user(None)
    assert ok(await client.get(f"/v1/reviews/{review_id}"))["helpful"] == "0"


async def test_official_reply_one_per_review_through_moderation_and_the_label_on_edit(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    sessionmaker: Any,
    platform: FakePlatform,
) -> None:
    from shafaf_api.ids import new_id
    from shafaf_api.models.employer import EmployerAccount

    slug, cid = world["slugs"]["Acme"], world["companies"]["Acme"]
    async with system_session(sessionmaker) as session:
        company = await session.get(
            __import__("shafaf_api.models.public", fromlist=["Company"]).Company, cid
        )
        company.claim_status, company.managed_by_org_id = "claimed", "org_acme"
        session.add(
            EmployerAccount(
                id=new_id("eac"),
                company_id=cid,
                org_id="org_acme",
                user_id="usr_hr",
                role="owner",
                verification_method="manual",
                verified_at=clock.now(),
                tenant_id="org_acme",
            )
        )
        session.add(
            EmployerAccount(
                id=new_id("eac"),
                company_id=cid,
                org_id="org_acme",
                user_id="usr_hr2",
                role="editor",
                verification_method="manual",
                verified_at=clock.now(),
                tenant_id="org_acme",
            )
        )
    as_user("usr_sara")
    ok(await client.post(f"/v1/companies/{slug}/reviews", json=REVIEW, headers=key()), 201)
    await moderate(client, ok)
    await go_live(sessionmaker, platform)
    review_id = (await events(sessionmaker, "shafaf.review.published"))[0]["data"]["review_id"]
    published = (await events(sessionmaker, "shafaf.review.published"))[0]["data"]
    assert published["org_id"] == "org_acme"
    # a stranger organisation cannot reply
    as_user("usr_rival", org="org_rival")
    forbidden = await client.post(
        f"/v1/employer/companies/{cid}/responses",
        json={"review_id": review_id, "body": "ممنون از شما بابت بازخورد"},
        headers=key(),
    )
    assert forbidden.status_code == 403
    assert forbidden.json()["type"].endswith("/company-not-managed")
    as_user("usr_hr2", org="org_acme")
    queue = ok(await client.get(f"/v1/employer/companies/{cid}/reviews"))["items"]
    assert len(queue) == 1
    assert "contributor" not in str(queue)
    assert queue[0]["answered"] is False
    reply = ok(
        await client.post(
            f"/v1/employer/companies/{cid}/responses",
            json={
                "review_id": review_id,
                "body": "ممنون از شما؛ از مهر ۱۴۰۵ پرداخت حقوق به روز پنجم منتقل شده است.",
                "signature": "تیم منابع انسانی",
            },
            headers=key(),
        ),
        201,
    )
    assert reply["status"] == "pending_moderation"
    again = await client.post(
        f"/v1/employer/companies/{cid}/responses",
        json={"review_id": review_id, "body": "پاسخ دوم برای همین نظر است"},
        headers=key(),
    )
    assert again.status_code == 409
    assert again.json()["type"].endswith("/response-exists")
    as_user(None)
    assert (
        ok(await client.get(f"/v1/reviews/{review_id}"))["response"] is None
    )  # not public before moderation
    as_user("usr_sara")
    await moderate(client, ok)
    as_user(None)
    shown = ok(await client.get(f"/v1/reviews/{review_id}"))["response"]
    assert shown["signature"] == "تیم منابع انسانی"
    assert shown["edited"] is False
    assert "contributor" not in str(shown)
    as_user("usr_other")
    report = {"target_type": "response", "target_id": shown["id"], "reason": "spam"}
    assert ok(await client.post("/v1/content-reports", json=report), 201)["status"] == "open"
    duplicate = await client.post("/v1/content-reports", json=report)
    assert duplicate.status_code == 409
    assert duplicate.json()["type"].endswith("/duplicate-report")
    # Reporting the reply must not count as reporting the original review.
    parent = {**report, "target_type": "review", "target_id": review_id}
    assert ok(await client.post("/v1/content-reports", json=parent), 201)["status"] == "open"


async def test_deleting_a_published_review_emits_removed_and_updates_the_rating_cache(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    sessionmaker: Any,
    platform: FakePlatform,
) -> None:
    slug = world["slugs"]["DigiNow"]
    for index, user in enumerate(("usr_a", "usr_b", "usr_c")):
        as_user(user)
        ok(
            await client.post(
                f"/v1/companies/{slug}/reviews",
                json={**REVIEW, "ratings": {**REVIEW["ratings"], "overall": 3 + index % 3}},
                headers=key(),
            ),
            201,
        )
    await moderate(client, ok)
    await go_live(sessionmaker, platform)
    as_user(None)
    assert (
        ok(await client.get(f"/v1/companies/{slug}/ratings"))["ratings"]["overall"] > 0
    )  # three reviews: the rating shows
    as_user("usr_a")
    mine = ok(await client.get("/v1/me/contributions"))["reviews"][0]
    assert (await client.delete(f"/v1/reviews/{mine['id']}")).status_code == 204
    removed = await events(sessionmaker, "shafaf.review.removed")
    assert len(removed) == 1
    assert removed[0]["data"]["review_id"] == mine["id"]
    assert removed[0]["data"]["rating_count"] == 2
    as_user(None)
    assert (
        "overall" not in ok(await client.get(f"/v1/companies/{slug}/ratings"))["ratings"]
    )  # two reviews are under the threshold again
    async with system_session(sessionmaker) as session:
        assert (
            await session.scalar(select(Review.status).where(Review.id == mine["id"]))
        ) == "withdrawn"
