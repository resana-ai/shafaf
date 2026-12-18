"""Coordinated waves (spec §4, hourly): an unusual number of reviews of one company in 72 hours that point
the same way, read alike or come from one network. The whole wave goes to the human queue together."""

from collections import Counter, defaultdict
from dataclasses import dataclass
from itertools import combinations
from statistics import mean
from typing import Any

from shafaf_ingest.moderation.rules import similarity

MIN_VOLUME = 5
DIRECTION_SHARE = 0.8
SIMILARITY = 0.35
NETWORK_SHARE = 0.4


@dataclass(frozen=True, slots=True)
class Wave:
    company_id: str
    review_ids: list[str]
    signals: dict[str, Any]


def detect(items: list[dict[str, Any]]) -> list[Wave]:
    by_company: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for item in items:
        by_company[item["company_id"]].append(item)
    waves = []
    for company_id, reviews in sorted(by_company.items()):
        if len(reviews) < MIN_VOLUME:
            continue
        ratings = [r["overall"] for r in reviews if isinstance(r.get("overall"), int)]
        direction = 0.0
        if ratings:
            low = sum(1 for x in ratings if x <= 2) / len(ratings)
            high = sum(1 for x in ratings if x >= 4) / len(ratings)
            direction = max(low, high)
        pairs = [similarity(a["text"], b["text"]) for a, b in combinations(reviews[:30], 2)]
        text_similarity = (
            mean(sorted(pairs, reverse=True)[: max(1, len(pairs) // 4)]) if pairs else 0.0
        )
        networks = Counter(r["net_hash"] for r in reviews if r.get("net_hash"))
        network_share = (networks.most_common(1)[0][1] / len(reviews)) if networks else 0.0
        hits = [
            direction >= DIRECTION_SHARE,
            text_similarity >= SIMILARITY,
            network_share >= NETWORK_SHARE,
        ]
        if sum(hits) >= 2:
            waves.append(
                Wave(
                    company_id,
                    [r["id"] for r in reviews],
                    {
                        "volume": len(reviews),
                        "same_direction_share": round(direction, 2),
                        "text_similarity": round(text_similarity, 2),
                        "network_share": round(network_share, 2),
                        "signals_hit": sum(hits),
                    },
                )
            )
    return waves
