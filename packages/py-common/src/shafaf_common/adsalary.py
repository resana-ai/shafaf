"""Salary ranges in Persian job-ad text: «۲۵ تا ۳۰ میلیون تومان», «حقوق توافقی», «از 40 میلیون».

Rules first (spec §4 ``shafaf-ingest``); a model is asked only when the rules are unsure and it is
reachable. «توافقی» yields nothing. The result is in rials per month unless the ad says otherwise.
"""

import re
from dataclasses import dataclass

from shafaf_common.persian import normalize_text, to_latin_digits

_MULT = {"هزار": 1_000, "میلیون": 1_000_000, "میلیارد": 1_000_000_000, "k": 1_000, "m": 1_000_000}
_NUM = r"\d+(?:[.,٫]\d+)?"
_UNIT = r"(?:هزار|میلیون|میلیارد)"
_AMOUNT = rf"(?P<{{n}}>{_NUM})(?:\s*(?P<{{u}}>{_UNIT}))?"
_RANGE = re.compile(
    rf"(?:از\s+)?{_AMOUNT.format(n='a', u='au')}\s*(?:تا|الی|-|–|—|to)\s*"
    rf"{_AMOUNT.format(n='b', u='bu')}\s*"
    rf"(?P<tail>{_UNIT})?\s*(?P<cur>تومان|ریال|دلار|یورو|usd|\$|eur|irr)?",
    re.IGNORECASE,
)
_SINGLE = re.compile(
    rf"(?P<prefix>حداقل|حداکثر|از|تا|حدود|بالای|پایه)?(?:\s+(?:حقوق|دستمزد|درآمد|پرداختی?)(?:\s+ماهانه)?)?\s*{_AMOUNT.format(n='a', u='au')}\s*"
    r"(?P<cur>تومان|ریال|دلار|یورو|usd|\$|eur|irr)?",
    re.IGNORECASE,
)
_CONTEXT = re.compile(r"حقوق|دستمزد|درآمد|پرداخت|salary|مزایا|پایه")
_NEGOTIABLE = re.compile(r"توافقی|قابل\s*توافق|negotiable")
_PERIOD = (
    (re.compile(r"ساعتی|هر\s*ساعت|در\s*ساعت|per\s*hour|hourly"), "hourly"),
    (re.compile(r"سالانه|در\s*سال|per\s*year|annual"), "annual"),
    (re.compile(r"ماهانه|ماهیانه|در\s*ماه|هر\s*ماه|per\s*month|monthly"), "monthly"),
)
_GROSS = re.compile(r"\b(?:نا[‌ ]?خالص|gross)\b")
_NET = re.compile(r"(?<!\.)\b(?:خالص|net)\b")
_UNITS = {
    "eur": re.compile(r"یورو|(?<![a-z])eur(?:os?)?\b|€"),
    "usd": re.compile(r"دلار|(?<![a-z])usd\b|\bdollars?\b|\$"),
    "rial": re.compile(r"ریال|(?<![a-z])irr\b|\brials?\b"),
    "toman": re.compile(r"تومان|تومن|\btomans?\b"),
}
_NEGATED = re.compile(r"\b(?:not|neither|نیست|نامشخص)\b")


def stated_basis(text: str) -> str | None:
    """Use only explicit, unambiguous salary labels, independently of a model's guess."""
    scoped = _salary_window(normalize_text(text).casefold())
    if _NEGATED.search(scoped):
        return None
    gross = bool(_GROSS.search(scoped))
    net = bool(_NET.search(_GROSS.sub(" ", scoped)))
    if gross == net:
        return None
    return "gross" if gross else "net"


def salary_unit(text: str, fallback: str = "toman") -> str | None:
    """Reject ambiguous ranges, unsupported euros and conflicting model currencies."""
    scoped = _salary_window(normalize_text(text).casefold())
    units = {unit for unit, pattern in _UNITS.items() if pattern.search(scoped)}
    if len(units) > 1 or "eur" in units:
        return None
    return next(iter(units), fallback)


@dataclass(frozen=True, slots=True)
class AdSalary:
    min: int | None
    max: int | None
    currency: str  # IRR (rials) or USD (cents)
    pay_period: str  # monthly | annual | hourly
    net_or_gross: str | None
    confidence: float
    method: str  # rules | model

    def as_dict(self) -> dict[str, object]:
        return {
            "min": self.min,
            "max": self.max,
            "currency": self.currency,
            "pay_period": self.pay_period,
            "net_or_gross": self.net_or_gross,
            "confidence": self.confidence,
            "method": self.method,
        }


def _value(number: str, unit: str | None, *, fallback_unit: str | None) -> float:
    cleaned = number.replace(",", "").replace("٫", ".")
    value = float(cleaned)
    chosen = unit or fallback_unit
    return value * _MULT.get(chosen or "", 1)


def currency_factor(unit: str) -> tuple[str, int]:
    """(currency, factor to the minor unit): toman to rial is 10, USD to cents is 100."""
    if unit == "usd":
        return "USD", 100
    if unit == "rial":
        return "IRR", 1
    return "IRR", 10


def extract(text: str, *, minimum_monthly_rial: int = 10_000_000) -> AdSalary | None:
    """The salary an ad states, or ``None`` for «توافقی» and ads without a figure."""
    cleaned = to_latin_digits(normalize_text(text)).casefold()
    unit = salary_unit(cleaned)
    if not unit:
        return None
    currency, factor = currency_factor(unit)
    if not cleaned or (
        _NEGOTIABLE.search(cleaned) and not re.search(_NUM + r"\s*" + _UNIT, cleaned)
    ):
        return None
    period = next((name for pattern, name in _PERIOD if pattern.search(cleaned)), "monthly")
    kind = stated_basis(cleaned)
    scoped = _salary_window(cleaned)
    match = _RANGE.search(scoped)
    if match and any(match.group(key) for key in ("au", "bu", "tail", "cur")):
        unit_b = match.group("bu") or match.group("tail")
        unit_a = match.group("au") or unit_b
        low = _value(match.group("a"), unit_a, fallback_unit=None) * factor
        high = _value(match.group("b"), unit_b, fallback_unit=None) * factor
        if low > high:
            low, high = high, low
        return _finish(int(low), int(high), currency, period, kind, scoped, rules_confidence=0.95)
    for single in _SINGLE.finditer(scoped):
        if not (single.group("au") or single.group("cur")):
            continue
        value = int(_value(single.group("a"), single.group("au"), fallback_unit=None) * factor)
        prefix = single.group("prefix") or ""
        least: int | None = value
        most: int | None = value
        if prefix in {"حداقل", "از", "بالای", "پایه"}:
            most = None
        elif prefix in {"حداکثر", "تا"}:
            least = None
        return _finish(
            least,
            most,
            currency,
            period,
            kind,
            scoped,
            rules_confidence=0.8 if prefix else 0.85,
        )
    return None


def _salary_window(text: str) -> str:
    """The sentence around «حقوق» when the ad has one, else the whole text."""
    match = _CONTEXT.search(text)
    if not match:
        return text
    start = max(0, match.start() - 20)
    return text[start : match.end() + 120]


def _finish(
    low: int | None,
    high: int | None,
    currency: str,
    period: str,
    kind: str | None,
    text: str,
    *,
    rules_confidence: float,
) -> AdSalary | None:
    values = [v for v in (low, high) if v is not None]
    if not values:
        return None
    monthly_floor = 10_000_000 if currency == "IRR" else 100
    if period == "monthly" and max(values) < monthly_floor:
        return None  # a year, a count of people or a phone fragment, not a salary
    confidence = rules_confidence
    if not _CONTEXT.search(text):
        confidence -= 0.25
    return AdSalary(low, high, currency, period, kind, round(confidence, 2), "rules")
