# PhilFacilities developer commands.
# `just` is optional: every recipe maps to a plain command shown in README.md.

set shell := ["bash", "-eu", "-o", "pipefail", "-c"]

db_port := env("PHILFACILITIES_DB_PORT", "54329")
test_db_port := env("PHILFACILITIES_TEST_DB_PORT", "54330")
database_url := env("PHILFACILITIES_DATABASE_URL", "postgresql+psycopg://philfacilities:philfacilities@localhost:" + db_port + "/philfacilities")
test_database_url := env("PHILFACILITIES_TEST_DATABASE_URL", "postgresql+psycopg://philfacilities:philfacilities@localhost:" + test_db_port + "/philfacilities_test")

default:
    @just --list

install:
    uv sync --all-packages
    pnpm install --frozen-lockfile

setup: install db-up migrate
    @echo "Local dependencies and PostgreSQL/PostGIS are ready. Run 'uv run philfacilities-ingest source run --group approved' to load the rights-cleared real data."

format:
    uv run ruff format .

db-up:
    docker compose -f infra/compose.yaml up -d db

db-test-up:
    docker compose -f infra/compose.yaml --profile test up -d test-db

db-down:
    docker compose -f infra/compose.yaml --profile test down

migrate:
    DATABASE_URL="{{database_url}}" uv run alembic -c apps/api/alembic.ini upgrade head

db-migrate: migrate

fixtures:
    uv run philfacilities-ingest generate-fixtures

demo:
    uv run philfacilities-ingest demo load --reset

demo-status:
    uv run philfacilities-ingest status

backup-db:
    scripts/db_backup.sh

restore-verify *args:
    scripts/db_restore_verify.sh {{args}}

# Native encoder crate (optional; pure-Python fallbacks remain available).
native-test:
    cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace

native-build:
    uv run --group native maturin develop --release --manifest-path apps/ingestion/rust/philfacilities-native/Cargo.toml --features python

# Build the public-only read model that Heroku serves (does not touch Heroku).
# Requires PHILFACILITIES_DATABASE_URL pointing at the authoritative database.
publish:
    uv run python scripts/build_public_projection.py

# Package the latest dump as a GitHub release and trigger the Heroku publish.
publish-deploy *args:
    scripts/publish_deploy.sh {{args}}

# Finish data and publish the projection when main/curated inputs moved since
# the last successful publish (same chain the scheduled task runs).
auto-publish *args:
    scripts/auto_publish.sh {{args}}

# Install the Windows scheduled task that runs auto-publish in WSL every 6 hours.
auto-publish-install:
    powershell -NoProfile -ExecutionPolicy Bypass -File scripts/install-auto-publish.ps1

# Register this machine as the self-hosted runner that publishes data on push.
auto-publish-runner:
    scripts/install-self-hosted-runner.sh

# Verify a deployed projection against its manifest.
verify-public *args:
    uv run python scripts/verify_public_projection.py {{args}}

smoke:
    scripts/smoke_check.sh

benchmark-api *args:
    uv run python apps/api/scripts/api_benchmark.py {{args}}

benchmark-ingest *args:
    uv run python apps/ingestion/scripts/ingest_benchmark.py {{args}}

api:
    PHILFACILITIES_DATABASE_URL="{{database_url}}" uv run uvicorn philfacilities_api.main:app --host 127.0.0.1 --port 8010 --reload

website:
    pnpm --filter @philfacilities/website dev

# Local stdio MCP server. Requires the API to be running (just api).
mcp:
    uv run philfacilities-mcp

# Hosted-style Streamable HTTP MCP server on 127.0.0.1:8011.
mcp-http:
    uv run philfacilities-mcp-http

mcp-test:
    uv run pytest packages/mcp/tests -q

test:
    uv run pytest

test-db:
    PHILFACILITIES_TEST_DATABASE_URL="{{test_database_url}}" uv run pytest

# Fail instead of skipping integration tests when the test database is unavailable.
test-required:
    PHILFACILITIES_TEST_DATABASE_URL="{{test_database_url}}" uv run pytest --require-integration

# Build and verify the deterministic logical manifest.
build-verify:
    uv run philfacilities-ingest build manifest -o var/reports/data-integrity/build-manifest.json
    uv run philfacilities-ingest build verify --manifest var/reports/data-integrity/build-manifest.json

lint:
    uv run ruff check .
    uv run ruff format --check .
    uv run mypy
    pnpm lint

typecheck:
    pnpm typecheck

build:
    pnpm build

e2e:
    pnpm --filter @philfacilities/website test:e2e

typegen: openapi-export
    pnpm typegen

openapi-export:
    uv run python -c "import json; from pathlib import Path; from philfacilities_api.main import app; Path('packages/api-client/openapi.json').write_text(json.dumps(app.openapi(), indent=2) + '\n')"

check: lint typecheck
    uv run pytest
    pnpm build
    uv run python scripts/check_markdown_links.py
    uv run python scripts/check_import_boundaries.py
    uv run python scripts/check_repo_layout.py
