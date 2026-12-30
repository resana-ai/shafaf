"""Every tool of ``mcp/actions.py`` is called once with valid values and reaches a real route.

A tool that names a route which is not there, or sends it something it cannot read, looks fine until
a person asks for it. ``STEPS`` are valid calls that must succeed, in this order. ``UNKNOWN`` are
tools whose thing only a longer story makes (another test has it): they get valid values and an id
that does not exist, and the route must answer that there is no such thing.
"""

import re
from collections.abc import Awaitable, Callable
from typing import Any

import pytest
from httpx import AsyncClient
from support import REVIEW, events, go_live, moderate

from shafaf_api import clock
from shafaf_api.db import system_session
from shafaf_api.ids import new_id
from shafaf_api.mcp import Authority, registry
from shafaf_api.mcp.actions import ACTIONS, PERSON
from shafaf_api.mcp.registry import REQUIRED, _versioned, inputs, routes
from shafaf_api.models.employer import EmployerAccount
from shafaf_api.models.public import Company

from .test_agent_actions import sees_tools
from .test_mcp_and_calculators import Mcp, mcp, publish_cited_summary  # noqa: F401 - fixture

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


def CURRENT(action: Any) -> str | None:  # noqa: N802
    return action.current  # type: ignore[no-any-return]


NONE = "x_none"
EARLIER: set[str] = set()
ROLE = "frontend-developer"
WHERE = {"role": ROLE, "location": "city:shiraz", "experience": "3-5"}
PAY = {"role_id": "$role", "location": "city:shiraz", "experience_band": "3-5"}
SAID = "ممنون از شما بابت بازخورد؛ بررسی می‌کنیم."
STEPS: list[tuple[str, dict[str, Any], str]] = [
    ("get_salaries", WHERE, ""),
    ("get_salary_trend", WHERE, ""),
    ("get_salary_distribution", WHERE, ""),
    ("compare_salaries", {"cells": [WHERE, WHERE]}, ""),
    ("get_salary_position", {**WHERE, "amount_toman": 45_000_000}, ""),
    ("get_advertised_salary", {"role": ROLE}, ""),
    ("get_remote_salary", {"role": ROLE}, ""),
    ("get_salary_coverage", {"role": ROLE}, ""),
    ("calculate_real_value", {"amount_toman": 45_000_000, "from_month": "1404-06"}, ""),
    ("calculate_future_value", {"amount_toman": 45_000_000, "annual_inflation_percent": 30}, ""),
    ("convert_currency", {"amount_foreign": 500, "on": "2026-12-07"}, ""),
    ("get_exchange_rate", {"date": "2026-12-07"}, ""),
    ("get_company_ratings", {"slug": "$slug"}, ""),
    ("get_company_summary", {"slug": "$summary_company"}, ""),
    ("get_company_salaries", {"slug": "$slug"}, ""),
    ("list_company_reviews", {"slug": "$slug"}, ""),
    ("get_review", {"review_id": "$review"}, ""),
    ("list_interview_experiences", {"slug": "$slug"}, ""),
    ("get_interview_statistics", {"slug": "$slug"}, ""),
    ("check_review_text", {"pros": REVIEW["pros"], "cons": REVIEW["cons"]}, ""),
    ("report_content", {"target_type": "review", "target_id": "$review", "reason": "spam"}, ""),
    ("report_wrong_summary", {"slug": "$summary_company"}, ""),
    ("suggest_company", {"name_fa": "نوآوران", "city": "تهران"}, ""),
    ("suggest_role", {"title": "مهندس داده"}, ""),
    ("check_salary_report", {**PAY, "net_toman": 45_000_000}, ""),
    ("list_my_contributions", {}, "mine:salaries.0.id"),
    ("get_my_salary_report", {"submission_id": "$mine"}, ""),
    ("update_my_salary_report", {"contribution_id": "$mine", "net_toman": 46_000_000}, ""),
    ("update_my_settings", {"language": "en"}, ""),
    ("mark_review_helpful", {"review_id": "$review"}, ""),
    ("unmark_review_helpful", {"review_id": "$review"}, ""),
    ("update_company_page", {"company_id": "$company", "website": "https://acme.example/fa"}, ""),
    ("list_company_managers", {"company_id": "$company"}, ""),
    ("list_reviews_to_answer", {"company_id": "$company"}, ""),
    (
        "answer_review",
        {"company_id": "$company", "review_id": "$review", "body": SAID},
        "answer:id",
    ),
    ("update_answer", {"response_id": "$answer", "body": SAID + " باز هم ممنون."}, ""),
    ("get_employer_statistics", {"company_id": "$company"}, ""),
    ("update_employer_settings", {"weekly_digest": False}, ""),
    (
        "check_benchmark_coverage",
        {"roles": [ROLE], "locations": ["city:shiraz"], "experience_bands": ["3-5"]},
        "",
    ),
]
UNKNOWN: dict[str, dict[str, Any]] = {
    "get_interview_experience": {"interview_id": NONE},
    "mark_interview_helpful": {"interview_id": NONE},
    "appeal_moderation": {
        "case_id": NONE,
        "explanation": "این تصمیم درست نبود و باید دوباره دیده شود.",
    },
    "get_appeal": {"appeal_id": NONE},
    "get_company_claim": {"claim_id": NONE},
    "get_benchmark_report": {"report_id": NONE},
}


async def test_a_change_can_read_the_item_it_changes() -> None:
    """``If-Match`` needs the version, so the address it is read from must exist."""
    for action in ACTIONS:
        path = action.route.split(" ")[1]
        if _versioned(routes()[action.route]):
            source = re.sub(r"{\w+}", "{}", f"GET {CURRENT(action) or path}")
            assert source in {re.sub(r"{\w+}", "{}", name) for name in routes()}, action.name


def _fill(value: Any, known: dict[str, Any]) -> Any:
    if isinstance(value, dict):
        return {key: _fill(one, known) for key, one in value.items()}
    if isinstance(value, list):
        return [_fill(one, known) for one in value]
    return known[value[1:]] if isinstance(value, str) and value.startswith("$") else value


async def walk(call: Callable[..., Awaitable[dict[str, Any]]], known: dict[str, Any]) -> None:
    page = {
        a.name
        for a in ACTIONS
        if a.authority is Authority.CRITICAL and not getattr(a, "after_yes", False)
    }
    named = {step[0] for step in STEPS} | set(UNKNOWN) | EARLIER
    plain: list[tuple[str, dict[str, Any], str]] = [
        (action.name, {}, "")
        for action in ACTIONS
        if action.name not in named
        and (action.name in page or not any(f.default is REQUIRED for f in inputs(action)))
    ]
    left = {a.name for a in ACTIONS} - named - {name for name, _, _ in plain}
    assert not left, f"no valid call for {sorted(left)}"
    wrong: dict[str, str] = {}
    for name, given, keep in [
        *STEPS,
        *((name, args, "") for name, args in UNKNOWN.items()),
        *plain,
    ]:
        if name in page:
            continue  # it never acts: test_a_critical_action_only_returns_the_page
        try:
            answer = await call(name, **_fill(given, known))
        except KeyError as exc:
            wrong[name] = f"an earlier call did not give {exc}"
            continue
        said = str(answer["content"][0]["text"]) if answer.get("content") else ""
        if name in PERSON:  # not part of the owner's yes: the page, and nothing is done
            if '"requires_human"' not in said or '"link"' not in said:
                wrong[name] = f"expected the page: {said[:300]}"
        elif name in UNKNOWN:
            if not answer.get("isError") or not re.search(r"\bnot-found\b|-not-found:", said):
                wrong[name] = f"expected no such thing: {said[:300]}"
        elif answer.get("isError"):
            wrong[name] = said[:300]
        elif (done := answer["structuredContent"]).get("status") != "ok":
            wrong[name] = str(done)[:300]
        elif keep:
            found = done["result"]
            for part in keep.split(":", 1)[1].split("."):
                found = found[int(part)] if isinstance(found, list) else found[part]
            known[keep.split(":", 1)[0]] = found
    assert not wrong, "\n" + "\n".join(f"{name}: {why}" for name, why in wrong.items())


async def test_every_tool_reaches_its_route_with_valid_values(
    app: Any, client: AsyncClient, world: dict[str, Any], as_user: Any, ok: Any, key: Any, sessionmaker: Any, platform: Any,
    publish_cell: Any, mcp: Mcp, monkeypatch: pytest.MonkeyPatch,  # noqa: F811
) -> None:  # fmt: skip
    async def unlimited(*_: Any) -> None: ...

    monkeypatch.setattr(registry, "count_call", unlimited)
    company, role = world["companies"]["Acme"], world["roles"][ROLE]
    await publish_cell(role_id=role)
    async with system_session(sessionmaker) as session:
        page = await session.get_one(Company, company)
        page.claim_status, page.managed_by_org_id = "claimed", "org_acme"
        session.add(EmployerAccount(id=new_id("eac"), company_id=company, org_id="org_acme", user_id="usr_hr", role="owner", verification_method="manual",
                                    verified_at=clock.now(), tenant_id="org_acme"))  # fmt: skip
    as_user("usr_sara")
    slug = world["slugs"]["Acme"]
    ok(await client.post(f"/v1/companies/{slug}/reviews", json=REVIEW, headers=key()), 201)
    await moderate(client, ok)
    await go_live(sessionmaker, platform)
    known: dict[str, Any] = {"slug": slug, "company": company, "role": role}
    await publish_cited_summary(world, sessionmaker)
    known["summary_company"] = world["slugs"]["DigiNow"]
    known["review"] = (await events(sessionmaker, "shafaf.review.published"))[0]["data"][
        "review_id"
    ]
    as_user("usr_reader")
    body = {"role_id": role, "location": "city:tabriz", "experience_band": "3-5", "entered_unit": "toman",
            "base_net": {"amount": 450_000_000, "currency": "IRR"}}  # fmt: skip
    ok(await client.post("/v1/salary-submissions", json=body, headers=key()), 202)
    sees_tools(app)  # ``as_user`` put its own caller in place of the tools' one
    scopes = " ".join(sorted({action.scope for action in ACTIONS}))
    desk = {a.name for a in ACTIONS if "/employer" in a.route or a.name == "update_company_page"}

    async def call(name: str, **arguments: Any) -> dict[str, Any]:
        mcp.act(
            "usr_hr" if name in desk else "usr_reader",
            agent="hamyar",
            scope=scopes,
            by_core="resana-core",
        )
        return await mcp.call(name, **arguments)

    await walk(call, known)
