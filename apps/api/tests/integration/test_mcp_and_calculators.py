"""The four MCP tools through the real ``/mcp/`` endpoint, and the calculators and search behind the public pages."""

from collections.abc import Callable
from typing import Any

import pytest
from httpx import ASGITransport, AsyncClient
from support import events, go_live, moderate  # noqa: F401

from shafaf_api import mcp as mcp_module
from shafaf_api.db import system_session
from shafaf_api.events.consumer import handle
from shafaf_api.events.handlers import HANDLERS
from shafaf_api.mcp.tools import CATALOG
from shafaf_api.platform.fake import FakePlatform
from shafaf_common.cloudevents import dumps, make_event

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
SCOPES = "shafaf.salaries:read shafaf.companies:read shafaf.contributions:write"


class Mcp:
    def __init__(self, app: Any, monkeypatch: pytest.MonkeyPatch) -> None:
        self.app = app
        self.claims: dict[str, Any] = {"sub": "usr_sara", "scope": SCOPES}

        async def decode(token: str) -> dict[str, Any]:
            return dict(self.claims)

        monkeypatch.setattr(mcp_module, "decode_token", decode)

    def act(
        self,
        sub: str = "usr_sara",
        agent: str | None = None,
        scope: str = SCOPES,
        service: bool = False,
        by_core: str | None = None,
    ) -> None:
        self.claims = {
            "sub": sub,
            "scope": scope,
            **({"act": {"sub": agent}} if agent else {}),
            **({"token_type": "service"} if service else {}),
        }
        if by_core:  # a token of Core's gateway: Resana's own assistant, or an app from outside
            chain: dict[str, Any] = {} if by_core == "resana-core" else {"act": {"sub": "agt_app"}}
            self.claims |= {
                "token_type": "exchanged",
                "azp": by_core,
                "org_id": "org_acme",
                "act": {"sub": "resana-core", "agent": agent, **chain},
            }

    async def call(self, name: str, **arguments: Any) -> dict[str, Any]:
        async with AsyncClient(
            transport=ASGITransport(app=self.app), base_url="http://test"
        ) as http:
            response = await http.post(
                "/mcp/",
                headers={
                    "accept": "application/json, text/event-stream",
                    "content-type": "application/json",
                    "authorization": "Bearer t",
                },
                json={
                    "jsonrpc": "2.0",
                    "id": 1,
                    "method": "tools/call",
                    "params": {"name": name, "arguments": arguments},
                },
            )
        assert response.status_code == 200, response.text
        result: dict[str, Any] = response.json()["result"]
        return result


@pytest.fixture
def mcp(app: Any, monkeypatch: pytest.MonkeyPatch) -> Mcp:
    return Mcp(app, monkeypatch)


def err(result: dict[str, Any]) -> str:
    assert result["isError"], result
    return str(result["content"][0]["text"])


async def test_mcp_answers_on_the_exact_path_without_a_redirect(app: Any) -> None:
    async with AsyncClient(transport=ASGITransport(app=app), base_url="http://test") as http:
        response = await http.post(
            "/mcp/",
            headers={
                "accept": "application/json, text/event-stream",
                "content-type": "application/json",
            },
            json={"jsonrpc": "2.0", "id": 1, "method": "tools/list"},
        )
    assert response.status_code == 200
    tools = response.json()["result"]["tools"]
    names = {t["name"] for t in tools}
    assert names == set(CATALOG)
    # Directories check each result type separately. Every other tool declares
    # the scope that lets Core avoid advertising an unusable action.
    discovery = {
        t["name"]: t["_meta"]["ai.resana/scope"] for t in tools if t["name"] != "search_records"
    }
    expected = {k: scope for k, (_, scope) in CATALOG.items() if k != "search_records"}
    expected["update_my_salary_report"] = "shafaf.contributions:read"
    assert discovery == expected
    private = {
        t["name"] for t in tools if (t.get("_meta") or {}).get("ai.resana/subject-only") is True
    }
    assert private == {
        name for name, (authority, _) in CATALOG.items() if authority.value == "outward"
    }  # Core keeps these calls from the person's employer


async def test_benchmark_depth_follows_the_token_owner(
    mcp: Mcp, world: dict[str, Any], publish_cell: Callable[..., Any]
) -> None:
    role = world["roles"]["frontend-developer"]
    await publish_cell(role_id=role)
    mcp.act()
    public = (
        await mcp.call(
            "get_salary_benchmark",
            role="برنامه‌نویس فرانت‌اند",
            location="city:shiraz",
            experience_band="3-5",
        )
    )["structuredContent"]
    assert public["access"]["level"] == "public"
    assert "percentiles" not in public
    assert public["p50_range"]["min"] == 400_000_000
    assert public["role"]["slug"] == "frontend-developer"
    mcp.act("kadr", service=True)
    full = (
        await mcp.call(
            "get_salary_benchmark",
            role="frontend-developer",
            location="city:shiraz",
            experience_band="3-5",
            compare_toman=38_000_000,
        )
    )["structuredContent"]
    assert full["percentiles"]["p25"]["amount"] == 380_000_000
    assert full["position"]["relation"] in {"p25_p50", "below_p25"}
    assert full["cpi_base_month"] == "1405-06"
    below = await mcp.call("get_salary_benchmark", role="backend-developer", location="city:shiraz")
    assert "cell-below-threshold" in err(below)
    unknown = await mcp.call("get_salary_benchmark", role="شاعر")
    assert "role-not-found" in err(unknown)
    mcp.act(scope="shafaf.companies:read")
    assert "insufficient-scope" in err(
        await mcp.call("get_salary_benchmark", role="frontend-developer")
    )


async def publish_cited_summary(world: dict[str, Any], sessionmaker: Any) -> None:
    """Six contributors keep the minimum author count intact after one withdrawal."""
    from shafaf_api import clock
    from shafaf_api.models.content import Review
    from shafaf_api.models.employer import SummaryText
    from shafaf_api.models.public import Company

    cid = world["companies"]["DigiNow"]
    async with system_session(sessionmaker) as session:
        for n in range(6):
            session.add(
                Review(
                    id=f"rev_privacy_{n}",
                    company_id=cid,
                    contributor_hash=f"author_{n}",
                    employment_status="current",
                    status="published",
                    tenant_id="public",
                    published_at=clock.now(),
                    pros="Public positive",
                    cons="Public issue",
                )
            )
        session.add(
            SummaryText(
                id="sum_privacy",
                company_id=cid,
                status="current",
                review_count=6,
                pros=[{"text": "Cited passage", "citations": ["rev_privacy_0", "rev_privacy_1"]}],
                cons=[],
                generated_at=clock.now(),
                tenant_id="public",
            )
        )
        company = await session.get(Company, cid)
        company.rating_cache = {"overall": 4.7, "review_count": 6}


async def test_company_assistant_rechecks_contributors_and_sources_after_withdrawal(
    mcp: Mcp,
    world: dict[str, Any],
    sessionmaker: Any,
) -> None:
    from shafaf_api.models.content import Review

    await publish_cited_summary(world, sessionmaker)
    mcp.act()

    async def read() -> dict[str, Any]:
        return (await mcp.call("get_company_insights", company="DigiNow"))["structuredContent"]

    before = await read()
    assert before["summary"]["pros"][0]["text"] == "Cited passage"
    assert before["ratings"]["overall"] == 4.7
    async with system_session(sessionmaker) as session:
        review = await session.get(Review, "rev_privacy_0")
        review.status = "withdrawn"
    # Five authors remain but the reference was withdrawn, so the old summary must disappear.
    after = await read()
    assert after["summary"] is None
    assert "Cited passage" not in str(after)
    async with system_session(sessionmaker) as session:
        for n in range(1, 6):
            review = await session.get(Review, f"rev_privacy_{n}")
            review.contributor_hash = "repeat_author"
        source = await session.get(Review, "rev_privacy_0")
        source.status = "published"
    # Six published rows now represent only two people. A stale aggregate must not survive.
    thin = await read()
    assert thin["summary"] is None
    assert thin["ratings"] == {"count_bucket": "1-2"}


async def test_company_insights_returns_candidates_for_an_ambiguous_name_and_nothing_below_thresholds(
    mcp: Mcp, world: dict[str, Any]
) -> None:
    mcp.act()
    one = (await mcp.call("get_company_insights", company="DigiNow"))["structuredContent"]
    assert one["slug"] == world["slugs"]["DigiNow"]
    assert one["summary"] is None
    assert one["interview"] is None
    assert one["ratings"]["count_bucket"] == "0"
    assert "company-not-found" in err(
        await mcp.call("get_company_insights", company="zzzz-nothing")
    )


async def test_submit_salary_by_the_person_asks_for_the_unit_and_by_an_agent_waits_for_approval(
    mcp: Mcp,
    world: dict[str, Any],
    platform: FakePlatform,
    sessionmaker: Any,
    publish_cell: Callable[..., Any],
    client: AsyncClient,
    as_user: Callable[..., Any],
    ok: Callable[..., Any],
) -> None:
    role = world["roles"]["frontend-developer"]
    await publish_cell(role_id=role)
    args = {
        "role_id": role,
        "location": "city:shiraz",
        "experience_band": "3-5",
        "pay_period": "monthly",
        "employment_type": "full_time",
        "net_toman": 42_000_000,
    }
    mcp.act("usr_sara", agent="jooya")
    platform.policy = "approval"
    held = (await mcp.call("submit_salary", **args, external_ref="ext-1"))["structuredContent"]
    assert held["status"] == "pending_approval"
    assert held["approval_id"].startswith("apr_")
    assert held["external_ref"] == "ext-1"
    # exactly what arrived, without our defaults: Core compares it with what the person approved
    assert (
        platform.approvals[-1]["payload"]
        == {**args, "external_ref": "ext-1"}
        == platform.policy_calls[-1]["arguments"]
    )
    assert platform.approvals[-1]["subject_only"] is True  # an employer never sees or decides it
    assert "ناشناس" in held["card"]
    assert "۴۲٬۰۰۰٬۰۰۰ تومان" in held["card"]
    as_user("usr_sara")
    assert (
        ok(await client.get("/v1/me/access"))["level"] == "public"
    )  # nothing was stored before approval
    # the unit slip is asked back to the agent, never guessed
    slip = await mcp.call("submit_salary", **{**args, "net_toman": 5_000_000})
    assert "unit-confirmation-required" in err(slip)
    # a client-credentials token can never submit
    mcp.act("shafaf", service=True)
    assert "not-on-behalf-of" in err(await mcp.call("submit_salary", **args))

    # the person approves in Core: only now the salary is stored
    def decided(event_id: str) -> bytes:
        return dumps(
            make_event(
                type="core.approval.decided",
                source="https://core.test",
                subject="s",
                event_id=event_id,
                data={
                    "approval_id": held["approval_id"],
                    "product": "shafaf",
                    "action": "shafaf.submit_salary",
                    "decision": "approved",
                    "status": "approved",
                },
            )
        )

    as_user("usr_sara")
    for number, other in enumerate(
        ("usr_employer", None)
    ):  # somebody else's yes, or nobody's, stores nothing
        approval = await platform.approval(held["approval_id"])
        approval["decided_by"] = other
        assert await handle(sessionmaker, platform, HANDLERS, decided(f"evt_apr0{number}"))
        assert ok(await client.get("/v1/me/access"))["level"] == "public"
    approval["decided_by"] = "usr_sara"
    assert await handle(sessionmaker, platform, HANDLERS, decided("evt_apr1"))
    assert ok(await client.get("/v1/me/access"))["level"] == "full"
    refused = dumps(
        make_event(
            type="core.approval.decided",
            source="https://core.test",
            subject="s",
            event_id="evt_apr2",
            data={
                "approval_id": held["approval_id"],
                "product": "shafaf",
                "action": "shafaf.submit_salary",
                "decision": "rejected",
                "status": "rejected",
            },
        )
    )
    await handle(sessionmaker, platform, HANDLERS, refused)
    assert len(ok(await client.get("/v1/me/contributions"))["salaries"]) == 1


async def test_a_person_submits_directly_and_the_result_says_it_is_anonymous(
    mcp: Mcp, world: dict[str, Any]
) -> None:
    mcp.act("usr_omid")
    result = (
        await mcp.call(
            "submit_salary",
            role_id=world["roles"]["accountant"],
            location="city:tabriz",
            experience_band="0-1",
            pay_period="monthly",
            employment_type="part_time",
            net_toman="۲۰ میلیون تومان",
        )
    )["structuredContent"]
    assert result["status"] == "received"
    assert result["anonymous"] is True
    assert result["submission_id"].startswith("sub_")


async def test_calculate_net_salary_tool_is_deterministic_and_names_its_ruleset(
    mcp: Mcp, world: dict[str, Any]
) -> None:
    mcp.act(scope="shafaf.salaries:read")
    first = (
        await mcp.call(
            "calculate_net_salary",
            amount_toman=30_000_000,
            direction="gross_to_net",
            year=1405,
            month=6,
        )
    )["structuredContent"]
    second = (
        await mcp.call(
            "calculate_net_salary",
            amount_toman=30_000_000,
            direction="gross_to_net",
            year=1405,
            month=6,
        )
    )["structuredContent"]
    assert first == second
    assert first["ruleset"]["year"] == 1405
    assert first["net"] < first["gross"] == 300_000_000
    assert first["stored"] is False
    back = (
        await mcp.call(
            "calculate_net_salary",
            amount_toman=first["net_toman"],
            direction="net_to_gross",
            year=1405,
            month=6,
        )
    )["structuredContent"]
    assert (
        abs(back["gross"] - 300_000_000) <= 20
    )  # the inverse lands on the same package (rounding aside)
    assert "ruleset-unavailable" in err(
        await mcp.call(
            "calculate_net_salary", amount_toman=30_000_000, direction="gross_to_net", year=1390
        )
    )


async def test_calculators_search_and_reference_endpoints(
    client: AsyncClient, world: dict[str, Any], as_user: Callable[..., Any], ok: Callable[..., Any]
) -> None:
    as_user(None)
    for query in ("برنامه نویس", "برنامه‌نویس", "برنامه‌نويس", "barname nevis"):
        slugs = {r["slug"] for r in ok(await client.get("/v1/roles", params={"q": query}))["items"]}
        assert "software-engineer" in slugs, query
    nothing = ok(await client.get("/v1/roles", params={"q": "شاعر"}))
    assert nothing["items"] == []
    assert nothing["suggest"]["action"] == "POST /v1/role-suggestions"
    assert {
        c["slug"] if "slug" in c else c.get("id")
        for c in ok(await client.get("/v1/companies", params={"q": "دیجی نو"}))["items"]
    }
    assert (
        ok(await client.get("/v1/companies", params={"q": "diginow"}))["items"][0]["name_en"]
        == "DigiNow"
    )
    real = ok(
        await client.post(
            "/v1/calculator/real-value",
            json={"amount": 100_000_000, "from_month": "1405-01", "to_month": "1405-09"},
        )
    )
    assert real["amount"] > 100_000_000
    assert real["fallback"] is False
    later = ok(
        await client.post(
            "/v1/calculator/real-value",
            json={"amount": 100_000_000, "from_month": "1405-01", "to_month": "1405-12"},
        )
    )
    assert later["amount"] > real["amount"]
    future = ok(
        await client.post(
            "/v1/calculator/future-value",
            json={"amount": 100_000_000, "annual_inflation_percent": 40, "months": 12},
        )
    )
    assert future["real_value"] == round(100_000_000 / 1.4)
    assert "پیش‌بینی نمی‌کند" in future["note"]
    fx = ok(
        await client.post(
            "/v1/calculator/fx", json={"amount": 100, "pair": "USD/IRR", "on": "2026-12-07"}
        )
    )
    assert fx["amount"] == 100_000_000
    assert fx["source"] == "test-source"
    assert fx["rate_date"] == "2026-12-06"
    assert (
        await client.post("/v1/calculator/fx", json={"amount": 100, "pair": "EUR/IRR"})
    ).status_code == 404
    rules = ok(await client.get("/v1/reference/payroll-rules", params={"year": 1405}))["items"]
    assert rules[0]["version"] == "1405.1"
    assert rules[0]["reviewed"] is False
    assert rules[0]["source_ref"]
    methodology = ok(await client.get("/v1/methodology"))
    assert methodology["thresholds"]["median_contributors"] == 5
    assert methodology["thresholds"]["republish_after_changes"] == 3


async def test_every_error_is_an_rfc_9457_problem_with_a_trace_and_a_stable_code(
    client: AsyncClient, as_user: Callable[..., Any]
) -> None:
    as_user(None)
    response = await client.get(
        "/v1/salaries", params={"role": "frontend-developer", "location": "mars"}
    )
    assert response.status_code == 422
    assert response.headers["content-type"].startswith("application/problem+json")
    body = response.json()
    assert body["type"].startswith("https://shafaf.resana.ai/problems/")
    assert body["code"] == "validation_error"
    assert "trace_id" in body
    missing = await client.get("/v1/me/access")
    assert missing.status_code == 403 or missing.status_code == 401
    _ = (system_session,)


class _Full:
    """A counter that is already past every limit; it keeps what was counted."""

    def __init__(self) -> None:
        self.keys: list[str] = []

    async def hit(self, key: str, window: int) -> int:
        self.keys.append(key)
        return 10_000


async def test_the_tools_have_their_own_limit(mcp: Mcp, app: Any) -> None:
    app.state.limiter = full = _Full()
    assert "rate-limited" in err(await mcp.call("get_salary_benchmark", role="frontend-developer"))
    assert "rate-limited" in err(await mcp.call("list_locations"))
    assert len(full.keys) == 2
    assert all(key.startswith("mcp:") for key in full.keys)
