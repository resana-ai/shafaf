"""A tool of ``mcp/actions.py`` is the page's own route: one that acts, one refused, one that waits
for approval, one that only returns the page."""

from typing import Annotated, Any

import pytest
from fastapi import Depends
from httpx import AsyncClient

from shafaf_api import security
from shafaf_api.platform.fake import FakePlatform

from .test_mcp_and_calculators import SCOPES, Mcp, err, mcp  # noqa: F401 - fixture

pytestmark = [pytest.mark.integration, pytest.mark.anyio]
DEP = security.optional_principal
ALL = f"{SCOPES} shafaf.contributions:read shafaf.reviews:write"


def sees_tools(app: Any) -> None:
    """``client`` is a person in their browser; a route behind a tool sees the tool's own caller."""
    person = app.dependency_overrides[DEP]

    async def who(found: Annotated[Any, Depends(person)]) -> Any:
        return security.CLEARED.get() or found

    app.dependency_overrides[DEP] = who


@pytest.fixture(autouse=True)
def caller(app: Any, client: AsyncClient) -> None:
    sees_tools(app)


def done(result: dict[str, Any]) -> dict[str, Any]:
    assert not result.get("isError"), result
    return dict(result["structuredContent"])


async def test_a_write_acts_and_says_how_to_undo_it(
    mcp: Mcp,  # noqa: F811
    world: dict[str, Any],
    platform: FakePlatform,
) -> None:
    mcp.act(agent="hamyar", scope=ALL, by_core="resana-core")
    out = done(await mcp.call("update_my_settings", language="en"))
    assert out["status"] == "ok"
    assert out["undo"]
    assert platform.approvals == []
    assert done(await mcp.call("get_my_settings"))["result"]["language"] == "en"
    roles = done(await mcp.call("search_roles", q="فرانت"))["result"]
    assert "frontend-developer" in str(roles)


async def test_an_outward_action_waits_for_the_person_alone(
    mcp: Mcp,  # noqa: F811
    world: dict[str, Any],
    platform: FakePlatform,
) -> None:
    mcp.act(agent="hamyar", scope=ALL)
    platform.policy = "approval"
    waiting = done(await mcp.call("suggest_company", name_fa="نوآوران", city="تهران"))
    assert waiting["status"] == "pending_approval"
    assert waiting["approval_id"]
    asked = {"name_fa": "نوآوران", "city": "تهران"}
    assert platform.approvals[-1]["payload"] == asked == platform.policy_calls[-1]["arguments"]
    assert platform.approvals[-1]["subject_only"] is True  # an employer never sees it
    platform.policy = "allow"
    assert (
        done(await mcp.call("suggest_company", name_fa="نوآوران", city="تهران"))["status"] == "ok"
    )


async def test_a_critical_action_only_returns_the_page(mcp: Mcp, world: dict[str, Any]) -> None:  # noqa: F811
    mcp.act(agent="hamyar", scope=ALL)
    out = done(await mcp.call("delete_all_my_contributions", confirm="delete"))
    assert out["status"] == "requires_human"
    assert out["link"].endswith("/me/settings")


async def test_no_scope_and_nobody_mean_no(mcp: Mcp, world: dict[str, Any]) -> None:  # noqa: F811
    mcp.act(agent="hamyar")
    assert "shafaf.reviews:write" in err(await mcp.call("suggest_company", name_fa="نوآوران"))
    assert "shafaf.contributions:read" in err(
        await mcp.call("update_my_salary_report", contribution_id="sub_none", net_toman=25_000_000)
    )
    mcp.act(agent="hamyar", scope=ALL, by_core="resana-core")
    assert "Nothing was changed" in err(
        await mcp.call("get_my_salary_report", submission_id="sub_none")
    )


async def test_the_tools_have_their_own_limit(mcp: Mcp, world: dict[str, Any]) -> None:  # noqa: F811
    refused = [(await mcp.call("list_industries")).get("isError") for _ in range(61)]
    assert not any(refused[:60])
    assert refused[60]


async def test_what_a_person_gave_is_shown_to_that_person_alone(
    app: Any,
    mcp: Mcp,  # noqa: F811
    world: dict[str, Any],
    client: AsyncClient,
    as_user: Any,
    ok: Any,
    key: Any,
) -> None:
    from support import REVIEW

    as_user("usr_sara")
    ok(
        await client.post(
            f"/v1/companies/{world['slugs']['Acme']}/reviews", json=REVIEW, headers=key()
        ),
        201,
    )
    app.dependency_overrides.pop(
        DEP
    )  # from here the route finds its caller as it does in production
    mcp.act("usr_sara", agent="hamyar", scope=ALL, by_core="resana-core")
    own = done(await mcp.call("list_my_contributions"))["result"]
    assert "Acme" in str(own) or world["companies"]["Acme"] in str(own), own
    mcp.act("usr_omid", agent="hamyar", scope=ALL, by_core="resana-core")
    assert str(world["companies"]["Acme"]) not in str(
        done(await mcp.call("list_my_contributions"))["result"]
    )
    mcp.act("usr_sara", agent="app", scope=ALL, by_core="app_from_outside")
    assert "own assistant" in err(await mcp.call("list_my_contributions"))


async def test_only_who_manages_a_company_answers_its_reviews_and_the_rest_is_the_page(
    mcp: Mcp,  # noqa: F811
    world: dict[str, Any],
) -> None:
    cid = world["companies"]["Acme"]
    scope = f"{SCOPES} shafaf.employer:read shafaf.employer:write"
    mcp.act("usr_stranger", agent="hamyar", scope=scope, by_core="resana-core")
    answer = await mcp.call(
        "answer_review", company_id=cid, review_id="rev_x", body="ممنون از شما بابت بازخورد"
    )
    assert "Nothing was changed" in err(answer)
    assert "Nothing was changed" in err(await mcp.call("list_reviews_to_answer", company_id=cid))
    page = done(await mcp.call("update_employer_settings", weekly_digest=False))
    assert page["status"] == "requires_human"
    assert page["link"].endswith("/employer")


async def test_a_salary_goes_in_as_toman_and_a_slip_never_reaches_the_figures(
    mcp: Mcp,  # noqa: F811
    world: dict[str, Any],
    platform: FakePlatform,
) -> None:
    def through_core() -> None:
        mcp.act("usr_sara", agent="hamyar", scope=ALL, by_core="resana-core")

    def straight() -> None:  # the tool asks for the approval itself; Core's gateway did it already
        mcp.act("usr_sara", agent="hamyar", scope=ALL)

    pay = {
        "role_id": world["roles"]["accountant"],
        "location": "city:tabriz",
        "experience_band": "0-1",
        "pay_period": "monthly",
        "employment_type": "full_time",
    }

    async def count() -> int:
        through_core()
        return len(done(await mcp.call("list_my_contributions"))["result"]["salaries"])

    straight()
    for wrong in (25, "25", "۲۵", "۲۵ تا ۳۵ میلیون تومان"):
        assert "25000000 for 25 million toman" in err(
            await mcp.call("submit_salary", **pay, net_toman=wrong)
        )
        assert "25000000 for 25 million toman" in err(
            await mcp.call("check_salary_report", **pay, net_toman=wrong)
        )
        assert "25000000 for 25 million toman" in err(
            await mcp.call("calculate_net_salary", amount_toman=wrong, direction="gross_to_net")
        )
        assert "25000000 for 25 million toman" in err(
            await mcp.call(
                "calculate_future_value", amount_toman=wrong, annual_inflation_percent=30
            )
        )
    slip = err(
        await mcp.call("submit_salary", **pay, net_toman=250_000_000)
    )  # 25 million toman in rials
    assert "rials sent as toman" in slip
    assert "۲۵ میلیون تومان" in slip
    assert "unit_confirmed" in slip
    assert "net_toman or gross_toman" in err(await mcp.call("submit_salary", **pay))
    assert "one currency" in err(
        await mcp.call("submit_salary", **pay, net_toman=25_000_000, gross_usd=900)
    )
    assert platform.approvals == []
    assert await count() == 0
    ready = done(await mcp.call("check_salary_report", **pay, net_toman="۲۵ میلیون تومان"))
    assert ready["amounts"] == {"net_toman": "۲۵ میلیون تومان"}
    assert ready["result"]["ok"] is True
    platform.policy = "approval"
    straight()
    waiting = done(await mcp.call("submit_salary", **pay, net_toman=25_000_000))
    assert "۲۵ میلیون تومان" in waiting["card"]
    assert "۲۵ میلیون تومان" in platform.approvals[-1]["summary"]
    assert await count() == 0
    platform.policy = "allow"
    straight()
    assert done(await mcp.call("submit_salary", **pay, net_toman=25_000_000))["amounts"] == {
        "net_toman": "۲۵ میلیون تومان"
    }
    through_core()
    own = done(await mcp.call("list_my_contributions"))["result"]["salaries"]
    assert [one["base_net"] for one in own] == [
        {"amount": 250_000_000, "currency": "IRR", "toman": 25_000_000, "words": "۲۵ میلیون تومان"}
    ]
    # A correction must first read the current salary. A direct outside
    # agent cannot do that, even if it supplies both scopes.
    platform.policy = "approval"
    straight()
    prior = len(platform.approvals)
    assert "own assistant" in err(
        await mcp.call(
            "update_my_salary_report", contribution_id=own[0]["id"], net_toman="۲۸ میلیون"
        )
    )
    assert len(platform.approvals) == prior
    through_core()
    assert (
        done(await mcp.call("list_my_contributions"))["result"]["salaries"][0]["base_net"]["toman"]
        == 25_000_000
    )
    platform.policy = "allow"
    changed = done(
        await mcp.call(
            "update_my_salary_report", contribution_id=own[0]["id"], net_toman="۲۸ میلیون"
        )
    )
    assert changed["before"]["base_net"]["words"] == "۲۵ میلیون تومان"
    assert changed["result"]["base_net"]["amount"] == 280_000_000


async def test_a_report_keeps_its_currency(
    client: AsyncClient, world: dict[str, Any], as_user: Any, ok: Any, key: Any
) -> None:
    as_user("usr_omid")
    body = {
        "role_id": world["roles"]["accountant"],
        "location": "city:tabriz",
        "experience_band": "0-1",
        "entered_unit": "toman",
        "base_net": {"amount": 250_000_000, "currency": "IRR"},
    }
    made = ok(await client.post("/v1/salary-submissions", json=body, headers=key()), 202)
    mixed = {"base_net": {"amount": 300_000, "currency": "USD"}, "unit_confirmed": True}
    refused = await client.patch(f"/v1/me/contributions/{made['id']}", json=mixed)
    assert refused.status_code == 422
    assert "IRR" in refused.text
