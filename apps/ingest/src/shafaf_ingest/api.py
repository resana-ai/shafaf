"""The internal API of ``shafaf-api`` as ingest and moderation use it (mTLS in the cluster)."""

from typing import Any

import httpx

from shafaf_common.platform import ServiceTokenProvider


class InternalApi:
    def __init__(
        self,
        base_url: str,
        *,
        token: str | None = None,
        tokens: ServiceTokenProvider | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._static, self._tokens = token, tokens
        self._http = httpx.AsyncClient(
            base_url=base_url.rstrip("/"), timeout=30, transport=transport
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def call(self, method: str, path: str, **kwargs: Any) -> Any:
        token = self._static or (await self._tokens.token() if self._tokens else "")
        response = await self._http.request(
            method, path, headers={"Authorization": f"Bearer {token}"}, **kwargs
        )
        response.raise_for_status()
        return response.json() if response.content else {}

    async def submission(self, submission_id: str) -> dict[str, Any]:
        found: dict[str, Any] = await self.call("GET", f"/internal/v1/submissions/{submission_id}")
        return found

    async def validated(
        self,
        submission_id: str,
        status: str,
        reason: str | None,
        rules_version: str,
        results: dict[str, Any],
    ) -> None:
        await self.call(
            "POST",
            f"/internal/v1/submissions/{submission_id}/validation",
            json={
                "status": status,
                "reason": reason,
                "rules_version": rules_version,
                "rule_results": results,
            },
        )

    async def needs_review_ids(self, role_id: str | None = None) -> list[str]:
        return list(
            (
                await self.call(
                    "GET", "/internal/v1/submissions-needing-review", params={"cell_role": role_id}
                )
            )["ids"]
        )

    async def reference(self) -> dict[str, Any]:
        found: dict[str, Any] = await self.call("GET", "/internal/v1/exports/reference")
        return found

    async def put_advertised(self, job_ref: str, body: dict[str, Any]) -> dict[str, Any]:
        found: dict[str, Any] = await self.call(
            "PUT", f"/internal/v1/advertised-salaries/{job_ref}", json=body
        )
        return found

    async def advertised_closed(self, job_ref: str) -> None:
        await self.call("POST", f"/internal/v1/advertised-salaries/{job_ref}/closed")

    async def purge_signals(self, days: int = 90) -> dict[str, int]:
        found: dict[str, int] = await self.call(
            "POST", "/internal/v1/signals/purge", params={"older_than_days": days}
        )
        return found

    async def claim_jobs(self, limit: int) -> list[dict[str, Any]]:
        return list(
            (await self.call("POST", "/internal/v1/moderation-jobs/claim", json={"limit": limit}))[
                "items"
            ]
        )

    async def job_result(self, job_id: str, result: dict[str, Any]) -> dict[str, Any]:
        found: dict[str, Any] = await self.call(
            "POST", f"/internal/v1/moderation-jobs/{job_id}/result", json=result
        )
        return found

    async def recent_reviews(self, hours: int = 72) -> list[dict[str, Any]]:
        return list(
            (await self.call("GET", "/internal/v1/moderation/recent", params={"hours": hours}))[
                "items"
            ]
        )

    async def report_wave(
        self, company_id: str, review_ids: list[str], signals: dict[str, Any]
    ) -> dict[str, Any]:
        found: dict[str, Any] = await self.call(
            "POST",
            "/internal/v1/moderation/waves",
            json={"company_id": company_id, "review_ids": review_ids, "signals": signals},
        )
        return found

    async def sla_tick(self) -> dict[str, int]:
        found: dict[str, int] = await self.call("POST", "/internal/v1/moderation/sla-tick")
        return found

    async def summary(self) -> dict[str, Any]:
        found: dict[str, Any] = await self.call("GET", "/internal/v1/moderation/summary")
        return found
