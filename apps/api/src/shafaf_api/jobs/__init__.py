"""Scheduled jobs (spec §4 "background jobs"): one module per job, ``python -m shafaf_api.jobs.<name>``.

Each job runs under a PostgreSQL advisory lock, so a CronJob that overlaps itself, or two replicas, run
it once; each is idempotent, so a run repeated after a crash changes nothing twice. Times are
``Asia/Tehran`` in the Helm chart's CronJob schedules.
"""

import hashlib
import sys
from collections.abc import Awaitable, Callable
from typing import Any

import anyio
import structlog
from prometheus_client import Counter
from sqlalchemy import text

from shafaf_api.db import SessionMaker, create_sessionmaker
from shafaf_api.settings import Settings, get_settings
from shafaf_common.logs import configure_logging

log = structlog.get_logger()
JOB_RUNS = Counter("shafaf_job_runs_total", "Job runs by outcome", ["job", "outcome"])

type JobBody = Callable[[SessionMaker, Settings], Awaitable[dict[str, Any]]]


async def locked(
    sessionmaker: SessionMaker, name: str, body: Callable[[], Awaitable[dict[str, Any]]]
) -> dict[str, Any] | None:
    """Run ``body`` only if no other process holds the job's lock; ``None`` when skipped."""
    key = int.from_bytes(hashlib.sha256(f"shafaf-job:{name}".encode()).digest()[:7], "big")
    async with sessionmaker() as session:
        got = (
            await session.execute(text("SELECT pg_try_advisory_lock(:k)"), {"k": key})
        ).scalar_one()
        if not got:
            log.info("job_skipped_locked", job=name)
            return None
        try:
            return await body()
        finally:
            await session.execute(text("SELECT pg_advisory_unlock(:k)"), {"k": key})


def run_cli(name: str, body: JobBody) -> None:  # pragma: no cover - exercised by the CronJobs
    async def main() -> None:
        settings = get_settings()
        configure_logging(settings.log_level)
        engine, sessionmaker = create_sessionmaker(str(settings.database_url), settings.db_schema)
        try:
            result = await locked(sessionmaker, name, lambda: body(sessionmaker, settings))
            JOB_RUNS.labels(name, "skipped" if result is None else "ok").inc()
            log.info("job_done", job=name, result=result)
        except Exception:
            JOB_RUNS.labels(name, "error").inc()
            log.exception("job_failed", job=name)
            raise
        finally:
            await engine.dispose()

    try:
        anyio.run(main)
    except Exception:
        sys.exit(1)
