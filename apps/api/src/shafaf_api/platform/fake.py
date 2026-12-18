"""An in-process Core for tests and standalone runs (``SHAFAF_PLATFORM_MODE=fake``).

It implements the calls this product makes against Core, remembers what it was asked (notifications,
audit records, e-mails, AI calls) for assertions, and lets a test choose how the AI behaves:
``ai`` is a callable ``(prompt_id, payload) -> output`` or ``None`` for "no model answers".
"""

from collections.abc import Callable
from datetime import UTC, datetime, timedelta
from typing import Any

from shafaf_common.ids import new_id
from shafaf_common.platform import CoreClient, CoreError, CoreUnavailable, StaticTokenProvider


class FakePlatform(CoreClient):
    def __init__(self) -> None:
        super().__init__("http://core.invalid/platform/v1", StaticTokenProvider("fake"))
        self.names: dict[str, str] = {}
        self.members: dict[str, set[str]] = {}  # org id -> user ids
        self.orgs: dict[str, dict[str, Any]] = {}
        self.users: dict[str, dict[str, Any]] = {}
        self.otps: dict[str, dict[str, Any]] = {}
        self.sent_codes: list[tuple[str, str]] = []  # (destination, code), for tests only
        self.notifications: list[dict[str, Any]] = []
        self.emails: list[dict[str, Any]] = []
        self.audits: list[dict[str, Any]] = []
        self.dsr_results: list[dict[str, Any]] = []
        self.checkouts: list[dict[str, Any]] = []
        self.usage: list[dict[str, Any]] = []
        self.ai: Callable[[str, dict[str, Any]], dict[str, Any]] | None = None
        self.ai_calls: list[tuple[str, dict[str, Any]]] = []
        self.prompts: dict[str, dict[str, Any]] = {}
        self.entitlement_limits: dict[str, dict[str, Any]] = {}
        self.documents: dict[str, dict[str, Any]] = {}  # file id -> parse result
        self.deleted_files: list[str] = []
        self.rendered: list[dict[str, Any]] = []
        self.policy: str = "allow"
        self.approvals: list[dict[str, Any]] = []
        self.policy_calls: list[dict[str, Any]] = []
        self.pack: dict[str, Any] | None = None
        self.registered: dict[str, Any] = {}
        self.down = False  # simulate Core being unreachable

    def _check(self) -> None:
        if self.down:
            raise CoreUnavailable("fake core is down")

    async def authz_check(
        self, *, subject: str, relation: str, object: str, org_id: str | None = None
    ) -> bool:
        self._check()
        org = object.removeprefix("org:")
        return subject.removeprefix("user:") in self.members.get(org, set())

    async def org(self, org_id: str) -> dict[str, Any]:
        self._check()
        return self.orgs.get(org_id, {"id": org_id, "name": "سازمان آزمایشی", "verified": False})

    async def org_members(self, org_id: str) -> list[dict[str, Any]]:
        self._check()
        return [
            {"user_id": u, "name": self.names.get(u, u), "role": "member"}
            for u in sorted(self.members.get(org_id, set()))
        ]

    async def user(self, user_id: str) -> dict[str, Any]:
        self._check()
        return self.users.get(user_id, {"id": user_id, "name": user_id, "locale": "fa"})

    async def send_otp(
        self, *, destination: str, purpose: str, bind_hash: str | None = None, locale: str = "fa"
    ) -> dict[str, Any]:
        self._check()
        otp_id = new_id("otp")
        code = "123456"
        self.otps[otp_id] = {"code": code, "destination": destination, "attempts": 0}
        self.sent_codes.append((destination, code))
        return {
            "otp_id": otp_id,
            "expires_at": (datetime.now(UTC) + timedelta(minutes=10)).isoformat(),
            "destination_masked": destination[:2] + "***",
        }

    async def verify_otp(self, otp_id: str, code: str) -> bool:
        self._check()
        record = self.otps.get(otp_id)
        if record is None:
            return False
        record["attempts"] += 1
        return bool(record["code"] == code and record["attempts"] <= 5)

    async def notify(
        self,
        *,
        user_ids: Any,
        kind: str,
        title: Any,
        body: Any = None,
        link: str | None = None,
        org_id: str | None = None,
        channels: Any = (),
        idempotency_key: str | None = None,
    ) -> None:
        self._check()
        self.notifications.append(
            {
                "user_ids": list(user_ids),
                "kind": kind,
                "title": title,
                "body": body,
                "link": link,
                "org_id": org_id,
            }
        )

    async def send_email(
        self, *, to: str, subject: str, body: str, locale: str = "fa", org_id: str | None = None
    ) -> None:
        self._check()
        self.emails.append({"to": to, "subject": subject, "body": body})

    async def entitlements(self, org_id: str) -> dict[str, Any]:
        self._check()
        return self.entitlement_limits.get(
            org_id,
            {
                "plan": "shafaf-base",
                "limits": {"members": 3, "benchmark_reports": 0},
                "features": [],
            },
        )

    async def report_usage(self, *, org_id: str, unit: str, quantity: int, key: str) -> None:
        self.usage.append({"org_id": org_id, "unit": unit, "quantity": quantity, "key": key})

    async def audit(
        self,
        *,
        action: str,
        actor: Any,
        subject: str,
        meta: dict[str, Any] | None = None,
        org_id: str | None = None,
        idempotency_key: str | None = None,
    ) -> None:
        self.audits.append(
            {
                "action": action,
                "actor": actor,
                "subject": subject,
                "meta": meta or {},
                "org_id": org_id,
            }
        )

    async def dsr_result(
        self,
        dsr_id: str,
        *,
        status: str,
        summary: dict[str, Any] | None = None,
        export_file_id: str | None = None,
    ) -> None:
        self.dsr_results.append(
            {
                "dsr_id": dsr_id,
                "status": status,
                "summary": summary or {},
                "export_file_id": export_file_id,
            }
        )

    async def upload_direct(
        self,
        *,
        name: str,
        content: bytes,
        content_type: str,
        org_id: str | None = None,
        purpose: str = "shafaf-payslip",
    ) -> str:
        self._check()
        file_id = new_id("file")
        text = content.decode("utf-8", errors="ignore")
        self.documents[file_id] = {
            "pages": [text],
            "fields": {},
            "status": "parsed" if text.strip() else "failed",
        }
        return file_id

    async def parse_document(
        self, file_id: str, *, kind: str = "payslip", locale: str = "fa"
    ) -> dict[str, Any]:
        self._check()
        document = self.documents.pop(file_id, None)
        self.deleted_files.append(file_id)  # retain=false: Core deletes the file after parsing
        if document is None:
            raise CoreError(404, {"code": "not_found"})
        return document

    async def delete_file(self, file_id: str) -> None:
        self.deleted_files.append(file_id)

    async def render_pdf(
        self, *, html: str, title: str, org_id: str | None = None, key: str | None = None
    ) -> dict[str, Any]:
        self._check()
        file_id = new_id("file")
        self.rendered.append({"file_id": file_id, "html": html, "title": title, "org_id": org_id})
        return {
            "file_id": file_id,
            "document_id": file_id,
            "url": f"http://core.invalid/files/{file_id}",
            "sha256": "0" * 64,
        }

    async def file_url(self, file_id: str, ttl: int = 3600) -> str:
        return f"http://core.invalid/files/{file_id}?ttl={ttl}"

    async def register_prompt(self, prompt_id: str, spec: dict[str, Any]) -> dict[str, Any]:
        self.prompts[prompt_id] = spec
        return {"prompt_id": prompt_id, "version": 1}

    async def ai_chat(
        self,
        prompt_id: str,
        payload: dict[str, Any],
        *,
        locale: str = "fa",
        org_id: str | None = None,
    ) -> dict[str, Any]:
        self.ai_calls.append((prompt_id, payload))
        if self.ai is None:
            raise CoreUnavailable("no model is configured")
        return {
            "output": self.ai(prompt_id, payload),
            "prompt_version": f"{prompt_id}@test",
            "model_version": "stub",
        }

    async def labor_law_pack(self, year: int | None = None) -> dict[str, Any] | None:
        self._check()
        return self.pack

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
        self.policy_calls.append({"action": action, "run_id": run_id, "arguments": arguments})
        return {"decision": self.policy}

    async def checkout_session(
        self, *, item: str, amount_irr: int, return_url: str, org_id: str, key: str
    ) -> dict[str, Any]:
        self._check()
        self.checkouts.append(
            {
                "item": item,
                "amount_irr": amount_irr,
                "return_url": return_url,
                "org_id": org_id,
                "key": key,
            }
        )
        return {
            "id": f"pay_{len(self.checkouts)}",
            "url": f"https://pay.invalid/{len(self.checkouts)}",
        }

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
        approval = {
            "id": new_id("apr"),
            "agent": agent,
            "subject": on_behalf_of,
            "action": action,
            "subject_only": subject_only,
            "payload": payload,
            "summary": summary,
            "status": "pending",
        }
        self.approvals.append(approval)
        return approval

    async def approval(self, approval_id: str) -> dict[str, Any]:
        for item in self.approvals:
            if item["id"] == approval_id:
                return item
        raise CoreError(404, {})

    async def register_product(self, product: str, manifest: dict[str, Any]) -> dict[str, Any]:
        self.registered = manifest
        return {"id": product, "scopes": manifest.get("scopes", [])}
