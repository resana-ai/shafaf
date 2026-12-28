# 2. Every backend service is Python 3.14 and FastAPI

Status: accepted. Deviation from the spec's service table (Go for `shafaf-api` and `shafaf-reports`).

**Context.** The spec lists Go for the API and the reports module. The engineering handbook (§3, §6) fixes one backend
stack for every Resana repository: Python 3.14, FastAPI, SQLAlchemy 2, Alembic, Pydantic 2.

**Decision.** `shafaf-api`, `shafaf-ingest` and `shafaf-analytics` are Python services in one uv workspace;
`shafaf-reports` is a module of the API (a `report_jobs` queue read with `FOR UPDATE SKIP LOCKED`), as the spec
already allows ("module ← shafaf-api").

**Consequences.** One language across the statistics engine, the validation rules and the API means the anonymity
policy lives in one tested library (`shafaf_common.anonymity`) that all three services import. The API is I/O-bound,
so the speed difference does not matter at the SLOs (p95 read under 300 ms comes from `aggregate_cells` being small).
