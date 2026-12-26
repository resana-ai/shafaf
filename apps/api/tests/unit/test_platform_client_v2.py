"""The Platform API client against the request shapes Resana Core v2 documents (``docs/contract.md``).

The transport is a stub that answers like Core and records what was sent: no network, and no mock of the
client itself. What matters here is what Core would see: the idempotency key it requires, the `subject`
shape of ``/authz/check``, the actor object of the audit chain, the policy fields.
"""

import json
from typing import Any

import httpx
import pytest

from shafaf_common.platform import CoreClient, CoreError, CoreUnavailable, StaticTokenProvider

pytestmark = pytest.mark.anyio


class Core:
    def __init__(self, answers: dict[tuple[str, str], Any] | None = None) -> None:
        self.calls: list[httpx.Request] = []
        self.answers = answers or {}

    def __call__(self, request: httpx.Request) -> httpx.Response:
        self.calls.append(request)
        body = self.answers.get((request.method, request.url.path), {})
        return httpx.Response(200, json=body)

    def client(self) -> CoreClient:
        return CoreClient(
            "http://core.test/platform/v1",
            StaticTokenProvider("t"),
            transport=httpx.MockTransport(self),
        )

    def last(self) -> tuple[httpx.Request, dict[str, Any]]:
        request = self.calls[-1]
        return request, (json.loads(request.content) if request.content else {})


@pytest.mark.anyio
async def test_authz_uses_the_subject_shape_core_documents() -> None:
    core = Core({("POST", "/platform/v1/authz/check"): {"allowed": True, "role": "owner"}})
    assert (
        await core.client().authz_check(
            subject="usr_1", relation="member", object="org:org_1", org_id="org_1"
        )
        is True
    )
    request, body = core.last()
    assert body == {"subject": "user:usr_1", "relation": "member", "object": "org:org_1"}
    assert request.headers["x-resana-org"] == "org_1"


@pytest.mark.anyio
@pytest.mark.parametrize("call", ["notify", "email", "render", "usage"])
async def test_calls_core_requires_a_key_for_carry_one(call: str) -> None:
    core = Core({("POST", "/platform/v1/documents/render"): {"file_id": "f"}})
    client = core.client()
    if call == "notify":
        await client.notify(
            user_ids=["usr_1"], kind="shafaf.content.published", title={"fa": "a", "en": "b"}
        )
    elif call == "email":
        await client.send_email(to="x@y.example", subject="s", body="b")
    elif call == "render":
        await client.render_pdf(html="<p>x</p>", title="t")
    else:
        await client.report_usage(org_id="org_1", unit="benchmark_report", quantity=1, key="rpt_1")
    request, _ = core.last()
    assert request.headers.get("idempotency-key")


@pytest.mark.anyio
async def test_the_audit_actor_is_an_object_and_the_org_header_is_sent() -> None:
    core = Core()
    await core.client().audit(
        action="employer.claim.approved",
        actor="usr_9",
        subject="clm_1",
        meta={"k": 1},
        org_id="org_1",
    )
    request, body = core.last()
    assert body["actor"] == {"user_id": "usr_9"}
    assert request.headers["x-resana-org"] == "org_1"
    await core.client().audit(
        action="x", actor="auto:domain-email", subject="clm_2", org_id="org_1"
    )
    assert core.last()[1]["actor"] == {"name": "auto:domain-email"}


@pytest.mark.anyio
async def test_policy_check_names_the_person_and_the_class() -> None:
    core = Core({("POST", "/platform/v1/policies/check"): {"decision": "approval"}})
    out = await core.client().policy_check(
        agent="jooya",
        on_behalf_of="usr_1",
        action="shafaf.submit_salary",
        action_class="outward",
        org_id=None,
        run_id="run_1",
        arguments={"role_id": "r"},
    )
    assert out["decision"] == "approval"
    _, body = core.last()
    assert body["subject"] == "user:usr_1"
    assert body["tool_class"] == "outward"
    assert body["arguments"] == {"role_id": "r"}
    assert body["run_id"] == "run_1"
    assert "payload" not in body


@pytest.mark.anyio
async def test_plan_limits_read_core_v2_unlimited_as_unlimited() -> None:
    from shafaf_api.platform.fake import FakePlatform
    from shafaf_api.services.employer import plan_limits

    fake = FakePlatform()
    fake.entitlement_limits["org_1"] = {
        "plan": "shafaf-benchmark",
        "limits": {"members": -1, "stats_history_days": 90, "benchmark_reports": -1},
        "features": [],
    }
    limits = await plan_limits(fake, "org_1")
    assert limits["members"] >= 10**6
    assert limits["history_days"] == 90


@pytest.mark.parametrize("name", ["brand", "shafaf-brand"])
async def test_plan_limits_know_the_plan_with_or_without_the_products_name(name: str) -> None:
    """Core answers "brand", the manifest says "shafaf-brand": both get the brand plan's own limits."""
    from shafaf_api.platform.fake import FakePlatform
    from shafaf_api.services.employer import plan_limits

    platform = FakePlatform()
    platform.entitlement_limits["org_1"] = {"plan": name, "limits": {}}
    limits = await plan_limits(platform, "org_1")
    assert limits["plan"] == "shafaf-brand"
    assert limits["members"] == 10
    assert limits["history_days"] == 730


@pytest.mark.anyio
async def test_when_every_ai_place_is_taken_the_next_caller_uses_the_fallback_at_once() -> None:
    core = Core({("POST", "/platform/v1/ai/chat/completions"): {"output": {"text": "x"}}})
    client = core.client()
    while not client._ai_slots.locked():
        await client._ai_slots.acquire()
    for call in (
        client.ai_chat("prompts/shafaf/anonymize-rewrite", {}),
        client.parse_document("f"),
    ):
        with pytest.raises(CoreUnavailable, match="busy"):
            await call
    assert core.calls == []
    client._ai_slots.release()
    assert (await client.ai_chat("prompts/shafaf/anonymize-rewrite", {}))["output"] == {"text": "x"}


async def test_an_id_never_leads_to_another_address_of_core() -> None:
    core = Core()
    client = core.client()
    seen = core.calls
    for value in (
        "",
        ".",
        "..",
        "../",
        "%2e%2e%2f",
        "a/b",
        "a?b",
        "a#b",
        "a b",
        "a\nb",
        "۱۲",
        "{id}",
    ):
        with pytest.raises(CoreError):
            await client.user(value)
        with pytest.raises(CoreError):
            await client.org(value)
        with pytest.raises(CoreError):
            await client.org_members(value)
        with pytest.raises(CoreError):
            await client.verify_otp(value, "example")
        with pytest.raises(CoreError):
            await client.dsr_result(value, status="done")
        with pytest.raises(CoreError):
            await client.delete_file(value)
        with pytest.raises(CoreError):
            await client.file_url(value)
        with pytest.raises(CoreError):
            await client.register_prompt(value, {})
        with pytest.raises(CoreError):
            await client.register_prompt("prompts/shafaf/" + value, {})
        with pytest.raises(CoreError):
            await client.approval(value)
        with pytest.raises(CoreError):
            await client.register_product(value, {})
    assert seen == []
    await client.user("read:2026.a-b")
    asked = [r.url.raw_path for r in seen if not r.url.path.endswith("/token")]
    assert asked == [b"/platform/v1/users/read%3A2026.a-b"]
    await client.register_prompt("prompts/shafaf/review.v1", {})
    assert seen[-1].url.raw_path == b"/platform/v1/ai/prompts/prompts/shafaf/review.v1"
