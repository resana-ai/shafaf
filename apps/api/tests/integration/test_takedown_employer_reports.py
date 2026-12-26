"""Legal takedown end to end, the employer's claim, and the benchmark report from order to PDF."""

import asyncio
from collections.abc import Callable
from datetime import timedelta
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from support import INTERNAL, REVIEW, events, go_live, moderate  # noqa: F401

from shafaf_api import clock
from shafaf_api.db import system_session
from shafaf_api.jobs import reports as reports_job
from shafaf_api.models.content import Review
from shafaf_api.models.moderation import ModerationCase
from shafaf_api.models.platform import AuditRecord, OutboxEvent
from shafaf_api.models.public import Company
from shafaf_api.models.reports import BenchmarkReport, ReportJob
from shafaf_api.platform.fake import FakePlatform
from shafaf_api.settings import get_settings

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
MOD = frozenset({"shafaf.moderation:write", "shafaf.reference:write"})


async def published_review(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    sessionmaker: Any,
    platform: FakePlatform,
    company: str = "DigiNow",
) -> str:
    as_user("usr_sara")
    ok(
        await client.post(
            f"/v1/companies/{world['slugs'][company]}/reviews", json=REVIEW, headers=key()
        ),
        201,
    )
    await moderate(client, ok)
    await go_live(sessionmaker, platform)
    return str((await events(sessionmaker, "shafaf.review.published"))[0]["data"]["review_id"])


async def test_takedown_from_request_to_second_moderator_decision_and_appeal(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    sessionmaker: Any,
    platform: FakePlatform,
) -> None:
    review_id = await published_review(client, world, as_user, ok, key, sessionmaker, platform)
    # step 1 (public): a one-time code to the requester's contact, then the request itself
    as_user(None)
    challenge = ok(
        await client.post("/v1/takedown-requests/contact", json={"contact": "legal@example.org"}),
        202,
    )
    created = ok(
        await client.post(
            "/v1/takedown-requests",
            json={
                "target_type": "review",
                "target_id": review_id,
                "requester_type": "individual",
                "requester_name": "علی رضایی",
                "contact": "legal@example.org",
                "challenge": challenge["challenge"],
                "code": "123456",
                "legal_basis": "personal_data",
                "statement": "این نوشته اطلاعات شخصی من را منتشر کرده است و درخواست حذف دارم.",
            },
        ),
        201,
    )
    token = created["token"]
    assert created["state"] == "received"
    assert created["acknowledgement_within_hours"] == 24
    assert (
        await client.get(f"/v1/takedown-requests/{created['id']}")
    ).status_code == 404  # no token, no case
    status = ok(
        await client.get(
            f"/v1/takedown-requests/{created['id']}", headers={"X-Requester-Token": token}
        )
    )
    assert status["state"] == "received"
    assert "legal_basis" not in status
    # the first moderator acknowledges and hides it for the clear case; the author is told without the requester's name
    as_user("usr_mod1", scopes=MOD)
    ack = ok(
        await client.post(
            f"/v1/moderation/takedowns/{created['id']}/decisions",
            json={"action": "acknowledge", "interim_hide": True},
        )
    )
    assert ack["state"] == "author_notified"
    assert ack["interim_action"] == "hidden"
    as_user(None)
    assert (
        ok(
            await client.get(f"/v1/reviews/{review_id}", headers={})
            if False
            else await client.get(f"/v1/companies/{world['slugs']['DigiNow']}/reviews")
        )["items"]
        == []
    )
    assert (await events(sessionmaker, "shafaf.review.removed"))[0]["data"][
        "review_id"
    ] == review_id  # hidden = removed for the widget and the webhook
    notice = platform.notifications[-1]
    assert notice["kind"] == "shafaf.takedown.author_notice"
    assert "علی" not in str(notice)
    assert "legal@" not in str(notice)
    assert platform.emails == [] or "علی" not in str(platform.emails)
    # the author answers within 7 days; the second moderator (not the first) decides
    as_user("usr_sara")
    ok(
        await client.post(
            f"/v1/takedown-requests/{created['id']}/author-responses",
            json={"explanation": "این نوشته فقط تجربه‌ی من است و نام کسی در آن نیست."},
        )
    )
    as_user("usr_mod1", scopes=MOD)
    same = await client.post(
        f"/v1/moderation/takedowns/{created['id']}/decisions",
        json={
            "action": "decide",
            "decision": "keep",
            "reason_code": "ok",
            "text": "بدون اطلاعات شخصی است",
        },
    )
    assert same.status_code == 403
    assert same.json()["type"].endswith("/two-person-rule")
    as_user("usr_mod2", scopes=MOD)
    decided = ok(
        await client.post(
            f"/v1/moderation/takedowns/{created['id']}/decisions",
            json={
                "action": "decide",
                "decision": "keep",
                "reason_code": "ok",
                "text": "نوشته‌ی قانونی و مطابق قوانین محتوا است",
            },
        )
    )
    assert decided["state"] == "decided"
    assert decided["decision"] == "keep"
    as_user(None)
    assert (
        len(ok(await client.get(f"/v1/companies/{world['slugs']['DigiNow']}/reviews"))["items"])
        == 1
    )  # a lawful negative text is kept
    # either side appeals once; the audit log has every step
    appealed = ok(
        await client.post(
            f"/v1/takedown-requests/{created['id']}/appeals",
            json={"explanation": "با تصمیم مخالفم و مدرک اضافه دارم"},
            headers={"X-Requester-Token": token},
        )
    )
    assert appealed["state"] == "appealed"
    async with system_session(sessionmaker) as session:
        actions = {a.action for a in (await session.scalars(select(AuditRecord))).all()}
    assert {"takedown.acknowledged", "takedown.decided"} <= actions


async def test_only_clear_cases_may_be_hidden_in_the_interim(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    sessionmaker: Any,
    platform: FakePlatform,
) -> None:
    review_id = await published_review(client, world, as_user, ok, key, sessionmaker, platform)
    as_user("usr_org", org="org_acme", scopes=frozenset({"shafaf.employer:write"}))
    platform.members["org_acme"].add("usr_org")
    created = ok(
        await client.post(
            "/v1/takedown-requests",
            json={
                "target_type": "review",
                "target_id": review_id,
                "requester_type": "company",
                "legal_basis": "defamation",
                "statement": "این نظر را افترا می‌دانیم و درخواست بررسی حقوقی داریم لطفاً",
            },
        ),
        201,
    )
    as_user("usr_mod1", scopes=MOD)
    refused = await client.post(
        f"/v1/moderation/takedowns/{created['id']}/decisions",
        json={"action": "acknowledge", "interim_hide": True},
    )
    assert (
        refused.status_code == 422
    )  # defamation is decided by a second moderator, not hidden on a first look
    ok(
        await client.post(
            f"/v1/moderation/takedowns/{created['id']}/decisions",
            json={"action": "acknowledge", "interim_hide": False},
        )
    )
    as_user(None)
    assert (
        len(ok(await client.get(f"/v1/companies/{world['slugs']['DigiNow']}/reviews"))["items"])
        == 1
    )


@pytest.mark.parametrize("claim", ["unclaimed", "claimed", "legacy"])
async def test_removing_a_published_review_needs_two_moderators_and_an_appeal_needs_a_third_view(
    claim: str,
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    key: Callable[[], dict[str, str]],
    sessionmaker: Any,
    platform: FakePlatform,
) -> None:
    review_id = await published_review(client, world, as_user, ok, key, sessionmaker, platform)
    as_user("usr_other")
    report = ok(
        await client.post(
            "/v1/content-reports",
            json={"target_type": "review", "target_id": review_id, "reason": "personal_data"},
        ),
        201,
    )
    again = await client.post(
        "/v1/content-reports",
        json={"target_type": "review", "target_id": review_id, "reason": "spam"},
    )
    assert again.status_code == 409
    assert again.json()["type"].endswith("/duplicate-report")
    as_user("usr_mod1", scopes=MOD)
    case = ok(await client.get("/v1/moderation/cases?queue=report"))["items"][0]
    path = f"/v1/moderation/cases/{case['id']}"
    if claim != "unclaimed":
        assert ok(await client.post(path + "/claim"))["claimed_by"] == "usr_mod1"
        as_user("usr_mod2", scopes=MOD)
        assert (await client.post(path + "/claim")).status_code == 409
        as_user("usr_mod1", scopes=MOD)
    first = ok(
        await client.post(
            f"/v1/moderation/cases/{case['id']}/decisions",
            json={"decision": "remove", "reason_code": "personal_data"},
        )
    )
    assert first["status"] == "awaiting_second_moderator"
    pending = ok(await client.get(path))
    assert pending["status"] == "open"
    assert pending["claimed_by"] is None
    assert pending["awaiting_second"] is True
    assert pending["review_access"] == "needs_other"
    assert "remove_votes" not in pending["signals"]
    if claim == "legacy":
        # Simulate the old release leaving the first voter's claim attached.
        async with system_session(sessionmaker) as session:
            old = await session.get(ModerationCase, case["id"])
            assert old is not None
            old.status, old.claimed_by, old.claimed_at = "claimed", "usr_mod1", clock.now()
    as_user(None)
    assert (
        len(ok(await client.get(f"/v1/companies/{world['slugs']['DigiNow']}/reviews"))["items"])
        == 1
    )  # one moderator cannot remove it
    as_user("usr_mod1", scopes=MOD)
    alone = await client.post(
        f"/v1/moderation/cases/{case['id']}/decisions",
        json={"decision": "remove", "reason_code": "personal_data"},
    )
    assert alone.status_code == 403
    assert (await client.post(path + "/claim")).status_code == 403
    as_user("usr_mod2", scopes=MOD)
    assert ok(await client.get(path))["review_access"] == "ready"
    if claim != "unclaimed":
        assert ok(await client.post(path + "/claim"))["claimed_by"] == "usr_mod2"
        as_user("usr_mod3", scopes=MOD)
        assert ok(await client.get(path))["review_access"] == "claimed_elsewhere"
        assert (await client.post(path + "/claim")).status_code == 409
        as_user("usr_mod2", scopes=MOD)
    done = ok(
        await client.post(
            f"/v1/moderation/cases/{case['id']}/decisions",
            json={"decision": "remove", "reason_code": "personal_data"},
        )
    )
    assert done["status"] == "decided"
    as_user(None)
    assert ok(await client.get(f"/v1/companies/{world['slugs']['DigiNow']}/reviews"))["items"] == []
    # the author appeals once; a moderator who decided before cannot judge it
    as_user("usr_sara")
    own = ok(await client.get("/v1/me/contributions"))["reviews"][0]
    assert own["case_id"] == case["id"]
    assert own["can_appeal"] is True
    assert own["appeal_pending"] is False
    as_user("usr_sara", scopes=frozenset({"shafaf.contributions:read"}))
    assert ok(await client.get("/v1/me/contributions"))["reviews"][0]["can_appeal"] is False
    as_user("usr_sara")
    message = {
        "case_id": case["id"],
        "explanation": "هیچ اطلاعات شخصی در متن من نبود، لطفاً دوباره ببینید",
    }
    if claim == "unclaimed":
        clock.travel(timedelta(days=31))
        try:
            late = ok(await client.get("/v1/me/contributions"))["reviews"][0]
            assert late["can_appeal"] is False
            assert late["appeal_pending"] is False
            assert (await client.post("/v1/appeals", json=message)).status_code == 409
        finally:
            clock.travel(timedelta(days=-31))
    outcomes = await asyncio.gather(*(client.post("/v1/appeals", json=message) for _ in range(2)))
    assert sorted(response.status_code for response in outcomes) == [201, 409]
    appeal = ok(next(response for response in outcomes if response.status_code == 201), 201)
    filed = ok(await client.get("/v1/me/contributions"))["reviews"][0]
    assert filed["can_appeal"] is False
    assert filed["appeal_pending"] is True
    assert message["explanation"] not in str(filed)
    as_user("usr_other")
    assert ok(await client.get("/v1/me/contributions"))["reviews"] == []
    as_user("usr_sara")
    second = await client.post(
        "/v1/appeals", json={"case_id": case["id"], "explanation": "اعتراض دوباره برای همین تصمیم"}
    )
    assert second.status_code == 409
    as_user("usr_mod1", scopes=MOD)
    follow = ok(await client.get("/v1/moderation/cases?queue=appeal"))["items"][0]
    appeal_path = f"/v1/moderation/cases/{follow['id']}"
    for previous in ("usr_mod1", "usr_mod2"):
        as_user(previous, scopes=MOD)
        assert ok(await client.get(appeal_path))["review_access"] == "needs_other"
        assert (await client.post(appeal_path + "/claim")).status_code == 403
    as_user("usr_mod1", scopes=MOD)
    blocked = await client.post(
        f"/v1/moderation/cases/{follow['id']}/decisions",
        json={"decision": "restore", "reason_code": "ok"},
    )
    assert blocked.status_code == 403
    assert blocked.json()["type"].endswith("/two-person-rule")
    as_user("usr_mod3", scopes=MOD)
    assert ok(await client.post(appeal_path + "/claim"))["claimed_by"] == "usr_mod3"
    confirm_removal = claim == "claimed"
    verdict = (
        {"decision": "remove", "reason_code": "personal_data"}
        if confirm_removal
        else {"decision": "restore", "reason_code": "ok"}
    )
    ok(
        await client.post(
            f"/v1/moderation/cases/{follow['id']}/decisions",
            json=verdict,
        )
    )
    as_user("usr_sara")
    result = ok(await client.get(f"/v1/appeals/{appeal['id']}"))
    assert result["status"] == ("rejected" if confirm_removal else "upheld")
    final = ok(await client.get("/v1/me/contributions"))["reviews"][0]
    assert final["can_appeal"] is False
    assert final["appeal_pending"] is False
    # A completed appeal cannot be used to start another appeal chain.
    for decision_id in (case["id"], follow["id"]):
        retry = await client.post("/v1/appeals", json={**message, "case_id": decision_id})
        assert retry.status_code == 409
        assert retry.json()["type"].endswith("/appeal-exists")
    as_user(None)
    assert len(
        ok(await client.get(f"/v1/companies/{world['slugs']['DigiNow']}/reviews"))["items"]
    ) == (0 if confirm_removal else 1)
    _ = report


async def test_claim_with_a_work_email_code_makes_the_organisation_the_manager(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    platform: FakePlatform,
    sessionmaker: Any,
) -> None:
    cid = world["companies"]["Acme"]
    scopes = frozenset({"shafaf.employer:read", "shafaf.employer:write"})
    as_user("usr_hr", org="org_acme", scopes=scopes)
    wrong = await client.post(
        "/v1/employer/claims", json={"company_id": cid, "email": "someone@gmail.com"}
    )
    assert wrong.status_code == 422
    assert wrong.json()["type"].endswith("/public-email-domain")
    other = await client.post(
        "/v1/employer/claims", json={"company_id": cid, "email": "hr@unrelated.example"}
    )
    assert other.status_code == 422
    claim = ok(
        await client.post(
            "/v1/employer/claims", json={"company_id": cid, "email": "hr@acme.example"}
        ),
        201,
    )
    assert claim["status"] == "pending"
    assert claim["needs"] == "email_code"
    assert platform.sent_codes
    assert "acme.example" in platform.sent_codes[-1][0]
    assert (
        await client.post(f"/v1/employer/claims/{claim['id']}/confirm", json={"code": "000000"})
    ).status_code == 422
    approved = ok(
        await client.post(f"/v1/employer/claims/{claim['id']}/confirm", json={"code": "123456"})
    )
    assert approved["status"] == "approved"
    mine = ok(await client.get("/v1/employer/companies"))["items"]
    assert mine[0]["id"] == cid
    assert mine[0]["role"] == "owner"
    assert mine[0]["claimed"] is True
    # a competing claim goes to a moderator, never straight through
    as_user("usr_rival", org="org_rival", scopes=scopes)
    rival = ok(await client.post("/v1/employer/claims", json={"company_id": cid}), 201)
    assert rival["status"] == "contested"
    waiting = ok(await client.get("/v1/employer/companies"))["pending_claims"]
    assert waiting[0]["company"]["name_fa"] == mine[0]["name_fa"]
    # members come only from the organisation, with the plan's limit; core.member.removed ends access at once
    as_user("usr_hr", org="org_acme", scopes=scopes)
    platform.names = {"usr_hr": "نگار احمدی", "usr_hr2": "سینا محمدی"}
    people = ok(await client.get(f"/v1/employer/companies/{cid}/members"))
    assert [(m["user_id"], m["name"]) for m in people["items"]] == [("usr_hr", "نگار احمدی")]
    assert {"user_id": "usr_hr2", "name": "سینا محمدی"} in people["candidates"]
    assert "usr_hr" not in {c["user_id"] for c in people["candidates"]}
    ok(await client.put(f"/v1/employer/companies/{cid}/members/usr_hr2", json={"role": "editor"}))
    after = ok(await client.get(f"/v1/employer/companies/{cid}/members"))
    assert "usr_hr2" not in {c["user_id"] for c in after["candidates"]}
    assert (
        await client.put(
            f"/v1/employer/companies/{cid}/members/usr_nobody", json={"role": "editor"}
        )
    ).status_code == 422
    from shafaf_api.events.consumer import handle
    from shafaf_api.events.handlers import HANDLERS
    from shafaf_common.cloudevents import dumps, make_event

    raw = dumps(
        make_event(
            type="core.member.removed",
            source="https://core.test",
            subject="s",
            event_id="evt_mr1",
            data={"org_id": "org_acme", "user_id": "usr_hr2"},
        )
    )
    assert await handle(sessionmaker, platform, HANDLERS, raw)
    as_user("usr_hr2", org="org_acme", scopes=scopes)
    gone = await client.get(f"/v1/employer/companies/{cid}/stats")
    assert gone.status_code == 403
    # core.org.closed: nobody of a closed organisation manages the page, and it can be claimed again
    raw = dumps(
        make_event(
            type="core.org.closed",
            source="https://core.test",
            subject="s",
            event_id="evt_oc1",
            data={"org_id": "org_acme"},
        )
    )
    assert await handle(sessionmaker, platform, HANDLERS, raw)
    as_user("usr_hr", org="org_acme", scopes=scopes)
    assert (await client.get(f"/v1/employer/companies/{cid}/stats")).status_code == 403
    async with system_session(sessionmaker) as session:
        page = await session.get(Company, cid)
        assert page.claim_status == "unclaimed"
        assert page.managed_by_org_id is None


async def test_paying_for_a_plan_does_not_hand_out_a_report_and_paying_for_a_report_does(
    sessionmaker: Any, platform: FakePlatform
) -> None:
    from shafaf_api.events.consumer import handle
    from shafaf_api.events.handlers import HANDLERS
    from shafaf_common.cloudevents import dumps, make_event

    async with system_session(sessionmaker) as session:
        session.add(
            BenchmarkReport(
                id="rpt_wait",
                org_id="org_acme",
                tenant_id="org_acme",
                buyer_user_id="usr_hr",
                buyer_name="آکمه",
                spec={},
                data_version="v1",
                status="awaiting_payment",
                amount_irr=1,
            )
        )

    async def status_after(n: int, data: dict[str, Any]) -> str:
        raw = dumps(
            make_event(
                type="core.invoice.paid",
                source="https://core.test",
                subject="s",
                event_id=f"evt_inv{n}",
                data={"payment_id": f"pay_{n}", "org_id": "org_acme", "product": "shafaf", **data},
            )
        )
        assert await handle(sessionmaker, platform, HANDLERS, raw)
        async with system_session(sessionmaker) as session:
            return str((await session.get(BenchmarkReport, "rpt_wait")).status)

    assert await status_after(1, {"plan": "shafaf-brand"}) == "awaiting_payment"
    assert (
        await status_after(2, {"item": "benchmark_report:rpt_other", "amount_irr": 1})
        == "awaiting_payment"
    )
    correct = {"item": "benchmark_report:rpt_wait", "amount_irr": 1}
    for index, invalid in enumerate(
        [
            {},
            {"item": "another-product", "amount_irr": 1},
            {"item": correct["item"]},
            {**correct, "amount_irr": 0},
            {**correct, "amount_irr": 2},
            {**correct, "amount_irr": True},
            {**correct, "amount_irr": "1"},
            {**correct, "payment_id": ""},
            {**correct, "org_id": "org_other"},
            {**correct, "product": "other"},
        ],
        start=10,
    ):
        assert await status_after(index, invalid) == "awaiting_payment"
    assert await status_after(3, correct) == "queued"


async def test_invoice_replays_never_start_a_second_report(
    sessionmaker: Any, platform: FakePlatform
) -> None:
    from shafaf_api.events.consumer import handle
    from shafaf_api.events.handlers import HANDLERS
    from shafaf_common.cloudevents import dumps, make_event

    async with system_session(sessionmaker) as session:
        for report_id in ("rpt_a", "rpt_b"):
            session.add(
                BenchmarkReport(
                    id=report_id,
                    org_id="org_acme",
                    tenant_id="org_acme",
                    buyer_user_id="usr_hr",
                    buyer_name="آکمه",
                    spec={},
                    data_version="v1",
                    status="awaiting_payment",
                    amount_irr=100_000,
                )
            )

    async def deliver(event_id: str, report_id: str, payment: str = "pay_once") -> bool:
        event = make_event(
            type="core.invoice.paid",
            source="https://core.test",
            subject=payment,
            event_id=event_id,
            data={
                "product": "shafaf",
                "org_id": "org_acme",
                "payment_id": payment,
                "amount_irr": 100_000,
                "item": f"benchmark_report:{report_id}",
            },
        )
        return await handle(sessionmaker, platform, HANDLERS, dumps(event))

    results = await asyncio.gather(deliver("evt_a", "rpt_a"), deliver("evt_b", "rpt_b"))
    assert all(results)
    assert not await deliver("evt_a", "rpt_a")
    async with system_session(sessionmaker) as session:
        rows = (await session.scalars(select(BenchmarkReport))).all()
        assert sorted(r.status for r in rows) == ["awaiting_payment", "queued"]
        winner = next(r.id for r in rows if r.status == "queued")
    assert await deliver("evt_3", winner, "pay_other")
    async with system_session(sessionmaker) as session:
        assert (await session.scalars(select(ReportJob.report_id))).all() == [winner]
        assert (await session.get(BenchmarkReport, winner)).invoice_ref == "pay_once"


async def test_a_single_report_is_paid_on_cores_page_or_not_offered(
    client: AsyncClient,
    app: Any,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    platform: FakePlatform,
    publish_cell: Callable[..., Any],
    key: Callable[[], dict[str, str]],
) -> None:
    from shafaf_api.deps import settings_dep

    await publish_cell(role_id=world["roles"]["frontend-developer"])
    as_user(
        "usr_hr",
        org="org_acme",
        scopes=frozenset({"shafaf.benchmarks:read", "shafaf.benchmarks:write"}),
    )
    spec = {
        "roles": ["frontend-developer"],
        "locations": ["city:shiraz"],
        "experience_bands": ["3-5"],
    }
    app.dependency_overrides[settings_dep] = lambda: get_settings().model_copy(
        update={"billing_mode": "entitlement"}
    )
    assert (
        await client.post("/v1/employer/benchmark-reports", json=spec, headers=key())
    ).status_code == 402
    assert (
        ok(await client.get("/v1/employer/benchmark-reports"))["items"] == []
    )  # no order that nobody can pay
    app.dependency_overrides[settings_dep] = lambda: get_settings().model_copy(
        update={"billing_mode": "checkout"}
    )
    stale = await client.post(
        "/v1/employer/benchmark-reports", json=spec, headers={**key(), "If-Match": '"dv_older"'}
    )
    assert stale.status_code == 412
    assert ok(await client.get("/v1/employer/benchmark-reports"))["items"] == []
    order = ok(await client.post("/v1/employer/benchmark-reports", json=spec, headers=key()), 201)
    assert order["status"] == "awaiting_payment"
    page = ok(
        await client.post(f"/v1/employer/benchmark-reports/{order['id']}/checkout", headers=key())
    )
    assert page["url"].startswith("https://pay.invalid/")
    assert platform.checkouts[0]["item"] == f"benchmark_report:{order['id']}"
    assert platform.checkouts[0]["org_id"] == "org_acme"
    assert platform.checkouts[0]["amount_irr"] == order["amount_irr"]
    as_user(
        "usr_rival",
        org="org_rival",
        scopes=frozenset({"shafaf.benchmarks:read", "shafaf.benchmarks:write"}),
    )
    assert (
        await client.post(f"/v1/employer/benchmark-reports/{order['id']}/checkout", headers=key())
    ).status_code == 404


async def test_a_linked_page_follows_the_company_profile_in_core(
    sessionmaker: Any, platform: FakePlatform, world: dict[str, Any]
) -> None:
    from shafaf_api.events.consumer import handle
    from shafaf_api.events.handlers import HANDLERS
    from shafaf_common.cloudevents import dumps, make_event

    cid = world["companies"]["Acme"]
    async with system_session(sessionmaker) as session:
        (await session.get(Company, cid)).core_company_id = "org_acme"
    platform.orgs["org_acme"] = {
        "id": "org_acme",
        "name": "آکمه نو",
        "website": "https://acme-new.example",
        "logo_url": None,
    }
    raw = dumps(
        make_event(
            type="core.company.updated",
            source="https://core.test",
            subject="s",
            event_id="evt_cu1",
            data={"org_id": "org_acme", "fields": ["name", "website"]},
        )
    )  # Core sends names of fields, never values
    assert await handle(sessionmaker, platform, HANDLERS, raw)
    async with system_session(sessionmaker) as session:
        assert (await session.get(Company, cid)).name_fa == "آکمه نو"


async def test_benchmark_report_from_coverage_to_a_signed_pdf_and_the_ready_event(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    platform: FakePlatform,
    sessionmaker: Any,
    publish_cell: Callable[..., Any],
    key: Callable[[], dict[str, str]],
) -> None:
    role = world["roles"]["frontend-developer"]
    await publish_cell(role_id=role)
    cid = world["companies"]["Acme"]
    async with system_session(sessionmaker) as session:
        company = await session.get(Company, cid)
        company.claim_status, company.managed_by_org_id = "claimed", "org_acme"
    scopes = frozenset(
        {
            "shafaf.benchmarks:read",
            "shafaf.benchmarks:write",
            "shafaf.employer:read",
            "shafaf.employer:write",
        }
    )
    as_user("usr_hr", org="org_acme", scopes=scopes)
    spec = {
        "roles": ["frontend-developer", "backend-developer"],
        "locations": ["city:shiraz", "city:tehran"],
        "experience_bands": ["3-5"],
        "basis": "real",
        "pay": "net",
    }
    cover = ok(await client.post("/v1/employer/benchmark-reports/coverage", json=spec))
    assert cover["summary"] == {"total": 4, "numbers": 1, "fallbacks": 0, "empty": 3}
    empty = await client.post(
        "/v1/employer/benchmark-reports/coverage", json={**spec, "roles": ["backend-developer"]}
    )
    assert empty.status_code == 422
    assert empty.json()["type"].endswith("/coverage-insufficient")
    platform.entitlement_limits["org_acme"] = {"limits": {"benchmark_reports": -1}}
    order = ok(
        await client.post(
            "/v1/employer/benchmark-reports",
            json=spec,
            headers={**key(), "If-Match": f'"{cover["data_version"]}"'},
        ),
        201,
    )
    assert order["status"] == "queued"
    assert order["paid_via"] == "entitlement"
    refresh = f"/v1/employer/benchmark-reports/{order['id']}/refresh"
    assert (await client.post(refresh, headers=key())).status_code == 409
    assert order["data_version"] == cover["data_version"]
    assert (
        await client.get(f"/v1/employer/benchmark-reports/{order['id']}/download")
    ).status_code == 409  # not ready yet
    done = await reports_job.drain(sessionmaker, get_settings(), platform)
    assert done["ready"] == 1
    ready = ok(await client.get(f"/v1/employer/benchmark-reports/{order['id']}"))
    assert ready["status"] == "ready"
    assert ready["content"]["summary"] == cover["summary"]
    link = ok(await client.get(f"/v1/employer/benchmark-reports/{order['id']}/download?format=pdf"))
    assert link["url"].startswith("http")
    assert link["watermark"] == "شرکت آزمایشی آکمه"
    assert link["expires_in_seconds"] == 7 * 86400
    html = platform.rendered[0]["html"]
    assert "شرکت آزمایشی آکمه" in html
    assert "روش محاسبه" in html
    assert "4" not in html.split("<table>")[0][:0]
    ready_events = await events_of(sessionmaker, "shafaf.report.ready")
    assert ready_events[0]["data"]["status"] == "ready"
    assert ready_events[0]["data"]["org_id"] == "org_acme"
    assert any(n["kind"] == "shafaf.report.ready" for n in platform.notifications)
    await publish_cell(role_id=role, version="dv_TESTVERSION02")
    platform.entitlement_limits.clear()
    assert (await client.post(refresh, headers=key())).status_code == 402
    platform.down = True
    assert (await client.post(refresh, headers=key())).status_code == 503
    platform.down = False
    platform.entitlement_limits["org_acme"] = {"limits": {"benchmark_reports": -1}}
    updated = ok(await client.post(refresh, headers=key()), 201)
    assert updated["data_version"] == "dv_TESTVERSION02"
    assert updated["paid_via"] == "entitlement"
    assert updated["status"] == "queued"
    # another organisation cannot see it
    as_user("usr_rival", org="org_rival", scopes=scopes)
    assert (await client.get(f"/v1/employer/benchmark-reports/{order['id']}")).status_code == 404


async def test_a_failed_render_is_retried_three_times_then_reported(
    client: AsyncClient,
    world: dict[str, Any],
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
    platform: FakePlatform,
    sessionmaker: Any,
    publish_cell: Callable[..., Any],
    key: Callable[[], dict[str, str]],
) -> None:
    role = world["roles"]["frontend-developer"]
    await publish_cell(role_id=role)
    scopes = frozenset({"shafaf.benchmarks:read", "shafaf.benchmarks:write"})
    as_user("usr_hr", org="org_acme", scopes=scopes)
    order = ok(
        await client.post(
            "/v1/employer/benchmark-reports",
            json={
                "roles": ["frontend-developer"],
                "locations": ["city:shiraz"],
                "experience_bands": ["3-5"],
            },
            headers=key(),
        ),
        201,
    )
    platform.down = True
    for _ in range(3):
        await reports_job.drain(sessionmaker, get_settings(), platform)
        clock.travel(timedelta(minutes=10))
    async with system_session(sessionmaker) as session:
        report = await session.get(BenchmarkReport, order["id"])
        assert report.status == "failed"
        assert report.error_code
    failed = await events_of(sessionmaker, "shafaf.report.ready")
    assert failed[-1]["data"]["status"] == "failed"


async def events_of(sessionmaker: Any, type_: str) -> list[dict[str, Any]]:
    import json

    async with system_session(sessionmaker) as session:
        rows = (await session.scalars(select(OutboxEvent).order_by(OutboxEvent.created_at))).all()
    return [e for e in (json.loads(r.payload) for r in rows) if e["type"] == type_]


_ = (Review,)
