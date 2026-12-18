"""Shafaf's MCP tools (spec §6 "ابزارهای MCP"), mirrored from the REST endpoints they stand for.

- ``get_salary_benchmark`` and ``calculate_net_salary`` (``read``): published cells and a deterministic
  calculation; the depth of a benchmark is the depth the token's owner has (a user without a
  contribution gets a median band; a user with full access or a product's service token, percentiles).
- ``get_company_insights`` (``read``): ratings, summary with citations, interview trend; a section below its
  threshold comes back empty, never estimated.
- ``submit_salary`` (``outward``): the user's own salary, anonymously, only with their own token. An agent
  outside its autonomy limit gets ``pending_approval``; nothing is stored before ``core.approval.decided``.
"""

from typing import Annotated, Any, Literal

from mcp.server.mcpserver import Context, MCPServer
from pydantic import Field, ValidationError

from shafaf_api import clock
from shafaf_api.db import PUBLIC, tenant_session
from shafaf_api.errors import Problem
from shafaf_api.mcp import (
    Authority,
    ToolDeps,
    ToolError,
    arguments_of,
    authorize,
    count_call,
    gate,
    money,
    records,
)
from shafaf_api.mcp.actions import ACTIONS, HIDDEN, OURS, PAID, PERSON, WAITING
from shafaf_api.mcp.registry import add_actions
from shafaf_api.schemas.salary import SalaryIn
from shafaf_api.security import Principal
from shafaf_api.services import benchmarks as _benchmarks  # noqa: F401
from shafaf_api.services import companies as company_service
from shafaf_api.services import content as content_service
from shafaf_api.services import reference, salary, stats
from shafaf_api.services.common import audit
from shafaf_api.services.contributors import Access, Contributors
from shafaf_common.anonymity import DEFAULT_POLICY, count_bucket
from shafaf_common.persian import to_persian_digits
from shafaf_common.taxonomy import location_names

# name → (authority, scope); the README "API, MCP and events" table is generated from this.
CATALOG: dict[str, tuple[Authority, str]] = {
    "get_salary_benchmark": (Authority.READ, "shafaf.salaries:read"),
    "get_company_insights": (Authority.READ, "shafaf.companies:read"),
    "submit_salary": (Authority.OUTWARD, "shafaf.contributions:write"),
    "calculate_net_salary": (Authority.READ, "shafaf.salaries:read"),
}
FIRST = tuple(CATALOG)  # the tools written in this file; the others call a page's route
CATALOG |= {action.name: (action.authority, action.scope) for action in ACTIONS}
# Resana's search over all products; records.py looks at the scope of each kind of record
CATALOG["search_records"] = (Authority.READ, "shafaf.companies:read")
# What an agent may hold: never a scope that still waits for the user's yes.
AGENT_SCOPES = {scope for _, scope in CATALOG.values()} - WAITING
# What an outside app may ask a person for.
OUTSIDE_SCOPES = AGENT_SCOPES - OURS


async def _limit(deps: ToolDeps, principal: Principal) -> None:
    try:
        await count_call(deps, principal)
    except Problem as exc:
        raise ToolError(exc.slug, exc.title) from exc


def _wrap(exc: Problem) -> ToolError:
    extra = {
        k: v for k, v in exc.extra.items() if k in {"candidates", "question", "required_scope"}
    }
    return ToolError(exc.slug, exc.detail or exc.title, **extra)


PERIOD_FA = {"monthly": "ماهانه", "annual": "سالانه", "hourly": "ساعتی"}
ASKED = (
    "role_id",
    "location",
    "experience_band",
    "pay_period",
    "employment_type",
    "company_id",
    "benefits",
    "pay_delay",
    "period",
    "unit_confirmed",
)


async def salary_from(
    deps: ToolDeps, arguments: dict[str, Any]
) -> tuple[dict[str, Any], dict[str, str]]:
    """The body of the form from the tool's arguments: toman becomes rials here and nowhere else."""
    given = {k: v for k, v in arguments.items() if v is not None}
    amounts, sets, said = await money.read(deps, PAID, given)
    if "base_net" not in amounts and "base_gross" not in amounts:
        raise ToolError("validation-error", "Give the pay in net_toman or gross_toman")
    return {**{k: v for k, v in given.items() if k in ASKED}, **sets, **amounts}, said


async def perform_submit(
    deps: ToolDeps, user_id: str, payload: dict[str, Any], act: dict[str, Any] | None = None
) -> dict[str, Any]:
    """The submission itself: used for a person's own call and for an approved agent request."""
    body = SalaryIn.model_validate(payload)
    contributors = Contributors(deps.settings)
    async with tenant_session(deps.sessionmaker, PUBLIC) as session:
        row, grant = await salary.submit(
            session, deps.platform, contributors, deps.settings, user_id=user_id, body=body
        )
        audit(
            session,
            action="mcp.submit_salary",
            actor=f"user:{user_id}",
            subject=row.id,
            meta={"via": "agent_or_tool", **(act or {})},
        )
        return {
            "submission_id": row.id,
            "status": row.status,
            "access": {"unlock_until": grant.unlock_until.isoformat()},
            "anonymous": True,
            "delete_at": "/me/contributions",
        }


WORK_FA = {
    "full_time": "تمام‌وقت",
    "part_time": "پاره‌وقت",
    "contract": "قراردادی",
    "hourly": "ساعتی",
}


def card_text(payload: dict[str, Any], role_title: str | None = None) -> str:
    """The text a person approves: exactly the fields, in toman and Persian digits, and what anonymity means."""

    def toman(paid: dict[str, Any] | None) -> str:
        if not paid:
            return "—"
        said = money.words(paid["amount"], paid.get("currency", "IRR"))
        if paid.get("currency", "IRR") != "IRR":
            return said
        return f"{money.digits(paid['amount'] // 10)} تومان ({said})"

    place = location_names(str(payload.get("location", "country:ir")))[0]
    work = WORK_FA.get(str(payload.get("employment_type") or "full_time"), "")
    return (
        f"ثبت ناشناس حقوق: نقش {role_title or payload.get('role_id')} · {work} · {place} · سابقه {to_persian_digits(str(payload.get('experience_band')))}"
        f" · خالص {PERIOD_FA[str(payload.get('pay_period') or 'monthly')]} {toman(payload.get('base_net'))} · ناخالص {toman(payload.get('base_gross'))}. "
        "ناشناس ثبت می‌شود، فقط در آمار تجمیعی اثر دارد و هر وقت بخواهید از «مشارکت‌های من» حذفش می‌کنید."
    )


COMPARED = (money.Amount("amount", "compare_toman"),)
MONTH = (money.Amount("amount", "amount_toman", money=False),)


def register(server: MCPServer[Any], deps: ToolDeps) -> None:
    add_actions(server, deps, ACTIONS, HIDDEN, PERSON, OURS)

    @server.tool(
        name="search_records",
        description=(
            "Search companies and job titles of the public directory (by name) "
            "that this person may open. Every word of q must occur. total counts all of them; url opens the record."
        ),
    )
    async def search_records(
        ctx: Context,
        q: Annotated[str, Field(min_length=2, max_length=80)],
        limit: Annotated[int, Field(ge=1, le=20)] = 6,
    ) -> dict[str, Any]:
        return await records.search(ctx, deps, q, limit)

    @server.tool(
        name="get_salary_benchmark",
        meta={"ai.resana/scope": CATALOG["get_salary_benchmark"][1]},
        description=(
            "Salary benchmark of a role, location and experience band from published cells only: percentiles (or a rounded "
            "median band for a user without a contribution), sample-size bucket, the inflation base month and a link to the page. "
            "role is a role id, slug or free text (Persian or English); location is city:<id>, province:<id>, remote_domestic or "
            "remote_international (default: all of Iran). A cell below the privacy threshold falls back to a coarser level and says so. "
            "compare_toman adds where a month's pay stands. Amounts come back in toman and in words."
        ),
    )
    async def get_salary_benchmark(
        ctx: Context,
        role: str,
        location: str = "country:ir",
        experience_band: str = "all",
        basis: str = "real",
        pay: str = "net",
        compare_toman: money.Toman | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, deps, scope=CATALOG["get_salary_benchmark"][1])
        await _limit(deps, principal)
        contributors = Contributors(deps.settings)
        compared, _, said = await money.read(
            deps, COMPARED, {} if compare_toman is None else {"compare_toman": compare_toman}
        )
        try:
            stats.validate_query(location, experience_band, basis, pay)
            async with (
                tenant_session(deps.sessionmaker, PUBLIC) as public,
                tenant_session(deps.sessionmaker, PUBLIC, scope="stats") as session,
            ):
                role_row = await reference.resolve_role(public, role)
                if role_row is None:
                    found = await reference.find_roles(public, role, 5)
                    raise Problem(  # noqa: TRY301 - told to the model by the except below
                        404,
                        "role-not-found",
                        "Role not found",
                        candidates=[reference.view(r).as_dict() for r in found],
                    )
                # a product's service token (Kadr, Niroo, Copilot) reads like a full-access subscriber; a user reads what they earned
                access = (
                    Access("full", None)
                    if principal.kind == "service"
                    else await contributors.access(public, principal.sub)
                )
                cell, fallback = await stats.find_cell(
                    session, stats.CellQuery(role_row, location, experience_band, basis, pay)
                )
                if cell is None:
                    raise Problem(  # noqa: TRY301 - as above
                        422,
                        "cell-below-threshold",
                        "No publishable data for this cell or any coarser level",
                    )
                remaining = None
                request = ctx.request_context.request
                if access.full and principal.kind != "service" and request is not None:
                    remaining = await deps.app.state.guard.charge(
                        request, contributors.hash(principal.sub, "access"), cell.cell_key
                    )
                body = stats.render_cell(
                    cell,
                    role_row,
                    access,
                    fallback_from=fallback,
                    views_remaining=remaining,
                    base_url=str(deps.settings.public_url).rstrip("/"),
                )
                body = dict(money.spoken(body))
                if compared:
                    body["position"] = {
                        **stats.position(cell, compared["amount"], access),
                        "compared_with": said["compare_toman"],
                    }
                return body
        except Problem as exc:
            raise _wrap(exc) from exc

    @server.tool(
        name="get_company_insights",
        meta={"ai.resana/scope": CATALOG["get_company_insights"][1]},
        description=(
            "What employees and candidates say about a company: overall and sub-ratings (with a review-count range), "
            "strengths and weaknesses with citations to reviews, the interview process trend and the pay-timeliness index. "
            "company is a Persian or English name, slug or cmp_ id; an ambiguous name returns candidates instead of a guess. "
            "Any section below its anonymity threshold is empty, never estimated."
        ),
    )
    async def get_company_insights(
        ctx: Context, company: str, include: list[str] | None = None, lang: str = "fa"
    ) -> dict[str, Any]:
        principal = await authorize(ctx, deps, scope=CATALOG["get_company_insights"][1])
        await _limit(deps, principal)
        wanted = set(include or ["ratings", "summary", "interviews", "pay_timeliness"])
        from shafaf_api.services.search import PostgresSearch

        async with tenant_session(deps.sessionmaker, PUBLIC) as session:
            found, candidates = await company_service.by_ref(session, company, PostgresSearch())
            if found is None:
                if candidates:
                    return {
                        "candidates": [
                            {
                                "company_id": c.id,
                                "slug": c.slug,
                                "name_fa": c.name_fa,
                                "name_en": c.name_en,
                            }
                            for c in candidates[:5]
                        ]
                    }
                raise ToolError("company-not-found", "Company not found")
            cache = found.rating_cache or {}
            body: dict[str, Any] = {
                "company_id": found.id,
                "slug": found.slug,
                "name_fa": found.name_fa,
                "name_en": found.name_en,
                "url": f"{str(deps.settings.public_url).rstrip('/')}/companies/{found.slug}",
            }
            if "ratings" in wanted:
                authors = await company_service.published_authors(session, found.id)
                safe = authors >= DEFAULT_POLICY.min_rating_reviews and authors == cache.get(
                    "review_count"
                )
                ratings = {
                    k: v
                    for k, v in cache.items()
                    if safe
                    and k
                    in {
                        "overall",
                        "work_life",
                        "management",
                        "growth",
                        "pay_fairness",
                        "pay_timeliness",
                        "job_security",
                    }
                }
                body["ratings"] = {
                    **ratings,
                    "count_bucket": count_bucket(authors),
                }
            if "summary" in wanted:
                row = await company_service.current_summary(session, found.id)
                body["summary"] = (
                    None
                    if row is None
                    else {
                        "pros": row.pros,
                        "cons": row.cons,
                        "generated_with_ai": row.method == "ai",
                    }
                )
            if "interviews" in wanted:
                data = await content_service.interview_stats(
                    session, found.id, DEFAULT_POLICY.min_interview_stats
                )
                body["interview"] = (
                    None
                    if not data.get("available")
                    else {
                        "offer_rate_band": data["offer_rate_band"],
                        "median_duration_band": data["median_duration_band"],
                        "difficulty": data["difficulty"],
                        "common_stages": data["common_stages"],
                    }
                )
            if "pay_timeliness" in wanted:
                body["pay_timeliness"] = cache.get("pay_timeliness")
            return body

    @server.tool(
        name="submit_salary",
        description=(
            "Submit the USER'S OWN salary anonymously (never anyone else's). It joins the aggregate statistics only after "
            "validation and the next batch, and the user can delete it any time from their contributions. Always ask the user "
            "whether the amounts are in toman or rial, net or gross, and for a month, a year or an hour, and full time or not; never guess. net_toman and "
            "gross_toman are whole toman for one pay_period; net_usd and gross_usd only for a salary paid in dollars. Outside the agent's autonomy limit this returns pending_approval and "
            "stores nothing until the user approves."
        ),
        meta={
            "ai.resana/scope": CATALOG["submit_salary"][1],
            "ai.resana/subject-only": True,
        },  # Core shows the call and its approval to this person alone, never to an employer
    )
    async def submit_salary(
        ctx: Context,
        role_id: str,
        location: str,
        experience_band: str,
        pay_period: Literal["monthly", "annual", "hourly"],
        employment_type: Literal["full_time", "part_time", "contract", "hourly"],
        net_toman: money.Toman | None = None,
        gross_toman: money.Toman | None = None,
        net_usd: money.Dollars | None = None,
        gross_usd: money.Dollars | None = None,
        yearly_bonus_toman: money.Toman | None = None,
        company_id: str | None = None,
        benefits: dict[str, bool] | None = None,
        pay_delay: str | None = None,
        period: str | None = None,
        unit_confirmed: bool = False,
        external_ref: str | None = None,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, deps, scope=CATALOG["submit_salary"][1], on_behalf_of=True)
        await _limit(deps, principal)
        payload, said = await salary_from(
            deps,
            {
                "role_id": role_id,
                "location": location,
                "experience_band": experience_band,
                "pay_period": pay_period,
                "employment_type": employment_type,
                "net_toman": net_toman,
                "gross_toman": gross_toman,
                "net_usd": net_usd,
                "gross_usd": gross_usd,
                "yearly_bonus_toman": yearly_bonus_toman,
                "company_id": company_id,
                "benefits": benefits,
                "pay_delay": pay_delay,
                "period": period,
                "unit_confirmed": unit_confirmed,
            },
        )
        try:
            body = SalaryIn.model_validate(payload)
        except ValidationError as exc:
            raise ToolError(
                "validation-error", "Invalid input", errors=str(exc.errors()[:3])
            ) from exc
        role_title = None
        try:
            async with tenant_session(deps.sessionmaker, PUBLIC) as session:
                warnings = await salary.preflight(session, body)
                role_row = await reference.resolve_role(session, role_id)
                role_title = role_row.title_fa if role_row else None
        except Problem as exc:
            raise _wrap(exc) from exc
        slips = [w for w in warnings if w["code"] == "unit-confirmation-required"]
        if slips and not unit_confirmed:
            raise ToolError(
                "unit-confirmation-required",
                slips[0]["detail_fa"],
                candidates=money.spoken(slips[0]["candidates"]),
                question=slips[0]["question"],
            )
        held = await gate(
            deps,
            principal,
            authority=CATALOG["submit_salary"][0],
            action="submit_salary",
            summary=card_text(payload, role_title),
            arguments=arguments_of(ctx),
            key=f"submit_salary:{principal.sub}:{external_ref or clock.now().timestamp()}",
            subject_only=True,
        )
        if held is not None:
            return {
                **held,
                "external_ref": external_ref,
                "card": card_text(payload, role_title),
                "amounts": said,
            }
        try:
            result = await perform_submit(
                deps,
                principal.sub,
                payload,
                {"agent": principal.agent, "run": principal.run_id} if principal.agent else None,
            )
        except Problem as exc:
            raise _wrap(exc) from exc
        return {**result, "external_ref": external_ref, "amounts": said}

    @server.tool(
        name="calculate_net_salary",
        meta={"ai.resana/scope": CATALOG["calculate_net_salary"][1]},
        description=(
            "Deterministic gross to net (or net to gross) conversion of a monthly salary under the versioned payroll ruleset "
            "of the Jalali year (tax brackets, insurance, allowances); nothing is stored. amount_toman is a month's pay in "
            "whole toman; allowances_toman holds housing, grocery and child in toman, children is their number. Returns gross, net, a breakdown and the ruleset (year, version, source, effective date)."
        ),
    )
    async def calculate_net_salary(
        ctx: Context,
        amount_toman: money.Toman,
        direction: Literal["gross_to_net", "net_to_gross"],
        year: int | None = None,
        month: int | None = None,
        allowances_toman: dict[str, money.Toman] | None = None,
        children: int = 0,
        unit_confirmed: bool = False,
    ) -> dict[str, Any]:
        principal = await authorize(ctx, deps, scope=CATALOG["calculate_net_salary"][1])
        await _limit(deps, principal)
        from shafaf_api.api.v1.public import NetGrossIn, calculate
        from shafaf_common.jalali import to_jalali

        given = {"amount_toman": amount_toman, "unit_confirmed": unit_confirmed}
        amounts, _, said = await money.read(deps, MONTH, given)
        extra = {
            k: money.rials(v, f"allowances_toman.{k}") for k, v in (allowances_toman or {}).items()
        }
        allowances = {**extra, "children": children} if extra or children else None
        try:
            spec = NetGrossIn.model_validate(
                {
                    "amount": amounts["amount"],
                    "direction": direction,
                    "year": year,
                    "month": month,
                    "allowances": allowances,
                }
            )
        except ValidationError as exc:
            raise ToolError(
                "validation-error", "Invalid input", errors=str(exc.errors()[:3])
            ) from exc
        today = to_jalali(clock.now().date())
        async with tenant_session(deps.sessionmaker, PUBLIC) as session:
            try:
                rules = await reference.ruleset_for(
                    session,
                    spec.year or today.year,
                    spec.month or (today.month if spec.year in (None, today.year) else 12),
                )
            except Problem as exc:
                raise ToolError("ruleset-unavailable", "No payroll ruleset for this year") from exc
            return {**money.spoken(calculate(rules, spec)), "asked_for": said["amount_toman"]}
