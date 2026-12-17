"""JSON Schema of every event this product publishes (``contracts/events/``, attached to releases).

Each entry maps a CloudEvents ``type`` to the Pydantic model of its ``data``. Payloads carry ids and
status enums only: never an amount, a user id, a pseudonym or a text (spec §9 "event contents"). A
test walks these schemas and fails when a field could carry one of those.

    python -m shafaf_api.events.catalog contracts/events
"""

import json
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict


class EventData(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class SalarySubmitted(EventData):
    """A salary report arrived (``shafaf-ingest`` validates it). Never delivered to customers."""

    submission_id: str
    verification: Literal["none", "work_email", "payslip"]
    submitted_on: str  # the day only


class ReviewPublished(EventData):
    """A review or an interview experience became public (Core's company widget, the employer's webhook)."""

    review_id: str
    kind: Literal["company_review", "interview_experience"]
    company_id: str
    core_company_id: str | None = None
    org_id: str | None = None
    rating_count: int


class ReviewRemoved(EventData):
    """A published review or interview was removed or hidden (author, moderation, takedown)."""

    review_id: str
    kind: Literal["company_review", "interview_experience"]
    company_id: str
    core_company_id: str | None = None
    org_id: str | None = None
    rating_count: int


class BenchmarkUpdated(EventData):
    """A published cell changed. Keyed by ``cell_key`` (compacted topic); percentiles come from the API."""

    cell_key: str
    role_id: str
    location: str
    experience_band: str
    basis: Literal["nominal", "real"]
    n_bucket: str
    data_version: str


class ReportReady(EventData):
    """A benchmark report is ready or its build failed."""

    report_id: str
    org_id: str
    data_version: str
    status: Literal["ready", "failed"]
    expires_at: datetime | None = None


EVENTS: dict[str, type[EventData]] = {
    "shafaf.salary.submitted": SalarySubmitted,
    "shafaf.review.published": ReviewPublished,
    "shafaf.review.removed": ReviewRemoved,
    "shafaf.benchmark.updated": BenchmarkUpdated,
    "shafaf.report.ready": ReportReady,
}
# topics that are log-compacted by key (a consumer only needs the latest event of a key)
COMPACTED_TOPICS = {"shafaf.benchmark"}


EXAMPLES: dict[str, dict[str, Any]] = {
    "shafaf.salary.submitted": {
        "submission_id": "sub_06H5K1A7JSRHD0HBV0T74GJN88",
        "verification": "none",
        "submitted_on": "2026-12-09",
    },
    "shafaf.review.published": {
        "review_id": "rev_06H5K1A7JSRHD0HBV0T74GJN88",
        "kind": "company_review",
        "company_id": "cmp_06H5K1A7JSRHD0HBV0T74GJN89",
        "org_id": "org_06H5K1A21DSNK2FX40G7PC6N34",
        "rating_count": 12,
    },
    "shafaf.review.removed": {
        "review_id": "rev_06H5K1A7JSRHD0HBV0T74GJN88",
        "kind": "company_review",
        "company_id": "cmp_06H5K1A7JSRHD0HBV0T74GJN89",
        "rating_count": 11,
    },
    "shafaf.benchmark.updated": {
        "cell_key": "frontend-developer|city:shiraz|3-5|all",
        "role_id": "role_06H5K1A7JSRHD0HBV0T74GJN90",
        "location": "city:shiraz",
        "experience_band": "3-5",
        "basis": "real",
        "n_bucket": "25-49",
        "data_version": "dv_06H5K1A7JSRHD0HBV0T74GJN91",
    },
    "shafaf.report.ready": {
        "report_id": "rpt_06H5K1A7JSRHD0HBV0T74GJN92",
        "org_id": "org_06H5K1A21DSNK2FX40G7PC6N34",
        "data_version": "dv_06H5K1A7JSRHD0HBV0T74GJN91",
        "status": "ready",
        "expires_at": "2027-03-17T10:00:00Z",
    },
}


def schema_for(event_type: str, model: type[EventData]) -> dict[str, Any]:
    """The contract of one event: the whole CloudEvent, Core v2's convention (``resana_core.tools.check_event_contracts``).

    ``tenantid`` is required: the org the event belongs to, or ``public`` for content that belongs to nobody's org.
    """
    data = model.model_json_schema()
    defs = data.pop("$defs", None)
    data.pop("title", None)
    example_data = EXAMPLES[event_type]
    org = example_data.get("org_id", "public")
    schema: dict[str, Any] = {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": f"https://shafaf.resana.ai/contracts/events/{event_type}.json",
        "title": event_type,
        "description": (model.__doc__ or "").strip(),
        "allOf": [{"$ref": "https://core.resana.ai/contracts/events/cloudevent.json"}],
        "properties": {"type": {"const": event_type}, "data": data},
        "examples": [
            {
                "specversion": "1.0",
                "id": "evt_06H5K1A7JSRHD0HBV0T74GJN93",
                "source": "https://shafaf.resana.ai",
                "type": event_type,
                "subject": example_data.get("review_id")
                or example_data.get("submission_id")
                or example_data.get("cell_key")
                or example_data.get("report_id"),
                "time": "2026-12-09T06:37:16.566742Z",
                "datacontenttype": "application/json",
                "tenantid": org,
                "data": example_data,
            }
        ],
    }
    if defs:
        schema["$defs"] = defs
    return schema


def main(out_dir: str = "contracts/events") -> None:
    target = Path(out_dir)
    target.mkdir(parents=True, exist_ok=True)
    for stale in target.glob("*.json"):
        if stale.stem not in EVENTS:
            stale.unlink()
    for event_type, model in sorted(EVENTS.items()):
        schema = json.dumps(schema_for(event_type, model), indent=2, ensure_ascii=False)
        (target / f"{event_type}.json").write_text(schema + "\n")


if __name__ == "__main__":
    main(*sys.argv[1:])
