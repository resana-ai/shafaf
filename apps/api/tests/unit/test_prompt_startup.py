"""Exercise application startup without uploading a second copy of Core's product manifest."""

import asyncio
import json

import httpx
import pytest
from pydantic import AnyHttpUrl

from shafaf_api import main
from shafaf_api.settings import Settings
from shafaf_common.platform import CoreClient, StaticTokenProvider


@pytest.mark.anyio
async def test_startup_registers_every_prompt(monkeypatch: pytest.MonkeyPatch) -> None:
    paths: list[str] = []
    ready = asyncio.Event()

    def reply(request: httpx.Request) -> httpx.Response:
        assert request.method == "PUT"
        assert request.url.path.startswith("/platform/v1/ai/prompts/prompts/shafaf/")
        paths.append(request.url.path.rsplit("/", 1)[-1])
        assert json.loads(request.content)["output_schema"]["type"] == "object"
        if len(paths) == 6:
            ready.set()
        return httpx.Response(200, json={"version": 1})

    settings = Settings(
        platform_mode="http",
        core_register=False,
        platform_token_url=AnyHttpUrl("http://core/token"),
    )
    monkeypatch.setattr(main, "get_settings", lambda: settings)
    platform = CoreClient(
        "http://core/platform/v1", StaticTokenProvider("test"), transport=httpx.MockTransport(reply)
    )
    app = main.create_app(platform=platform)
    async with app.router.lifespan_context(app):
        await asyncio.wait_for(ready.wait(), 5)
        assert set(paths) == {
            "normalize-role",
            "summarize-company",
            "anonymize-rewrite",
            "moderate-response",
            "moderate-review",
            "extract-ad-salary",
        }
