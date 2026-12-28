# First session with Shafaf

Compare pay, read interview experiences and review employers anonymously. [Open the interactive guide](explore.html) from a checkout in your browser, or follow the workflow below against a private development environment.

## Install the locked dependencies

Run these commands in the repository root. Use Python 3.14 with `uv`, Node.js 24 and pnpm 12.14.0, GNU Make and Docker Compose with Watch support. Use a clean environment, synthetic people and private development storage. Keep live delivery destinations and provider credentials out of the demo.

```sh
make install
```

[The install target](../Makefile) resolves this repository's Python workspace with `uv sync --locked --all-packages` and its JavaScript workspace with `pnpm install --frozen-lockfile`. The [Python manifest](../pyproject.toml) and [Node manifest](../package.json) specify the toolchain. Reserve the ports below or run just one product stack at a time.

## Choose one development path

**With Core**, use [the included stack](../compose.yaml). It starts the web app, API, data services, ingestion, analytics, event workers and the bundled Core. The development settings stay in the disposable environment.

```sh
make dev
```

Open the web app on `http://localhost:3000`, check the API at `http://localhost:8000/readyz` and use the development identity service on port 8080. Mailpit is on port 8025. In a second terminal `make seed-demo` loads fictional Persian companies, salaries and reviews into the development database.

**With the standalone Linux script**, prepare a separate writable PostgreSQL database and set `SHAFAF_DATABASE_URL` to its `postgresql+asyncpg` connection URI. The script runs three sets of migrations, loads test data, starts a development identity service and publishes aggregates. It uses a development platform adapter.

```sh
scripts/run_local.sh up
scripts/run_local.sh logs
```

Open `http://localhost:3600`. The API uses port 9600 and sign-in uses 9610. Stop these processes with `scripts/run_local.sh down`. The script and the Compose setup have different ports and identity services.

## Trace a salary comparison

```mermaid
flowchart LR
    U[Contributor] --> WEB[Shafaf web]
    WEB --> API[Salary API]
    API --> Q[Submitted reports]
    Q --> V[Ingest and validation]
    V --> A[Accepted records]
    A --> P[Analytics and privacy checks]
    P -->|Enough observations| C[Published aggregate cells]
    P -->|Too few observations| H[Withheld cell]
    R[Reader or permitted assistant] --> API
    API -->|Salary lookup| C
```

1. Choose a role and city on the salary page. Note the publication period and the amount's unit before comparing roles.
2. Add a second role. Keep pay basis and net or gross amounts consistent. Compare both roles on the same inflation basis.
3. Choose a sparsely represented location. A hidden result means the cell is unavailable. Do not treat it as a zero salary or combine details to infer a contributor's identity.
4. With a test account, preview a review and remove identifying details before submission. Publication depends on moderation and aggregation.

## Check the assistant and publication

Ask for a published salary range for the chosen role and location. `shafaf.get_salaries` reads the published result available to the caller. A salary submission is a separate action and needs the contributor’s approval.

If the result is missing, check the source period and privacy threshold before examining the analytics worker. A ready web page does not by itself establish that the latest period has been published.

## Verify and stop

The commands below use the bundled Core service ports. Use the separate ports listed above for the script. In a second terminal, check the API readiness endpoint and open the product reference. The first request checks service readiness. The second checks the public documentation route.

```sh
curl -fsS http://localhost:8000/readyz
curl -fsS http://localhost:3000/reference/index.html -o /dev/null
```

Stop the foreground Watch session with Ctrl+C. To stop any remaining Compose services while retaining data, use `docker compose stop`. The Makefile's `make down` removes development volumes. Keep that reset separate from a normal stop.

## Connect to Resana

For a separately managed instance, follow [external Core](external-core.md). Register [the product manifest](../deploy/resana/product.yaml), set the service origins, provision the declared client and check the user's organization and scopes. Use [the configuration table](configuration.md) for environment variables. [Assistant actions](agent-actions.md) maps tools to HTTP operations and approval rules. Browse the [OpenAPI contract](../contracts/openapi/shafaf-api.json) for request and response shapes.

Read [how identity is separated from content](adr/0005-identity-apart-from-content.md) and [how publication works](runbooks/aggregates-held.md). [Runbooks](runbooks/README.md) cover recovery and service health.
