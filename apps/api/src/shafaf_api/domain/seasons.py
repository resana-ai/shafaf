"""Jalali seasons and months: how a time is shown (only season and year) and how pay is dated."""

from datetime import UTC, date, datetime
from zoneinfo import ZoneInfo

from shafaf_common.jalali import to_gregorian, to_jalali
from shafaf_common.persian import to_persian_digits

TEHRAN = ZoneInfo("Asia/Tehran")
SEASON_NAMES = ("بهار", "تابستان", "پاییز", "زمستان")
SEASON_NAMES_EN = ("Spring", "Summer", "Autumn", "Winter")


def jalali_today(now: datetime) -> date:
    return now.astimezone(TEHRAN).date()


def season_of(now: datetime) -> tuple[int, int]:
    """(Jalali year, season 1-4) of an instant in Tehran time."""
    jalali = to_jalali(jalali_today(now))
    return jalali.year, (jalali.month - 1) // 3 + 1


def season_label(year: int | None, season: int | None, locale: str = "fa") -> str | None:
    if year is None or season is None:
        return None
    if locale == "en":
        return f"{SEASON_NAMES_EN[season - 1]} {year}"
    return f"{SEASON_NAMES[season - 1]} {to_persian_digits(str(year))}"


def month_key(now: datetime) -> str:
    """The Jalali month of an instant as ``1405-09`` (the key of the price index and of pay dates)."""
    jalali = to_jalali(jalali_today(now))
    return f"{jalali.year:04d}-{jalali.month:02d}"


def parse_month(value: str) -> tuple[int, int]:
    year, _, month = value.partition("-")
    y, m = int(year), int(month)
    if not (1300 <= y <= 1500 and 1 <= m <= 12):
        raise ValueError(value)
    return y, m


def month_start(value: str) -> date:
    year, month = parse_month(value)
    return to_gregorian(year, month, 1)


def month_index(value: str) -> int:
    year, month = parse_month(value)
    return year * 12 + month - 1


def season_index(year: int, season: int) -> int:
    return year * 4 + season - 1


def utc(day: date) -> datetime:
    return datetime(day.year, day.month, day.day, tzinfo=UTC)
