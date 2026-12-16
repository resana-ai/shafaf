"""The anonymity policy: what may be published, how it is rounded and when it may change.

Anonymity is the product (spec §10). Every number a visitor can ever see passes through this
module, in ``shafaf-analytics`` (which decides what a cell may show) and nowhere else. The API only
serves cells that already passed it. The defaults are floors: configuration may raise them, never
lower them (:func:`Policy.with_floors`).

Rules, in the order they bite:

1. **Distinct contributors, not rows.** Every statistic counts one value per contributor.
2. **Thresholds.** A median needs 5 contributors (and 3 companies unless the cell is a company
   cell); the 25th and 75th percentiles need 10; a role in one named company needs 5 contributors
   and a company of 50 or more employees, otherwise the reader gets industry x size x city.
3. **Rounding and buckets.** Amounts are rounded; counts are only ever shown as a range.
4. **Batching.** A published cell changes only after at least 3 contributors joined or left it
   since it was last published, so subtracting two published versions never isolates one person.
"""

import math
from dataclasses import dataclass
from fractions import Fraction

EXPERIENCE_BANDS = ("0-1", "1-3", "3-5", "5-8", "8-12", "12+")
SIZE_BANDS = ("1-9", "10-19", "20-49", "50-199", "200-999", "1000+")
SIZE_LOWER_BOUND = {"1-9": 1, "10-19": 10, "20-49": 20, "50-199": 50, "200-999": 200, "1000+": 1000}
N_BUCKETS = (
    (5, 9, "5-9"),
    (10, 24, "10-24"),
    (25, 49, "25-49"),
    (50, 99, "50-99"),
    (100, 249, "100-249"),
)
SEASONS_FA = ("بهار", "تابستان", "پاییز", "زمستان")
SEASONS_EN = ("Spring", "Summer", "Autumn", "Winter")

# the rounding step per currency, in the minor unit the amounts are stored in (IRR: rial, USD: cent)
ROUND_STEP = {"IRR": 5_000_000, "USD": 5_000, "EUR": 5_000}  # 500,000 toman; 50 USD; 50 EUR


@dataclass(frozen=True, slots=True)
class Policy:
    """Publication thresholds. Defaults are the floors of the spec's §10 table."""

    min_median: int = 5
    min_companies: int = 3
    min_quartiles: int = 10
    min_company_cell: int = 5
    min_company_size: int = 50
    min_change_to_republish: int = 3
    min_season_point: int = 5
    min_rating_reviews: int = 3
    min_rating_distribution: int = 10
    min_summary_reviews: int = 5
    min_interview_stats: int = 5
    min_timeliness_reviews: int = 5
    small_company_employees: int = 20  # below it a review hides role and tenure (spec §10)
    max_daily_cell_views: int = 300

    def with_floors(self, **requested: int) -> Policy:
        """A policy whose thresholds are at least the defaults: a lower request is ignored."""
        defaults = Policy()
        values = {
            name: max(getattr(defaults, name), value)
            for name, value in requested.items()
            if name in Policy.__slots__ and name != "max_daily_cell_views"
        }
        return Policy(**values)


DEFAULT_POLICY = Policy()


def experience_band(years: float) -> str:
    """The band of a number of years of experience."""
    for upper, band in ((1, "0-1"), (3, "1-3"), (5, "3-5"), (8, "5-8"), (12, "8-12")):
        if years < upper:
            return band
    return "12+"


def size_band(employees: int) -> str:
    for upper, band in (
        (10, "1-9"),
        (20, "10-19"),
        (50, "20-49"),
        (200, "50-199"),
        (1000, "200-999"),
    ):
        if employees < upper:
            return band
    return "1000+"


def size_allows_company_cell(band: str | None, policy: Policy = DEFAULT_POLICY) -> bool:
    return band is not None and SIZE_LOWER_BOUND.get(band, 0) >= policy.min_company_size


def is_small_company(band: str | None, policy: Policy = DEFAULT_POLICY) -> bool:
    """Under 20 employees (or unknown): reviews drop role family and tenure."""
    return band is None or SIZE_LOWER_BOUND.get(band, 1) < policy.small_company_employees


def n_bucket(n: int, policy: Policy = DEFAULT_POLICY) -> str | None:
    """A sample size as a range; ``None`` below the smallest publishable range."""
    if n < policy.min_median:
        return None
    for low, high, label in N_BUCKETS:
        if low <= n <= high:
            return label
    return "250+" if n >= 250 else "100-249"


def count_bucket(n: int) -> str:
    """A count that is shown as a range even when small (votes, review counts): never exact."""
    for upper, label in (
        (1, "0"),
        (3, "1-2"),
        (5, "3-4"),
        (10, "5-9"),
        (25, "10-24"),
        (50, "25-49"),
    ):
        if n < upper:
            return label
    return "50+"


def round_amount(amount: int, currency: str = "IRR") -> int:
    """Round an amount (minor units) to the nearest 500,000 toman; above 50 million toman to the
    nearest power of ten at or below 1% of the value (the spec's "or 1% for larger numbers")."""
    if amount <= 0:
        return 0
    step = ROUND_STEP.get(currency, ROUND_STEP["IRR"])
    one_percent = amount * Fraction(1, 100)
    if one_percent > step:
        step = 10 ** math.floor(math.log10(float(one_percent)))
    return math.floor(Fraction(amount, step) + Fraction(1, 2)) * step


def public_range(amount: int) -> tuple[int, int]:
    """The only figure a visitor without full access sees: a coarse band around the median."""
    if amount <= 0:
        return (0, 0)
    exponent = math.floor(math.log10(amount))
    mantissa = amount / 10**exponent
    width = 10**exponent // 2 if mantissa < 2 else 10**exponent
    low = amount // width * width
    return (low, low + width)


def percentile(values: list[int], q: float) -> int:
    """Linear-interpolated percentile of ``values`` (``q`` in 0..100), integer result."""
    if not values:
        raise ValueError("percentile of nothing")
    ordered = sorted(values)
    if len(ordered) == 1:
        return ordered[0]
    position = Fraction(q).limit_denominator(1000) / 100 * (len(ordered) - 1)
    low = math.floor(position)
    high = min(low + 1, len(ordered) - 1)
    value = ordered[low] + (ordered[high] - ordered[low]) * (position - low)
    return int(value + Fraction(1, 2)) if value >= 0 else int(value)


def median_abs_deviation(values: list[int]) -> int:
    center = percentile(values, 50)
    return percentile([abs(v - center) for v in values], 50)


def confidence(n: int, p25: int | None, p50: int, p75: int | None, verified_share: float) -> str:
    """``low``/``medium``/``high`` from sample size, dispersion and the verified share."""
    score = 0
    score += 2 if n >= 50 else 1 if n >= 15 else 0
    if p25 is not None and p75 is not None and p50 > 0:
        spread = (p75 - p25) / p50
        score += 2 if spread <= 0.35 else 1 if spread <= 0.7 else 0
    score += 1 if verified_share >= 0.3 else 0
    return "high" if score >= 4 else "medium" if score >= 2 else "low"


@dataclass(frozen=True, slots=True)
class CellStats:
    """What :func:`evaluate` may publish for one cell."""

    n_bucket: str
    companies_bucket: str | None
    p50: int
    p25: int | None
    p75: int | None
    confidence: str


@dataclass(frozen=True, slots=True)
class Observation:
    """One contributor's value in a cell: pseudonym, company pseudonym id and the amount."""

    contributor: str
    company: str | None
    amount: int
    verified: bool = False


def evaluate(
    observations: list[Observation],
    *,
    currency: str = "IRR",
    company_cell: bool = False,
    company_size: str | None = None,
    policy: Policy = DEFAULT_POLICY,
) -> CellStats | None:
    """The publishable statistics of a cell, or ``None`` when it must fall back to a coarser one.

    One value per contributor (the highest-sorted pseudonym's latest value is the caller's job;
    duplicates here are collapsed defensively, keeping the median of a contributor's values).
    """
    per_contributor: dict[str, list[Observation]] = {}
    for item in observations:
        per_contributor.setdefault(item.contributor, []).append(item)
    values: list[int] = []
    companies: set[str] = set()
    verified = 0
    for rows in per_contributor.values():
        values.append(percentile([row.amount for row in rows], 50))
        companies.update(row.company for row in rows if row.company)
        verified += any(row.verified for row in rows)
    n = len(values)
    if company_cell:
        if n < policy.min_company_cell or not size_allows_company_cell(company_size, policy):
            return None
    else:
        if n < policy.min_median or len(companies) < policy.min_companies:
            return None
    bucket = n_bucket(n, policy)
    if bucket is None:
        return None
    p50 = round_amount(percentile(values, 50), currency)
    quartiles = n >= policy.min_quartiles
    p25 = round_amount(percentile(values, 25), currency) if quartiles else None
    p75 = round_amount(percentile(values, 75), currency) if quartiles else None
    return CellStats(
        n_bucket=bucket,
        companies_bucket=count_bucket(len(companies))
        if len(companies) >= policy.min_companies
        else None,
        p50=p50,
        p25=p25,
        p75=p75,
        confidence=confidence(n, p25, p50, p75, verified / n),
    )


def should_republish(
    published_members: frozenset[str] | None,
    current_members: frozenset[str],
    policy: Policy = DEFAULT_POLICY,
) -> bool:
    """The anti-differencing gate: a published cell changes only after enough people joined or left.

    ``published_members`` is ``None`` for a cell never published (it may be published as soon as it
    passes :func:`evaluate`). Otherwise the symmetric difference must reach the threshold, so the
    difference between two published versions always involves at least ``min_change_to_republish``
    people and never isolates one.
    """
    if published_members is None:
        return True
    changed = len(current_members - published_members) + len(published_members - current_members)
    return changed >= policy.min_change_to_republish


def histogram(values: list[int], currency: str = "IRR", bins: int = 6) -> list[dict[str, int]]:
    """A coarse histogram for unlocked readers: round bin edges, shares in 5% steps (never counts)."""
    if len(values) < DEFAULT_POLICY.min_quartiles:
        return []
    low, high = min(values), max(values)
    if low == high:
        return []
    width = (high - low) / bins
    counts = [0] * bins
    for value in values:
        counts[min(int((value - low) / width), bins - 1)] += 1
    out = []
    for index, count in enumerate(counts):
        share = round(count / len(values) * 20) * 5
        out.append(
            {
                "from": round_amount(int(low + width * index), currency),
                "to": round_amount(int(low + width * (index + 1)), currency),
                "share_percent": share,
            }
        )
    return out
