"""The aggregation engine: from pseudonymous facts to the cells that may be published.

Pure functions, no I/O, so the anonymity guarantees are testable by trying to break them:

* one value per contributor, thresholds and rounding from :mod:`shafaf_common.anonymity`;
* a published cell changes only when at least three contributors joined or left it since it was
  published (:func:`should_republish`), so subtracting two versions never isolates one person;
* a held cell is carried over *byte for byte*; when only the inflation base month moves, its real
  figures are rescaled by one public factor, which depends on nothing individual;
* nothing in the output is a count, a pseudonym or a user id.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from fractions import Fraction
from itertools import product
from typing import Any

from shafaf_common.anonymity import (
    DEFAULT_POLICY,
    EXPERIENCE_BANDS,
    CellStats,
    Observation,
    Policy,
    evaluate,
    histogram,
    round_amount,
    should_republish,
)
from shafaf_common.taxonomy import province_of

BASES = ("nominal", "real")
PAYS = ("net", "gross")
TREND_SEASONS = 8


@dataclass(frozen=True, slots=True)
class Fact:
    id: str
    contributor: str
    role_id: str
    location: str
    experience_band: str
    period: str  # Jalali month "1405-06"
    currency: str
    base_net: int | None
    base_gross: int | None
    company_id: str | None = None
    industry: str | None = None
    size_band: str | None = None
    verification: str = "none"

    def amount(self, pay: str) -> int | None:
        return self.base_net if pay == "net" else self.base_gross


@dataclass(frozen=True, slots=True)
class Reference:
    price_index: dict[str, float]  # month -> index value (approved months only)
    role_slugs: dict[str, str]  # role id -> slug

    @property
    def base_month(self) -> str | None:
        return max(self.price_index) if self.price_index else None

    def factor(self, period: str, base: str | None = None) -> Fraction | None:
        """``index(base) / index(period)``: how much more today's money is worth than that month's."""
        base = base or self.base_month
        if base is None or not self.price_index:
            return None
        known = [m for m in self.price_index if m <= period]
        if not known:
            return None
        return Fraction(str(self.price_index[base])) / Fraction(str(self.price_index[max(known)]))


@dataclass
class State:
    """What the engine remembers between runs: for each published cell, who it was published from and
    what exactly was published (so a held cell is returned unchanged)."""

    cells: dict[str, dict[str, Any]] = field(default_factory=dict)


@dataclass
class Result:
    cells: list[dict[str, Any]]
    state: State
    published: int = 0
    held: int = 0
    dropped: int = 0
    new: int = 0


def season_of_month(period: str) -> tuple[int, int]:
    year, month = int(period[:4]), int(period[5:7])
    return year, (month - 1) // 3 + 1


def last_seasons(base_month: str, n: int = TREND_SEASONS) -> list[tuple[int, int]]:
    year, season = season_of_month(base_month)
    out = []
    for _ in range(n):
        out.append((year, season))
        season -= 1
        if season == 0:
            year, season = year - 1, 4
    return list(reversed(out))


def locations_of(fact: Fact) -> list[str]:
    """The cells a fact belongs to: its city, province and country; remote work only to its own series."""
    if fact.location in {"remote_domestic", "remote_international"}:
        return [fact.location] + (["country:ir"] if fact.location == "remote_domestic" else [])
    out = [fact.location]
    province = province_of(fact.location)
    if province and province != fact.location:
        out.append(province)
    out.append("country:ir")
    return out


def level_of(location: str) -> str:
    kind = location.partition(":")[0]
    return {"city": "city", "province": "province", "country": "country"}.get(kind, "remote")


def cell_key(slug: str, location: str, band: str, tail: str = "all", currency: str = "IRR") -> str:
    key = f"{slug}|{location}|{band}|{tail}"
    return key if currency == "IRR" else f"{key}|{currency}"


def _observations(facts: list[Fact], pay: str, basis: str, ref: Reference) -> list[Observation]:
    out = []
    for fact in facts:
        amount = fact.amount(pay)
        if not amount:
            continue
        if basis == "real":
            factor = ref.factor(fact.period)
            if factor is None:
                continue
            amount = int(amount * factor + Fraction(1, 2))
        out.append(
            Observation(
                fact.contributor,
                fact.company_id or f"-{fact.contributor}",
                amount,
                fact.verification != "none",
            )
        )
    return out


def _trend(
    facts: list[Fact],
    pay: str,
    basis: str,
    ref: Reference,
    currency: str,
    policy: Policy,
    company_cell: bool,
    size: str | None,
) -> list[dict[str, Any]]:
    if ref.base_month is None:
        return []
    by_season: dict[tuple[int, int], list[Fact]] = defaultdict(list)
    for fact in facts:
        by_season[season_of_month(fact.period)].append(fact)
    out = []
    for year, season in last_seasons(ref.base_month):
        stats = evaluate(
            _observations(by_season.get((year, season), []), pay, basis, ref),
            currency=currency,
            company_cell=company_cell,
            company_size=size,
            policy=policy,
        )
        out.append(
            {
                "year": year,
                "season": season,
                "p50": stats.p50 if stats else None,
                "n_bucket": stats.n_bucket if stats else None,
            }
        )
    return out


def _payload(
    stats: CellStats,
    *,
    key: str,
    series: str,
    basis: str,
    pay: str,
    currency: str,
    level: str,
    role_id: str,
    location: str,
    band: str,
    company_id: str | None,
    industry: str | None,
    size_band: str | None,
    cpi_base: str | None,
    trend: list[dict[str, Any]],
    hist: list[dict[str, int]],
) -> dict[str, Any]:
    return {
        "cell_key": key,
        "series": series,
        "basis": basis,
        "pay": pay,
        "currency": currency,
        "level": level,
        "role_id": role_id,
        "location": location,
        "experience_band": band,
        "company_id": company_id,
        "industry": industry,
        "size_band": size_band,
        "p25": stats.p25,
        "p50": stats.p50,
        "p75": stats.p75,
        "n_bucket": stats.n_bucket,
        "companies_bucket": stats.companies_bucket,
        "confidence": stats.confidence,
        "cpi_base_month": cpi_base,
        "trend": trend,
        "histogram": hist,
    }


def candidate_groups(facts: list[Fact]) -> dict[tuple[Any, ...], list[Fact]]:
    """Every grid cell with the facts that fall in it. Groups smaller than the policy minimum are
    dropped by :func:`evaluate`; building them is only a way of enumerating the grid."""
    groups: dict[tuple[Any, ...], list[Fact]] = defaultdict(list)
    for fact in facts:
        bands = ("all", fact.experience_band)
        for location, band in product(locations_of(fact), bands):
            groups[("role", fact.role_id, location, band, fact.currency)].append(fact)
        if (
            fact.company_id
            and fact.currency == "IRR"
            and fact.location not in {"remote_international"}
        ):
            groups[
                ("company", fact.role_id, "country:ir", "all", fact.company_id, fact.currency)
            ].append(fact)
        if (
            fact.industry
            and fact.size_band
            and fact.currency == "IRR"
            and fact.location.startswith("city:")
        ):
            groups[
                (
                    "industry",
                    fact.role_id,
                    fact.location,
                    "all",
                    fact.industry,
                    fact.size_band,
                    fact.currency,
                )
            ].append(fact)
    return groups


def build(
    facts: list[Fact],
    ref: Reference,
    state: State,
    *,
    policy: Policy = DEFAULT_POLICY,
    advertised: list[dict[str, Any]] | None = None,
) -> Result:
    """Evaluate the whole grid, apply the batching gate and return what to publish and what to remember."""
    cells: list[dict[str, Any]] = []
    new_state = State()
    published = held = new = dropped = 0
    cpi_base = ref.base_month
    for group_key, members in sorted(candidate_groups(facts).items(), key=lambda kv: str(kv[0])):
        kind, role_id, location, band = group_key[0], group_key[1], group_key[2], group_key[3]
        currency = group_key[-1]
        slug = ref.role_slugs.get(role_id)
        if slug is None:
            continue
        company_id = group_key[4] if kind == "company" else None
        industry = group_key[4] if kind == "industry" else None
        size_band = (
            group_key[5]
            if kind == "industry"
            else (members[0].size_band if kind == "company" else None)
        )
        tail = (
            f"company:{company_id}"
            if company_id
            else (f"{industry}:{size_band}" if industry else "all")
        )
        key = cell_key(slug, location, band, tail, currency)
        for pay in PAYS:
            state_key = f"{key}#{pay}"
            nominal = _observations(members, pay, "nominal", ref)
            stats = evaluate(
                nominal,
                currency=currency,
                company_cell=kind == "company",
                company_size=size_band,
                policy=policy,
            )
            people = frozenset(o.contributor for o in nominal)
            previous = state.cells.get(state_key)
            if stats is None:
                if previous is not None:
                    dropped += 1  # fell below the threshold: it stops being published at once (the safe direction)
                continue
            republish = should_republish(
                frozenset(previous["members"]) if previous else None, people, policy
            )
            if previous is not None and not republish:
                carried = _carry_over(previous, ref, currency)
                cells.extend(carried["payloads"])
                new_state.cells[state_key] = carried
                held += 1
                continue
            payloads = []
            for basis in BASES:
                obs = nominal if basis == "nominal" else _observations(members, pay, "real", ref)
                basis_stats = (
                    stats
                    if basis == "nominal"
                    else evaluate(
                        obs,
                        currency=currency,
                        company_cell=kind == "company",
                        company_size=size_band,
                        policy=policy,
                    )
                )
                if basis_stats is None:
                    continue
                values = [o.amount for o in obs]
                payloads.append(
                    _payload(
                        basis_stats,
                        key=key,
                        series="reported",
                        basis=basis,
                        pay=pay,
                        currency=currency,
                        level="company"
                        if kind == "company"
                        else "industry"
                        if kind == "industry"
                        else level_of(location),
                        role_id=role_id,
                        location=location,
                        band=band,
                        company_id=company_id,
                        industry=industry,
                        size_band=size_band,
                        cpi_base=cpi_base if basis == "real" else None,
                        trend=_trend(
                            members, pay, basis, ref, currency, policy, kind == "company", size_band
                        ),
                        hist=histogram(values, currency) if basis_stats.p25 is not None else [],
                    )
                )
            cells.extend(payloads)
            new_state.cells[state_key] = {
                "members": sorted(people),
                "payloads": payloads,
                "cpi_base_month": cpi_base,
            }
            published += 1
            new += previous is None
    cells.extend(advertised_cells(advertised or [], ref, policy))
    return Result(
        cells=cells, state=new_state, published=published, held=held, dropped=dropped, new=new
    )


def _carry_over(previous: dict[str, Any], ref: Reference, currency: str) -> dict[str, Any]:
    """A cell that did not change enough is republished exactly as it was; only when the inflation base
    month moved is its real series rescaled by the one factor ``index(new base) / index(old base)``."""
    old_base, new_base = previous.get("cpi_base_month"), ref.base_month
    if (
        old_base == new_base
        or new_base is None
        or old_base is None
        or old_base not in ref.price_index
    ):
        return previous
    factor = Fraction(str(ref.price_index[new_base])) / Fraction(str(ref.price_index[old_base]))
    payloads = []
    for payload in previous["payloads"]:
        if payload["basis"] != "real":
            payloads.append(payload)
            continue
        scaled = dict(payload)
        for field_name in ("p25", "p50", "p75"):
            if payload.get(field_name) is not None:
                scaled[field_name] = round_amount(int(payload[field_name] * factor), currency)
        scaled["cpi_base_month"] = new_base
        scaled["trend"] = [
            dict(
                p, p50=None if p["p50"] is None else round_amount(int(p["p50"] * factor), currency)
            )
            for p in payload.get("trend", [])
        ]
        scaled["histogram"] = [
            dict(
                b,
                **{
                    "from": round_amount(int(b["from"] * factor), currency),
                    "to": round_amount(int(b["to"] * factor), currency),
                },
            )
            for b in payload.get("histogram", [])
        ]
        payloads.append(scaled)
    return {"members": previous["members"], "payloads": payloads, "cpi_base_month": new_base}


def advertised_cells(
    ads: list[dict[str, Any]], ref: Reference, policy: Policy
) -> list[dict[str, Any]]:
    """The advertised-pay series: separate, labelled, under the same thresholds (distinct companies and ads).

    The midpoint of each ad's range is one observation; ads for one company count as one contributor."""
    groups: dict[tuple[str, str], list[Observation]] = defaultdict(list)
    for ad in ads:
        if not ad.get("role_id") or ad["currency"] != "IRR" or ad.get("pay_period") != "monthly":
            continue
        low, high = ad.get("min"), ad.get("max")
        mid = (low + high) // 2 if low and high else (low or high)
        if not mid:
            continue
        location = ad.get("location") or "country:ir"
        company = ad.get("company_ref") or ad["job_ref"]
        for loc in dict.fromkeys([location, province_of(location) or location, "country:ir"]):
            groups[(ad["role_id"], loc)].append(Observation(company, company, mid))
    out = []
    for (role_id, location), obs in sorted(groups.items()):
        stats = evaluate(obs, policy=policy)
        slug = ref.role_slugs.get(role_id)
        if stats is None or slug is None:
            continue
        key = cell_key(slug, location, "all", "advertised")
        out.append(
            _payload(
                stats,
                key=key,
                series="advertised",
                basis="nominal",
                pay="net",
                currency="IRR",
                level=level_of(location),
                role_id=role_id,
                location=location,
                band="all",
                company_id=None,
                industry=None,
                size_band=None,
                cpi_base=None,
                trend=[],
                hist=[],
            )
        )
    return out


def moved_share(
    previous: list[dict[str, Any]], current: list[dict[str, Any]], threshold: float = 0.20
) -> tuple[float, int]:
    """Share of cells (real basis) whose median moved by more than ``threshold`` against the last version."""
    before = {
        (c["cell_key"], c["pay"]): c["p50"]
        for c in previous
        if c["basis"] == "real" and c["series"] == "reported"
    }
    after = {
        (c["cell_key"], c["pay"]): c["p50"]
        for c in current
        if c["basis"] == "real" and c["series"] == "reported"
    }
    common = before.keys() & after.keys()
    if not common:
        return 0.0, 0
    moved = sum(1 for k in common if before[k] and abs(after[k] / before[k] - 1) > threshold)
    return moved / len(common), len(common)


_ = EXPERIENCE_BANDS
