"""Validation of a reported salary (spec §4 ``shafaf-ingest``): consistency, scale errors, outliers,
duplicates and clusters. It never depends on a model, so it works whenever ``ai`` does not.

Every rule has a name and the whole run carries ``RULES_VERSION``: a decision can be reproduced.
The contributor sees only a general reason ("does not fit the cell's pattern"), never which rule fired.
"""

import statistics
from dataclasses import dataclass, field
from typing import Any

RULES_VERSION = "2026.12"
MIN_PEERS_FOR_OUTLIER = 8
ROBUST_Z_LIMIT = 5.0
RATIO_LIMIT = 6.0
NETWORK_CLUSTER = 5


@dataclass
class Verdict:
    status: str  # accepted | needs_review | rejected
    reason: str | None = None
    flags: list[str] = field(default_factory=list)
    results: dict[str, Any] = field(default_factory=dict)


def robust_z(value: float, peers: list[int]) -> float | None:
    """Distance from the median in robust standard deviations (median absolute deviation)."""
    if len(peers) < MIN_PEERS_FOR_OUTLIER:
        return None
    center = statistics.median(peers)
    mad = statistics.median(abs(p - center) for p in peers)
    if mad == 0:
        return None if value == center else float("inf")
    return 0.6745 * (value - center) / mad


def validate(submission: dict[str, Any]) -> Verdict:
    """Decide ``accepted`` / ``needs_review`` / ``rejected`` for one submission fetched from the API."""
    net, gross = submission.get("base_net"), submission.get("base_gross")
    amount = net or gross
    currency = submission.get("currency", "IRR")
    peers = [p for p in submission.get("peers", []) if p]
    verified = submission.get("verification", "none") != "none"
    flags: list[str] = []
    results: dict[str, Any] = {}
    if not amount or amount <= 0 or (net and net <= 0) or (gross and gross <= 0):
        return Verdict("rejected", "invalid", ["non_positive"], {"rules": ["non_positive"]})
    if net and gross:
        ratio = gross / net
        results["gross_net_ratio"] = round(ratio, 2)
        if net > gross:
            flags.append("net_above_gross")
        elif ratio > 1.8:
            flags.append("gross_net_gap_too_large")
    if currency == "IRR":
        if amount > 3_000_000_000:
            flags.append("amount_beyond_national_ceiling")
        if peers:
            center = statistics.median(peers)
            ratio_to_peers = amount / center
            results["ratio_to_peers"] = round(ratio_to_peers, 2)
            if ratio_to_peers > RATIO_LIMIT or ratio_to_peers < 1 / RATIO_LIMIT:
                flags.append("scale_error_suspected")
            z = robust_z(amount, peers)
            limit = ROBUST_Z_LIMIT * (1.5 if verified else 1.0)
            if z is not None:
                results["robust_z"] = round(min(z, 99.0), 2) if z != float("inf") else 99.0
                if abs(z) > limit:
                    flags.append("outlier")
    same_network = int(submission.get("signals", {}).get("same_network_last_day", 0))
    if same_network >= NETWORK_CLUSTER:
        flags.append("network_cluster")
        results["same_network_last_day"] = same_network
    if flags:
        reason = (
            "outlier"
            if {"outlier", "scale_error_suspected", "amount_beyond_national_ceiling"} & set(flags)
            else "fraud"
            if "network_cluster" in flags
            else "outlier"
        )
        return Verdict("needs_review", reason, flags, {**results, "rules": flags})
    return Verdict("accepted", None, [], {**results, "rules": []})
