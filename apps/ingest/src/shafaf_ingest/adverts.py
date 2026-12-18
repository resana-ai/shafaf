"""Salaries stated in job ads (spec §4): from Kadr's and Niroo's job events, rules first and a model only when
the rules are unsure and one answers. «توافقی» yields nothing. The result is a separate, labelled series."""

import hashlib
from dataclasses import dataclass
from typing import Any

from shafaf_common import adsalary
from shafaf_common.jalali import to_jalali
from shafaf_common.persian import compact_key, finglish_keys
from shafaf_common.taxonomy import CITIES, ROLES, best_role

SOURCES = {"kadr": "kadr", "niroo": "niroo", "core": "core", "jaryan": "jaryan", "fori": "fori"}


@dataclass(frozen=True, slots=True)
class Ad:
    job_ref: str
    role_slug: str | None
    location: str | None
    company_ref: str | None
    low: int | None
    high: int | None
    currency: str
    pay_period: str
    net_or_gross: str | None
    confidence: float
    posted_month: str
    dedupe_key: str
    method: str


def role_of(title: str, roles: tuple[Any, ...] = ROLES) -> tuple[str | None, float]:
    """The role a title means: an exact key is confident, a clearly best partial match less so, else no role."""
    if not title:
        return None, 0.0
    found = best_role(title, roles)
    if found is None:
        return None, 0.0
    from shafaf_common.taxonomy import role_keys

    needles = {compact_key(title), *finglish_keys(title)}
    return found.slug, 0.95 if any(n in role_keys(found) for n in needles) else 0.75


def location_of(city: str | None, remote: str | None = None) -> str:
    if remote and remote.lower() in {"remote", "fully_remote", "دورکار"}:
        return "remote_domestic"
    if city:
        needle = compact_key(city)
        for slug, (fa, en, _province) in CITIES.items():
            if needle in {compact_key(fa), compact_key(en)}:
                return f"city:{slug}"
    return "country:ir"


def posted_month(published_at: str | None) -> str:
    from datetime import UTC, datetime

    moment = (
        datetime.fromisoformat(published_at.replace("Z", "+00:00"))
        if published_at
        else datetime.now(UTC)
    )
    jalali = to_jalali(moment.date())
    return f"{jalali.year:04d}-{jalali.month:02d}"


def dedupe_key(company_ref: str | None, role: str | None, low: int | None, high: int | None) -> str:
    return hashlib.sha256(f"{company_ref}|{role}|{low}|{high}".encode()).hexdigest()


def from_structured(job_ref: str, data: dict[str, Any], *, company_ref: str | None) -> Ad | None:
    """Kadr states the range as money; Niroo as integers with a period; both in rials a month."""
    salary = data.get("salary") or {}

    def amount(value: Any) -> int | None:
        if isinstance(value, dict):
            value = value.get("amount")
        return int(value) if value else None

    low, high = amount(salary.get("min")), amount(salary.get("max"))
    if not low and not high:
        return None
    currencies = {
        bound["currency"]
        for bound in (salary.get("min"), salary.get("max"))
        if isinstance(bound, dict) and bound.get("currency")
    }
    if salary.get("currency"):
        currencies.add(salary["currency"])
    if len(currencies) > 1 or currencies - {"IRR", "USD"}:
        return None
    currency = next(iter(currencies), "IRR")
    period = str(salary.get("period") or "monthly")
    period = period if period in {"monthly", "annual", "hourly"} else "monthly"
    slug, confidence = role_of(str(data.get("title") or ""))
    city = (
        data.get("location")
        if isinstance(data.get("location"), str)
        else (data.get("location") or {}).get("city")
    )
    return Ad(
        job_ref,
        slug,
        location_of(city, data.get("remote_type")),
        company_ref,
        low,
        high,
        currency,
        period,
        None,
        round(min(1.0, 0.9 * (confidence or 0.5) + 0.1), 2),
        posted_month(data.get("published_at")),
        dedupe_key(company_ref, slug, low, high),
        "structured",
    )


def from_text(
    job_ref: str,
    title: str,
    text: str,
    *,
    city: str | None,
    remote: str | None,
    company_ref: str | None,
    published_at: str | None,
    model_answer: dict[str, Any] | None = None,
) -> Ad | None:
    extracted = adsalary.extract(text)
    method = "rules"
    if (
        extracted is None
        and model_answer
        and model_answer.get("confidence", 0) >= 0.8
        and (model_answer.get("min") or model_answer.get("max"))
    ):
        unit = model_answer.get("unit")
        if unit not in ("toman", "rial", "usd") or adsalary.salary_unit(text, unit) != unit:
            return None
        currency, factor = adsalary.currency_factor(unit)
        extracted = adsalary.AdSalary(
            int(model_answer["min"] * factor) if model_answer.get("min") else None,
            int(model_answer["max"] * factor) if model_answer.get("max") else None,
            currency,
            model_answer["pay_period"],
            adsalary.stated_basis(text),
            float(model_answer["confidence"]),
            "model",
        )
        method = "model"
    if extracted is None or extracted.confidence < 0.6:
        return None
    slug, role_conf = role_of(title)
    return Ad(
        job_ref,
        slug,
        location_of(city, remote),
        company_ref,
        extracted.min,
        extracted.max,
        extracted.currency,
        extracted.pay_period,
        extracted.net_or_gross,
        round(extracted.confidence * (0.5 + role_conf / 2), 2),
        posted_month(published_at),
        dedupe_key(company_ref, slug, extracted.min, extracted.max),
        method,
    )


def body(ad: Ad, role_ids: dict[str, str], version: int = 1) -> dict[str, Any] | None:
    """The payload for ``PUT /internal/v1/advertised-salaries/{job_ref}`` (``None`` when the role is unknown)."""
    role_id = role_ids.get(ad.role_slug or "")
    if role_id is None:
        return None
    return {
        "job_ref": ad.job_ref,
        "version": version,
        "role_id": role_id,
        "location": ad.location,
        "company_ref": ad.company_ref,
        "min": ad.low,
        "max": ad.high,
        "currency": ad.currency,
        "pay_period": ad.pay_period,
        "net_or_gross": ad.net_or_gross,
        "posted_month": ad.posted_month,
        "extraction_confidence": ad.confidence,
        "dedupe_key": ad.dedupe_key,
    }
