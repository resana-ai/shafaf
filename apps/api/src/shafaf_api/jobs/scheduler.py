"""``shafaf-scheduler``: every job of this package on its schedule, in one process, for an installation
without Kubernetes CronJobs (``compose.external.yaml``). The times are those of the Helm chart, in Tehran.

Each job takes its advisory lock (:func:`shafaf_api.jobs.locked`), so two schedulers do no harm. A failed job
is logged and the others go on. After a restart a daily job whose time has passed is not run a second time,
unless repeating it changes nothing (``catch_up``): a digest must not reach people twice.
"""

import importlib
import signal
import time
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime
from zoneinfo import ZoneInfo

import anyio
import structlog

from shafaf_api import clock
from shafaf_api.db import SessionMaker, create_sessionmaker
from shafaf_api.jobs import JOB_RUNS, locked
from shafaf_api.settings import Settings, get_settings
from shafaf_common.logs import configure_logging

log = structlog.get_logger()
TEHRAN = ZoneInfo("Asia/Tehran")


def any_day(_: date) -> bool:
    return True


@dataclass
class Entry:
    name: str
    every: float | None = None  # seconds
    at: str = ""  # "HH:MM" in Tehran, when `every` is not set
    on: Callable[[date], bool] = any_day
    catch_up: bool = False
    last: float | None = None
    last_day: date | None = None

    def due(self, mono: float, now: datetime) -> bool:
        if self.every is not None:
            return self.last is None or mono - self.last >= self.every
        return (
            now.strftime("%H:%M") >= self.at and self.last_day != now.date() and self.on(now.date())
        )

    def started(self, now: datetime) -> None:
        """At start: today's run of a job that must not repeat counts as done once its time has passed."""
        if self.every is None and not self.catch_up and now.strftime("%H:%M") > self.at:
            self.last_day = now.date()


def schedule() -> list[Entry]:
    return [
        Entry("audit_forward", every=300),
        Entry("reports", every=300),
        Entry("publish_reviews", every=900),
        Entry("retention", at="03:30", catch_up=True),
        Entry("summaries", at="03:40", on=lambda day: day.weekday() == 5),
        Entry("reference_sync", at="06:00", catch_up=True),
        Entry("access_expiry", at="08:30", catch_up=True),
        Entry("employer_digest", at="09:00"),
        Entry("price_index_reminder", at="09:00", on=lambda day: day.day == 5),
    ]


async def run_once(entry: Entry, sessionmaker: SessionMaker, settings: Settings) -> None:
    module = importlib.import_module(f"shafaf_api.jobs.{entry.name}")
    try:
        result = await locked(sessionmaker, entry.name, lambda: module.body(sessionmaker, settings))
        JOB_RUNS.labels(entry.name, "skipped" if result is None else "ok").inc()
        log.info("job_done", job=entry.name, result=result)
    except Exception:  # one failing job must not stop the rest
        JOB_RUNS.labels(entry.name, "error").inc()
        log.exception("job_failed", job=entry.name)


async def tick(entries: list[Entry], sessionmaker: SessionMaker, settings: Settings) -> list[str]:
    mono, now = time.monotonic(), clock.now().astimezone(TEHRAN)
    due = [entry for entry in entries if entry.due(mono, now)]
    for entry in due:
        entry.last, entry.last_day = mono, now.date()
        await run_once(entry, sessionmaker, settings)
    return [entry.name for entry in due]


async def main() -> None:  # pragma: no cover - a long-running loop
    settings = get_settings()
    configure_logging(settings.log_level)
    engine, sessionmaker = create_sessionmaker(str(settings.database_url), settings.db_schema)
    entries = schedule()
    for entry in entries:
        entry.started(clock.now().astimezone(TEHRAN))
    stop = anyio.Event()

    async def watch() -> None:
        with anyio.open_signal_receiver(signal.SIGTERM, signal.SIGINT) as signals:
            async for _ in signals:
                stop.set()
                return

    log.info("scheduler_started", jobs=[entry.name for entry in entries])
    async with anyio.create_task_group() as tg:
        tg.start_soon(watch)
        while not stop.is_set():
            await tick(entries, sessionmaker, settings)
            with anyio.move_on_after(10):
                await stop.wait()
        tg.cancel_scope.cancel()
    await engine.dispose()


if __name__ == "__main__":  # pragma: no cover
    anyio.run(main)
