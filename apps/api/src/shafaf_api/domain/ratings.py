"""Rating aggregation: weighted means, with more weight for verified authors and the last 24 months."""

from collections.abc import Iterable
from dataclasses import dataclass

CRITERIA = (
    "overall",
    "work_life",
    "management",
    "growth",
    "pay_fairness",
    "pay_timeliness",
    "job_security",
)
VERIFIED_WEIGHT = 1.5
RECENT_WEIGHT = 1.5
STALE_WEIGHT = 0.6
RECENT_SEASONS = 8  # 24 months


@dataclass(frozen=True, slots=True)
class RatedReview:
    ratings: dict[str, int]
    verified: bool
    seasons_ago: int  # 0 = this season


def weight(item: RatedReview) -> float:
    base = VERIFIED_WEIGHT if item.verified else 1.0
    return base * (RECENT_WEIGHT if item.seasons_ago < RECENT_SEASONS else STALE_WEIGHT)


def summarize(
    reviews: Iterable[RatedReview], *, min_reviews: int = 3, min_distribution: int = 10
) -> dict[str, object]:
    """Overall and sub-ratings; nothing below ``min_reviews``, the star distribution below ``min_distribution``."""
    items = list(reviews)
    count = len(items)
    out: dict[str, object] = {"review_count": count}
    if count < min_reviews:
        return out
    for key in CRITERIA:
        pairs = [
            (item.ratings[key], weight(item))
            for item in items
            if isinstance(item.ratings.get(key), int)
        ]
        if len(pairs) >= min_reviews:
            total = sum(w for _, w in pairs)
            out[key] = round(sum(v * w for v, w in pairs) / total, 1)
    if count >= min_distribution:
        counts = {star: 0 for star in range(1, 6)}
        for item in items:
            star = item.ratings.get("overall")
            if isinstance(star, int) and 1 <= star <= 5:
                counts[star] += 1
        out["distribution"] = {str(star): round(c / count * 20) * 5 for star, c in counts.items()}
    return out
