"""Writes ``deploy/resana/product.yaml``, the manifest Resana Core v2 reads to learn about Shafaf.

The scopes, tool classes, plans, limits and notification kinds are defined once in the code (``shafaf_api``);
this script renders them, so the file cannot drift from what the API enforces. ``tests/unit/test_manifest.py``
runs it in memory and compares. Usage: ``uv run python scripts/export_manifest.py [--check]``.
"""

import sys
from pathlib import Path

import yaml

from shafaf_api.core_registration import EVENTS, LIMITS, PLANS, ROLES, SCOPES_META
from shafaf_api.mcp.actions import OURS
from shafaf_api.mcp.tools import AGENT_SCOPES, CATALOG
from shafaf_api.services.notify import CATALOG as NOTICES

TARGET = Path(__file__).resolve().parent.parent / "deploy" / "resana" / "product.yaml"
WEB = "${SHAFAF_WEB_URL:-http://localhost:3600}"
API = "${SHAFAF_API_URL:-http://localhost:9600}"

# what the API's service token calls in Platform API v2 (each scope is checked against Core's route table by the unit test)
API_CORE_SCOPES = [
    "core.authz:read",
    "core.orgs:read",
    "core.people:read",
    "core.otp:write",
    "core.dsr:write",
    "core.billing:write",
    "core.notifications:write",
    "core.messages:write",
    "core.files:write",
    "core.documents:use",
    "core.ai:use",
    "core.ai:write",
    "core.approvals:write",
    "core.audit:write",
    "core.reference:read",
]
WEB_CORE_SCOPES = [
    "core.me:read",
    "core.ai:use",
    "core.agents:write",
    "core.approvals:write",
]  # the assistant acts as the person
PUBLISHES = ["shafaf.salary.submitted", *EVENTS]
CONSUMES = [
    "core.dsr.requested",
    "core.user.deleted",
    "core.consent.revoked",
    "core.member.removed",
    "core.org.closed",
    "core.product.installed",
    "core.product.uninstalled",
    "core.entitlement.changed",
    "core.invoice.paid",
    "core.document.rendered",
    "core.approval.decided",
    "core.job.published",
    "core.job.closed",
    "kadr.job.published",
    "kadr.job.closed",
    "niroo.job.published",
]


def build() -> dict[str, object]:
    agent = AGENT_SCOPES
    scopes = []
    for name, (en, fa, staff) in SCOPES_META.items():
        entry: dict[str, object] = {"name": name, "description": {"en": en, "fa": fa}}
        if name in agent:
            entry["agent"] = True
        if name in OURS:
            entry["outside"] = False
        if staff:
            entry["staff_only"] = True
        scopes.append(entry)
    notifications = {
        kind.removeprefix("shafaf."): {
            "title": {"fa": fa[0], "en": en[0]},
            "link": f"{WEB}/me/contributions",
        }
        for kind, (fa, en) in ((k, (v[0], (v[0][1], v[1][1]))) for k, v in NOTICES.items())
    }
    return {
        "id": "shafaf",
        "name": {"en": "Shafaf", "fa": "شفاف"},
        "summary": {
            "en": "Salaries, anonymous company reviews and interview experiences, with inflation and give-to-get.",
            "fa": "حقوق بازار کار، نظر ناشناس کارمندان درباره‌ی شرکت‌ها و تجربه‌ی مصاحبه، با تورم و قاعده‌ی «بده تا ببینی».",
        },
        "public_url": WEB,
        "api_url": API,
        "mcp": {"url": f"{API}/mcp/", "audience": "shafaf"},
        "oidc_clients": [
            {
                "client_id": "shafaf-web",
                "name": "Shafaf web",
                "type": "public",
                "first_party": True,
                "redirect_uris": [
                    f"{WEB}/api/auth/callback",
                    "http://localhost:3600/api/auth/callback",
                ],
                "post_logout_redirect_uris": [WEB],
                "scopes": [
                    "openid",
                    "profile",
                    "email",
                    "offline_access",
                    "shafaf.*",
                    *WEB_CORE_SCOPES,
                ],
            },
            {
                "client_id": "shafaf",
                "name": "Shafaf API",
                "grant_types": ["client_credentials"],
                "scopes": ["platform", "shafaf.*", *API_CORE_SCOPES],
            },
        ],
        "roles": ["owner", "editor", *ROLES],
        "scopes": scopes,
        "events": {
            "publishes": PUBLISHES,
            "consumes": CONSUMES,
            "public_data": [
                "shafaf.review.published",
                "shafaf.review.removed",
                "shafaf.benchmark.updated",
            ],
        },
        "webhook_events": EVENTS,
        "tools": {name: authority.value for name, (authority, _) in CATALOG.items()},
        "agents": [],
        "unlimited_limit": -1,
        "limits": {k: {"en": v["en"], "fa": v["fa"], "kind": v["kind"]} for k, v in LIMITS.items()},
        "plans": [
            {
                "id": p["id"],
                "name_en": p["name_en"],
                "name_fa": p["name_fa"],
                "price_month_irr": p["price_month_irr"],
                **({"price_year_irr": p["price_year_irr"]} if "price_year_irr" in p else {}),
                **({"default": True} if p.get("default") else {}),
                "limits": p["limits"],
            }
            for p in PLANS
        ],
        "notifications": notifications,
    }


def render() -> str:
    header = (
        "# Shafaf in the Resana registry. The product's own repository is authoritative for this file; Resana Core v2 loads it\n"
        "# from CORE_PRODUCT_MANIFESTS (scripts/sync_manifests.py in the Core checkout copies it byte for byte).\n"
        "# Generated by scripts/export_manifest.py from the code (scopes, tool classes, plans); do not edit by hand.\n"
    )
    return header + str(yaml.safe_dump(build(), allow_unicode=True, sort_keys=False, width=120))


def main() -> int:
    text = render()
    if "--check" in sys.argv:
        return 0 if TARGET.exists() and TARGET.read_text(encoding="utf-8") == text else 1
    TARGET.parent.mkdir(parents=True, exist_ok=True)
    TARGET.write_text(text, encoding="utf-8")
    return 0


if __name__ == "__main__":
    sys.exit(main())
