# 03 — Repository conventions

> **Purpose** — Make the clean layout repeatable, not a one-time rearrangement.
> **Audience** — Contributors and agents adding files after the reset.
> **Rule** — If a new file does not fit one of these categories, stop and decide where it belongs
> before writing it.

## 1. Directory naming

| Kind | Convention | Examples |
|---|---|---|
| Product apps | lowercase, singular domain noun | `apps/website`, `apps/ingestion`, `apps/api` |
| Shared packages | lowercase, short noun | `packages/core`, `packages/mcp`, `packages/api-client` |
| Python import packages | snake_case, `philfacilities_` prefix | `philfacilities_api`, `philfacilities_ingest`, `philfacilities_core`, `philfacilities_mcp` |
| Rust crates | kebab-case | `philfacilities-native` |
| Docs | lowercase, hyphenated, numbered when ordered | `data-model.md`, `0028-smart-search.md` |
| Date-stamped evidence | `YYYY-MM-DD-<slug>` | `2026-12-02-monorepo-reset` |

Folder names describe the product domain. Python import names remain stable to avoid churn; for
example, the folder is `apps/ingestion` and the import package is `philfacilities_ingest`. This is a
documented exception, not an inconsistency to "fix" later.

## 2. File placement

### `apps/website`

- `src/app/**` — routes only. A route file should compose components and fetch data; it should not
  contain large presentational blocks.
- `src/components/<feature>/**` — feature components. `ui/` holds generic primitives only.
- `src/lib/api/**` — all API base-URL, fetch, cache, and error handling. No component constructs an
  API URL by hand.
- `src/lib/env.ts` — the only place that reads `process.env`. Validate at module load and export
  typed values.
- `e2e/**` — Playwright specs named `<feature>.spec.ts`.
- `scripts/**` — website-only build, capture, and responsive-check scripts.
- Never import `philfacilities_api`, `philfacilities_ingest`, `philfacilities_core`, or a database
  driver.

### `apps/ingestion`

- `acquisition/**` — HTTP, conditional requests, storage, manifests, probes, scrapers, OCR helpers.
- `domain/**` — pure identity, matching, fusion, labeling, correction, and normalization logic.
- `sources/adapters/**` — one source adapter per source. `parse -> validate -> normalize` only.
- `sources/connectors/**` — acquisition connectors (URLs, paging, PDF indexes, OSM layers).
- `sources/registry.py`, `registry_data.py`, `catalog.py` — source metadata and registration.
- `pipeline/**` — release preservation, staging, canonical writes, geography, statistics, replay.
- `reporting/**` — source reports, inventory, coverage reports, rebuild reports.
- `commands/**` — Typer command bodies grouped by domain.
- `native.py` — the optional Python wrapper over the Rust extension. Keep the pure-Python fallback.
- `fixtures/**` — deterministic synthetic fixtures and their manifest.
- `rust/**` — the app-local Cargo workspace.
- No source-specific branch belongs in `pipeline/`. A new source registers metadata and an adapter.

### `apps/api`

- `api/**` — one router module per endpoint family. Routers validate input, call services, and
  return response models. No SQL in a router.
- `services/**` — query and response assembly. A service may use `core.db` and `core.domain`.
- `schemas/**` — Pydantic response/request models grouped by domain. Re-export only from
  `schemas/__init__.py` when a stable import surface is useful.
- `config.py`, `db.py`, `errors.py`, `middleware.py`, `pagination.py`, `csv_safety.py` — app-wide
  infrastructure.
- `migrations/**`, `alembic.ini` — the ordered schema history and runner. Migrations import
  `philfacilities_core`; they never import ingestion.
- `mcp_mount.py` — the optional thin host for `packages/mcp`; no MCP tool logic here.
- Never import ingestion, parser, acquisition, or report code.

### `packages/core`

- `domain/**` — pure Python. No SQLAlchemy, FastAPI, Typer, HTTP, or app imports.
- `db/**` — SQLAlchemy models, base metadata, publication predicates, materialized-view names,
  shared search-view SQL.
- No migrations, response schemas, routers, CLI commands, or source adapters. Alembic history stays
  in `apps/api` because that deployable applies it and some migrations depend on API read models.

### `packages/mcp`

- `client.py` — HTTP client to `/v1`.
- `server.py`, `http.py` — stdio and Streamable HTTP transports.
- `tools/**` — curated tools. No endpoint dumps.
- No database driver, no SQLAlchemy, no API import, no second publication gate.

### `packages/api-client`

- `openapi.json` — committed contract, generated from the API.
- `src/schema.ts` — generated TypeScript. Do not hand-edit.
- No runtime business logic.

## 3. Python conventions

- Python 3.12–3.14; use `from __future__ import annotations` in new modules.
- Use type hints on public functions. Mypy coverage expands module by module; do not add a new
  untyped core module.
- Module names are snake_case; classes are PascalCase; constants are UPPER_SNAKE_CASE.
- One module should have one reason to change. Split at domain boundaries, not at arbitrary line
  counts. Treat 600 lines as a warning, not a hard limit for data-heavy mappings.
- Package `__init__.py` re-exports only a documented public surface. Do not use it to hide imports
  or create cycles.
- Prefer explicit imports over wildcard imports.
- Raise domain exceptions or return typed results; do not use bare `except`.
- Keep pure logic in `domain/` free of I/O so it can be tested and, if needed, ported to Rust.

## 4. TypeScript and React conventions

- TypeScript strict mode stays on.
- Files are kebab-case (`facility-atlas.tsx`); exported React components are PascalCase.
- Server components are the default. Add `"use client"` only at the smallest interactive boundary.
- All data fetching goes through `src/lib/api/`. A component may receive data as props but should
  not build a URL.
- No `any` in new code unless an external boundary forces it; isolate and comment if so.
- Formatting belongs in `src/lib/format/`, not inline in multiple components.
- Environment variables are read only in `src/lib/env.ts` (plus Next.js config files).
- Accessibility is part of the definition of done: keyboard path, focus state, labels, and axe
  checks for new interactive UI.

## 5. Tests

| Test kind | Location | Naming |
|---|---|---|
| API contract | `apps/api/tests/contract/` or root `tests/contract/` if it spans the generated client | `test_*.py` |
| API integration | `apps/api/tests/integration/` | `test_*.py` |
| Ingestion unit/parser | `apps/ingestion/tests/` | `test_<subject>.py` |
| Core model/vocabulary | `packages/core/tests/` | `test_<subject>.py` |
| MCP | `packages/mcp/tests/` | `test_*.py` |
| Website end-to-end | `apps/website/e2e/` | `<feature>.spec.ts` |
| Repository invariants | `tests/repo/` | `test_*.py` |
| Cross-app integration | `tests/integration/` | `test_*.py` |

Rules:

- A test belongs to the app or package that owns the behavior under test.
- Root `tests/` is only for behavior that genuinely spans deployed surfaces or checks the repository
  itself (structure, links, import boundaries, generated artifacts).
- Keep the root `conftest.py` as the shared database/test harness until a dedicated testkit package
  is justified. Do not duplicate its fixtures into every app.
- Every new parser, endpoint, or shared vocabulary entry gets a test in the owning app/package.
- A Rust port keeps the Python test suite and adds parity cases from `rust-anything record`.

## 6. Scripts

| Script kind | Location |
|---|---|
| API benchmark, probe, example capture | `apps/api/scripts/` |
| Ingestion benchmark, parser parity, report generation | `apps/ingestion/scripts/` |
| Website capture/responsive checks | `apps/website/scripts/` |
| Repository checks, database backup/restore, deploy/publish | `scripts/` |
| Compose and hosting support | `infra/` |

A root script must work for the repository as a whole. If it only works because the API or ingestion
package is installed, it belongs to that app.

## 7. Configuration and environment

- Python settings use the `PHILFACILITIES_` prefix, except Alembic's `DATABASE_URL`.
- The website uses `API_BASE_URL` on the server and `NEXT_PUBLIC_*` only for values that must reach
  the browser.
- Do not commit secrets. `.env*` is ignored; `.env.example` is the committed template.
- Add new variables to the relevant `.env.example`, the settings class, and the docs in the same
  change.
- Runtime configuration is validated at startup. A missing required value should fail clearly, not
  fall back to a production-looking default.

## 8. Generated files

| File | Generated by | Rule |
|---|---|---|
| `packages/api-client/openapi.json` | `just openapi-export` from the API app | Commit; CI checks drift |
| `packages/api-client/src/schema.ts` | `just typegen` | Commit; never hand-edit |
| `apps/api/migrations/versions/*.py` | Alembic, run from `apps/api` | Commit; one migration per schema change |
| `apps/website/public/vendor/maplibre-gl/**` | `copy-maplibre-worker.mjs` | Ignore |
| `var/reports/**`, `var/raw/**` | Runtime/report commands | Ignore |
| Rust build output | Cargo | Ignore |

## 9. Documentation

- `docs/README.md` is the map. A new guide must be linked there.
- `docs/architecture.md` describes the current layout. Update it in the same change as a move.
- `docs/testing.md` describes where tests live and how to run them.
- `docs/operations/` is for runbooks and dated evidence; do not put new generated reports in `docs/`.
- Add an ADR for a structural decision that future contributors would otherwise re-litigate.
- Historical ADRs and dated evidence are immutable records. Add a supersession note or a new ADR;
  do not rewrite old measurements.
- Run `uv run python scripts/check_markdown_links.py` after any path change.

## 10. Git and workspace hygiene

- One phase per reviewable change set. Do not mix a path move with a behavior change.
- Use `git mv` so history follows the file.
- No build artifacts, caches, virtualenvs, `node_modules`, `.next`, `target`, or local env files in
  commits.
- `.gitignore` must cover `target/`, `**/target/`, `*.so`, `*.pyd`, `*.dylib`, and the existing
  caches.
- Commit `Cargo.lock` inside each app-local Rust workspace. Do not commit a root Cargo lock.
- If a move changes an import, run the owning tests and the import-boundary check before committing.

## 11. Import-boundary rules

These are enforced by `scripts/check_import_boundaries.py` after Phase 3.

| Source | Forbidden imports |
|---|---|
| `apps/website/**` | `philfacilities_api`, `philfacilities_ingest`, `philfacilities_core`, `philfacilities_mcp`, `sqlalchemy`, `psycopg` |
| `apps/ingestion/**` | `philfacilities_api`, `philfacilities_mcp`, `fastapi` |
| `apps/api/**` | `philfacilities_ingest`, `apps.ingestion`, `apps.api` (self-relative imports are fine) |
| `packages/core/philfacilities_core/domain/**` | `sqlalchemy`, `fastapi`, `typer`, `httpx`, app packages |
| `packages/core/**` | `philfacilities_api`, `philfacilities_ingest`, `philfacilities_mcp`, `fastapi`, `typer`, `alembic` |
| `packages/mcp/**` | `philfacilities_api`, `philfacilities_ingest`, `philfacilities_core`, `sqlalchemy`, `psycopg` |

Allowed exceptions must be narrow, documented in the script, and covered by a test. The MCP mount in
`apps/api` is the only cross-package host edge.
