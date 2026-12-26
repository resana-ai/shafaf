"""The author corrects an own salary and an own review: only what they send changes, wrong values are
refused, and nobody else can do it."""

from collections.abc import Callable
from typing import Any

import pytest
from httpx import AsyncClient
from sqlalchemy import select
from support import REVIEW, go_live, moderate

from shafaf_api.db import system_session
from shafaf_api.models.content import ReviewRevision
from shafaf_api.schemas.salary import BENEFITS

pytestmark = [pytest.mark.integration, pytest.mark.anyio]


async def test_every_benefit_is_kept_and_an_edit_changes_only_what_is_sent(
    client: AsyncClient, world: dict[str, Any], as_user: Callable[..., Any], ok: Any, key: Any
) -> None:
    body = {
        "role_id": world["roles"]["frontend-developer"],
        "location": "city:tabriz",
        "experience_band": "3-5",
        "entered_unit": "toman",
        "base_net": {"amount": 450_000_000, "currency": "IRR"},
        "benefits": dict.fromkeys(BENEFITS, True),
        "pay_delay": "never",
    }
    made = ok(await client.post("/v1/salary-submissions", json=body, headers=key()), 202)
    mine = ok(await client.get("/v1/me/contributions"))["salaries"][0]
    assert mine["benefits"] == dict.fromkeys(BENEFITS, True)
    assert mine["entered_unit"] == "toman"
    path, now = f"/v1/me/contributions/{made['id']}", {"If-Match": f'"{mine["version"]}"'}
    refused = await client.patch(path, json={"benefits": {"free_car": True}}, headers=now)
    assert refused.status_code == 422
    bonus = {"amount": 900_000_000, "currency": "IRR"}
    changed = ok(
        await client.patch(
            path, json={"bonus_annual": bonus, "benefits": {"meal": True}}, headers=now
        )
    )
    assert changed["bonus_annual"] == bonus
    assert changed["benefits"] == {"meal": True}
    assert changed["base_net"] == mine["base_net"]
    assert changed["pay_delay"] == "never"
    assert (await client.patch(path, json={"pay_delay": "often"}, headers=now)).status_code == 412
    as_user("usr_other")
    assert (await client.patch(path, json={"pay_delay": "often"})).status_code == 404


async def test_two_edits_of_a_published_review_add_up_while_readers_see_the_old_text(
    client: AsyncClient, world: dict[str, Any], as_user: Any, ok: Any, key: Any,
    sessionmaker: Any, platform: Any,
) -> None:  # fmt: skip
    slug = world["slugs"]["Acme"]
    as_user("usr_sara")
    made = ok(await client.post(f"/v1/companies/{slug}/reviews", json=REVIEW, headers=key()), 201)
    await moderate(client, ok)
    await go_live(sessionmaker, platform)
    as_user("usr_sara")
    path = f"/v1/reviews/{made['id']}"

    async def mine() -> dict[str, Any]:
        return dict(ok(await client.get("/v1/me/contributions"))["reviews"][0])

    async def edit(**body: Any) -> Any:
        version = (await mine())["version"]
        return await client.patch(path, json=body, headers={"If-Match": f'"{version}"'})

    for wrong in ({"overall": 900}, {**REVIEW["ratings"], "overall": 6}, {"luck": 3}):
        assert (await edit(ratings=wrong)).status_code == 422
    pros = "تیم همراه و یادگیری واقعی؛ جلسه‌های کوتاه و هدف‌های روشن."
    ok(await edit(pros=pros))
    ok(await edit(ratings={**REVIEW["ratings"], "overall": 2}))
    seen = await mine()
    assert seen["pros"] == REVIEW["pros"]
    assert seen["waiting_edit"]["pros"] == pros
    assert seen["waiting_edit"]["ratings"]["overall"] == 2
    async with system_session(sessionmaker) as session:
        states = (await session.scalars(select(ReviewRevision.status))).all()
    assert sorted(states) == ["pending_moderation", "replaced"]
