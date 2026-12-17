"""Amounts: one normal form (monthly, minor unit), and the unit/period check of the spec.

The form asks for "toman or rial?" and "monthly or annual?" and the check below catches the
mistakes people make anyway: ten times too much or too little (rial against toman) and twelve times
(annual against monthly). It never decides for the user; it returns the question and the
candidates, and the submission is accepted only after the user confirmed the figure.
"""

import math
from dataclasses import dataclass

from shafaf_common.persian import parse_amount

HOURS_PER_MONTH = 190  # 44 hours a week, 52 weeks a year, 12 months
NATIONAL_MONTHLY_NET_CEILING = 3_000_000_000  # rial: 300 million toman a month
RATIO_LOW, RATIO_HIGH = 0.25, 4.0  # within these multiples of the cell median is plausible


def to_rial(amount: int, unit: str) -> int:
    """The entered figure as rials (``toman`` ×10); dollars and euros stay in cents."""
    return amount * 10 if unit == "toman" else amount


def monthly(amount: int, pay_period: str) -> int:
    if pay_period == "annual":
        return round(amount / 12)
    if pay_period == "hourly":
        return amount * HOURS_PER_MONTH
    return amount


def parse_typed_amount(text: str) -> int | None:
    return parse_amount(text)


@dataclass(frozen=True, slots=True)
class UnitQuestion:
    code: str  # unit | period
    message_fa: str
    candidates: list[dict[str, int | str]]

    def as_problem_extra(self) -> dict[str, object]:
        return {"question": self.code, "candidates": self.candidates, "detail_fa": self.message_fa}


def check(
    *,
    monthly_rial_or_minor: int,
    currency: str,
    reference_monthly: int | None,
    entered_pay_period: str,
    min_monthly_wage: int,
) -> UnitQuestion | None:
    """The question to ask about an amount, or ``None`` when it looks right.

    ``reference_monthly`` is the median of the cell (or of the nearest coarser published cell);
    without one the amount is compared with the statutory minimum wage and a national ceiling.
    """
    value = monthly_rial_or_minor
    if currency != "IRR":
        return None  # foreign-currency pay is checked against its own series only when it has one
    if reference_monthly:
        ratio = value / reference_monthly
        if RATIO_LOW <= ratio <= RATIO_HIGH:
            return None
    elif min_monthly_wage // 2 <= value <= NATIONAL_MONTHLY_NET_CEILING:
        return None
    # which slip explains it: a factor of ten (rial/toman) or twelve (month/year)? the nearer one is asked first
    basis = reference_monthly or max(min(value, NATIONAL_MONTHLY_NET_CEILING), min_monthly_wage)
    ratio = value / basis
    candidates: list[dict[str, int | str]] = [
        {"amount": value, "currency": "IRR", "label": "as_entered"}
    ]
    if ratio > 1:
        unit_gap, period_gap = abs(math.log(ratio / 10)), abs(math.log(ratio / 12))
        candidates.append({"amount": value // 10, "currency": "IRR", "label": "if_toman_was_rial"})
        if ratio >= 6 and entered_pay_period != "annual":
            candidates.append(
                {"amount": round(value / 12), "currency": "IRR", "label": "if_annual"}
            )
            if period_gap < unit_gap:
                return UnitQuestion(
                    "period", "ماهانه است یا سالانه؟", [candidates[0], candidates[2], candidates[1]]
                )
        return UnitQuestion("unit", "تومان وارد کرده‌اید یا ریال؟", candidates)
    unit_gap, period_gap = abs(math.log(ratio * 10)), abs(math.log(ratio * 12))
    candidates.append({"amount": value * 10, "currency": "IRR", "label": "if_rial_was_toman"})
    if ratio <= 1 / 6 and entered_pay_period == "annual":
        candidates.append({"amount": value * 12, "currency": "IRR", "label": "if_monthly"})
        if period_gap < unit_gap:
            return UnitQuestion(
                "period", "ماهانه است یا سالانه؟", [candidates[0], candidates[2], candidates[1]]
            )
    return UnitQuestion("unit", "تومان وارد کرده‌اید یا ریال؟", candidates)
