"""The internal API of ``shafaf-api`` as the analytics worker uses it (mTLS in the cluster)."""

from datetime import datetime
from typing import Any

import httpx

from shafaf_analytics.engine import Fact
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
            base_url=base_url.rstrip("/"), timeout=60, transport=transport
        )

    async def aclose(self) -> None:
        await self._http.aclose()

    async def _headers(self) -> dict[str, str]:
        token = self._static or (await self._tokens.token() if self._tokens else "")
        return {"Authorization": f"Bearer {token}"}

    async def _call(self, method: str, path: str, **kwargs: Any) -> Any:
        response = await self._http.request(method, path, headers=await self._headers(), **kwargs)
        response.raise_for_status()
        return response.json()

    async def export_accepted(self, since: datetime | None = None) -> tuple[list[Fact], list[str]]:
        """All accepted contributions (or those changed since ``since``) and the ids to delete."""
        facts: list[Fact] = []
        deleted: list[str] = []
        cursor = ""
        while True:
            params: dict[str, Any] = {"cursor": cursor, "limit": 2000}
            if since is not None:
                params["since"] = since.isoformat()
            page = await self._call("GET", "/internal/v1/exports/accepted", params=params)
            for item in page["items"]:
                if item.get("deleted"):
                    deleted.append(item["id"])
                    continue
                facts.append(
                    Fact(
                        id=item["id"],
                        contributor=item["contributor"],
                        role_id=item["role_id"],
                        location=item["location"],
                        experience_band=item["experience_band"],
                        period=item["period"],
                        currency=item["currency"],
                        base_net=item["base_net"],
                        base_gross=item["base_gross"],
                        company_id=item["company_id"],
                        industry=item["industry"],
                        size_band=item["size_band"],
                        verification=item["verification"],
                    )
                )
            cursor = page.get("next_cursor") or ""
            if not cursor:
                return facts, deleted

    async def export_advertised(self) -> list[dict[str, Any]]:
        return list((await self._call("GET", "/internal/v1/exports/advertised"))["items"])

    async def export_reference(self) -> dict[str, Any]:
        result: dict[str, Any] = await self._call("GET", "/internal/v1/exports/reference")
        return result

    async def put_aggregates(
        self, version: str, cells: list[dict[str, Any]], *, reason: str, cpi_base_month: str | None
    ) -> dict[str, Any]:
        result: dict[str, Any] = await self._call(
            "PUT",
            f"/internal/v1/aggregates/{version}",
            json={"cells": cells, "reason": reason, "cpi_base_month": cpi_base_month},
        )
        return result

    async def report_held(self, version: str, moved_share: float, threshold: float) -> None:
        await self._call(
            "POST",
            "/internal/v1/aggregates/held",
            json={"version": version, "moved_share": moved_share, "threshold": threshold},
        )

    async def put_fx(self, rates: list[dict[str, Any]]) -> dict[str, Any]:
        result: dict[str, Any] = await self._call(
            "PUT", "/internal/v1/fx-rates", json={"rates": rates}
        )
        return result
