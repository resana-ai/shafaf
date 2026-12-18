"""Re-export of the season helpers under ``services`` for import convenience."""

from datetime import datetime

from shafaf_api.domain.seasons import season_of


def jalali_year_of(now: datetime) -> int:
    return season_of(now)[0]
