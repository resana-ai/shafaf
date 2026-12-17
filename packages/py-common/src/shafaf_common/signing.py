"""Short-lived signed tokens (HMAC-SHA256): captcha passes, takedown requester links, signed
challenges. Not a session: nothing is stored server side, and a token is only valid for the purpose
it was signed for."""

import base64
import hashlib
import hmac
import json
import time
from typing import Any

from shafaf_common.crypto import derive_key


class InvalidTokenError(ValueError):
    pass


def _b64(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).decode().rstrip("=")


def sign(
    secret: bytes, purpose: str, data: dict[str, Any], ttl_seconds: int, *, now: float | None = None
) -> str:
    body = {**data, "exp": int((now or time.time()) + ttl_seconds), "p": purpose}
    payload = _b64(json.dumps(body, separators=(",", ":"), ensure_ascii=False).encode())
    mac = hmac.new(derive_key(secret, "sign", purpose), payload.encode(), hashlib.sha256).digest()
    return f"{payload}.{_b64(mac)}"


def unsign(secret: bytes, purpose: str, token: str, *, now: float | None = None) -> dict[str, Any]:
    try:
        payload, mac = token.split(".", 1)
        expected = hmac.new(
            derive_key(secret, "sign", purpose), payload.encode(), hashlib.sha256
        ).digest()
        if not hmac.compare_digest(_b64(expected), mac):
            raise InvalidTokenError("bad signature")
        body: dict[str, Any] = json.loads(
            base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        )
    except (ValueError, KeyError, json.JSONDecodeError) as exc:
        raise InvalidTokenError("malformed token") from exc
    if body.get("p") != purpose or body.get("exp", 0) < (now or time.time()):
        raise InvalidTokenError("expired or for another purpose")
    return body
