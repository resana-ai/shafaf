"""The moderation module: drains ``moderation_jobs`` through the API, runs rules and (when it answers) the model."""

import asyncio
import time
from typing import Any

import structlog

from shafaf_common.platform import CoreClient
from shafaf_ingest.api import InternalApi
from shafaf_ingest.moderation import pipeline, waves
from shafaf_ingest.store import Store

log = structlog.get_logger()
AI_PAUSE_SECONDS = 60


class AiGate:
    """After a model failure the next minute of jobs skips the model: no job waits on a dead service."""

    def __init__(self) -> None:
        self._until = 0.0

    @property
    def open(self) -> bool:
        return time.monotonic() >= self._until

    def failed(self) -> None:
        self._until = time.monotonic() + AI_PAUSE_SECONDS

    def worked(self) -> None:
        self._until = 0.0


async def drain(
    api: InternalApi,
    store: Store,
    core: CoreClient | None,
    *,
    ai_enabled: bool,
    gate: AiGate | None = None,
    batch: int = 10,
) -> dict[str, int]:
    """Claim a batch of jobs, judge each, post the verdicts. Returns the counts by decision."""
    gate = gate or AiGate()
    counts: dict[str, int] = {}
    for job in await api.claim_jobs(batch):
        if job.get("missing"):
            await api.job_result(
                job["job_id"],
                {
                    "decision": "human",
                    "risk_level": "low",
                    "categories": [],
                    "spans": [],
                    "ai_used": False,
                },
            )
            continue
        seen = await store.seen_hashes(job["company_id"])
        result = await pipeline.moderate(
            job, core=core if gate.open else None, ai_enabled=ai_enabled, seen=seen
        )
        if result["ai_used"]:
            gate.worked()
        elif ai_enabled and core is not None and gate.open:
            gate.failed()
        await api.job_result(job["job_id"], result)
        await store.remember(result["text_hash"], job["company_id"], job["target_id"])
        counts[result["decision"]] = counts.get(result["decision"], 0) + 1
    return counts


async def detect_waves(api: InternalApi) -> dict[str, int]:
    """Hourly: look at the last 72 hours of every company and hold coordinated waves for a person."""
    held = 0
    found = waves.detect(await api.recent_reviews(72))
    for wave in found:
        outcome = await api.report_wave(wave.company_id, wave.review_ids, wave.signals)
        held += int(outcome.get("held", 0))
    return {"waves": len(found), "reviews_held": held}


async def loop(
    api: InternalApi,
    store: Store,
    core: CoreClient | None,
    *,
    ai_enabled: bool,
    poll: float,
    batch: int,
    stop: asyncio.Event,
) -> None:  # pragma: no cover
    gate = AiGate()
    ticks = 0
    while not stop.is_set():
        try:
            done = await drain(api, store, core, ai_enabled=ai_enabled, gate=gate, batch=batch)
            if done:
                log.info("moderation_jobs_done", **done)
            ticks += 1
            if ticks % max(1, int(900 / poll)) == 0:
                log.info("sla_tick", result=await api.sla_tick())
            if ticks % max(1, int(3600 / poll)) == 0:
                log.info("wave_check", result=await detect_waves(api))
            if (ticks - 1) % max(
                1, int(86_400 / poll)
            ) == 0:  # at the start too: a restart must not postpone it
                log.info(
                    "signals_purged", api=await api.purge_signals(90), local=await store.purge(60)
                )
        except Exception:
            log.exception("moderation_tick_failed")
        try:
            await asyncio.wait_for(stop.wait(), timeout=poll)
        except TimeoutError:
            continue


_ = Any
