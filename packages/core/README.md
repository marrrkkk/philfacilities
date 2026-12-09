# packages/core

Shared schema, vocabularies, and publication rules consumed by both the API and ingestion. A library: no HTTP, no CLI, no app orchestration.

## Layout

- `philfacilities_core/domain/` — pure Python taxonomy, rights, correction allowlist, text normalization, UUIDv7. No ORM.
- `philfacilities_core/db/` — one SQLAlchemy metadata/model set (split by schema domain), publication predicates, shared materialized-view helpers.

## Tests

`uv run pytest packages/core/tests -q`

## Rules

- Must not import FastAPI, Typer, HTTP clients, Alembic, or any app package.
- `domain/` must not import SQLAlchemy.
- This is the single owner of the controlled vocabularies and publication predicate; Alembic history stays in `apps/api` and imports core.
