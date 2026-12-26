"""The scheduler of an installation without CronJobs runs what the Helm chart runs."""

from datetime import datetime
from pathlib import Path
from typing import Any

import pytest
import yaml

from shafaf_api.jobs import scheduler

ROOT = Path(__file__).resolve().parents[4]


def day(hour: int, minute: int = 0, of: int = 23) -> datetime:
    return datetime(2026, 12, of, hour, minute, tzinfo=scheduler.TEHRAN)


def test_it_runs_every_job_of_the_chart_and_compose_starts_it() -> None:
    chart = yaml.safe_load((ROOT / "deploy/helm/shafaf/values.yaml").read_text())["cronJobs"]
    wanted = {
        job["args"][-1].removeprefix("shafaf_api.jobs.") for job in chart if "component" not in job
    }
    assert {entry.name for entry in scheduler.schedule()} == wanted
    services = yaml.safe_load((ROOT / "compose.external.yaml").read_text())["services"]
    assert ["shafaf_api.jobs.scheduler"] in [
        service.get("command") for service in services.values()
    ]


def test_a_daily_job_runs_once_and_a_restart_does_not_send_the_digest_again() -> None:
    digest = scheduler.Entry("employer_digest", at="09:00")
    assert not digest.due(0, day(8, 59))
    assert digest.due(0, day(9))
    digest.last_day = day(9).date()
    assert not digest.due(0, day(10))
    assert digest.due(0, day(9, of=24))
    restarted = scheduler.Entry("employer_digest", at="09:00")
    restarted.started(day(10))
    assert not restarted.due(0, day(10))
    assert restarted.due(0, day(9, of=24))
    retention = scheduler.Entry("retention", at="03:30", catch_up=True)
    retention.started(day(10))
    assert retention.due(0, day(10))


def test_the_weekly_and_the_monthly_job_keep_their_day() -> None:
    entries = {entry.name: entry for entry in scheduler.schedule()}
    assert entries["summaries"].due(0, day(4, of=26))
    assert not entries["summaries"].due(0, day(4, of=25))
    assert entries["price_index_reminder"].due(0, day(9, of=5))
    assert not entries["price_index_reminder"].due(0, day(9, of=6))


@pytest.mark.anyio
async def test_one_failing_job_does_not_stop_the_others(monkeypatch: pytest.MonkeyPatch) -> None:
    from shafaf_api.jobs import audit_forward, reports

    ran: list[str] = []

    async def lock(_: Any, __: str, body: Any) -> Any:
        return await body()

    async def broken(*_: Any) -> dict[str, Any]:
        raise RuntimeError("Core is down")

    async def fine(*_: Any) -> dict[str, Any]:
        ran.append("reports")
        return {}

    monkeypatch.setattr(scheduler, "locked", lock)
    monkeypatch.setattr(audit_forward, "body", broken)
    monkeypatch.setattr(reports, "body", fine)
    entries = [scheduler.Entry("audit_forward", every=300), scheduler.Entry("reports", every=300)]
    assert await scheduler.tick(entries, None, None) == ["audit_forward", "reports"]  # type: ignore[arg-type]
    assert ran == ["reports"]
    assert await scheduler.tick(entries, None, None) == []  # type: ignore[arg-type]
