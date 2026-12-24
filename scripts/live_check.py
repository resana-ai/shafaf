"""A live check of Shafaf on the shared Resana stack (Core v2): sign the demo person in through Core's real
pages, use the product API with her token, call Shafaf's tools through Core's MCP gateway (a read tool, a
calculation and the outward ``submit_salary`` through the approval path) and print what was seen.

    uv run python scripts/live_check.py            # needs Core on core.localhost:8080, Shafaf API on :9600

Nothing here is secret: the demo person is the one documented for the local stack.
"""

import base64
import hashlib
import json
import os
import re
import secrets
import sys
import time
from typing import Any
from urllib.parse import parse_qs, urlparse

import httpx

CORE = os.environ.get("CORE_URL", "http://core.localhost:8080")
API = os.environ.get("SHAFAF_API", "http://localhost:9600")
EMAIL = os.environ.get("RESANA_DEMO_EMAIL", "negar@diginow.example")
PASSWORD = os.environ.get("RESANA_DEMO_PASSWORD", "Resana-Demo-2026!")
CLIENT, REDIRECT = "shafaf-web", "http://localhost:3600/api/auth/callback"
SCOPE = (
    "openid profile email shafaf.salaries:read shafaf.contributions:read shafaf.contributions:write shafaf.companies:read "
    "shafaf.reviews:write shafaf.employer:read shafaf.employer:write shafaf.benchmarks:read shafaf.benchmarks:write"
)
OK = True


def say(label: str, value: Any) -> None:
    print(f"{label}: {value}")


def check(label: str, condition: bool, detail: Any = "") -> None:
    global OK
    OK &= bool(condition)
    print(f"[{'ok' if condition else 'FAIL'}] {label} {detail if not condition else ''}")


def csrf(html: str) -> str:
    match = re.search(r'name="csrf" value="([^"]+)"', html)
    if not match:
        raise SystemExit("no csrf field on Core's page")
    return match.group(1)


def sign_in() -> httpx.Client:
    web = httpx.Client(base_url=CORE, follow_redirects=False, trust_env=False, timeout=30)
    page = web.get("/signin")
    done = web.post("/signin", data={"email": EMAIL, "password": PASSWORD, "csrf": csrf(page.text)})
    if done.status_code not in (302, 303):
        raise SystemExit(f"sign-in failed: {done.status_code}")
    return web


def token(
    web: httpx.Client,
    *,
    resource: str | None = None,
    client: str = CLIENT,
    redirect: str = REDIRECT,
    scope: str = SCOPE,
) -> str:
    verifier = secrets.token_urlsafe(48)
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).decode().rstrip("=")
    )
    params = {
        "response_type": "code",
        "client_id": client,
        "redirect_uri": redirect,
        "scope": scope,
        "state": "s",
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if resource:
        params["resource"] = resource
    auth = web.get("/oauth/authorize", params=params)
    if (
        auth.status_code == 200
    ):  # a consent page (third-party clients); the web client is first-party
        form = auth.text
        query = re.search(r'name="query" value="([^"]+)"', form)
        if not query:
            raise SystemExit("no query field on Core's consent page")
        import html as h

        auth = web.post(
            "/oauth/consent",
            data={"csrf": csrf(form), "query": h.unescape(query.group(1)), "decision": "allow"},
        )
    if auth.status_code not in (302, 303):
        raise SystemExit(f"no code from Core: {auth.status_code}")
    code = parse_qs(urlparse(auth.headers["location"]).query)["code"][0]
    body = {
        "grant_type": "authorization_code",
        "code": code,
        "redirect_uri": redirect,
        "code_verifier": verifier,
        "client_id": client,
    }
    if resource:
        body["resource"] = resource
    tok = web.post("/oauth/token", data=body)
    if tok.status_code != 200:
        raise SystemExit(f"no token from Core: {tok.status_code}")
    return str(tok.json()["access_token"])


def claims(jwt: str) -> dict[str, Any]:
    return json.loads(base64.urlsafe_b64decode(jwt.split(".")[1] + "=="))  # type: ignore[no-any-return]


def mcp(
    client: httpx.Client,
    headers: dict[str, str],
    method: str,
    params: dict[str, Any] | None = None,
    *,
    rid: int = 1,
) -> dict[str, Any]:
    response = client.post(
        f"{CORE}/mcp",
        json={"jsonrpc": "2.0", "id": rid, "method": method, "params": params or {}},
        headers={**headers, "Accept": "application/json, text/event-stream"},
    )
    text = response.text
    if text.startswith("event:") or "\ndata:" in text:  # an SSE frame
        text = next(line[5:].strip() for line in text.splitlines() if line.startswith("data:"))
    return json.loads(text)  # type: ignore[no-any-return]


def main() -> int:
    web = sign_in()
    user = token(web)
    c = claims(user)
    say("user token", {k: c.get(k) for k in ("sub", "aud", "orgs", "org_id", "scope")})
    org = (c.get("orgs") or [None])[0]
    org = org.get("id") if isinstance(org, dict) else org
    api = httpx.Client(
        base_url=API,
        trust_env=False,
        timeout=30,
        headers={"Authorization": f"Bearer {user}", **({"X-Resana-Org": org} if org else {})},
    )

    access = api.get("/v1/me/access")
    check("the product API accepts Core's user token", access.status_code == 200, access.text[:200])
    say("access", access.json() if access.status_code == 200 else access.text[:200])
    check(
        "public statistics answer",
        httpx.get(f"{API}/v1/methodology", trust_env=False).status_code == 200,
    )
    mine = api.get("/v1/employer/companies")
    check(
        "the active organisation is a member (authz/check against Core v2)",
        mine.status_code == 200,
        mine.text[:300],
    )

    # --- through Core's MCP gateway -----------------------------------------------------------------
    resource = f"{CORE}/mcp"
    mcp_token = token(web, resource=resource)
    headers = {"Authorization": f"Bearer {mcp_token}", **({"X-Resana-Org": org} if org else {})}
    with httpx.Client(trust_env=False, timeout=60) as client:
        listed = mcp(client, headers, "tools/list")
        names = sorted(t["name"] for t in listed.get("result", {}).get("tools", []))
        say("tools", [n for n in names if n.startswith("shafaf.")])
        check(
            "Core lists Shafaf's four tools",
            {
                "shafaf.get_salary_benchmark",
                "shafaf.get_company_insights",
                "shafaf.submit_salary",
                "shafaf.calculate_net_salary",
            }
            <= set(names),
            names,
        )

        calc = mcp(
            client,
            headers,
            "tools/call",
            {
                "name": "shafaf.calculate_net_salary",
                "arguments": {"amount_toman": 30_000_000, "direction": "gross_to_net"},
            },
            rid=2,
        )
        result = calc.get("result", {})
        say(
            "calculate_net_salary", (result.get("structuredContent") or result.get("content"))
        ) if not result.get("isError") else say("calculate_net_salary error", calc)
        check(
            "calculate_net_salary (read) through the gateway",
            not result.get("isError") and "net" in json.dumps(result.get("structuredContent", {})),
            calc,
        )

        bench = mcp(
            client,
            headers,
            "tools/call",
            {
                "name": "shafaf.get_salary_benchmark",
                "arguments": {"role": "frontend-developer", "location": "city:tehran"},
            },
            rid=3,
        )
        result = bench.get("result", {})
        check("get_salary_benchmark (read) through the gateway", not result.get("isError"), bench)
        say(
            "benchmark",
            json.dumps(result.get("structuredContent", result), ensure_ascii=False)[:300],
        )

        role = httpx.get(f"{API}/v1/roles/frontend-developer", trust_env=False).json()["id"]
        arguments = {
            "role_id": role,
            "location": "city:tehran",
            "experience_band": "3-5",
            "pay_period": "monthly",
            "employment_type": "full_time",
            "net_toman": 45_000_000,
            "external_ref": f"live-{int(time.time())}",
        }
        submit = mcp(
            client,
            headers,
            "tools/call",
            {"name": "shafaf.submit_salary", "arguments": arguments},
            rid=4,
        )
        result = submit.get("result", {})
        out = result.get("structuredContent") or {}
        say("submit_salary", json.dumps(out or submit, ensure_ascii=False)[:400])
        pending = out.get("status") == "pending_approval"
        check("submit_salary (outward) waits for a person: pending_approval", pending, submit)
        if pending:
            approval = out.get("approval_id")
            # the person decides in Core (its Copilot client holds core.approvals:write); the card shows what will be submitted
            decider = token(
                web,
                client="resana-copilot",
                redirect=f"{CORE}/copilot/callback",
                scope="openid profile email core.approvals:write core.approvals:read",
            )
            auth = {"Authorization": f"Bearer {decider}", **({"X-Resana-Org": org} if org else {})}
            card = web.get(f"{CORE}/platform/v1/approvals/{approval}", headers=auth)
            say(
                "approval card",
                json.dumps(card.json(), ensure_ascii=False)[:500]
                if card.status_code == 200
                else card.text[:200],
            )
            decided = web.post(
                f"{CORE}/platform/v1/approvals/{approval}/decision",
                json={"decision": "approved"},
                headers=auth,
            )
            say("approval decision", decided.status_code)
            check(
                "the person approved in Core", decided.status_code in (200, 201), decided.text[:300]
            )
            # the agent retries the same call; Core's gateway finds the approval and now lets it through to the product
            again = mcp(
                client,
                headers,
                "tools/call",
                {"name": "shafaf.submit_salary", "arguments": arguments},
                rid=5,
            )
            out2 = again.get("result", {}).get("structuredContent") or {}
            say("submit_salary after approval", json.dumps(out2 or again, ensure_ascii=False)[:300])
            check(
                "after the approval the tool ran and stored the salary",
                bool(out2.get("submission_id")),
                again,
            )
            mine = api.get("/v1/me/contributions")
            check(
                "the salary is listed under the person's own contributions",
                mine.status_code == 200
                and any(
                    s["id"] == out2.get("submission_id") for s in mine.json().get("salaries", [])
                ),
                mine.text[:200],
            )
    print("RESULT", "ok" if OK else "FAILED")
    return 0 if OK else 1


if __name__ == "__main__":
    sys.exit(main())
