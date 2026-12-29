# Developing Shafaf

[Product overview](README.md) · [Installation](docs/guide/en/deployment.md) · [API and tool inventory](docs/guide/en/interfaces.md)

## Who it is for

| Who                                 | What they do here                                                                                                                                                                                                                       |
| ----------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Job seekers and employees           | Look up a role's pay in a city (rounded median for everyone, percentiles, trend and distribution after one contribution), compare offers with the net/gross calculator, read reviews and interview experiences, contribute anonymously. |
| Employers and HR                    | Claim the company page, answer reviews officially, see page statistics, order a salary benchmark report (PDF + online). They can never edit, hide or delete a review and never see who wrote it.                                        |
| Moderators (staff)                  | Review what the rules and the AI could not decide, handle legal takedown requests with a second moderator, enter the price index (two people).                                                                                          |
| Agents (through Core's MCP gateway) | `get_salary_benchmark`, `get_company_insights`, `calculate_net_salary`; `submit_salary` only for the user's own salary and only after the user approves.                                                                                |

## What it does

- **Salary statistics.** Percentiles by role (normalised Persian, Finglish included), place (city, province, remote),
  experience band, industry and company size, nominal and real (CPI-adjusted), net and gross. Cells below the
  thresholds fall back to a wider level and never show a number of their own. Remote pay in dollars or euros is a
  series of its own. Advertised salaries (from Resana job ads) are another, always labelled.
- **Give to get.** Public pages show a rounded median band. A valid contribution (salary, review or interview) opens
  distribution, trend, filters and comparison for 12 months; a rejected report takes it back; first-job seekers get
  30 days once a year. 300 full-cell views a day, then a CAPTCHA, then 429; scrapers that read cells in order are locked.
- **Anonymous salary reports.** A two-minute wizard that asks "rial or toman?" and "monthly or annual?" whenever a
  figure looks ten times or twelve times off, optional verification by work e-mail (one-time code, the address is
  discarded) or payslip (parsed in memory by Core, nothing is kept).
- **Company pages.** Weighted ratings and six sub-ratings, star distribution (from ten reviews), pay-timeliness
  index, interview statistics (from five experiences), an AI summary in which every sentence cites two reviews
  (shown only when it passes the faithfulness check), reviews with seasons instead of dates.
- **Writing reviews.** A preview shows exactly what a reader will see and marks personal data found by rules before
  anything is stored; publication follows moderation and a random delay of 1 to 7 days.
- **Calculators.** Net/gross with the versioned rule table of the Jalali year (the version, source and date are
  always shown), inflation between two months, future value at a rate the user chooses (Shafaf forecasts nothing),
  currency at a dated rate with its source. Inputs live in the URL, never on the server.
- **Employers.** Claim a page (Core-verified company, or a code to a work e-mail on its domain, then a moderator),
  official replies that pass content review, aggregate statistics, benchmark reports with a free coverage preview.
- **Moderation and law.** Human queue with highlighted risky parts and no author, reports and appeals, a legal
  takedown process with SLAs, a quarterly transparency report. A paid plan has no effect on moderation.
- **Privacy.** Identity is separated from content: contributions carry a keyed pseudonym; the mapping to the user is
  encrypted with its own key and reachable only for the user, a data request or an abuse check with a recorded
  reason and two staff members.

## Architecture

```mermaid
flowchart LR
  subgraph Users
    U1["Job seekers and employees"]
    U2["Employers / HR"]
    U3["Moderators"]
    AG["Agents via Core MCP"]
  end
  subgraph Shafaf["Shafaf (namespace shafaf)"]
    WEB["shafaf-web<br/>Next.js SSR, Persian first"]
    API["shafaf-api<br/>FastAPI, REST /v1, MCP /mcp"]
    REL["relay + consumer<br/>outbox to Kafka, Core events"]
    ING["shafaf-ingest<br/>validation, ad salaries, moderation"]
    ANA["shafaf-analytics<br/>k-anonymity, CPI, FX"]
    PG[("PostgreSQL 18<br/>RLS, three schemas")]
  end
  subgraph Core["Resana Core v2"]
    OIDC["OIDC + JWKS"]
    PAPI["Platform API /platform/v1"]
    GW["MCP gateway /mcp"]
    K[["Kafka"]]
  end
  U1 & U2 & U3 --> WEB --> API
  AG --> GW -->|"exchanged token"| API
  API --> PG
  API -->|"identity, orgs, otp, notifications,<br/>documents, ai, audit, billing"| PAPI
  API --> REL --> K
  K -->|"shafaf.salary.submitted, core.*"| ING
  ING -->|"validation result (internal API)"| API
  ANA -->|"accepted, pseudonymous export"| API
  ANA -->|"PUT publishable cells only"| API
  WEB -->|"sign in with Resana"| OIDC
```

| Service              | Module           | Role                                                                                                                                                                                                             |
| -------------------- | ---------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `shafaf-web`         | `apps/web`       | Public SEO site and signed-in pages (contribute, `/me`, employer, console). BFF with the token in an httpOnly cookie; public pages carry no cookie so they can be cached, signed-in visitors get a private twin. |
| `shafaf-api`         | `apps/api`       | REST `/v1`, MCP at `/mcp`, internal API for the workers, jobs (`python -m shafaf_api.jobs <name>`), outbox relay and event consumer. Owns the `shafaf_api` schema.                                               |
| `shafaf-ingest`      | `apps/ingest`    | Validation of reported salaries (unit and period slips, robust outliers, caps, velocity), extraction of advertised salaries, and the moderation pipeline (rules, AI pre-check, human queue, wave detection).     |
| `shafaf-analytics`   | `apps/analytics` | Nightly and hourly aggregation: percentiles, inflation and exchange adjustment, thresholds, rounding, differential protection, quality gate, versioned publication.                                              |
| `packages/py-common` | `shafaf_common`  | The anonymity policy, Persian text, PII detection, payroll engine, Jalali calendar, CloudEvents, the Platform API client.                                                                                        |
| `packages/ui`        | `@resana/ui`     | The shared design system (vendored, never forked).                                                                                                                                                               |

The public path never reads an individual's data: statistics endpoints read only `aggregate_cells`, which
`shafaf-analytics` fills with publishable cells (see [ADR 0005](docs/adr/0005-identity-apart-from-content.md)).

## API, MCP and events

REST under `/v1` follows the shared Resana contract: cursor pagination, RFC 9457 problems with
`https://shafaf.resana.ai/problems/<slug>`, `Idempotency-Key` on every creating POST, `ETag`/`If-Match`,
`RateLimit-*` headers. The OpenAPI document is [`contracts/openapi/shafaf-api.json`](contracts/openapi/shafaf-api.json)
(`make openapi`).

| Area                     | Paths                                                                                                                       |
| ------------------------ | --------------------------------------------------------------------------------------------------------------------------- |
| Reference                | `/v1/roles`, `/v1/locations`, `/v1/industries`, `/v1/methodology`, `/v1/reference/*`, `/v1/transparency`                    |
| Statistics               | `/v1/salaries` (+ `/trends`, `/distribution`, `/compare`, `/position`, `/remote`, `/advertised`, `/coverage`)               |
| Contributions            | `/v1/salary-submissions` (+ verification), `/v1/companies/{slug}/reviews`, `/interviews`, `/v1/reviews/preview`, `/v1/me/*` |
| Companies                | `/v1/companies`, `/v1/companies/{slug}` (+ ratings, summary, salaries, interview stats)                                     |
| Calculators              | `/v1/calculator/{net-gross,real-value,future-value,fx}`                                                                     |
| Moderation and law       | `/v1/content-reports`, `/v1/appeals`, `/v1/takedown-requests`, `/v1/moderation/*`, `/v1/ops/*`                              |
| Employers                | `/v1/employer/*` (claims, members, replies, stats, settings, benchmark reports)                                             |
| Internal (token or mTLS) | `/internal/v1/*` for `shafaf-ingest` and `shafaf-analytics`                                                                 |

**MCP tools** (served at `/mcp/`, published by Core's gateway as `shafaf.<tool>`):

| Tool                   | Class   | Scope                                                                   |
| ---------------------- | ------- | ----------------------------------------------------------------------- |
| `get_salary_benchmark` | read    | `shafaf.salaries:read`                                                  |
| `search_records`       | read    | `shafaf.companies:read`, `shafaf.salaries:read` (each for its own kind) |
| `get_company_insights` | read    | `shafaf.companies:read`                                                 |
| `calculate_net_salary` | read    | `shafaf.salaries:read`                                                  |
| `submit_salary`        | outward | `shafaf.contributions:write` (the user's own token only)                |

An `outward` call waits for the person's approval in Core (`pending_approval`); the tool refuses a token that is
not the user's own and never accepts a salary for a third party.

**Events** (CloudEvents through a transactional outbox, `tenantid` required; contracts in
[`contracts/events/`](contracts/events), checked by Core's checker in CI):

| Event                                               | Carries                                                                                                |
| --------------------------------------------------- | ------------------------------------------------------------------------------------------------------ |
| `shafaf.salary.submitted`                           | submission id, verification kind, day (never delivered outside the product)                            |
| `shafaf.review.published` / `shafaf.review.removed` | review id, kind, company id, managing org, rating count                                                |
| `shafaf.benchmark.updated`                          | cell key, role, location, band, basis, sample bucket, data version (percentiles are read from the API) |
| `shafaf.report.ready`                               | report id, buying org, data version, status                                                            |

No event carries an amount, a user id, a pseudonym or a text. Consumed: `core.dsr.requested`, `core.user.deleted`,
`core.consent.revoked`, `core.member.removed`, `core.entitlement.changed`, `core.invoice.paid`,
`core.document.rendered`, `core.approval.decided`, `core.job.published`/`closed`.

## Runs on Resana Core v2

Shafaf registers through its manifest, [`deploy/resana/product.yaml`](deploy/resana/product.yaml), which Core v2 reads at
start-up. The file is generated from the code (`python scripts/export_manifest.py`) so scopes, tool classes, plans
and notification kinds cannot drift from what the API enforces; unit tests hold the `core.*` scopes of the service
client to Core's own route table. Details and the differences from the earlier Core:
[ADR 0008](docs/adr/0008-runs-on-resana-core-v2.md). What Core v2 does not offer yet and what Shafaf needs from the
other repositories: [`docs/integration-requests.md`](docs/integration-requests.md).

## Quick start

Use Python 3.14, `uv`, Node.js 24 and pnpm 12.14.0. The [installation guide](docs/getting-started.md) covers the bundled Core environment started by `make dev` on port 3000 and the lighter path below.

For a private development database, set `SHAFAF_DATABASE_URL` to a writable PostgreSQL asyncpg URL. On Linux the following script migrates the database and loads fictional data.

```bash
make install                         # uv sync + pnpm install
scripts/run_local.sh up              # IdP stand-in :9610, API :9600, web :3600; migrates, seeds, publishes cells
open http://localhost:3600           # sign in as a demo person (sara, omid, negar, karimi, mod1, mod2)
scripts/run_local.sh down
```

`scripts/run_local.sh` talks to no Resana Core: it uses an in-process Core stand-in
([ADR 0010](docs/adr/0010-in-process-core-stand-in.md)) and a development OpenID Connect stand-in
(`scripts/dev_idp.py`, loopback only). Needs PostgreSQL (`SHAFAF_DATABASE_URL`); Valkey and Redpanda are optional.

### On the shared Resana stack (Core v2)

The environment files live outside the repository. With Core v2 running and `deploy/resana/product.yaml` linked
into it (`reload.sh` of the stack), start the API, relay, consumer, ingest and analytics workers and the web app
with the stack scripts, then run `uv run python scripts/live_check.py`: it signs the demo person in through Core's
pages, calls the API with her token, calls two read tools and the outward `submit_salary` through Core's MCP gateway
including the approval, and the events can be read with `rpk topic consume shafaf.salary`.

## Configuration

Environment only, `SHAFAF_*` for the Python services; the full generated list is
[`docs/configuration.md`](docs/configuration.md) (CI fails when it is stale). Secrets come from the ExternalSecret.

## Tests

```bash
make test-unit          # pure tests, no Docker
make test-integration   # the API against a real PostgreSQL 18 (Testcontainers)
make test               # everything, with coverage
pnpm --filter web test  # Vitest
pnpm --filter web e2e   # Playwright (desktop-fa, mobile-fa, desktop-en) + axe accessibility
```

- **Anonymity tests** (`apps/analytics/tests/test_engine.py`, `apps/api/tests/integration/test_boundaries.py`):
  a cell with four contributors never shows a number; adding contributors up to the batch size changes nothing that
  is published (differencing); the internal export carries no user id; every endpoint is checked for author leaks.
- **Contract tests**: the OpenAPI document, the event contracts (Core's checker) and the manifest scopes.
- **Live check**: `scripts/live_check.py` against Core v2.

## Deploy

Docker images per service (`docker buildx bake`), the Helm chart `deploy/helm/shafaf` on `resana-service` (probes,
HPA, PDB, NetworkPolicy, ExternalSecret, ServiceMonitor, migration Job, CronJobs per job). See
[`docs/runbooks/`](docs/runbooks) for operating it.

## Security and privacy

See [`docs/threat-model.md`](docs/threat-model.md). The short version: thresholds and batching defend against
re-identification, identity lives apart from content under its own key, employers and support never see authors,
the payslip and the work e-mail are never stored, model calls go only through Core with personal data masked, and
there is no model output in any published number.

## Part of the Resana hire stack

Shafaf is a shared product: Kadr and Niroo (advertised ranges when writing a job), Jooya (negotiation data), Separ
and Masir (offer comparison, target-role pay) call its tools; Core shows company ratings next to jobs through
`shafaf.review.published`. Each is optional: Shafaf works alone.

## Contributing and license

See [`CODEOWNERS`](CODEOWNERS), the pull request template and the commit convention (Conventional Commits). Licensed
under the [LICENSE](LICENSE) of this repository.
