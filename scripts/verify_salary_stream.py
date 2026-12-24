"""Run only against a fresh OpenSandbox database and an isolated Kafka broker.

Use test settings with a disposable SHAFAF_INTERNAL_TOKEN. Migrate the API and
ingest schemas, seed only the role catalogue, and set SHAFAF_KAFKA_BOOTSTRAP.
The script starts its own HTTP server after seeing a real connection failure.
"""

import asyncio
import os
import sys
from contextlib import suppress
from uuid import uuid4

from aiokafka import AIOKafkaProducer
from sqlalchemy import text
from sqlalchemy.ext.asyncio import create_async_engine

from shafaf_common.cloudevents import dumps, make_event
from shafaf_ingest.api import InternalApi
from shafaf_ingest.consumer import Handlers, run
from shafaf_ingest.store import Store


async def main() -> None:
    if os.environ.get("SHAFAF_ENV") != "test":
        raise RuntimeError("Requires a disposable test environment")
    broker = os.environ["SHAFAF_KAFKA_BOOTSTRAP"]
    token = os.environ["SHAFAF_INTERNAL_TOKEN"]
    engine = create_async_engine(
        os.environ["SHAFAF_DATABASE_URL"],
        connect_args={"server_settings": {"search_path": "shafaf_ingest,public"}},
    )
    api = InternalApi("http://127.0.0.1:18655", token=token)
    stopped, failed = asyncio.Event(), asyncio.Event()
    identifier = uuid4().hex

    class ObservedStore(Store):
        async def forget(self, event_id: str, consumer: str) -> None:
            await super().forget(event_id, consumer)
            if event_id == identifier:
                failed.set()

    handlers = Handlers(api, ObservedStore(engine), None, ai_enabled=False)
    producer = AIOKafkaProducer(bootstrap_servers=broker)
    await producer.start()
    server = None
    worker = None
    job, hire = f"j{identifier}", f"h{identifier}"
    pub = dumps(
        make_event(
            type="kadr.job.published",
            source="kadr",
            subject=job,
            event_id=identifier,
            data={
                "job_id": job,
                "tenant_id": "org_test",
                "title": "Backend Developer",
                "location": "تهران",
                "salary": {"max": {"amount": 200_000, "currency": "USD"}},
            },
        )
    )
    close = dumps(
        make_event(
            type="kadr.job.closed",
            source="kadr",
            subject=job,
            data={"job_id": job},
        )
    )
    ad = dumps(
        make_event(
            type="niroo.job.published",
            source="niroo",
            subject=hire,
            data={
                "hire_id": hire,
                "business_id": "biz_test",
                "title": "حسابدار",
                "body": "حقوق ۲۰ تا ۲۴ میلیون تومان",
                "location": {"city": "تبریز"},
            },
        )
    )
    try:
        for event in (pub, pub, close):
            await producer.send_and_wait("kadr.job", event, key=job.encode())
        await producer.send_and_wait("niroo.job", ad, key=hire.encode())
        worker = asyncio.create_task(run(handlers, broker, f"pay-{identifier}", stopped))
        await asyncio.wait_for(failed.wait(), timeout=50)
        print("Observed an unavailable HTTP service during delivery")
        server = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "uvicorn",
            "shafaf_api.main:app",
            "--host",
            "127.0.0.1",
            "--port",
            "18655",
        )
        query = text(
            "SELECT job_ref, min_amount, max_amount, currency, closed_at IS NOT NULL "
            "FROM shafaf_api.advertised_salaries WHERE job_ref IN (:job, :hire) ORDER BY job_ref"
        )
        expected = [
            (f"kadr:{job}", None, 200_000, "USD", True),
            (f"niroo:{hire}", 200_000_000, 240_000_000, "IRR", False),
        ]
        async with asyncio.timeout(50):
            while True:
                if worker.done():
                    await worker
                    raise RuntimeError("Consumer exited early")
                async with engine.connect() as conn:
                    params = {"job": f"kadr:{job}", "hire": f"niroo:{hire}"}
                    rows = await conn.execute(query, params)
                    if [tuple(row) for row in rows] == expected:
                        print("Recovered both ads and applied the Kadr close in order")
                        break
                await asyncio.sleep(0.25)
    finally:
        stopped.set()
        if worker is not None:
            with suppress(TimeoutError):
                await asyncio.wait_for(worker, timeout=10)
        if server is not None and server.returncode is None:
            server.terminate()
            await server.wait()
        await producer.stop()
        await api.aclose()
        await engine.dispose()


if __name__ == "__main__":
    asyncio.run(main())
