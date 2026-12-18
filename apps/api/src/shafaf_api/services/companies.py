"""Company pages: the directory, suggestions, merges, redirects, ratings and the public view.

A company page exists on its own (``core_company_id`` is empty) until Core has a companies module;
then ``core.company.updated``/``verified`` events keep the linked fields in step and make a claim
automatic. The rating cache is rebuilt after every publication or removal.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any

from sqlalchemy import func, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from shafaf_api import clock
from shafaf_api.domain.ratings import RatedReview, summarize
from shafaf_api.domain.seasons import season_index, season_of
from shafaf_api.errors import Problem
from shafaf_api.ids import new_id
from shafaf_api.models.content import InterviewExperience, Review
from shafaf_api.models.contributions import SalarySubmission
from shafaf_api.models.employer import EmployerAccount, SummaryText
from shafaf_api.models.public import Company, CompanyRedirect, CompanySuggestion
from shafaf_api.services.common import slugify
from shafaf_api.services.search import SearchAdapter, company_search_text
from shafaf_common.anonymity import DEFAULT_POLICY, count_bucket, is_small_company
from shafaf_common.persian import normalize_text

DOMAIN = __import__("re").compile(
    r"^(?:https?://)?(?:www\.)?([a-z0-9][a-z0-9.\-]*\.[a-z]{2,})(?:[/:?#].*)?$", __import__("re").I
)


def domain_of(website: str | None) -> str | None:
    if not website:
        return None
    match = DOMAIN.match(website.strip())
    return match.group(1).lower() if match else None


async def unique_slug(session: AsyncSession, *names: str | None) -> str:
    base = slugify(*names)
    slug, counter = base, 1
    while (
        await session.scalar(select(func.count()).select_from(Company).where(Company.slug == slug))
    ) or await session.scalar(
        select(CompanyRedirect.old_slug).where(CompanyRedirect.old_slug == slug)
    ):
        counter += 1
        slug = f"{base}-{counter}"
    return slug


async def create(
    session: AsyncSession,
    *,
    name_fa: str,
    name_en: str | None = None,
    website: str | None = None,
    industry: str | None = None,
    size_band: str | None = None,
    cities: list[str] | None = None,
    aliases: list[str] | None = None,
    core_company_id: str | None = None,
    slug: str | None = None,
) -> Company:
    name_fa, name_en = normalize_text(name_fa), normalize_text(name_en) if name_en else None
    domain = domain_of(website)
    company = Company(
        id=new_id("cmp"),
        slug=slug or await unique_slug(session, name_en, name_fa),
        name_fa=name_fa,
        name_en=name_en,
        aliases=[normalize_text(a) for a in aliases or []],
        website_domain=domain,
        industry=industry,
        size_band=size_band,
        cities=cities or [],
        core_company_id=core_company_id,
        claim_status="unclaimed",
        search_text=company_search_text(name_fa, name_en, aliases or [], domain),
    )
    session.add(company)
    await session.flush()
    return company


def refresh_search_text(company: Company) -> None:
    company.search_text = company_search_text(
        company.name_fa, company.name_en, company.aliases, company.website_domain
    )


@dataclass(frozen=True, slots=True)
class Resolved:
    company: Company | None
    redirect_to: str | None = None


async def by_slug(session: AsyncSession, slug: str) -> Resolved:
    company = (await session.scalars(select(Company).where(Company.slug == slug))).first()
    if company is not None and company.status == "merged" and company.merged_into:
        target = await session.get(Company, company.merged_into)
        return Resolved(None, target.slug if target else None)
    if company is not None:
        return Resolved(company if company.status == "active" else None)
    redirect = await session.get(CompanyRedirect, slug)
    if redirect is not None:
        target = await session.get(Company, redirect.company_id)
        return Resolved(None, target.slug if target else None)
    return Resolved(None)


async def by_ref(
    session: AsyncSession, ref: str, search: SearchAdapter
) -> tuple[Company | None, list[Company]]:
    """A company by id, slug or name; an ambiguous name returns candidates instead of a guess."""
    if ref.startswith("cmp_"):
        return await session.get(Company, ref), []
    resolved = await by_slug(session, ref)
    if resolved.company is not None:
        return resolved.company, []
    ids = await search.companies(session, ref, 5)
    rows = [c for c in [await session.get(Company, i) for i in ids] if c is not None]
    exact = [
        c
        for c in rows
        if normalize_text(ref).casefold()
        in {c.name_fa.casefold(), (c.name_en or "").casefold(), *[a.casefold() for a in c.aliases]}
    ]
    if len(exact) == 1:
        return exact[0], []
    if len(rows) == 1:
        return rows[0], []
    return None, rows


async def suggest(
    session: AsyncSession,
    *,
    name_fa: str,
    name_en: str | None,
    city: str | None,
    website: str | None,
    by_hash: str,
) -> CompanySuggestion:
    row = CompanySuggestion(
        id=new_id("csg"),
        name_fa=normalize_text(name_fa),
        name_en=name_en,
        city=city,
        website=website,
        suggested_by_hash=by_hash,
        status="pending",
    )
    session.add(row)
    await session.flush()
    return row


async def merge(session: AsyncSession, *, source_id: str, target_id: str) -> Company:
    """Two pages are one company: reviews, interviews, salaries and replies move; the old slug
    answers 301; the old page stops existing as a page."""
    if source_id == target_id:
        raise Problem(
            422,
            "validation-error",
            "Invalid input",
            errors=[
                {
                    "loc": ["body", "target_id"],
                    "msg": "cannot merge a company into itself",
                    "type": "value_error",
                }
            ],
        )
    source, target = await session.get(Company, source_id), await session.get(Company, target_id)
    if source is None or target is None:
        raise Problem(404, "company-not-found", "Company not found")
    from shafaf_api.models.content import EmployerResponse

    for model in (Review, InterviewExperience, SalarySubmission, EmployerResponse):
        await session.execute(
            update(model).where(model.company_id == source.id).values(company_id=target.id)
        )
    for column in ("aliases",):
        merged = [
            *target.aliases,
            source.name_fa,
            *([source.name_en] if source.name_en else []),
            *getattr(source, column),
        ]
        target.aliases = list(
            dict.fromkeys(a for a in merged if a and a not in {target.name_fa, target.name_en})
        )
    target.cities = list(dict.fromkeys([*target.cities, *source.cities]))
    refresh_search_text(target)
    source.status, source.merged_into = "merged", target.id
    session.add(
        CompanyRedirect(
            old_slug=source.slug, company_id=target.id, reason="merge", created_at=clock.now()
        )
    )
    await session.flush()
    await recompute_rating_cache(session, target)
    return target


async def recompute_rating_cache(
    session: AsyncSession, company: Company, policy: Any = DEFAULT_POLICY
) -> dict[str, Any]:
    """Weighted rating cache after a publication or a removal (never from unpublished text)."""
    year, season = season_of(clock.now())
    now_index = season_index(year, season)
    rows = (
        await session.execute(
            select(
                Review.ratings,
                Review.verification,
                Review.published_year,
                Review.published_season,
                Review.contributor_hash,
            )
            .where(Review.company_id == company.id, Review.status == "published")
            .order_by(Review.published_at.asc(), Review.id.asc())
        )
    ).all()
    latest = {row[4]: row for row in rows}
    rated = [
        RatedReview(
            ratings=ratings or {},
            verified=verification != "none",
            seasons_ago=max(0, now_index - season_index(py or year, ps or season)),
        )
        for ratings, verification, py, ps, _author in latest.values()
    ]
    cache = summarize(
        rated,
        min_reviews=policy.min_rating_reviews,
        min_distribution=policy.min_rating_distribution,
    )
    cache["interview_count"] = (
        await session.scalar(
            select(func.count())
            .select_from(InterviewExperience)
            .where(
                InterviewExperience.company_id == company.id,
                InterviewExperience.status == "published",
            )
        )
        or 0
    )
    cache["pay_timeliness"] = await pay_timeliness(session, company, policy)
    company.rating_cache = cache
    await session.flush()
    return cache


async def pay_timeliness(
    session: AsyncSession, company: Company, policy: Any = DEFAULT_POLICY
) -> dict[str, Any] | None:
    """The share of accepted salary reports of a company that report late pay: a range, and only
    from at least five distinct contributors."""
    rows = (
        await session.execute(
            select(SalarySubmission.contributor_hash, SalarySubmission.pay_delay).where(
                SalarySubmission.company_id == company.id,
                SalarySubmission.status == "accepted",
                SalarySubmission.pay_delay.is_not(None),
            )
        )
    ).all()
    per_person: dict[str, str] = {h: d for h, d in rows if d}
    if len(per_person) < policy.min_timeliness_reviews:
        return None
    late = sum(1 for d in per_person.values() if d in {"sometimes", "often"})
    share = late / len(per_person)
    band = "on_time" if share < 0.15 else "sometimes_late" if share < 0.5 else "often_late"
    return {"band": band, "reports_bucket": count_bucket(len(per_person))}


def public_view(
    company: Company, summary: SummaryText | None = None, base_url: str = ""
) -> dict[str, Any]:
    cache = company.rating_cache or {}
    body: dict[str, Any] = {
        "id": company.id,
        "slug": company.slug,
        "name_fa": company.name_fa,
        "name_en": company.name_en,
        "website_domain": company.website_domain,
        "industry": company.industry,
        "size_band": company.size_band,
        "cities": company.cities,
        "logo_url": company.logo_url,
        "claimed": company.claim_status == "claimed",
        "ratings": {
            k: v for k, v in cache.items() if k not in {"pay_timeliness", "interview_count"}
        },
        "pay_timeliness": cache.get("pay_timeliness"),
        "interview_count_bucket": count_bucket(int(cache.get("interview_count", 0) or 0)),
        "url": f"{base_url}/companies/{company.slug}",
    }
    body["ratings"]["review_count_bucket"] = count_bucket(int(cache.get("review_count", 0) or 0))
    body["ratings"].pop("review_count", None)
    if summary is not None and summary.status == "current":
        body["summary"] = {
            "pros": summary.pros,
            "cons": summary.cons,
            "generated_with_ai": summary.method == "ai",
            "review_count_bucket": count_bucket(summary.review_count),
        }
    return body


async def published_authors(session: AsyncSession, company_id: str) -> int:
    return int(
        await session.scalar(
            select(func.count(Review.contributor_hash.distinct())).where(
                Review.company_id == company_id, Review.status == "published"
            )
        )
        or 0
    )


async def current_summary(session: AsyncSession, company_id: str) -> SummaryText | None:
    """An old summary can outlive a takedown, withdrawal or moderator edit. Recheck on read."""
    row = (
        await session.scalars(
            select(SummaryText)
            .where(SummaryText.company_id == company_id, SummaryText.status == "current")
            .order_by(SummaryText.generated_at.desc())
            .limit(1)
        )
    ).first()
    if row is None or row.review_count < DEFAULT_POLICY.min_summary_reviews:
        return None
    if await published_authors(session, company_id) < DEFAULT_POLICY.min_summary_reviews:
        return None
    groups = [set(item.get("citations") or []) for item in (*row.pros, *row.cons)]
    if not groups:
        return None
    sources = dict(
        (
            await session.execute(
                select(Review.id, Review.contributor_hash).where(
                    Review.company_id == company_id,
                    Review.status == "published",
                    Review.id.in_(set.union(*groups)),
                    Review.published_at <= row.generated_at,
                    (Review.edited_season.is_(None) | (Review.updated_at <= row.generated_at)),
                )
            )
        ).all()
    )
    if any(not ids.issubset(sources) or len({sources[rid] for rid in ids}) < 2 for ids in groups):
        return None
    return row


async def managing_members(session: AsyncSession, company_id: str) -> list[EmployerAccount]:
    return list(
        (
            await session.scalars(
                select(EmployerAccount).where(
                    EmployerAccount.company_id == company_id, EmployerAccount.status == "active"
                )
            )
        ).all()
    )


def small(company: Company) -> bool:
    return is_small_company(company.size_band)


def stamp(value: datetime | None) -> str | None:
    return None if value is None else value.isoformat()
