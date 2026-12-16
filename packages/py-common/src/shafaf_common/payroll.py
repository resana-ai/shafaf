"""Gross to net salary under a versioned ``PayrollRuleSet`` (spec §3 "calculators").

Deterministic and pure: the same ruleset and inputs always give the same answer, nothing is stored
and nothing here calls a model. A ruleset is a read-only snapshot of the labour-law reference pack
(Core ``admin``); Shafaf keeps the last snapshot it saw, so the calculator works when Core is down.

Amounts are rials per month. A calculation reports the ruleset it used (year, version, source,
effective date) so a shared link keeps meaning what it meant. The seed rulesets below are
**illustrative**: Core's pack replaces them as soon as it publishes a reviewed one, and every answer
says whether the table behind it was reviewed.
"""

from dataclasses import dataclass, field
from datetime import date
from fractions import Fraction
from typing import Any

from shafaf_common.jalali import to_gregorian, to_jalali

SEED_PACK_SOURCE = "shafaf-seed"


@dataclass(frozen=True, slots=True)
class Bracket:
    upper: int | None  # monthly taxable income up to this amount; None = no upper bound
    rate_percent: int


@dataclass(frozen=True, slots=True)
class RuleSet:
    year: int
    version: str
    source_ref: str
    effective_from: date
    min_monthly_wage: int
    housing_allowance: int
    grocery_allowance: int
    child_allowance_per_child: int
    insurance_employee_rate: Fraction
    insurance_employer_rate: Fraction
    insurance_cap_multiple: int
    tax_brackets: tuple[Bracket, ...]
    reviewed: bool = False
    pack_version: str | None = None
    # statutory allowance amounts that are exempt from income tax, per month
    exempt_housing: int = 0
    exempt_grocery: int = 0
    exempt_child: int = 0
    extra: dict[str, Any] = field(default_factory=dict, compare=False)

    @property
    def insurance_cap(self) -> int:
        return self.min_monthly_wage * self.insurance_cap_multiple

    def summary(self) -> dict[str, Any]:
        return {
            "year": self.year,
            "version": self.version,
            "pack_version": self.pack_version,
            "source_ref": self.source_ref,
            "effective_from": self.effective_from.isoformat(),
            "reviewed": self.reviewed,
            "min_monthly_wage": self.min_monthly_wage,
            "housing_allowance": self.housing_allowance,
            "grocery_allowance": self.grocery_allowance,
            "child_allowance_per_child": self.child_allowance_per_child,
            "insurance_employee_rate_percent": float(self.insurance_employee_rate * 100),
            "insurance_employer_rate_percent": float(self.insurance_employer_rate * 100),
            "insurance_cap": self.insurance_cap,
            "tax_brackets": [
                {"upper": bracket.upper, "rate_percent": bracket.rate_percent}
                for bracket in self.tax_brackets
            ],
        }


def seed_brackets(min_wage: int) -> tuple[Bracket, ...]:
    """Illustrative monthly brackets as multiples of the minimum wage (0 / 10 / 15 / 20 / 30 %)."""

    def at(multiple: Fraction) -> int:
        return round(min_wage * multiple / 1000) * 1000

    return (
        Bracket(at(Fraction(22, 10)), 0),
        Bracket(at(Fraction(3)), 10),
        Bracket(at(Fraction(4)), 15),
        Bracket(at(Fraction(6)), 20),
        Bracket(None, 30),
    )


def seed_ruleset(
    year: int,
    *,
    min_wage: int,
    housing: int,
    grocery: int,
    child: int,
    employee_rate: int = 7,
    employer_rate: int = 23,
    revision: int = 1,
    effective_from: date | None = None,
) -> RuleSet:
    return RuleSet(
        year=year,
        version=f"{year}.{revision}",
        source_ref=f"{SEED_PACK_SOURCE}:{year}:r{revision} (illustrative; replaced by the reviewed pack)",
        effective_from=effective_from or to_gregorian(year, 1, 1),
        min_monthly_wage=min_wage,
        housing_allowance=housing,
        grocery_allowance=grocery,
        child_allowance_per_child=child,
        insurance_employee_rate=Fraction(employee_rate, 100),
        insurance_employer_rate=Fraction(employer_rate, 100),
        insurance_cap_multiple=7,
        tax_brackets=seed_brackets(min_wage),
        exempt_housing=housing,
        exempt_grocery=grocery,
        exempt_child=child,
    )


SEED_RULESETS: tuple[RuleSet, ...] = (
    seed_ruleset(1402, min_wage=71_656_000, housing=9_000_000, grocery=14_000_000, child=7_166_000),
    seed_ruleset(1403, min_wage=85_000_000, housing=9_000_000, grocery=18_000_000, child=7_166_000),
    seed_ruleset(
        1404, min_wage=103_906_000, housing=9_000_000, grocery=22_000_000, child=7_166_000
    ),
    seed_ruleset(
        1405, min_wage=150_000_000, housing=12_000_000, grocery=30_000_000, child=15_000_000
    ),
)


def ruleset_from_pack(pack: dict[str, Any]) -> RuleSet:
    """Build a ruleset from Core's labour-law pack (``GET /platform/v1/reference/labor-law/packs``).

    Core's pack carries the wage, allowances and insurance rates; when it has no tax brackets the
    brackets are derived from the minimum wage exactly as the seed does, and the result stays
    ``reviewed=False`` until the pack says otherwise.
    """
    values = pack.get("values", {})
    year = int(pack["year"])
    min_wage = int(values["min_monthly_wage"])
    brackets = values.get("tax_brackets")
    parsed = (
        tuple(Bracket(b.get("upper"), int(b["rate_percent"])) for b in brackets)
        if brackets
        else seed_brackets(min_wage)
    )
    housing = int(values.get("housing_allowance", 0))
    grocery = int(values.get("grocery_allowance", 0))
    child = int(values.get("child_allowance_per_child", 0))
    return RuleSet(
        year=year,
        version=str(pack.get("version", f"{year}.1")),
        source_ref=str(pack.get("source_ref", "core:labor-law")),
        effective_from=date.fromisoformat(str(pack["effective_from"])),
        min_monthly_wage=min_wage,
        housing_allowance=housing,
        grocery_allowance=grocery,
        child_allowance_per_child=child,
        insurance_employee_rate=Fraction(str(values.get("insurance_employee_rate", 7))) / 100,
        insurance_employer_rate=Fraction(str(values.get("insurance_employer_rate", 23))) / 100,
        insurance_cap_multiple=int(values.get("insurance_cap_multiple", 7)),
        tax_brackets=parsed,
        reviewed=bool(values.get("reviewed", pack.get("reviewed", False))),
        pack_version=str(pack.get("version")),
        exempt_housing=int(values.get("exempt_housing", housing)),
        exempt_grocery=int(values.get("exempt_grocery", grocery)),
        exempt_child=int(values.get("exempt_child", child)),
    )


class RulesetUnavailableError(LookupError):
    """No ruleset for this year (``ruleset-unavailable``)."""


def pick_ruleset(rulesets: list[RuleSet], year: int, month: int) -> RuleSet:
    """The ruleset in force in a Jalali month: the highest ``effective_from`` not after its start.

    A mid-year amendment is a second ruleset of the same year with a later ``effective_from``;
    months before it keep using the earlier one, so a shared link still means what it meant.
    """
    start = to_gregorian(year, month, 1)
    candidates = [r for r in rulesets if r.year == year and r.effective_from <= start]
    if not candidates:
        candidates = [r for r in rulesets if r.year == year]
        if not candidates:
            raise RulesetUnavailableError(str(year))
    return max(candidates, key=lambda r: (r.effective_from, r.version))


def current_jalali_month(today: date) -> tuple[int, int]:
    jalali = to_jalali(today)
    return jalali.year, jalali.month


def _round(value: Fraction) -> int:
    return int((value + Fraction(1, 2)).__floor__())


@dataclass(frozen=True, slots=True)
class Allowances:
    housing: int | None = None  # None: the statutory amount of the year
    grocery: int | None = None
    child: int | None = None  # a sum; the statutory default is per child, so callers pass children
    children: int = 0

    def resolve(self, rules: RuleSet, gross: int) -> tuple[int, int, int]:
        housing = rules.housing_allowance if self.housing is None else self.housing
        grocery = rules.grocery_allowance if self.grocery is None else self.grocery
        child = (
            rules.child_allowance_per_child * self.children if self.child is None else self.child
        )
        total = housing + grocery + child
        if total > gross:  # a small package cannot carry the full statutory allowances
            scale = Fraction(gross, total) if total else Fraction(0)
            housing, grocery, child = (
                _round(Fraction(x) * scale) for x in (housing, grocery, child)
            )
            overshoot = housing + grocery + child - gross
            housing -= max(0, overshoot)
        return housing, grocery, child


def _tax(rules: RuleSet, taxable: int) -> tuple[int, list[dict[str, int]]]:
    lines: list[dict[str, int]] = []
    total = Fraction(0)
    floor = 0
    for bracket in rules.tax_brackets:
        if taxable <= floor:
            break
        top = taxable if bracket.upper is None else min(taxable, bracket.upper)
        part = top - floor
        if part > 0 and bracket.rate_percent > 0:
            amount = Fraction(part * bracket.rate_percent, 100)
            total += amount
            lines.append(
                {
                    "from": floor,
                    "to": top,
                    "rate_percent": bracket.rate_percent,
                    "taxable": part,
                    "tax": _round(amount),
                }
            )
        floor = bracket.upper if bracket.upper is not None else top
    return _round(total), lines


def gross_to_net(
    rules: RuleSet, gross: int, allowances: Allowances | None = None
) -> dict[str, Any]:
    """Net salary of a monthly gross package, with the whole breakdown."""
    if gross < 0:
        raise ValueError("gross must not be negative")
    housing, grocery, child = (allowances or Allowances()).resolve(rules, gross)
    base = gross - housing - grocery - child
    insurable = min(base + housing + grocery, rules.insurance_cap)
    employee_insurance = _round(insurable * rules.insurance_employee_rate)
    employer_insurance = _round(insurable * rules.insurance_employer_rate)
    taxable_allowances = (
        max(0, housing - rules.exempt_housing)
        + max(0, grocery - rules.exempt_grocery)
        + max(0, child - rules.exempt_child)
    )
    taxable = max(0, base + taxable_allowances - employee_insurance)
    tax, tax_lines = _tax(rules, taxable)
    net = gross - employee_insurance - tax
    return {
        "gross": gross,
        "net": net,
        "breakdown": [
            {"kind": "base", "amount": base},
            {"kind": "housing_allowance", "amount": housing},
            {"kind": "grocery_allowance", "amount": grocery},
            {"kind": "child_allowance", "amount": child},
            {"kind": "insurance_employee", "amount": -employee_insurance, "insurable": insurable},
            *({"kind": "income_tax", "amount": -line["tax"], **line} for line in tax_lines),
        ],
        "tax": tax,
        "taxable_income": taxable,
        "employee_insurance": employee_insurance,
        "employer_insurance": employer_insurance,
        "employer_cost": gross + employer_insurance,
    }


def net_to_gross(rules: RuleSet, net: int, allowances: Allowances | None = None) -> dict[str, Any]:
    """The gross package whose net is ``net``: the smallest gross with at least that net.

    Net is strictly increasing in gross, so a binary search finds it; the answer's own net is
    within one rial of the request (rounding of the tax lines makes some nets unreachable).
    """
    if net < 0:
        raise ValueError("net must not be negative")
    low, high = net, max(net * 4, net + 10_000_000)
    while gross_to_net(rules, high, allowances)["net"] < net:
        high *= 2
    while low < high:
        mid = (low + high) // 2
        if gross_to_net(rules, mid, allowances)["net"] >= net:
            high = mid
        else:
            low = mid + 1
    result = gross_to_net(rules, low, allowances)
    if low > 0:
        earlier = gross_to_net(rules, low - 1, allowances)
        if abs(earlier["net"] - net) < abs(result["net"] - net):
            result = earlier
    return result


def notes_for(rules: RuleSet, language: str = "fa") -> list[str]:
    if language == "en":
        english = [
            "This is a monthly calculation, rounded to the nearest rial.",
            "The yearly bonus and Eidi are not part of it.",
        ]
        if not rules.reviewed:
            english.append("No lawyer has checked the table of this year yet.")
        return english
    notes = [
        "محاسبه‌ی ماهانه است و به نزدیک‌ترین ریال گرد شده.",
        "پاداش و عیدی سالانه در این محاسبه نیامده است.",
    ]
    if not rules.reviewed:
        notes.append("هنوز حقوقدانی جدول این سال را بررسی نکرده است.")
    return notes
