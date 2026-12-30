"""Public reference endpoints and the calculators (no sign-in, no personal data, no storage)."""

from datetime import date
from typing import Annotated, Any, Literal

from fastapi import APIRouter, Depends, Query, Request, Response
from pydantic import Field
from sqlalchemy import select

from shafaf_api import clock
from shafaf_api.deps import ContributorsDep, PublicDB, SettingsDep
from shafaf_api.domain.seasons import jalali_today, month_key, parse_month
from shafaf_api.errors import STANDARD_ERRORS, Problem, problem_responses
from shafaf_api.i18n import request_language
from shafaf_api.idempotency import IdempotentRoute
from shafaf_api.ids import new_id
from shafaf_api.models.public import RoleSuggestion
from shafaf_api.ratelimit import limit as rate_limit
from shafaf_api.schemas.common import Strict
from shafaf_api.security import MaybePrincipal, require_user
from shafaf_api.services import guard, reference
from shafaf_common.anonymity import DEFAULT_POLICY, EXPERIENCE_BANDS, SIZE_BANDS
from shafaf_common.payroll import Allowances, gross_to_net, net_to_gross, notes_for
from shafaf_common.taxonomy import FAMILIES, INDUSTRIES, TAXONOMY_VERSION, search_locations

router = APIRouter(tags=["reference"], route_class=IdempotentRoute)


Limited = Annotated[None, Depends(rate_limit("public_read"))]
CalcLimited = Annotated[None, Depends(rate_limit("calculator"))]


@router.get("/roles", responses=problem_responses(*STANDARD_ERRORS))
async def search_roles(
    session: PublicDB,
    _: Limited,
    q: Annotated[str | None, Query(min_length=2, max_length=80)] = None,
    limit: Annotated[int, Query(ge=1, le=300)] = 200,
) -> dict[str, Any]:
    """Autocomplete with Persian normalisation and Finglish: «برنامه نویس», «برنامه‌نويس» and "barname nevis" agree.
    Without ``q``: the whole directory, roles with published data first."""
    from shafaf_api.models.stats import AggregateCell
    from shafaf_api.services.stats import active_version

    version = await active_version(session)
    with_data: set[str] = set()
    if version is not None:
        with_data = set(
            (
                await session.scalars(
                    select(AggregateCell.role_id)
                    .where(
                        AggregateCell.data_version == version.version,
                        AggregateCell.series == "reported",
                    )
                    .distinct()
                )
            ).all()
        )
    if q:
        # Preserve relevance for autocomplete, including exact aliases and Persian spellings.
        rows = await reference.find_roles(session, q, limit)
    else:
        rows = sorted(
            await reference.all_roles(session), key=lambda r: (r.id not in with_data, r.slug)
        )[:limit]
    items = [
        {**reference.view(r).as_dict(), "aliases": r.aliases, "has_data": r.id in with_data}
        for r in rows
    ]
    return {
        "items": items,
        "taxonomy_version": TAXONOMY_VERSION,
        "suggest": None
        if rows or not q
        else {
            "nearest_families": [
                {"id": k, "title_fa": v[0], "title_en": v[1]} for k, v in FAMILIES.items()
            ][:4],
            "action": "POST /v1/role-suggestions",
        },
    }


@router.get("/roles/{role_id}", responses=problem_responses(*STANDARD_ERRORS))
async def get_role(session: PublicDB, _: Limited, role_id: str) -> dict[str, Any]:
    from shafaf_api.models.stats import AggregateCell
    from shafaf_api.services.stats import active_version

    role = await reference.resolve_role(session, role_id)
    if role is None:
        raise Problem(404, "role-not-found", "Role not found")
    version = await active_version(session)
    locations: list[str] = []
    if version is not None:
        locations = sorted(
            set(
                (
                    await session.scalars(
                        select(AggregateCell.location).where(
                            AggregateCell.data_version == version.version,
                            AggregateCell.role_id == role.id,
                            AggregateCell.series == "reported",
                        )
                    )
                ).all()
            )
        )
    related = (
        await session.scalars(
            select(type(role))
            .where(type(role).family == role.family, type(role).id != role.id)
            .limit(8)
        )
    ).all()
    return {
        **reference.view(role).as_dict(),
        "isco_code": role.isco_code,
        "aliases": role.aliases,
        "related": [reference.view(r).as_dict() for r in related],
        "locations_with_data": locations,
    }


@router.get("/locations", responses=problem_responses(*STANDARD_ERRORS))
async def locations(_: Limited, q: Annotated[str, Query(max_length=60)] = "") -> dict[str, Any]:
    return {"items": search_locations(q, 15 if q.strip() else None)}


@router.get("/industries")
async def industries(_: Limited) -> dict[str, Any]:
    return {
        "industries": [{"id": k, "name_fa": v[0], "name_en": v[1]} for k, v in INDUSTRIES.items()],
        "size_bands": list(SIZE_BANDS),
        "experience_bands": list(EXPERIENCE_BANDS),
    }


@router.get("/methodology")
async def methodology(session: PublicDB, _: Limited) -> dict[str, Any]:
    from shafaf_api.services.stats import active_version

    version = await active_version(session)
    p = DEFAULT_POLICY
    return {
        "data_version": version.version if version else None,
        "cpi_base_month": version.cpi_base_month if version else None,
        "latest_price_index_month": await reference.latest_index_month(session),
        "thresholds": {
            "median_contributors": p.min_median,
            "median_companies": p.min_companies,
            "quartile_contributors": p.min_quartiles,
            "company_role_contributors": p.min_company_cell,
            "company_min_employees": p.min_company_size,
            "republish_after_changes": p.min_change_to_republish,
            "rating_reviews": p.min_rating_reviews,
            "star_distribution_reviews": p.min_rating_distribution,
            "summary_reviews": p.min_summary_reviews,
            "interview_stats_experiences": p.min_interview_stats,
        },
        "rounding": "به نزدیک‌ترین ۵۰۰ هزار تومان؛ برای مبلغ‌های بالای ۵۰ میلیون تومان، حدود یک درصد.",
        "publication": "اعداد حداکثر روزی یک بار و فقط بعد از حداقل ۳ مشارکت جدید به‌روز می‌شوند؛ نظرها ۱ تا ۷ روز با تأخیر تصادفی منتشر می‌شوند.",
        "sources": {
            "price_index": "مرکز آمار ایران / بانک مرکزی (یک نفر وارد و نفر دوم بررسی می‌کند)",
            "fx": "منبع مجاز، همراه با تاریخ و نام آن",
        },
        "series": ["reported", "advertised"],
        "taxonomy_version": TAXONOMY_VERSION,
        "policy_floor_note": "این حداقل‌ها هیچ‌وقت کمتر از این نمی‌شوند.",
    }


class RoleSuggestionIn(Strict):
    title: str = Field(min_length=2, max_length=120)


@router.post("/role-suggestions", status_code=202, responses=problem_responses(*STANDARD_ERRORS))
async def suggest_role(
    body: RoleSuggestionIn,
    session: PublicDB,
    contributors: ContributorsDep,
    principal: Annotated[Any, Depends(require_user("shafaf.contributions:write"))],
) -> dict[str, Any]:
    """Shafaf never creates a role; the title goes to the queue of the Core ``skills`` taxonomy."""
    row = RoleSuggestion(
        id=new_id("rsg"),
        title=body.title,
        suggested_by_hash=await contributors.ensure_link(session, principal.sub, "suggestion"),
    )
    session.add(row)
    return {"id": row.id, "status": "pending"}


@router.post("/captcha")
async def captcha(request: Request, settings: SettingsDep) -> dict[str, str]:
    """A small challenge for the step between the daily quota and the 429."""
    return guard.make_challenge(settings.secret_bytes)


class CaptchaSolve(Strict):
    token: str
    answer: int


@router.post("/captcha/solve", responses=problem_responses(*STANDARD_ERRORS))
async def captcha_solve(body: CaptchaSolve, settings: SettingsDep) -> dict[str, str]:
    return {
        "pass": guard.solve_challenge(settings.secret_bytes, body.token, body.answer),
        "header": "X-Shafaf-Captcha",
    }


@router.get("/transparency")
async def transparency(request: Request, _: Limited) -> dict[str, Any]:
    """The quarterly transparency counts: what was received, decided and removed, by reason (spec §3).
    Counts only: no text, no author, no requester."""
    from sqlalchemy import func

    from shafaf_api.db import system_session
    from shafaf_api.models.content import InterviewExperience, Review
    from shafaf_api.models.moderation import ModerationCase, TakedownRequest

    async with system_session(request.app.state.sessionmaker) as session:
        received = {
            "reviews": int(await session.scalar(select(func.count()).select_from(Review)) or 0),
            "interviews": int(
                await session.scalar(select(func.count()).select_from(InterviewExperience)) or 0
            ),
        }
        status = {
            s: int(c)
            for s, c in (
                await session.execute(select(Review.status, func.count()).group_by(Review.status))
            ).all()
        }
        decided = (
            await session.execute(
                select(ModerationCase.decision, ModerationCase.reason_code, func.count())
                .where(ModerationCase.status == "decided")
                .group_by(ModerationCase.decision, ModerationCase.reason_code)
            )
        ).all()
        takedowns = (
            await session.execute(
                select(
                    TakedownRequest.requester_type, TakedownRequest.decision, func.count()
                ).group_by(TakedownRequest.requester_type, TakedownRequest.decision)
            )
        ).all()
    return {
        "received": received,
        "review_status": status,
        "decisions": [{"decision": d, "reason": r, "count": int(c)} for d, r, c in decided],
        "takedown_requests": [
            {"requester_type": t, "decision": d, "count": int(c)} for t, d, c in takedowns
        ],
    }


EVENT_TYPES = {
    "shafaf.review.published": {"org": "managing organisation", "use": "a new review to answer"},
    "shafaf.review.removed": {
        "org": "managing organisation",
        "use": "refresh the rating cache and the reply queue",
    },
    "shafaf.report.ready": {
        "org": "buying organisation",
        "use": "fetch the benchmark report into the HRIS",
    },
    "shafaf.benchmark.updated": {
        "org": "annual subscribers and data partners",
        "use": "sync published cells (percentiles are read from the API)",
    },
}


@router.get("/webhook-event-types")
async def webhook_event_types() -> dict[str, Any]:
    return {
        "items": [{"type": k, **v} for k, v in EVENT_TYPES.items()],
        "never_delivered": ["shafaf.salary.submitted"],
        "subscriptions": "created in Core (business.resana.ai/settings)",
    }


# --- reference data and calculators ----------------------------------------------------------------------


@router.get("/reference/payroll-rules", responses=problem_responses(404, 422, 429))
async def payroll_rules(
    session: PublicDB, _: CalcLimited, year: int | None = None
) -> dict[str, Any]:
    """List rule versions for the requested Solar Hijri year. A missing ruleset returns 404.

    نسخه‌های مقررات سال شمسی انتخاب‌شده را ببینید. اگر مقرراتی برای آن سال موجود نباشد، پاسخ ۴۰۴ است.
    """
    rulesets = await reference.load_rulesets(session)
    if year is not None:
        rulesets = [r for r in rulesets if r.year == year]
    if not rulesets:
        raise Problem(404, "ruleset-unavailable", "No payroll ruleset for this year")
    return {
        "items": [r.summary() for r in sorted(rulesets, key=lambda r: (r.year, r.effective_from))]
    }


@router.get("/reference/price-index", responses=problem_responses(422, 429))
async def price_index(
    session: PublicDB,
    _: CalcLimited,
    start: Annotated[str | None, Query(alias="from")] = None,
    to: str | None = None,
) -> dict[str, Any]:
    """List approved monthly indices from `from` through `to` in Solar Hijri YYYY-MM order.

    ماه‌های تأییدشده در بازه، از جمله ماه آغاز و پایان، به‌ترتیب زمانی برمی‌گردند. اگر داده‌ای موجود نباشد، فهرست خالی است.
    """
    rows = await reference.price_series(session, start, to)
    return {
        "items": [
            {"month": r.month, "value": float(r.value), "source": r.source, "version": r.version}
            for r in rows
        ]
    }


@router.get("/reference/fx-rates", responses=problem_responses(404, 422, 429))
async def fx_rates(
    session: PublicDB,
    _: CalcLimited,
    pair: str = "USD/IRR",
    on: Annotated[date | None, Query(alias="date")] = None,
    kind: Literal["official", "market"] = "market",
) -> dict[str, Any]:
    """Return the latest rate on or before `date`. A gap longer than seven days returns 404.

    آخرین نرخ تا تاریخ درخواستی را ببینید. اگر بیش از هفت روز از آخرین نرخ گذشته باشد، پاسخ ۴۰۴ است.
    """
    row = await reference.fx_lookup(session, pair, on or jalali_today(clock.now()), kind)
    return {
        "pair": row.pair,
        "kind": row.kind,
        "rate": float(row.rate),
        "date": row.day.isoformat(),
        "source": row.source,
        "retrieved_at": row.retrieved_at.isoformat(),
    }


class AllowancesIn(Strict):
    housing: int | Literal["default"] | None = None
    grocery: int | Literal["default"] | None = None
    child: int | None = Field(default=None, ge=0)
    children: int = Field(default=0, ge=0, le=10)


class NetGrossIn(Strict):
    amount: int = Field(ge=0, le=10**12, description="monthly, in rials")
    direction: Literal["gross_to_net", "net_to_gross"]
    year: int | None = Field(default=None, ge=1390, le=1500)
    month: int | None = Field(default=None, ge=1, le=12)
    allowances: AllowancesIn | None = None


def calculate(rules: Any, body: NetGrossIn, language: str = "fa") -> dict[str, Any]:
    spec = body.allowances
    allowances = Allowances(
        housing=None if spec is None or spec.housing in (None, "default") else int(spec.housing),
        grocery=None if spec is None or spec.grocery in (None, "default") else int(spec.grocery),
        child=None if spec is None else spec.child,
        children=0 if spec is None else spec.children,
    )
    result = (
        gross_to_net(rules, body.amount, allowances)
        if body.direction == "gross_to_net"
        else net_to_gross(rules, body.amount, allowances)
    )
    return {
        **{
            k: result[k]
            for k in (
                "gross",
                "net",
                "tax",
                "employee_insurance",
                "employer_insurance",
                "employer_cost",
                "taxable_income",
            )
        },
        "breakdown": result["breakdown"],
        "ruleset": {
            k: rules.summary()[k]
            for k in ("year", "version", "pack_version", "source_ref", "effective_from", "reviewed")
        },
        "notes": notes_for(rules, language),
        "stored": False,
    }


@router.post("/calculator/net-gross", responses=problem_responses(*STANDARD_ERRORS))
async def net_gross(
    body: NetGrossIn, session: PublicDB, request: Request, _: CalcLimited
) -> dict[str, Any]:
    """Deterministic gross/net with the versioned ruleset of the Jalali year; the inputs are not stored."""
    from shafaf_common.jalali import to_jalali

    today = to_jalali(jalali_today(clock.now()))
    year, month = (
        body.year or today.year,
        body.month or (today.month if body.year in (None, today.year) else 12),
    )
    return calculate(
        await reference.ruleset_for(session, year, month), body, request_language(request)
    )


class RealValueIn(Strict):
    amount: int = Field(ge=0, le=10**13)
    from_month: str = Field(pattern=r"^1[34]\d{2}-(0[1-9]|1[0-2])$")
    to_month: str | None = Field(default=None, pattern=r"^1[34]\d{2}-(0[1-9]|1[0-2])$")


@router.post("/calculator/real-value", responses=problem_responses(*STANDARD_ERRORS))
async def real_value(body: RealValueIn, session: PublicDB, _: CalcLimited) -> dict[str, Any]:
    return await reference.real_value(
        session, body.amount, body.from_month, body.to_month or month_key(clock.now())
    )


class FutureValueIn(Strict):
    amount: int = Field(ge=0, le=10**13)
    annual_inflation_percent: float = Field(
        ge=0, le=500, description="chosen by the user: Shafaf forecasts nothing"
    )
    months: int = Field(default=12, ge=1, le=120)


@router.post("/calculator/future-value", responses=problem_responses(*STANDARD_ERRORS))
async def future_value(body: FutureValueIn, request: Request, _: CalcLimited) -> dict[str, Any]:
    return reference.future_value(
        body.amount, body.annual_inflation_percent, body.months, request_language(request)
    )


class FxIn(Strict):
    amount: int = Field(ge=0, le=10**13)
    pair: Literal["USD/IRR", "EUR/IRR"] = "USD/IRR"
    direction: Literal["to_irr", "from_irr"] = "to_irr"
    kind: Literal["official", "market"] = "market"
    on: date | None = None


@router.post("/calculator/fx", responses=problem_responses(*STANDARD_ERRORS))
async def fx(body: FxIn, session: PublicDB, request: Request, _: CalcLimited) -> dict[str, Any]:
    day = body.on or jalali_today(clock.now())
    row = await reference.fx_lookup(session, body.pair, day, body.kind)
    rate = float(row.rate)
    converted = (
        round(body.amount * rate) if body.direction == "to_irr" else round(body.amount / rate)
    )
    return {
        "amount": converted,
        "rate": rate,
        "pair": row.pair,
        "kind": row.kind,
        "rate_date": row.day.isoformat(),
        "source": row.source,
        "note": "There are several rates; you chose which kind to use."
        if request_language(request) == "en"
        else "بازار چندنرخی است؛ نوع نرخ را خودتان انتخاب کرده‌اید.",
    }


_ = (MaybePrincipal, parse_month, Response)
