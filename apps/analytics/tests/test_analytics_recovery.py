"""Exercise the workers on loopback, testing the ClickHouse wire contract without a live cluster."""

import asyncio
import json
from http.server import BaseHTTPRequestHandler, HTTPServer
from types import ModuleType

import httpx
import pytest
from sqlalchemy.ext.asyncio import create_async_engine

from shafaf_analytics import health as analytics
from shafaf_analytics.engine import Fact
from shafaf_analytics.store import ClickHouseStore
from shafaf_ingest import health as ingest


@pytest.mark.parametrize("module", [analytics, ingest])
def test_worker_can_report_liveness_readiness_and_metrics(
    module: ModuleType, monkeypatch: pytest.MonkeyPatch
) -> None:
    def private(address: tuple[str, int], handler: type[BaseHTTPRequestHandler]) -> HTTPServer:
        return HTTPServer(("127.0.0.1", address[1]), handler)

    monkeypatch.setattr(module, "HTTPServer", private)
    server = module.serve(0)
    try:
        with httpx.Client(
            base_url=f"http://127.0.0.1:{server.server_port}", trust_env=False
        ) as client:
            for path in ("/livez", "/readyz"):
                response = client.get(path)
                assert response.status_code == 200
                assert response.json() == {"status": "ok"}
            metrics = client.get("/metrics")
            assert metrics.status_code == 200
            assert "text/plain" in metrics.headers["content-type"]
            assert "# HELP" in metrics.text
            assert client.get("/missing").status_code == 404
    finally:
        server.shutdown()
        server.server_close()


def test_adapted_facts_round_trip_and_rejection() -> None:
    asyncio.run(run_round_trip())


async def run_round_trip() -> None:
    """A disconnected reporting service must not look like a successful empty publication."""
    engine = create_async_engine("postgresql+asyncpg://localhost/unused")
    sample = Fact(
        id="sub_1",
        contributor="alias",
        role_id="programmer",
        location="remote",
        experience_band="3-5",
        period="1405-08",
        currency="IRR",
        base_net=425_000_000,
        base_gross=None,
    )
    requests: list[httpx.Request] = []
    records: list[str] = []
    disabled = False

    def respond(request: httpx.Request) -> httpx.Response:
        requests.append(request)
        query = request.url.params["query"]
        if disabled:
            return httpx.Response(503)
        if query.startswith("INSERT"):
            records.extend(request.content.decode().splitlines())
        if query.startswith("SELECT"):
            return httpx.Response(200, text="\n".join(records) + "\n\n")
        return httpx.Response(200)

    try:
        async with httpx.AsyncClient(transport=httpx.MockTransport(respond)) as client:
            store = ClickHouseStore(engine, "http://clickhouse.test/", client)
            assert await store.replace_facts([]) == 0
            assert len(requests) == 1
            assert await store.replace_facts([sample]) == 1
            assert requests[1].url.params["query"].startswith("TRUNCATE TABLE")
            assert json.loads(records[0])["base_net"] == 425000000
            assert await store.facts() == [sample]
            assert await store.apply_changes([], []) == 0
            assert await store.apply_changes([sample], ["sub_2", "sub_3"]) == 1
            assert "DELETE WHERE id IN ('sub_2','sub_3')" in requests[-2].url.params["query"]
            assert requests[-1].url.params["query"].endswith("FORMAT JSONEachRow")
            assert json.loads(requests[-1].content)["contributor"] == "alias"
            disabled = True
            with pytest.raises(httpx.HTTPStatusError):
                await store.facts()
            with pytest.raises(httpx.HTTPStatusError):
                await store.apply_changes([], ["sub_2"])
    finally:
        await engine.dispose()
