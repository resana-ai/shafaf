#!/usr/bin/env bash
# Run Shafaf for development against local services: the dev IdP stand-in (scripts/dev_idp.py), the API
# (fake Core), the ingest worker, an analytics run and the web app. Nothing here talks to Resana Core.
#
#   scripts/run_local.sh up      migrate, seed, publish cells, start everything in the background
#   scripts/run_local.sh down    stop what "up" started
#   scripts/run_local.sh logs    where the logs are
#
# Needs a PostgreSQL (SHAFAF_DATABASE_URL) and optionally Valkey and Redpanda; without them the API uses
# memory stores and does not relay events. Ports: IdP 9610, API 9600, web 3600 (override with the *_PORT variables).
set -euo pipefail
cd "$(dirname "$0")/.."
export UV_SYSTEM_CERTS=1; unset UV_NATIVE_TLS || true
export NO_PROXY="${NO_PROXY:-},localhost,127.0.0.1,.localhost"
export no_proxy="$NO_PROXY"
IDP_PORT="${IDP_PORT:-9610}" API_PORT="${API_PORT:-9600}" WEB_PORT="${WEB_PORT:-3600}"
RUN="${SHAFAF_RUN_DIR:-$(pwd)/.run}"; mkdir -p "$RUN"

export SHAFAF_ENV=dev
export SHAFAF_DATABASE_URL="${SHAFAF_DATABASE_URL:-postgresql+asyncpg://shafaf:shafaf@localhost:55432/shafaf}"
export SHAFAF_OIDC_ISSUER="http://localhost:$IDP_PORT" SHAFAF_OIDC_JWKS_URL="http://localhost:$IDP_PORT/.well-known/jwks.json"
export SHAFAF_PLATFORM_MODE=fake SHAFAF_BILLING_MODE=dev SHAFAF_PORT="$API_PORT"
export SHAFAF_PUBLIC_URL="http://localhost:$WEB_PORT" SHAFAF_API_INTERNAL_URL="http://localhost:$API_PORT"
export SHAFAF_SECRET_KEY="${SHAFAF_SECRET_KEY:-dev-only-secret-key-dev-only-secret-key}"
export SHAFAF_INTERNAL_TOKEN="${SHAFAF_INTERNAL_TOKEN:-dev-internal-token}"
export SHAFAF_OPS_USER_IDS='["usr_mod1","usr_mod2"]'
export SHAFAF_DEV_ORG_MEMBERS='{"org_diginow":["usr_negar"],"org_pakhsh":["usr_karimi"],"org_resana_staff":["usr_mod1","usr_mod2"]}'
[ -n "${SHAFAF_REDIS_URL:-}" ] && export SHAFAF_REDIS_URL
export SHAFAF_MCP_ALLOWED_HOSTS='["localhost","localhost:'"$API_PORT"'","test"]'
export SHAFAF_RATE_LIMITS="${SHAFAF_RATE_LIMITS:-true}"

pidof_file() { echo "$RUN/$1.pid"; }
start() { # name, command...
  local name="$1"; shift
  if [ -f "$(pidof_file "$name")" ] && kill -0 "$(cat "$(pidof_file "$name")")" 2>/dev/null; then return; fi
  setsid nohup "$@" > "$RUN/$name.log" 2>&1 < /dev/null &
  echo $! > "$(pidof_file "$name")"
}
wait_http() { for _ in $(seq 1 60); do curl -fsS -m 2 "$1" >/dev/null 2>&1 && return 0; sleep 1; done; echo "timeout waiting for $1" >&2; return 1; }

case "${1:-up}" in
  up)
    start idp uv run python scripts/dev_idp.py --port "$IDP_PORT"
    wait_http "http://localhost:$IDP_PORT/.well-known/jwks.json"
    uv run python -m shafaf_api.migrate upgrade head > "$RUN/migrate.log" 2>&1
    uv run python -m shafaf_ingest migrate >> "$RUN/migrate.log" 2>&1
    uv run python -m shafaf_analytics migrate >> "$RUN/migrate.log" 2>&1
    uv run python -m shafaf_api.seed >> "$RUN/seed.log" 2>&1
    start api uv run python -m shafaf_api
    wait_http "http://localhost:$API_PORT/v1/methodology"
    SHAFAF_API_INTERNAL_URL="http://localhost:$API_PORT" uv run python -m shafaf_analytics nightly --force >> "$RUN/analytics.log" 2>&1
    if [ -f apps/web/.next/BUILD_ID ] && [ "${SHAFAF_WEB_DEV:-0}" != 1 ]; then
      (cd apps/web && start web env PORT="$WEB_PORT" APP_URL="http://localhost:$WEB_PORT" API_INTERNAL_URL="http://localhost:$API_PORT" \
        OIDC_ISSUER="http://localhost:$IDP_PORT" OIDC_PUBLIC_ISSUER="http://localhost:$IDP_PORT" OIDC_CLIENT_ID=shafaf-web \
        SESSION_SECRET="${SHAFAF_SECRET_KEY}" pnpm exec next start -p "$WEB_PORT")
    else
      (cd apps/web && start web env PORT="$WEB_PORT" APP_URL="http://localhost:$WEB_PORT" API_INTERNAL_URL="http://localhost:$API_PORT" \
        OIDC_ISSUER="http://localhost:$IDP_PORT" OIDC_PUBLIC_ISSUER="http://localhost:$IDP_PORT" OIDC_CLIENT_ID=shafaf-web \
        SESSION_SECRET="${SHAFAF_SECRET_KEY}" pnpm exec next dev -p "$WEB_PORT")
    fi
    echo "IdP :$IDP_PORT  API :$API_PORT  web :$WEB_PORT  (logs in $RUN)";;
  down)
    for f in "$RUN"/*.pid; do [ -f "$f" ] && { kill -- "-$(cat "$f")" 2>/dev/null || kill "$(cat "$f")" 2>/dev/null || true; rm -f "$f"; }; done
    echo stopped;;
  logs) ls -1 "$RUN"/*.log;;
  *) echo "usage: $0 up|down|logs" >&2; exit 2;;
esac
