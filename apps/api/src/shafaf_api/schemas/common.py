"""Wire types shared by several routers."""

from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)


class Money(Strict):
    """Whole rials (or cents for USD/EUR): ``{"amount": 450000000, "currency": "IRR"}``."""

    amount: int = Field(ge=0, le=10**13)
    currency: Literal["IRR", "USD", "EUR"] = "IRR"


class Access(BaseModel):
    level: Literal["full", "public"]
    unlock_until: str | None = None
    daily_views_remaining: int | None = None


Pay = Literal["net", "gross"]
Basis = Literal["real", "nominal"]
Experience = Literal["0-1", "1-3", "3-5", "5-8", "8-12", "12+"]
EXPERIENCE_OR_ALL = Literal["all", "0-1", "1-3", "3-5", "5-8", "8-12", "12+"]
