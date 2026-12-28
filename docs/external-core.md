# Shafaf with external Core

Use `compose.external.yaml` by itself in Coolify or Docker Compose 2.24+. It starts the product, migration job and workers on an existing network. It includes no database, broker, identity server, provider keys or demo data.

1. Attach Core, PostgreSQL, Valkey, Kafka and the required proxy and product services to the existing private network `resana-production`. Set `CORE_INTERNAL_URL` to Core's reachable origin and `CORE_PUBLIC_URL` to its public issuer. Omit trailing slashes.
2. Load `deploy/resana/product.yaml` into Core. Set `SHAFAF_API_URL=http://shafaf-api:8000` and the matching public `SHAFAF_WEB_URL` in Core. Provision the `shafaf` client secret. AI requests go through Core.
3. Provide a PostgreSQL migration role and a restricted runtime role with table and sequence grants, no superuser or RLS bypass. Use `postgresql+asyncpg://` DSNs, a dedicated Valkey database and the Core Kafka bootstrap address. Generate independent high-entropy secrets of at least 32 bytes each.
4. Route the web origin to `shafaf-web:3000`. Restrict API traffic to the internal network except for explicitly required public routes. Block public access to internal service endpoints. Verify `/readyz`, sign-in and an authenticated product action before enabling traffic.

The API migration command `python -m shafaf_api.migrate upgrade head` initializes an empty role directory with the bundled bilingual job taxonomy. It leaves a populated directory untouched. On a clean installation, role search works immediately and salary cells stay suppressed until enough eligible observations have been published. The migration creates no sample employers, compensation data or payroll rules.

Allocate separate ingest and analytics database roles and apply their schema migrations. This deployment uses the PostgreSQL analytics backend. Access checks go through Core entitlements. Install reviewed tax tables and licensed reference data before advertising compensation estimates.

## Private network

Every service, including migration jobs, explicitly joins `resana-production` and advertises its product-prefixed service name as a DNS alias. Coolify reads the network name before environment interpolation. Use a literal name in the deployment YAML. For another installation, supply a second Compose file named `network.override.yaml` with the following content and replace `another-private-network` with the existing network name.

```yaml
networks:
  resana-production:
    name: another-private-network
    external: true
```

Load it after `compose.external.yaml` with `docker compose -f compose.external.yaml -f network.override.yaml`. If the deployment accepts one file, merge the override before providing that file to Coolify. Check that the API and migration job resolve the database host on the selected network and that Core can resolve `shafaf-api` on port 8000.

## Required settings

`.env.example` lists every setting. In production the API and the webs do not start with a value from the development files, and the webs also need an https address. Before a release, read [backup, restore and rollback](runbooks/backup-restore-rollback.md).

Set these as deployment environment variables through a secret manager. Optional product flags can be provided via `SHAFAF_EXTRA_ENV_FILE` to the API and every worker. Keep secrets outside the build context. See [configuration](configuration.md) for formats.

- `CORE_INTERNAL_URL`
- `CORE_PUBLIC_URL`
- `KAFKA_BOOTSTRAP`
- `SHAFAF_ANALYTICS_DATABASE_URL`
- `SHAFAF_CONTRIBUTOR_KEY`
- `SHAFAF_DATABASE_URL`
- `SHAFAF_INGEST_DATABASE_URL`
- `SHAFAF_LINK_KEY`
- `SHAFAF_MIGRATION_DATABASE_URL`
- `SHAFAF_PLATFORM_CLIENT_SECRET`
- `SHAFAF_PUBLIC_API_URL`
- `SHAFAF_REDIS_URL`
- `SHAFAF_SECRET_KEY`
- `SHAFAF_WEB_SESSION_SECRET`
- `SHAFAF_WEB_URL`

Database connections: the API opens at most `replicas x SHAFAF_WEB_WORKERS x (SHAFAF_DB_POOL_SIZE + SHAFAF_DB_MAX_OVERFLOW)` (15 for one replica with the defaults), and each background service at most 10. Keep the sum over all products that share a PostgreSQL server below its `max_connections`, with room for migrations and backups. Prefer more replicas to more `SHAFAF_WEB_WORKERS`: the metrics of `/metrics` belong to one process.

Validate the resolved file with `docker compose -f compose.external.yaml config --quiet`. Never print the fully interpolated configuration in logs.

## Prompt deployment

The Python runtime image includes 6 [prompt templates](../prompts/shafaf/) under `/opt/prompts/shafaf`. The API registers them with Core in HTTP mode when AI is enabled. Missing registrations are retried separately. The ingest worker can register its three prompts independently. Keep provider credentials, model routing, spend limits and masking in Core. The service uses its existing `core.ai:write` and `core.ai:use` grants.

## Review workflows in Copilot

Members can check pay benchmarks on `/me`. Signed-in `/p/salaries/[role]` views additionally prefill the public catalogue slug in a URL fragment. Company, contribution and compensation data stay out of the link.

External Compose sets `RESANA_COPILOT_URL` to the public Core URL followed by `/copilot`. Leave it unset for independent deployments. The workflow selector stays hidden without a configured endpoint and an active organization matching the session. Core rechecks membership and product permissions.

Choose `shafaf_salary` for this product or `offer_checks` to review Shafaf salary benchmarks and Tik verification packages in order. The optional `pipeline_insights` view covers 7, 30 or 90 days and requires Core model access for a summary. Opening the link prepares a review in a new tab. The user starts the workflow in Core.
