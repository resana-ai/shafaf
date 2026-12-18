"""One moderation job: rules, then a model when one answers, then three outcomes.

``auto_publish`` only when a model agreed and every rule was clean; ``auto_reject`` only for certain
spam and exact duplicates; everything else, and everything when no model answers, goes to a person.
"""

import hashlib
from typing import Any

import structlog

from shafaf_common import pii
from shafaf_common.persian import search_key
from shafaf_common.platform import CoreClient, CoreError, CoreUnavailable
from shafaf_ingest.moderation.rules import RuleResult, evaluate, similarity

log = structlog.get_logger()
RISK = {"low": 1, "medium": 2, "high": 3}


def text_hash(texts: dict[str, str]) -> str:
    return hashlib.sha256(search_key(" ".join(v for v in texts.values() if v)).encode()).hexdigest()


async def ask_model(
    core: CoreClient | None, job: dict[str, Any], rules: RuleResult, enabled: bool
) -> dict[str, Any] | None:
    """The model's reading of the text with personal data masked (``None``: no model answered)."""
    if core is None or not enabled:
        return None
    joined = "\n".join(f"[{k}] {pii.mask(v, pii.detect(v))}" for k, v in job["texts"].items() if v)
    response = job["target_type"] == "response"
    prompt = "prompts/shafaf/moderate-response" if response else "prompts/shafaf/moderate-review"
    payload = (
        {
            "review": pii.mask(
                job.get("context_text", ""), pii.detect(job.get("context_text", ""))
            ),
            "text": joined,
        }
        if response
        else {"text": joined, "company_size": job.get("company_size")}
    )
    try:
        answer = await core.ai_chat(prompt, payload, locale="fa")
    except CoreUnavailable, CoreError:
        return None
    output = answer["output"]
    return output if isinstance(output, dict) and output.get("risk_level") in RISK else None


async def moderate(
    job: dict[str, Any], *, core: CoreClient | None, ai_enabled: bool, seen: dict[str, str]
) -> dict[str, Any]:
    """The verdict posted to ``/internal/v1/moderation-jobs/{id}/result``.

    ``seen`` maps the hash of earlier texts of the same company to their target id (exact duplicates)."""
    texts: dict[str, str] = job.get("texts", {})
    kind = "response" if job["target_type"] == "response" else "review"
    rules = evaluate(texts, company_size=job.get("company_size"), kind=kind)
    digest = text_hash(texts)
    duplicate = (
        digest in seen and seen[digest] != job["target_id"] and len(" ".join(texts.values())) >= 30
    )
    similar: list[str] = []
    if duplicate:
        rules.categories.add("duplicate")
        similar.append(seen[digest])
    model = await ask_model(core, job, rules, ai_enabled)
    categories = set(rules.categories)
    risk = rules.risk
    if model is not None:
        categories |= set(model.get("categories", []))
        risk = max([risk, model["risk_level"]], key=lambda r: RISK[r])
    spans = list(rules.spans)
    if model is not None:
        spans += [{"section": "text", **s} for s in model.get("spans", []) if isinstance(s, dict)]
    only_links = all(s.get("kind") == "url" for s in rules.spans)
    if duplicate or (rules.certain_spam and categories <= {"spam", "duplicate"} and only_links):
        decision = "auto_reject"
    elif (
        model is not None
        and model.get("suggested_action") == "publish"
        and risk == "low"
        and not categories
        and not spans
    ):
        decision = "auto_publish"
    else:
        decision = "human"
    return {
        "decision": decision,
        "risk_level": risk,
        "categories": sorted(categories),
        "spans": spans,
        "reasons": rules.reasons,
        "ai_used": model is not None,
        "similar": similar,
        "policy_version": "2026-12",
        "text_hash": digest,
    }


def near_duplicates(
    texts: dict[str, str], others: dict[str, str], threshold: float = 0.8
) -> list[str]:
    """Ids of earlier texts that are nearly the same (a copied review), for the human to see."""
    joined = " ".join(texts.values())
    return [target for target, other in others.items() if similarity(joined, other) >= threshold]
