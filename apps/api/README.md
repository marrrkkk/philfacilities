# apps/api

FastAPI read API for the public `/v1` contract, its response schemas, query services, and the Alembic history it applies. Nothing in this app acquires or parses source data.

## Entry points

- `uv run uvicorn philfacilities_api.main:app` (`just api`, port 8010)
- `uv run alembic -c apps/api/alembic.ini upgrade head`

## Layout

- `philfacilities_api/api/` — one router per endpoint family; no SQL in routers
- `philfacilities_api/services/` — query and response assembly
- `philfacilities_api/schemas/` — response models, re-exported from `schemas/__init__.py`
- `philfacilities_api/mcp_mount.py` — thin optional host for `packages/mcp`
- `migrations/`, `alembic.ini` — the ordered schema history and runner

## Tests

`uv run pytest apps/api/tests -q`

## Rules

- Shared models, vocabularies, and publication predicates come from `philfacilities_core`.
- Never import `philfacilities_ingest`.
- OpenAPI is the contract: `just openapi-export` must produce no drift.
