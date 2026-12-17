"""Register the product and its prompt templates with Core.

Core can load the product manifest directly at boot. When products announce themselves,
the manifest includes scopes, entitlements, MCP authority classes and the gateway URL.
The API independently registers AI prompts in HTTP mode. Failures trigger retries in the
background so callers can continue to use the deterministic operations.
"""

from typing import Any

import anyio
import httpx
import structlog

from shafaf_api.mcp.tools import CATALOG, OUTSIDE_SCOPES
from shafaf_api.settings import Settings
from shafaf_common import prompts
from shafaf_common.platform import CoreClient

log = structlog.get_logger()

PRODUCT = "shafaf"

SCOPES_META: dict[str, tuple[str, str, bool]] = {
    "shafaf.salaries:read": (
        "Read salary statistics (depth follows give-to-get)",
        "دیدن آمار حقوق",
        False,
    ),
    "shafaf.contributions:read": (
        "See your own contributions and access",
        "دیدن مشارکت‌ها و دسترسی خودت",
        False,
    ),
    "shafaf.contributions:write": (
        "Submit, verify, edit and delete your own salary",
        "ثبت، تأیید، ویرایش و حذف حقوق خودت",
        False,
    ),
    "shafaf.companies:read": (
        "Read companies, ratings, reviews and interviews",
        "خواندن شرکت‌ها، امتیازها، نظرها و تجربه‌های مصاحبه",
        False,
    ),
    "shafaf.reviews:write": (
        "Write and manage your reviews, votes and reports",
        "نوشتن و مدیریت نظر، رأی و گزارش تخلف خودت",
        False,
    ),
    "shafaf.employer:read": (
        "See the review queue, statistics and settings of a managed company page",
        "دیدن صف نظرها، آمار و تنظیمات صفحه‌ی شرکت",
        False,
    ),
    "shafaf.employer:write": (
        "Claim a page, reply officially, manage members and settings",
        "مدیریت صفحه، پاسخ رسمی، اعضا و تنظیمات",
        False,
    ),
    "shafaf.benchmarks:read": (
        "See and download benchmark reports",
        "دیدن و دانلود گزارش‌های حقوق بازار",
        False,
    ),
    "shafaf.benchmarks:write": (
        "Preview coverage, order and refresh benchmark reports",
        "سفارش و به‌روزرسانی گزارش حقوق بازار",
        False,
    ),
    "shafaf.data:read": (
        "Aggregate data API for partners (after MVP)",
        "آمار کلی برای شریک‌ها",
        False,
    ),
    "shafaf.moderation:write": (
        "Moderation queues and decisions",
        "صف‌ها و تصمیم‌های بررسی محتوا",
        True,
    ),
    "shafaf.reference:write": (
        "Price index, exchange rates and data rollbacks",
        "تورم، نرخ ارز و برگشت به آمار قبلی",
        True,
    ),
}
SCOPES = list(SCOPES_META)
ROLES = ["shafaf_moderator", "shafaf_senior_moderator"]
EVENTS = [
    "shafaf.review.published",
    "shafaf.review.removed",
    "shafaf.report.ready",
    "shafaf.benchmark.updated",
]
LIMITS: dict[str, dict[str, Any]] = {
    "members": {"en": "Page members", "fa": "اعضای صفحه", "kind": "count"},
    "stats_history_days": {
        "en": "Page statistics history (days)",
        "fa": "تاریخچه‌ی آمار صفحه (روز)",
        "kind": "count",
    },
    "benchmark_reports": {
        "en": "Market pay reports (unlimited on the annual plan)",
        "fa": "گزارش حقوق بازار",
        "kind": "count",
    },
    "brand_page": {"en": "Employer brand page", "fa": "صفحه‌ی برند کارفرمایی", "kind": "flag"},
}
PLANS: list[dict[str, Any]] = [
    {
        "id": "shafaf-base",
        "name_en": "Base",
        "name_fa": "پایه",
        "default": True,
        "price_month_irr": 0,
        "limits": {"members": 3, "stats_history_days": 90, "benchmark_reports": 0, "brand_page": 0},
    },
    {
        "id": "shafaf-brand",
        "name_en": "Employer brand",
        "name_fa": "برند کارفرمایی",
        "price_month_irr": 35_000_000,
        "price_year_irr": 336_000_000,
        "limits": {
            "members": 10,
            "stats_history_days": 730,
            "benchmark_reports": 0,
            "brand_page": 1,
        },
    },
    {
        "id": "shafaf-benchmark",
        "name_en": "Annual benchmark",
        "name_fa": "اشتراک سالانه‌ی حقوق بازار",
        "price_month_irr": 0,
        "price_year_irr": 900_000_000,
        "limits": {
            "members": 10,
            "stats_history_days": 90,
            "benchmark_reports": None,
            "brand_page": 0,
        },
    },
]


def _scope(name: str) -> dict[str, Any]:
    en, fa, staff = SCOPES_META[name]
    return {"name": name, "description_en": en, "description_fa": fa, "staff_only": staff}


def manifest(settings: Settings) -> dict[str, Any]:
    data: dict[str, Any] = {
        "name_en": "Shafaf",
        "name_fa": "شفاف",
        "app_url": str(settings.public_url).rstrip("/"),
        "roles": ROLES,
        "scopes": [_scope(name) for name in SCOPES],
        "agent_scopes": sorted(OUTSIDE_SCOPES),
        "webhook_events": EVENTS,
        "event_topics": ["shafaf.review", "shafaf.report", "shafaf.benchmark"],
        "limits": LIMITS,
        "plans": PLANS,
        "actions": {name: authority.value for name, (authority, _) in CATALOG.items()},
        "dsr": True,
    }
    if settings.gateway_base_url:
        data["gateway"] = {"base_url": str(settings.gateway_base_url).rstrip("/")}
    return data


async def register(settings: Settings, http: httpx.AsyncClient | None = None) -> dict[str, Any]:
    if settings.platform_token_url is None:
        raise RuntimeError("SHAFAF_PLATFORM_TOKEN_URL is required to register with Core")
    async with http or httpx.AsyncClient(timeout=settings.platform_timeout_seconds) as client:
        token = await client.post(
            str(settings.platform_token_url),
            data={"grant_type": "client_credentials", "scope": "platform"},
            auth=(settings.platform_client_id, settings.platform_client_secret.get_secret_value()),
        )
        token.raise_for_status()
        response = await client.put(
            f"{str(settings.platform_api_url).rstrip('/')}/products/{PRODUCT}",
            json=manifest(settings),
            headers={"Authorization": f"Bearer {token.json()['access_token']}"},
        )
        response.raise_for_status()
        body: dict[str, Any] = response.json()
        return body


async def register_until_done(
    settings: Settings, *, attempts: int = 40, delay: float = 2.0
) -> bool:
    for attempt in range(attempts):
        try:
            result = await register(settings)
        except (httpx.HTTPError, RuntimeError, KeyError) as exc:
            log.warning("core_registration_retry", attempt=attempt + 1, error=repr(exc)[:300])
            await anyio.sleep(min(delay * 2**attempt, 30.0))
            continue
        log.info("core_registered", product=PRODUCT, scopes=len(result.get("scopes", [])))
        return True
    log.error("core_registration_gave_up", product=PRODUCT)
    return False


async def register_prompts(core: CoreClient, *, attempts: int = 8, delay: float = 2) -> bool:
    """Load the API and worker prompts when Core owns the product manifest."""
    pending = prompts.all_names()
    if not pending:
        log.error("shafaf_prompt_files_missing")
        return False
    for attempt in range(attempts):
        registered = await prompts.register(core, pending)
        pending = [name for name in pending if f"prompts/shafaf/{name}" not in registered]
        if not pending:
            log.info("shafaf_prompts_registered")
            return True
        if attempt + 1 < attempts:
            await anyio.sleep(min(delay * 2**attempt, 30))
    log.error("shafaf_prompts_unavailable", names=pending)
    return False
