"""Fictional demo data for development: ``python -m shafaf_api.seed`` (refused in staging and production).

Companies, a price index, a dated exchange rate, accepted salary reports and published reviews and
interviews are generated deterministically so a clean checkout shows a living site. Nothing here is real:
names are invented, amounts follow a made-up market, and every pseudonym starts with ``demo-``.
Run ``python -m shafaf_analytics nightly`` afterwards to publish the cells.
"""

import random
from datetime import timedelta
from typing import Any

import structlog
from sqlalchemy import select

from shafaf_api import clock
from shafaf_api.db import PUBLIC, SessionMaker, create_sessionmaker, system_session
from shafaf_api.domain.seasons import month_key
from shafaf_api.ids import new_id
from shafaf_api.models.content import InterviewExperience, Review
from shafaf_api.models.contributions import SalarySubmission
from shafaf_api.models.public import Company
from shafaf_api.models.stats import PriceIndex
from shafaf_api.services import companies, reference
from shafaf_api.settings import get_settings
from shafaf_common.jalali import to_jalali

log = structlog.get_logger()

COMPANIES = [
    ("دیجی‌نو", "DigiNow", "diginow.example", "software", "200-999", ["tehran"]),
    (
        "پارسا سیستم",
        "Parsa Systems",
        "parsa-systems.example",
        "software",
        "50-199",
        ["tehran", "isfahan"],
    ),
    (
        "نیلوفر تجارت",
        "Niloufar Trade",
        "niloufar.example",
        "retail",
        "200-999",
        ["tehran", "mashhad"],
    ),
    (
        "ایران‌پخش آزمون",
        "Pakhsh Sample",
        "pakhsh-sample.example",
        "retail",
        "1000+",
        ["isfahan", "tehran"],
    ),
    ("سپهر مالی", "Sepehr Finance", "sepehr-fin.example", "fintech", "200-999", ["tehran"]),
    ("آوای فارس", "Avaye Fars", "avaye-fars.example", "telecom", "200-999", ["shiraz"]),
    ("کاوش داده", "Kavosh Data", "kavosh-data.example", "software", "50-199", ["tehran", "tabriz"]),
    (
        "صنایع زاگرس",
        "Zagros Industries",
        "zagros-ind.example",
        "manufacturing",
        "1000+",
        ["ahvaz", "tehran"],
    ),
    ("مهرگان آموزش", "Mehregan Edu", "mehregan-edu.example", "education", "20-49", ["mashhad"]),
    ("استارتاپ رویش", "Royesh Startup", "royesh.example", "ecommerce", "10-19", ["tehran"]),
    (
        "لجستیک شمال",
        "Shomal Logistics",
        "shomal-log.example",
        "logistics",
        "50-199",
        ["rasht", "sari"],
    ),
    ("طرح و نقش", "Tarh va Naqsh", "tarh-naqsh.example", "media", "20-49", ["tehran", "shiraz"]),
]
ROLE_BASE_TOMAN = {
    "frontend-developer": 38,
    "backend-developer": 42,
    "fullstack-developer": 44,
    "software-engineer": 36,
    "mobile-developer": 40,
    "devops-engineer": 50,
    "qa-engineer": 28,
    "data-analyst": 33,
    "data-scientist": 45,
    "product-manager": 52,
    "project-manager": 40,
    "ux-designer": 34,
    "ui-designer": 30,
    "graphic-designer": 22,
    "content-writer": 18,
    "seo-specialist": 25,
    "digital-marketer": 27,
    "sales-representative": 24,
    "customer-support": 16,
    "accountant": 26,
    "hr-specialist": 25,
    "recruiter": 24,
    "supply-chain-specialist": 27,
    "industrial-engineer": 30,
}
CITY_FACTOR = {
    "tehran": 1.0,
    "isfahan": 0.9,
    "shiraz": 0.88,
    "mashhad": 0.86,
    "tabriz": 0.87,
    "karaj": 0.95,
    "ahvaz": 0.9,
    "rasht": 0.85,
    "sari": 0.83,
}
BAND_FACTOR = {"0-1": 0.55, "1-3": 0.8, "3-5": 1.0, "5-8": 1.3, "8-12": 1.6, "12+": 1.9}
PROS = [
    "محیط کار دوستانه است و همکاران کمک می‌کنند.",
    "پروژه‌های واقعی و یادگیری مداوم داشتیم.",
    "مدیر مستقیم شفاف و منصف بود.",
    "ساعت کاری انعطاف‌پذیر و امکان دورکاری وجود دارد.",
    "بیمه‌ی تکمیلی و وام ضروری پرداخت می‌شود.",
    "ارتقای شغلی بر اساس عملکرد انجام می‌شود.",
]
CONS = [
    "حقوق گاهی با چند روز تأخیر پرداخت می‌شود.",
    "فشار کاری در پایان هر فصل زیاد است.",
    "فرایند تصمیم‌گیری کند است و جلسه‌ها زیاد است.",
    "افزایش حقوق سالانه با تورم هماهنگ نیست.",
    "مسیر رشد برای نقش‌های غیرفنی روشن نیست.",
    "محیط فیزیکی دفتر شلوغ و پرسروصداست.",
]
STAGES = ["phone_screen", "technical", "take_home", "manager", "hr", "offer"]
QUESTIONS = [
    "یک پروژه‌ی قبلی‌تان را توضیح بدهید و بگویید چه چیزی را متفاوت انجام می‌دادید.",
    "با تأخیر یک هم‌تیمی چطور برخورد می‌کنید؟",
    "تفاوت دو رویکرد را که در کارتان استفاده کرده‌اید مقایسه کنید.",
    "چرا می‌خواهید از شرکت فعلی‌تان بروید؟",
    "انتظار حقوقی‌تان چقدر است و بر چه اساسی؟",
]


async def seed(
    sessionmaker: SessionMaker, *, scale: float = 1.0, seed_value: int = 7
) -> dict[str, int]:
    settings = get_settings()
    if settings.env in {"staging", "prod"}:
        raise RuntimeError("the demo seed is for development only")
    rng = random.Random(seed_value)  # noqa: S311 - made-up demo data, the same on every run
    counts: dict[str, int] = {}
    async with system_session(sessionmaker) as session:
        counts["roles"] = await reference.seed_roles(session)
        counts["rulesets"] = await reference.seed_rulesets(session)
        today = to_jalali(clock.now().date())
        index = 100.0
        for year in range(1403, today.year + 1):
            for month in range(1, 13):
                if (year, month) > (today.year, today.month):
                    break
                key = f"{year:04d}-{month:02d}"
                index *= 1.025 + rng.random() * 0.01  # about 35% a year: a made-up inflation
                if await session.get(PriceIndex, key) is None:
                    session.add(
                        PriceIndex(
                            month=key,
                            value=round(index, 2),
                            source="synthetic demo series",
                            entered_by="demo-a",
                            approved_by="demo-b",
                            status="approved",
                        )
                    )
        await reference.put_fx(
            session,
            day=clock.now().date(),
            pair="USD/IRR",
            kind="market",
            rate=1_020_000.0,
            source="synthetic demo rate",
            retrieved_at=clock.now(),
        )
        await reference.put_fx(
            session,
            day=clock.now().date(),
            pair="USD/IRR",
            kind="official",
            rate=420_000.0,
            source="synthetic demo rate",
            retrieved_at=clock.now(),
        )
        existing = {c.name_en for c in (await session.scalars(select(Company))).all()}
        made: list[Company] = []
        for name_fa, name_en, domain, industry, size, cities in COMPANIES:
            if name_en in existing:
                made.append(
                    (await session.scalars(select(Company).where(Company.name_en == name_en))).one()
                )
                continue
            made.append(
                await companies.create(
                    session,
                    name_fa=name_fa,
                    name_en=name_en,
                    website=f"https://{domain}",
                    industry=industry,
                    size_band=size,
                    cities=cities,
                )
            )
        counts["companies"] = len(made)
        counts["claims"] = await _demo_claims(session, made)
        roles = {r.slug: r for r in await reference.all_roles(session)}
        if (await session.scalar(select(SalarySubmission.id).limit(1))) is None:
            n = 0
            for slug, base in ROLE_BASE_TOMAN.items():
                popularity = (
                    1.0
                    if slug
                    in {
                        "frontend-developer",
                        "backend-developer",
                        "software-engineer",
                        "accountant",
                        "sales-representative",
                    }
                    else 0.5
                )
                for city, band in [(c, b) for c in CITY_FACTOR for b in BAND_FACTOR]:
                    heavy = {"tehran": 7, "isfahan": 4, "shiraz": 3, "mashhad": 3, "tabriz": 3}.get(
                        city, 1
                    )
                    count = (
                        int(heavy * popularity * scale * rng.uniform(0.7, 1.6))
                        if band in {"1-3", "3-5", "5-8"}
                        else int(heavy * popularity * scale * rng.uniform(0.2, 0.8))
                    )
                    for _ in range(count):
                        company = rng.choice(made)
                        months_ago = rng.randint(0, 20)
                        year, month = divmod(today.year * 12 + today.month - 1 - months_ago, 12)
                        period = f"{year:04d}-{month + 1:02d}"
                        factor = (
                            CITY_FACTOR[city]
                            * BAND_FACTOR[band]
                            * rng.uniform(0.82, 1.2)
                            * (1 / (1.03**months_ago))
                        )
                        net = (
                            round(base * 10_000_000 * factor / 500_000) * 500_000
                        )  # rials, to the nearest 50,000 toman
                        session.add(
                            SalarySubmission(
                                id=new_id("sub"),
                                contributor_hash=f"demo-s{n:05d}",
                                role_id=roles[slug].id,
                                company_id=company.id,
                                location=f"city:{city}",
                                experience_band=band,
                                employment_type="full_time",
                                entered_pay_period="monthly",
                                entered_unit="toman",
                                currency="IRR",
                                base_net=net,
                                base_gross=round(net * 1.12 / 100_000) * 100_000,
                                period=period,
                                status="accepted",
                                submitted_on=clock.now().date(),
                                verification=rng.choice(["none", "none", "work_email", "payslip"]),
                                pay_delay=rng.choice(["never", "never", "sometimes", "often"]),
                                tenant_id=PUBLIC,
                                created_at=clock.now() - timedelta(days=months_ago * 30),
                            )
                        )
                        n += 1
            counts["salaries"] = n
        if (await session.scalar(select(Review.id).limit(1))) is None:
            reviews = interviews = 0
            for company in made:
                for _i in range(rng.randint(6, 22)):
                    published = clock.now() - timedelta(days=rng.randint(10, 600))
                    ratings = {
                        k: min(5, max(1, round(rng.gauss(3.6, 0.9))))
                        for k in (
                            "overall",
                            "work_life",
                            "management",
                            "growth",
                            "pay_fairness",
                            "pay_timeliness",
                            "job_security",
                        )
                    }
                    year, season = divmod(
                        to_jalali(published.date()).year * 4
                        + (to_jalali(published.date()).month - 1) // 3,
                        4,
                    )
                    session.add(
                        Review(
                            id=new_id("rev"),
                            company_id=company.id,
                            contributor_hash=f"demo-r{reviews:05d}",
                            employment_status=rng.choice(["current", "former"]),
                            role_family=rng.choice(["software", "sales", "finance", "marketing"]),
                            tenure_band=rng.choice(["<1", "1-3", "3-5", "5+"]),
                            ratings=ratings,
                            pros=" ".join(rng.sample(PROS, 2)),
                            cons=" ".join(rng.sample(CONS, 2)),
                            verification=rng.choice(["none", "work_email"]),
                            status="published",
                            publish_at=published,
                            published_at=published,
                            published_year=year,
                            published_season=season + 1,
                            helpful_count=rng.randint(0, 12),
                            search_text="",
                            tenant_id=PUBLIC,
                        )
                    )
                    reviews += 1
                for _i in range(rng.randint(2, 9)):
                    published = clock.now() - timedelta(days=rng.randint(10, 500))
                    year, season = divmod(
                        to_jalali(published.date()).year * 4
                        + (to_jalali(published.date()).month - 1) // 3,
                        4,
                    )
                    session.add(
                        InterviewExperience(
                            id=new_id("int"),
                            company_id=company.id,
                            contributor_hash=f"demo-i{interviews:05d}",
                            role_id=None,
                            stages=rng.sample(STAGES, rng.randint(2, 5)),
                            duration_band=rng.choice(["1-2w", "2-4w", "2-4w", "1-2m"]),
                            difficulty=rng.randint(2, 5),
                            outcome=rng.choice(
                                ["offer", "offer", "no_offer", "withdrew", "no_response"]
                            ),
                            questions=rng.sample(QUESTIONS, 2),
                            salary_discussed_at_stage=rng.choice(["hr", "manager", "offer"]),
                            experience_rating=rng.randint(2, 5),
                            status="published",
                            publish_at=published,
                            published_at=published,
                            published_year=year,
                            published_season=season + 1,
                            helpful_count=rng.randint(0, 5),
                            search_text="",
                            tenant_id=PUBLIC,
                        )
                    )
                    interviews += 1
            counts.update(reviews=reviews, interviews=interviews)
            await session.flush()
            for company in made:
                await companies.recompute_rating_cache(session, company)
    _ = month_key
    return counts


async def _demo_claims(session: Any, made: list[Company]) -> int:
    """DigiNow and Pakhsh Sample are managed by the demo organisations of the development identity provider."""
    from shafaf_api.db import tenant_as
    from shafaf_api.models.employer import EmployerAccount

    n = 0
    for name_en, org_id, user_id in (
        ("DigiNow", "org_diginow", "usr_negar"),
        ("Pakhsh Sample", "org_pakhsh", "usr_karimi"),
    ):
        company = next((c for c in made if c.name_en == name_en), None)
        if company is None or company.managed_by_org_id is not None:
            continue
        session.add(
            EmployerAccount(
                id=new_id("eac"),
                company_id=company.id,
                org_id=org_id,
                user_id=user_id,
                role="owner",
                verification_method="domain_email",
                verified_at=clock.now(),
                tenant_id=org_id,
            )
        )
        await session.flush()
        async with tenant_as(session, PUBLIC):
            company.claim_status, company.managed_by_org_id = "claimed", org_id
            await session.flush()
        n += 1
    return n


def main() -> None:  # pragma: no cover - a CLI
    import anyio

    async def run() -> None:
        settings = get_settings()
        engine, sessionmaker = create_sessionmaker(str(settings.database_url), settings.db_schema)
        try:
            log.info("seeded", **await seed(sessionmaker))
        finally:
            await engine.dispose()

    anyio.run(run)


if __name__ == "__main__":
    main()


_: Any = None
