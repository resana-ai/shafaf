"""The Core Platform API (``/platform/v1``) as this product uses it: one small async client for the
API, the ingest worker and the analytics worker.

Only what the running Core offers is called here; anything the spec needs that Core does not have
yet (a companies module, a skills normaliser, checkout sessions) sits behind a setting that is off
and is listed in ``docs/integration-requests.md``. Calls fail soft where the spec says a product
must keep working without the module (``ai`` unavailable, Core down): see :class:`CoreUnavailable`.
"""

import asyncio
import json
import re
import time
import uuid
from collections.abc import Sequence
from typing import Any, Protocol
from urllib.parse import quote

import httpx
import structlog

log = structlog.get_logger()


def _prompt_path(prompt_id: str) -> str:
    """A registered prompt has a fixed product namespace and one variable name."""
    prefix = "prompts/shafaf/"
    return prefix + _seg(prompt_id.removeprefix(prefix), "prompt_id")


def valid_identifier(value: object) -> bool:
    """Only accept a single Core identifier. Use this before any dependent side effect."""
    return (
        isinstance(value, str)
        and value not in {".", ".."}
        and re.fullmatch(r"[a-zA-Z0-9_.:-]+", value) is not None
    )


def _seg(value: str, field: str) -> str:
    """Validate one identifier before constructing a Core request or obtaining a token."""
    if not valid_identifier(value):
        raise CoreError(422, {"title": "Invalid identifier", "field": field})
    return quote(value, safe="")


class CoreUnavailable(Exception):  # noqa: N818 - reads as the condition, like Problem
    """Core (or the module behind a call) did not answer: callers use their fallback."""


class CoreError(Exception):
    """Core answered with a 4xx: the request is wrong or not allowed; ``body`` is its problem."""

    def __init__(self, status: int, body: Any) -> None:
        super().__init__(f"core returned {status}")
        self.status = status
        self.body = body


class TokenProvider(Protocol):
    async def token(self) -> str: ...


class ServiceTokenProvider:
    """Client-credentials token of this product's own client in Core (scope ``platform``)."""

    def __init__(
        self, token_url: str, client_id: str, client_secret: str, scope: str = "platform"
    ) -> None:
        self._url, self._client_id, self._secret, self._scope = (
            token_url,
            client_id,
            client_secret,
            scope,
        )
        self._cached: tuple[float, str] | None = None
        self._lock = asyncio.Lock()

    async def token(self) -> str:
        async with self._lock:
            if self._cached and self._cached[0] - 60 > time.time():
                return self._cached[1]
            try:
                async with httpx.AsyncClient(timeout=5) as client:
                    response = await client.post(
                        self._url,
                        data={"grant_type": "client_credentials", "scope": self._scope},
                        auth=(self._client_id, self._secret),
                    )
                    response.raise_for_status()
                    body = response.json()
            except httpx.HTTPError as exc:
                raise CoreUnavailable("token endpoint") from exc
            self._cached = (
                time.time() + float(body.get("expires_in", 300)),
                str(body["access_token"]),
            )
            return self._cached[1]


class StaticTokenProvider:
    def __init__(self, token: str) -> None:
        self._value = token

    async def token(self) -> str:
        return self._value


class CoreClient:
    def __init__(
        self,
        base_url: str,
        tokens: TokenProvider,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout: float = 6.0,
        ai_timeout: float = 25.0,
        ai_parallel: int = 4,
    ) -> None:
        self._base = base_url.rstrip("/")
        self._tokens = tokens
        self._http = httpx.AsyncClient(base_url=self._base, transport=transport, timeout=timeout)
        self._ai_timeout = ai_timeout
        self._ai_slots = asyncio.Semaphore(ai_parallel)

    async def aclose(self) -> None:
        await self._http.aclose()

    def _ai_slot(self) -> asyncio.Semaphore:
        """A caller holds a database connection while a model or a parser works: a few may, the
        rest use their fallback at once instead of taking every connection from the other readers."""
        if self._ai_slots.locked():
            raise CoreUnavailable("busy")
        return self._ai_slots

    async def request(
        self,
        method: str,
        path: str,
        *,
        json: Any = None,
        params: dict[str, Any] | None = None,
        files: Any = None,
        data: Any = None,
        org_id: str | None = None,
        idempotency_key: str | None = None,
        timeout: float | None = None,  # noqa: ASYNC109 - passed on to the HTTP client
        token: str | None = None,
        retries: int | None = None,
    ) -> Any:
        headers = {"Authorization": f"Bearer {token or await self._tokens.token()}"}
        if org_id:
            headers["X-Resana-Org"] = org_id
        if idempotency_key:
            headers["Idempotency-Key"] = idempotency_key
        attempts = retries if retries is not None else (2 if method == "GET" else 1)
        failure: Exception | None = None
        for _ in range(attempts):
            try:
                response = await self._http.request(
                    method,
                    path,
                    json=json,
                    params={k: v for k, v in (params or {}).items() if v is not None},
                    files=files,
                    data=data,
                    headers=headers,
                    timeout=timeout or httpx.USE_CLIENT_DEFAULT,
                )
            except httpx.HTTPError as exc:
                failure = exc
                continue
            if response.status_code >= 500:
                failure = CoreUnavailable(f"{method} {path} -> {response.status_code}")
                continue
            if response.status_code >= 400:
                kind = response.headers.get("content-type", "")
                raise CoreError(
                    response.status_code, response.json() if "json" in kind else response.text
                )
            if response.status_code == 204 or not response.content:
                return {}
            return response.json()
        raise CoreUnavailable(path) from failure

    # --- identity, organisations and authorisation -------------------------------------------------
    async def authz_check(
        self, *, subject: str, relation: str, object: str, org_id: str | None = None
    ) -> bool:
        # Core v2 answers every product's shape; this is Fori's, Moaref's and Pazira's: {subject: "user:<id>", relation, object: "org:<id>"}
        body = await self.request(
            "POST",
            "/authz/check",
            json={
                "subject": subject if ":" in subject else f"user:{subject}",
                "relation": relation,
                "object": object,
            },
            org_id=org_id,
        )
        return bool(body.get("allowed"))

    async def org(self, org_id: str) -> dict[str, Any]:
        result: dict[str, Any] = await self.request(
            "GET", f"/orgs/{_seg(org_id, 'org_id')}", org_id=org_id
        )
        return result

    async def org_members(self, org_id: str) -> list[dict[str, Any]]:
        body = await self.request("GET", f"/orgs/{_seg(org_id, 'org_id')}/members", org_id=org_id)
        return list(body.get("items", body if isinstance(body, list) else []))

    async def user(self, user_id: str) -> dict[str, Any]:
        result: dict[str, Any] = await self.request("GET", f"/users/{_seg(user_id, 'user_id')}")
        return result

    # --- one-time codes (work-email verification) ---------------------------------------------------
    async def send_otp(
        self, *, destination: str, purpose: str, bind_hash: str | None = None, locale: str = "fa"
    ) -> dict[str, Any]:
        result: dict[str, Any] = await self.request(
            "POST",
            "/otp",
            json={
                "destination": destination,
                "purpose": purpose,
                "bind_hash": bind_hash,
                "locale": locale,
            },
        )
        return result

    async def verify_otp(self, otp_id: str, code: str) -> bool:
        body = await self.request(
            "POST", f"/otp/{_seg(otp_id, 'otp_id')}/verify", json={"code": code}
        )
        return bool(body.get("verified"))

    # --- notifications, entitlements, usage, audit, DSR ---------------------------------------------
    async def notify(
        self,
        *,
        user_ids: Sequence[str],
        kind: str,
        title: dict[str, str] | str,
        body: dict[str, str] | str | None = None,
        link: str | None = None,
        org_id: str | None = None,
        channels: Sequence[str] = (),
        idempotency_key: str | None = None,
    ) -> None:
        await self.request(
            "POST",
            "/notifications",
            json={
                "user_ids": list(user_ids),
                "kind": kind,
                "title": title,
                "body": body,
                "link": link,
                "org_id": org_id,
                "channels": list(channels),
            },
            org_id=org_id,
            idempotency_key=idempotency_key or str(uuid.uuid4()),
        )

    async def send_email(
        self, *, to: str, subject: str, body: str, locale: str = "fa", org_id: str | None = None
    ) -> None:
        """A transactional mail to an address that is not a Resana user (a takedown requester);
        the address is not retained by Core."""
        await self.request(
            "POST",
            "/messages",
            json={
                "channel": "email",
                "to": to,
                "subject": subject,
                "body": body,
                "locale": locale,
                "org_id": org_id,
                "transactional": True,
                "retain_recipient": False,
            },
            org_id=org_id,
            idempotency_key=str(uuid.uuid4()),
        )

    async def entitlements(self, org_id: str) -> dict[str, Any]:
        result: dict[str, Any] = await self.request(
            "GET", "/entitlements", org_id=org_id, params={"org_id": org_id}
        )
        return result

    async def report_usage(self, *, org_id: str, unit: str, quantity: int, key: str) -> None:
        await self.request(
            "POST",
            "/usage",
            json={"org_id": org_id, "unit": unit, "quantity": quantity},
            org_id=org_id,
            idempotency_key=key,
        )

    async def audit(
        self,
        *,
        action: str,
        actor: dict[str, Any] | str,
        subject: str,
        meta: dict[str, Any] | None = None,
        org_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> None:
        """Tamper-evident audit record (``audit``); ``meta`` holds no personal data."""
        # Core v2 keeps an object for the actor; a bare string is a person's id
        who = (
            actor
            if isinstance(actor, dict)
            else ({"user_id": actor} if actor.startswith("usr_") else {"name": actor})
        )
        await self.request(
            "POST",
            "/audit/events",
            json={"action": action, "actor": who, "subject": subject, "meta": meta or {}},
            org_id=org_id,
            idempotency_key=idempotency_key,
        )

    async def dsr_result(
        self,
        dsr_id: str,
        *,
        status: str,
        summary: dict[str, Any] | None = None,
        export_file_id: str | None = None,
    ) -> None:
        body: dict[str, Any] = {"status": status, "summary": summary or {}}
        if export_file_id is not None:
            body["export_file_id"] = export_file_id
        await self.request("POST", f"/dsr/{_seg(dsr_id, 'dsr_id')}/result", json=body)

    # --- files and documents --------------------------------------------------------------------
    async def upload_direct(
        self,
        *,
        name: str,
        content: bytes,
        content_type: str,
        org_id: str | None = None,
        purpose: str = "shafaf-payslip",
    ) -> str:
        body = await self.request(
            "POST",
            "/files/direct",
            files={"file": (name, content, content_type)},
            data={"purpose": purpose},
            org_id=org_id,
            timeout=30,
        )
        return str(body["file_id"])

    async def parse_document(
        self, file_id: str, *, kind: str = "payslip", locale: str = "fa"
    ) -> dict[str, Any]:
        """Parse in the call and keep nothing: Core deletes the file when ``retain`` is false."""
        async with self._ai_slot():
            result: dict[str, Any] = await self.request(
                "POST",
                "/documents/parse",
                json={"file_id": file_id, "retain": False, "kind": kind, "locale": locale},
                timeout=self._ai_timeout,
                retries=1,
            )
        return result

    async def delete_file(self, file_id: str) -> None:
        await self.request("DELETE", f"/files/{_seg(file_id, 'file_id')}")

    async def render_pdf(
        self, *, html: str, title: str, org_id: str | None = None, key: str | None = None
    ) -> dict[str, Any]:
        result: dict[str, Any] = await self.request(
            "POST",
            "/documents/render",
            json={"html": html, "title": title, "format": "pdf"},
            org_id=org_id,
            idempotency_key=key or str(uuid.uuid4()),
            timeout=60,
            retries=1,
        )
        return result

    async def file_url(self, file_id: str, ttl: int = 3600) -> str:
        body = await self.request(
            "GET", f"/files/{_seg(file_id, 'file_id')}/url", params={"ttl": ttl}
        )
        return str(body["url"])

    # --- AI: only through Core, prompts registered by this product ---------------------------------
    async def register_prompt(self, prompt_id: str, spec: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = await self.request(
            "PUT", f"/ai/prompts/{_prompt_path(prompt_id)}", json=spec
        )
        return result

    async def ai_chat(
        self,
        prompt_id: str,
        payload: dict[str, Any],
        *,
        locale: str = "fa",
        org_id: str | None = None,
    ) -> dict[str, Any]:
        """One prompt run. ``CoreUnavailable`` when no model answers (the caller falls back); the
        returned dict is the model's validated JSON ``output`` plus ``prompt_version``."""
        try:
            async with self._ai_slot():
                body = await self.request(
                    "POST",
                    "/ai/chat/completions",
                    json={"prompt_id": prompt_id, "input": payload, "locale": locale},
                    org_id=org_id,
                    timeout=self._ai_timeout,
                    retries=1,
                )
        except CoreError as exc:
            if exc.status in {408, 409, 424, 429, 503}:
                raise CoreUnavailable(prompt_id) from exc
            raise
        output = body.get("output")
        if isinstance(output, str):
            try:
                output = json.loads(output)
            except ValueError as exc:
                raise CoreUnavailable("ai returned an unusable completion") from exc
        if not isinstance(output, dict):
            raise CoreUnavailable("ai returned an unusable completion")
        return {
            "output": output,
            "prompt_version": body.get("prompt_version"),
            "model_version": body.get("model_version"),
        }

    # --- reference data and agents ------------------------------------------------------------------
    async def labor_law_pack(self, year: int | None = None) -> dict[str, Any] | None:
        try:
            result: dict[str, Any] = await self.request(
                "GET", "/reference/labor-law/packs", params={"year": year}
            )
        except CoreError as exc:
            if exc.status == 404:
                return None
            raise
        return result

    async def policy_check(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        action_class: str,
        org_id: str | None,
        run_id: str | None = None,
        arguments: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        result: dict[str, Any] = await self.request(
            "POST",
            "/policies/check",
            json={
                "agent": agent,
                "subject": on_behalf_of if ":" in on_behalf_of else f"user:{on_behalf_of}",
                "action": action,
                "tool_class": action_class,
                "class": action_class,
                "org_id": org_id,
                "run_id": run_id,
                "arguments": arguments or {},
            },
        )
        return result

    async def checkout_session(
        self, *, item: str, amount_irr: int, return_url: str, org_id: str, key: str
    ) -> dict[str, Any]:
        """A one-off payment through Core: ``{id, url}``; ``core.invoice.paid`` follows with the same ``item``."""
        result: dict[str, Any] = await self.request(
            "POST",
            "/checkout-sessions",
            json={"item": item, "amount": amount_irr, "org_id": org_id, "return_url": return_url},
            org_id=org_id,
            idempotency_key=key,
            timeout=30,
        )
        return result

    async def request_approval(
        self,
        *,
        agent: str,
        on_behalf_of: str,
        action: str,
        action_class: str,
        summary: str,
        payload: dict[str, Any],
        org_id: str | None,
        key: str,
        subject_only: bool = False,
    ) -> dict[str, Any]:
        """``subject_only``: only the person it is for may see and decide it, not even the company's owner."""
        result: dict[str, Any] = await self.request(
            "POST",
            "/approvals",
            json={
                "agent": agent,
                "subject": on_behalf_of,
                "action": action,
                "class": action_class,
                "summary": summary,
                "payload": payload,
                "org_id": org_id,
                "subject_only": subject_only,
            },
            org_id=org_id,
            idempotency_key=key,
        )
        return result

    async def approval(self, approval_id: str) -> dict[str, Any]:
        result: dict[str, Any] = await self.request(
            "GET", f"/approvals/{_seg(approval_id, 'approval_id')}"
        )
        return result

    async def register_product(self, product: str, manifest: dict[str, Any]) -> dict[str, Any]:
        result: dict[str, Any] = await self.request(
            "PUT", f"/products/{_seg(product, 'product')}", json=manifest
        )
        return result
