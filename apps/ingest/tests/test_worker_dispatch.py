"""A failed model never delays the human queue or publishes another company's review."""

from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock

import pytest

from shafaf_common.platform import CoreUnavailable
from shafaf_ingest.api import InternalApi
from shafaf_ingest.moderation import worker
from shafaf_ingest.store import Store

pytestmark = pytest.mark.anyio


def job(n: int) -> dict[str, Any]:
    return {
        "job_id": f"mjb_{n}",
        "target_type": "review",
        "target_id": f"rev_{n}",
        "kind": "initial",
        "company_id": f"cmp_{n}",
        "company_size": "200-999",
        "texts": {
            "pros": "The handoff plan gave each new engineer a clear first project.",
            "cons": "Office hours and the training workshops sometimes overlapped.",
        },
    }


async def test_one_outage_defers_batch_to_people_and_resumes_after_a_minute(monkeypatch):
    now = 100.0
    monkeypatch.setattr(worker, "time", SimpleNamespace(monotonic=lambda: now))
    gate = worker.AiGate()
    api = AsyncMock(spec=InternalApi)
    api.claim_jobs.side_effect = [
        [{"job_id": "retired", "missing": True}, job(1), job(2)],
        [job(3)],
        [job(4)],
        [job(5)],
    ]
    store = AsyncMock(spec=Store)
    store.seen_hashes.return_value = {}
    core = AsyncMock()
    answer = {
        "output": {
            "risk_level": "low",
            "categories": [],
            "spans": [],
            "suggested_action": "publish",
        },
        "prompt_version": "synthetic",
    }
    core.ai_chat.side_effect = [CoreUnavailable("maintenance"), answer]
    assert await worker.drain(api, store, core, ai_enabled=True, gate=gate) == {"human": 2}
    assert not gate.open
    assert core.ai_chat.await_count == 1
    assert store.remember.await_count == 2
    assert api.job_result.await_count == 3
    assert all(item.args[1]["decision"] == "human" for item in api.job_result.await_args_list)
    now += 59
    assert await worker.drain(api, store, core, ai_enabled=True, gate=gate) == {"human": 1}
    assert core.ai_chat.await_count == 1
    now += 1
    assert gate.open
    assert await worker.drain(api, store, core, ai_enabled=True, gate=gate) == {"auto_publish": 1}
    assert gate.open
    assert core.ai_chat.await_count == 2
    assert await worker.drain(api, store, core, ai_enabled=False, gate=gate) == {"human": 1}
    assert core.ai_chat.await_count == 2
    assert [call.args[1:] for call in store.remember.await_args_list] == [
        (f"cmp_{i}", f"rev_{i}") for i in range(1, 6)
    ]


async def test_memory_tracks_only_acknowledged_results():
    api = AsyncMock(spec=InternalApi)
    api.claim_jobs.return_value = [job(1)]
    api.job_result.side_effect = TimeoutError
    store = AsyncMock(spec=Store)
    store.seen_hashes.return_value = {}
    with pytest.raises(TimeoutError):
        await worker.drain(api, store, None, ai_enabled=False)
    store.remember.assert_not_awaited()


async def test_wave_dispatch_reports_only_the_affected_company():
    api = AsyncMock(spec=InternalApi)
    api.recent_reviews.return_value = [
        {
            "id": f"review-{i}",
            "overall": 5,
            "net_hash": "same",
            "text": "We learned a lot from one another in weekly review meetings.",
            "company_id": "group-a" if i < 6 else "group-b",
        }
        for i in range(7)
    ]
    api.report_wave.return_value = {"held": 4}
    assert await worker.detect_waves(api) == {"waves": 1, "reviews_held": 4}
    api.recent_reviews.assert_awaited_once_with(72)
    company, ids, signals = api.report_wave.await_args.args
    assert company == "group-a"
    assert set(ids) == {f"review-{i}" for i in range(6)}
    assert signals["signals_hit"] >= 2
    api.recent_reviews.return_value = []
    assert await worker.detect_waves(api) == {"waves": 0, "reviews_held": 0}
    assert api.report_wave.await_count == 1
