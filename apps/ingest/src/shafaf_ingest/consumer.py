"""Event consumers of ``shafaf-ingest``: salary submissions to validate, job ads to read, benchmark updates to re-check.

Every handler is idempotent on its natural key (the submission, the job reference) and the CloudEvents id is
recorded in ``processed_events``, so a redelivery changes nothing.
"""

import asyncio
import json
from typing import Any

import structlog

from shafaf_common.adsalary import salary_unit
from shafaf_common.cloudevents import loads
from shafaf_common.platform import CoreClient, CoreError, CoreUnavailable
from shafaf_ingest import adverts, validation
from shafaf_ingest.api import InternalApi
from shafaf_ingest.store import Store

log = structlog.get_logger()
CONSUMER = "shafaf-ingest"
TOPICS = [
    "shafaf.salary",
    "shafaf.benchmark",
    "kadr.job",
    "niroo.job",
    "fori.job",
    "core.job",
    "jaryan.job",
]
SALARY_WORDS = ("حقوق", "میلیون", "دلار", "تومان", "salary")


class Handlers:
    def __init__(
        self, api: InternalApi, store: Store, core: CoreClient | None, *, ai_enabled: bool
    ) -> None:
        self.api, self.store, self.core, self.ai_enabled = api, store, core, ai_enabled
        self._roles: dict[str, str] | None = None
        self.table = {
            "shafaf.salary.submitted": self.salary_submitted,
            "shafaf.benchmark.updated": self.benchmark_updated,
            "kadr.job.published": self.kadr_job,
            "niroo.job.published": self.niroo_job,
            "fori.job.published": self.fori_job,
            "core.job.published": self.core_job,
            "jaryan.job.indexed": self.core_job,
            "kadr.job.closed": self.job_closed,
            "niroo.job.closed": self.job_closed,
            "fori.job.closed": self.job_closed,
            "core.job.closed": self.job_closed,
            "jaryan.job.closed": self.job_closed,
        }

    async def role_ids(self) -> dict[str, str]:
        if self._roles is None:
            reference = await self.api.reference()
            self._roles = {r["slug"]: r["id"] for r in reference["roles"]}
        return self._roles

    async def handle(self, raw: bytes) -> bool:
        event = loads(raw)
        handler = self.table.get(event["type"])
        if handler is None or not await self.store.first_time(event["id"], CONSUMER):
            return False
        try:
            await handler(event)
        except Exception:
            await self.store.forget(event["id"], CONSUMER)  # not processed: redelivered
            raise
        return True

    # --- salaries -------------------------------------------------------------------------------
    async def salary_submitted(self, event: dict[str, Any]) -> None:
        await self.validate(str(event["data"]["submission_id"]))

    async def validate(self, submission_id: str) -> validation.Verdict:
        submission = await self.api.submission(submission_id)
        verdict = validation.validate(submission)
        await self.api.validated(
            submission_id, verdict.status, verdict.reason, validation.RULES_VERSION, verdict.results
        )
        log.info(
            "salary_validated", submission=submission_id, status=verdict.status, rules=verdict.flags
        )
        return verdict

    async def benchmark_updated(self, event: dict[str, Any]) -> None:
        """A cell moved: ``needs_review`` reports of that role are judged again against the new data."""
        role_id = event["data"].get("role_id")
        for submission_id in await self.api.needs_review_ids(role_id):
            await self.validate(submission_id)

    # --- job ads ------------------------------------------------------------------------------------
    async def put(self, ad: adverts.Ad | None) -> bool:
        if ad is None:
            return False
        body = adverts.body(ad, await self.role_ids())
        if body is None:
            log.info("advert_without_role", job=ad.job_ref)
            return False
        await self.api.put_advertised(ad.job_ref, body)
        return True

    async def kadr_job(self, event: dict[str, Any]) -> None:
        data = event["data"]
        await self.put(
            adverts.from_structured(
                f"kadr:{data['job_id']}", data, company_ref=f"kadr:{data.get('tenant_id')}"
            )
        )

    async def niroo_job(self, event: dict[str, Any]) -> None:
        data = event["data"]
        ref, company = f"niroo:{data['hire_id']}", f"niroo:{data.get('business_id')}"
        if data.get("salary") and await self.put(
            adverts.from_structured(ref, data, company_ref=company)
        ):
            return
        text = str(data.get("body") or "")
        if not text:
            return
        ad = adverts.from_text(
            ref,
            str(data.get("title") or ""),
            text,
            city=(data.get("location") or {}).get("city"),
            remote=None,
            company_ref=company,
            published_at=data.get("published_at"),
        )
        if (
            ad is None
            and self.ai_enabled
            and self.core is not None
            and any(w in text.casefold() for w in SALARY_WORDS)
            and salary_unit(text) is not None
        ):
            ad = adverts.from_text(
                ref,
                str(data.get("title") or ""),
                text,
                city=(data.get("location") or {}).get("city"),
                remote=None,
                company_ref=company,
                published_at=data.get("published_at"),
                model_answer=await self.ask_model(text),
            )
        await self.put(ad)

    async def fori_job(self, event: dict[str, Any]) -> None:
        # Fori's event carries ids and channels only (no pay, no text); see docs/integration-requests.md
        log.info("advert_event_without_pay", source="fori", opening=event["data"].get("opening_id"))

    async def core_job(self, event: dict[str, Any]) -> None:
        # The board's display fields do not carry a public pay range.
        log.info("advert_event_without_pay", source=event["type"], job=event["data"].get("job_id"))

    async def job_closed(self, event: dict[str, Any]) -> None:
        data = event["data"]
        source = event["type"].split(".")[0]
        ident = data.get("job_id") or data.get("opening_id") or data.get("hire_id")
        if ident:
            await self.api.advertised_closed(f"{source}:{ident}")

    async def ask_model(self, text: str) -> dict[str, Any] | None:
        if self.core is None:
            return None
        try:
            answer = await self.core.ai_chat(
                "prompts/shafaf/extract-ad-salary", {"text": text[:6000]}, locale="fa"
            )
        except CoreUnavailable, CoreError:
            return None
        output = answer["output"]
        return output if isinstance(output, dict) else None


async def run(
    handlers: Handlers, bootstrap: str, group: str, stop: asyncio.Event | None = None
) -> None:  # pragma: no cover - needs Kafka
    from aiokafka import AIOKafkaConsumer

    consumer = AIOKafkaConsumer(
        *TOPICS,
        bootstrap_servers=bootstrap,
        group_id=group,
        enable_auto_commit=False,
        auto_offset_reset="earliest",
    )
    await consumer.start()
    try:
        while stop is None or not stop.is_set():
            batch = await consumer.getmany(timeout_ms=500, max_records=100)
            retry = False
            for partition, records in batch.items():
                for record in records:
                    try:
                        await handlers.handle(record.value)
                    except Exception:
                        log.exception("event_failed", topic=record.topic, offset=record.offset)
                        # getmany advances the position to the end of the fetched batch.
                        # Commit only the successful prefix, preserving publication/close order.
                        consumer.seek(partition, record.offset)
                        retry = True
                        break
            if batch:
                await consumer.commit()
            if retry:
                await asyncio.sleep(1)
    finally:
        await consumer.stop()


_ = json
