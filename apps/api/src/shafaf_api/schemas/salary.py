"""Request and response types of the salary submission API."""

from typing import Any, Literal

from pydantic import Field, field_validator

from shafaf_api.schemas.common import Experience, Money, Strict

BENEFITS = (
    "supplementary_insurance",
    "food_voucher",
    "housing_allowance",
    "child_allowance",
    "bonus_eid",
    "severance",
    "performance_bonus",
    "equity",
    "loan",
    "transport",
    "meal",
    "remote_days",
    "education_budget",
)


def known_benefits(value: dict[str, bool | int]) -> dict[str, bool | int]:
    if unknown := sorted(set(value) - set(BENEFITS)):
        raise ValueError("unknown benefit: " + ", ".join(unknown))
    return value


class SalaryIn(Strict):
    role_id: str = Field(max_length=60, description="`role_id` or slug from /v1/roles")
    location: str = Field(
        max_length=60,
        description="`city:<id>`, `province:<id>`, `remote_domestic` or `remote_international`",
    )
    experience_band: Experience
    company_id: str | None = Field(default=None, max_length=40)
    employment_type: Literal["full_time", "part_time", "contract", "hourly"] = "full_time"
    pay_period: Literal["monthly", "annual", "hourly"] = "monthly"
    base_net: Money | None = None
    base_gross: Money | None = None
    bonus_annual: Money | None = None
    benefits: dict[str, bool | int] = Field(
        default_factory=dict,
        description="benefit name to yes/no or an amount. Names: " + ", ".join(BENEFITS),
    )
    pay_delay: Literal["never", "sometimes", "often"] | None = None
    period: str | None = Field(
        default=None,
        pattern=r"^1[34]\d{2}-(0[1-9]|1[0-2])$",
        description="Jalali month of the pay, e.g. 1405-06",
    )
    entered_unit: Literal["toman", "rial", "usd"] = Field(
        description="What the person typed; agents must ask, never guess"
    )
    unit_confirmed: bool = Field(
        default=False,
        description="The person confirmed a figure that looked like a unit or period slip",
    )

    @field_validator("benefits")
    @classmethod
    def _benefit_names(cls, value: dict[str, bool | int]) -> dict[str, bool | int]:
        return known_benefits(value)


class SalaryPatch(Strict):
    base_net: Money | None = None
    base_gross: Money | None = None
    bonus_annual: Money | None = None
    benefits: dict[str, bool | int] | None = None
    pay_delay: Literal["never", "sometimes", "often"] | None = None
    unit_confirmed: bool = False

    @field_validator("benefits")
    @classmethod
    def _benefit_names(cls, value: dict[str, bool | int] | None) -> dict[str, bool | int] | None:
        return None if value is None else known_benefits(value)


class VerificationIn(Strict):
    method: Literal["work_email", "payslip"]
    email: str | None = Field(default=None, max_length=200)


class ConfirmIn(Strict):
    code: str = Field(min_length=6, max_length=6, pattern=r"^\d{6}$")


class PreflightOut(Strict):
    ok: bool
    warnings: list[dict[str, Any]]
