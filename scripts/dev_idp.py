"""A tiny stand-in for "Sign in with Resana" for local development and the Playwright suites.

It speaks just enough OpenID Connect for the web app's BFF and the API's token check:
discovery, JWKS, an authorize endpoint that signs a chosen demo person in without a password, and the
code-for-token exchange (PKCE). It is **not** a security component: it exists so the product can be
developed, tested and demonstrated without Core, and it refuses to bind to anything but loopback.

    uv run python scripts/dev_idp.py --port 9610

Demo people (id, name, organisations): see ``PERSONAS``. ``GET /token?persona=sara`` mints a bearer
token directly, which the e2e tests use to skip the browser dance.
"""

import argparse
import base64
import hashlib
import json
import secrets
import sys
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import jwt
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import rsa
from jwt.algorithms import RSAAlgorithm

SCOPES = (
    "openid profile shafaf.salaries:read shafaf.contributions:read shafaf.contributions:write shafaf.companies:read "
    "shafaf.reviews:write shafaf.employer:read shafaf.employer:write shafaf.benchmarks:read shafaf.benchmarks:write"
)
OPS_SCOPES = " shafaf.moderation:write shafaf.reference:write"

PERSONAS: dict[str, dict[str, object]] = {
    "sara": {"sub": "usr_sara", "name": "سارا (توسعه‌دهنده‌ی فرانت‌اند)", "orgs": []},
    "omid": {"sub": "usr_omid", "name": "امید (حسابدار)", "orgs": []},
    "negar": {"sub": "usr_negar", "name": "نگار (برند کارفرمایی دیجی‌نو)", "orgs": ["org_diginow"]},
    "karimi": {"sub": "usr_karimi", "name": "آقای کریمی (منابع انسانی)", "orgs": ["org_pakhsh"]},
    "mod1": {"sub": "usr_mod1", "name": "ناظر اول", "orgs": ["org_resana_staff"], "ops": True},
    "mod2": {"sub": "usr_mod2", "name": "ناظر دوم", "orgs": ["org_resana_staff"], "ops": True},
}

_key = rsa.generate_private_key(public_exponent=65537, key_size=2048)
_KID = "dev-" + secrets.token_hex(4)
_codes: dict[str, dict[str, object]] = {}


def _custom(query: dict[str, str]) -> dict[str, object] | None:
    """``sub=usr_x&name=…&orgs=a,b&ops=1``: a person made up on the spot, so tests never share state through a persona."""
    if not query.get("sub", "").startswith("usr_"):
        return None
    return {
        "sub": query["sub"],
        "name": query.get("name", query["sub"]),
        "orgs": [o for o in query.get("orgs", "").split(",") if o],
        "ops": query.get("ops") == "1",
    }


def jwks() -> dict[str, object]:
    jwk = json.loads(RSAAlgorithm.to_jwk(_key.public_key()))
    jwk.update({"kid": _KID, "use": "sig", "alg": "RS256"})
    return {"keys": [jwk]}


def mint(
    persona: str,
    issuer: str,
    audience: str,
    ttl: int = 3600,
    custom: dict[str, object] | None = None,
) -> str:
    who = custom or PERSONAS[persona]
    now = int(time.time())
    scope = SCOPES + (OPS_SCOPES if who.get("ops") else "")
    claims = {
        "iss": issuer,
        "aud": audience,
        "sub": who["sub"],
        "name": who["name"],
        "orgs": who["orgs"],
        "scope": scope,
        "iat": now,
        "exp": now + ttl,
        "azp": "shafaf-web",
    }
    pem = _key.private_bytes(
        serialization.Encoding.PEM, serialization.PrivateFormat.PKCS8, serialization.NoEncryption()
    )
    return jwt.encode(claims, pem, algorithm="RS256", headers={"kid": _KID})


class Handler(BaseHTTPRequestHandler):
    issuer = ""
    audience = "shafaf"

    def log_message(self, *args: object) -> None:  # quiet
        return

    def _send(
        self,
        status: int,
        body: object,
        kind: str = "application/json",
        headers: dict[str, str] | None = None,
    ) -> None:
        raw = (
            body
            if isinstance(body, bytes)
            else (body.encode() if isinstance(body, str) else json.dumps(body).encode())
        )
        self.send_response(status)
        self.send_header("Content-Type", kind)
        self.send_header("Content-Length", str(len(raw)))
        for key, value in (headers or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(raw)

    def do_GET(self) -> None:
        url = urlparse(self.path)
        query = {k: v[0] for k, v in parse_qs(url.query).items()}
        if url.path == "/.well-known/openid-configuration":
            self._send(
                200,
                {
                    "issuer": self.issuer,
                    "authorization_endpoint": f"{self.issuer}/authorize",
                    "token_endpoint": f"{self.issuer}/oauth/token",
                    "jwks_uri": f"{self.issuer}/.well-known/jwks.json",
                    "end_session_endpoint": f"{self.issuer}/logout",
                },
            )
        elif url.path == "/.well-known/jwks.json":
            self._send(200, jwks())
        elif url.path == "/token":  # test helper: a bearer token for a persona
            persona = query.get("persona", "sara")
            custom = _custom(query)
            if persona not in PERSONAS and custom is None:
                return self._send(404, {"error": "unknown persona"})
            self._send(
                200,
                {
                    "access_token": mint(
                        persona, self.issuer, self.audience, int(query.get("ttl", "3600")), custom
                    )
                },
            )
        elif url.path == "/authorize":
            persona = query.get("persona", "")
            custom = _custom(query)
            if persona in PERSONAS or custom is not None:
                code = secrets.token_urlsafe(16)
                _codes[code] = {
                    "persona": persona or "custom",
                    "challenge": query.get("code_challenge", ""),
                    "redirect_uri": query.get("redirect_uri", ""),
                    "custom": custom,
                }
                target = (
                    query["redirect_uri"]
                    + "?"
                    + urlencode({"code": code, "state": query.get("state", "")})
                )
                return self._send(302, b"", headers={"Location": target})
            links = "".join(
                f'<li><a href="/authorize?{urlencode({**query, "persona": key})}">{who["name"]}</a> <code>{key}</code></li>'
                for key, who in PERSONAS.items()
            )
            page = f'<!doctype html><meta charset="utf-8"><title>Sign in (dev)</title><h1>Sign in with Resana (development stand-in)</h1><ul id="personas">{links}</ul>'
            self._send(200, page, "text/html; charset=utf-8")
        elif url.path == "/logout":
            self._send(302, b"", headers={"Location": query.get("post_logout_redirect_uri", "/")})
        else:
            self._send(404, {"error": "not found"})

    def do_POST(self) -> None:
        if urlparse(self.path).path != "/oauth/token":
            return self._send(404, {"error": "not found"})
        form = {
            k: v[0]
            for k, v in parse_qs(
                self.rfile.read(int(self.headers.get("Content-Length", "0"))).decode()
            ).items()
        }
        record = _codes.pop(form.get("code", ""), None)
        if record is None:
            return self._send(400, {"error": "invalid_grant"})
        digest = (
            base64.urlsafe_b64encode(
                hashlib.sha256(form.get("code_verifier", "").encode()).digest()
            )
            .rstrip(b"=")
            .decode()
        )
        if record["challenge"] and digest != record["challenge"]:
            return self._send(400, {"error": "invalid_grant", "error_description": "PKCE mismatch"})
        self._send(
            200,
            {
                "access_token": mint(
                    str(record["persona"]),
                    self.issuer,
                    self.audience,
                    custom=record.get("custom"),  # type: ignore[arg-type]
                ),
                "token_type": "Bearer",
                "expires_in": 3600,
            },
        )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--port", type=int, default=9610)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--issuer", default=None, help="defaults to http://localhost:<port>")
    parser.add_argument("--audience", default="shafaf")
    args = parser.parse_args()
    if args.host not in {"127.0.0.1", "localhost", "::1"}:
        sys.exit("the development IdP binds to loopback only")
    Handler.issuer = (args.issuer or f"http://localhost:{args.port}").rstrip("/")
    Handler.audience = args.audience
    print(f"dev IdP on {Handler.issuer} (audience {args.audience})", flush=True)
    ThreadingHTTPServer((args.host, args.port), Handler).serve_forever()


if __name__ == "__main__":
    main()
