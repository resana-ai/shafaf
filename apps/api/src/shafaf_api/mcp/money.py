"""Amounts in the assistant's tools: people say toman, so the tools take toman and answer in words.

The API and the database keep whole rials. A model once sent 25 for "25 million toman", and a wrong
salary would spoil the figures everybody sees. So an amount is converted here, an implausible one is
refused with what to send instead, and each answer repeats the amount as a person would say it.
"""

import re
from collections.abc import Mapping
from dataclasses import dataclass
from typing import Annotated, Any, Literal

from pydantic import Field

from shafaf_api.db import PUBLIC, tenant_session
from shafaf_api.domain import units
from shafaf_api.mcp import ToolDeps, ToolError
from shafaf_api.services import reference
from shafaf_common.persian import normalize_text, to_persian_digits

SEND = "whole toman, all digits: 25000000 for 25 million toman. Never 25, never rials"
Toman = Annotated[int | str, Field(description=f"In {SEND}.")]
Dollars = Annotated[int, Field(ge=1, le=10**9, description="Whole dollars or euros, not cents.")]

LEAST = 10_000  # toman: below this nothing people mean here is an amount
MOST = 10**12  # toman
WAGES = 10  # a tenth to ten times the minimum wage of the year is a plausible month's pay
PERIODS = {"monthly", "annual", "hourly"}
CURRENCIES = {"USD": "دلار", "EUR": "یورو"}
_SCALE = {
    "هزار": 10**3, "thousand": 10**3, "k": 10**3,
    "میلیون": 10**6, "million": 10**6, "m": 10**6,
    "میلیارد": 10**9, "billion": 10**9,
}  # fmt: skip
_PART = re.compile(r"(\d+(?:\.\d+)?)\s*(هزار|میلیون|میلیارد|thousand|million|billion|k\b|m\b)?")
_RIAL = re.compile(r"ریال|rials?\b|irr\b")
_AROUND = re.compile(r"تومان|تومن|tomans?\b|ریال|rials?\b|irr\b|\band\b|\bو\b|\s")

# the fields of our answers that hold whole rials (or cents, by the "currency" beside them)
RIALS = frozenset({
    "amount", "min", "max", "from", "to", "p25", "p50", "p75", "gross", "net", "tax",
    "employee_insurance", "employer_insurance", "employer_cost", "taxable_income", "insurable",
    "real_value", "min_monthly_wage", "housing_allowance", "grocery_allowance",
    "child_allowance_per_child", "insurance_cap", "upper", "amount_irr",
})  # fmt: skip


@dataclass(frozen=True)
class Amount:
    """One argument with money: ``name`` for the assistant, ``source`` for the route."""

    source: str
    name: str
    rule: Literal["month", "any", "foreign", "cents"] = "month"
    money: bool = False  # the route takes {"amount": …, "currency": …}
    sets: tuple[tuple[str, Any], ...] = ()  # what the route must also be told
    needed: bool = False  # one of the arguments of this source must come

    @property
    def annotation(self) -> Any:
        return Dollars if self.rule in {"foreign", "cents"} else Toman


def words(amount: int, currency: str = "IRR") -> str:
    """``253_000_000`` rials: «۲۵ میلیون و ۳۰۰ هزار تومان»; dollars and euros come in cents."""
    sign = "منفی " if amount < 0 else ""
    if currency != "IRR":
        return f"{sign}{digits(abs(amount) // 100)} {CURRENCIES.get(currency, currency)}"
    rest, parts = abs(amount) // 10, []
    for size, name in ((10**9, " میلیارد"), (10**6, " میلیون"), (10**3, " هزار"), (1, "")):
        count, rest = divmod(rest, size)
        if count:
            parts.append(f"{digits(count)}{name}")
    return f"{sign}{' و '.join(parts) or '۰'} تومان"


def digits(number: int) -> str:
    return to_persian_digits(f"{number:,}").replace(",", "٬")


def _refuse(name: str, why: str) -> ToolError:
    return ToolError(
        "amount-unclear",
        f"{name}: {why} Send {SEND}. If the person did not say toman or rial, ask them. "
        "Nothing was changed.",
    )


def rials(value: int | str, name: str) -> int:
    """What the assistant sent, as whole rials: a number is toman, a text may say its own unit."""
    if isinstance(value, int):
        toman = value
    else:
        text = (
            re.sub(r"[,٬،_]", "", normalize_text(value))
            .replace("٫", ".")
            .replace("\u200c", " ")
            .lower()
        )
        parts = _PART.findall(text)
        left = _AROUND.sub("", _PART.sub("", text))
        if not parts or left or (len(parts) > 1 and not all(scale for _, scale in parts[:-1])):
            raise _refuse(name, f"«{value}» is not one amount.")
        found = sum(float(number) * _SCALE.get(scale, 1) for number, scale in parts)
        toman = round(found / 10) if _RIAL.search(text) else round(found)
    if toman < LEAST:
        raise _refuse(name, f"{toman} toman is too small to be meant.")
    if toman > MOST:
        raise _refuse(name, f"{toman} toman is too large to be meant.")
    return toman * 10


async def minimum_wage(deps: ToolDeps) -> int:
    """The newest one Core sent: in the first days of a year that is still the old one."""
    async with tenant_session(deps.sessionmaker, PUBLIC) as session:
        rulesets = await reference.load_rulesets(session)
    if not rulesets:
        raise ToolError("ruleset-unavailable", "No minimum wage to compare the amount with")
    return max(rulesets, key=lambda one: (one.year, one.effective_from)).min_monthly_wage


def plausible(amount: int, name: str, wage: int, *, confirmed: bool, how: str) -> None:
    """``amount``: a month's pay in rials. Ten times off is the slip between toman and rial."""
    if amount < wage // WAGES:
        raise _refuse(name, f"{words(amount)} a month is far below the minimum wage.")
    if amount > wage * WAGES and not confirmed:
        raise _refuse(
            name,
            f"{words(amount)} a month is over {WAGES} times the minimum wage: rials sent as toman? "
            f"In rials it would be {words(amount // 10)}. {how}",
        )


CONFIRM = "If the person says yes to the larger amount, send {flag}=true."


async def read(
    deps: ToolDeps, amounts: tuple[Amount, ...], values: Mapping[str, Any]
) -> tuple[dict[str, Any], dict[str, Any], dict[str, str]]:
    """The route's own fields, what it must also be told, and each amount in words."""
    fields: dict[str, Any] = {}
    sets: dict[str, Any] = {}
    said: dict[str, str] = {}
    given = [one for one in amounts if one.name in values]
    sources = {one.source for one in given}
    if missing := [one.name for one in amounts if one.needed and one.source not in sources]:
        raise ToolError("validation-error", f"Give the amount in {' or '.join(missing)}")
    for one in given:
        others = [x.name for x in amounts if x.source == one.source and x is not one]
        if any(name in values for name in others):
            raise ToolError("validation-error", f"Give {one.name} or {others[0]}, not both")
        if any(sets.get(k, v) != v for k, v in one.sets):
            raise ToolError("validation-error", "Give all amounts in one currency")
        sets.update(one.sets)
        value = values[one.name]
        if one.rule in {"foreign", "cents"}:
            currency = "USD" if one.rule == "cents" else str(values.get("pair") or "USD")[:3]
            said[one.name] = words(value * 100, currency)
            amount = value * 100 if one.rule == "cents" else value
        else:
            currency, amount = "IRR", rials(value, one.name)
            said[one.name] = words(amount)
            period = values.get("pay_period") or values.get("period")
            if one.rule == "month":
                flag = "unit_confirmed" if one.money or "unit_confirmed" in values else ""
                plausible(
                    units.monthly(amount, period if period in PERIODS else "monthly"),
                    one.name,
                    await minimum_wage(deps),
                    confirmed=bool(values.get("unit_confirmed")),
                    how=CONFIRM.format(flag=flag) if flag else "If it is right, use the page.",
                )
        fields[one.source] = {"amount": amount, "currency": currency} if one.money else amount
    return fields, sets, said


def spoken(value: Any, currency: str = "IRR") -> Any:
    """An answer with each amount in toman and in words beside the stored rials."""
    if isinstance(value, list):
        return [spoken(item, currency) for item in value]
    if not isinstance(value, dict):
        return value
    currency = value.get("currency") or currency
    out: dict[str, Any] = {}
    for key, item in value.items():
        out[key] = spoken(item, currency)
        if key in RIALS and type(item) is int:
            start = "" if key == "amount" else f"{key}_"
            if currency == "IRR":
                out[f"{start}toman"] = int(item / 10)
            out[f"{start}words"] = words(item, currency)
    if str(value.get("pair", "")).endswith("/IRR") and isinstance(value.get("rate"), int | float):
        out["rate_words"] = (
            f"هر {CURRENCIES.get(value['pair'][:3], '')} {words(round(value['rate']))}"
        )
    return out


def converted(result: dict[str, Any], direction: str) -> dict[str, Any]:
    """The exchange calculator answers whole dollars or euros one way and rials the other way."""
    if direction == "to_irr":
        return dict(spoken(result))
    out = dict(spoken({k: v for k, v in result.items() if k != "amount"}))
    return {
        "amount": result["amount"],
        "words": words(result["amount"] * 100, result["pair"][:3]),
        **out,
    }
