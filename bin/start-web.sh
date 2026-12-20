#!/usr/bin/env bash
# Single-dyno entrypoint: Caddy fronts port $PORT and routes Uppies paths
# (/s/*, /admin*, /api/v1/*, static assets) to the Uppies binary on
# 127.0.0.1:8080 and everything else to uvicorn (127.0.0.1:8001).
# Both binaries are staged into bin/ by the GitHub Actions deploy workflow;
# run locally without them and only the API is served (Caddy also skipped).
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."

if [ -x ./bin/uppies ] && [ -x ./bin/caddy ]; then
  dsn=${DATABASE_URL:-${PHILFACILITIES_DATABASE_URL:-}}
  dsn=${dsn/postgresql+psycopg:/postgres:}
  dsn=${dsn/postgresql+psycopg2:/postgres:}
  export UPPIES_DB_BACKEND=postgres
  export UPPIES_DATABASE_URL=$dsn
  export UPPIES_PUBLIC_URL=${UPPIES_PUBLIC_URL:-https://api.philapi.org}
  ./bin/uppies -addr 127.0.0.1:8080 -db-backend postgres &
  ./bin/caddy run --config Caddyfile --adapter caddyfile &
  trap 'kill $(jobs -p) 2>/dev/null || true' EXIT INT TERM
  exec uvicorn philfacilities_api.main:app --host 127.0.0.1 --port 8001
fi

exec uvicorn philfacilities_api.main:app --host 0.0.0.0 --port "${PORT:-8000}"
