# 02 — Target architecture

> **Purpose** — Define the destination precisely enough that a move can be checked mechanically.
> **Scope** — Repository layout, package ownership, dependency direction, and runtime boundaries.
> **Constraint** — Exactly three apps. No root crates. Shared code belongs in packages.

## 1. Design rules

1. **An app is a deployable or runnable product surface.** Apps are `website`, `ingestion`, and
   `api`. An app owns its entry points, its tests, its scripts, and any native extensions it uses.
2. **A package is shared code consumed by apps or external clients.** Packages are `core`, `mcp`,
   and `api-client`. A package may be deployable (MCP) but it is not one of the three product apps.
3. **Dependencies point inward to packages, never sideways between apps.**

   ```text
   website  ->  @philfacilities/api-client (types only)  ->  HTTP API
   api      ->  core
   api      ->  mcp (optional mount)
   ingestion->  core
   mcp      ->  HTTP API only
   core     ->  SQLAlchemy / PostGIS (no app imports)
   ```

   Forbidden: `api -> ingestion`, `ingestion -> api`, `mcp -> api` (as a Python import),
   `core -> api/ingestion/mcp`, `website -> any Python package`.

4. **A shared fact has one owner.** Models, taxonomy, rights, publication predicates,
   correction allowlists, UUIDv7, and materialized-view names live in `core`. The API and ingestion
   import them; neither re-exports or forks them.
5. **Rust is app-local.** The only Rust workspaces are `apps/ingestion/rust` and, if profiling ever
   justifies it, `apps/api/rust`. There is no repository-root Rust workspace.
6. **The public contract does not move.** `/v1`, `/mcp`, `/facilities`, downloads, cursors, error
   envelopes, and environment variable prefixes keep their current behavior.

## 2. Target tree

```text
.
├── apps/
│   ├── website/
│   │   ├── src/
│   │   │   ├── app/                     Next.js routes only
│   │   │   ├── components/
│   │   │   │   ├── atlas/               facility atlas feature
│   │   │   │   ├── data/                data and dictionary pages
│   │   │   │   ├── directory/           directory search and results
│   │   │   │   ├── facility/            facility profile
│   │   │   │   ├── layout/              shell, nav, footer
│   │   │   │   ├── map/                 MapLibre components
│   │   │   │   ├── methodology/         methodology page sections
│   │   │   │   ├── sources/             source pages
│   │   │   │   └── ui/                  generic primitives
│   │   │   ├── lib/
│   │   │   │   ├── api/                 API client wrapper and fetch policy
│   │   │   │   ├── format/              display formatting
│   │   │   │   └── env.ts               validated public/runtime env
│   │   │   └── styles/                  tokens and global CSS (if split from app)
│   │   ├── e2e/                         Playwright specs
│   │   ├── public/
│   │   ├── scripts/                     website-only build/capture scripts
│   │   ├── package.json
│   │   ├── next.config.*
│   │   └── tsconfig.json
│   ├── ingestion/
│   │   ├── philfacilities_ingest/
│   │   │   ├── acquisition/             HTTP, conditional requests, raw store, manifests
│   │   │   ├── domain/                  identity, matching, fusion, taxonomy labels, corrections
│   │   │   ├── sources/
│   │   │   │   ├── registry.py
│   │   │   │   ├── registry_data.py
│   │   │   │   ├── catalog.py
│   │   │   │   ├── adapters/            one module per source
│   │   │   │   └── connectors/          acquisition connectors
│   │   │   ├── pipeline/                release, staging, canonical, geography, stats, replay
│   │   │   ├── reporting/               source reports, inventory, rebuild reports
│   │   │   ├── commands/                Typer command groups
│   │   │   ├── native.py                optional Python wrapper over the Rust extension
│   │   │   ├── cli.py
│   │   │   ├── config.py
│   │   │   └── contracts.py
│   │   ├── tests/
│   │   ├── fixtures/                    deterministic synthetic fixtures and manifest
│   │   ├── scripts/                     ingestion benchmarks, parity, report generation
│   │   ├── rust/
│   │   │   ├── Cargo.toml               app-local workspace
│   │   │   ├── Cargo.lock               committed
│   │   │   └── philfacilities-native/   existing PyO3 crate
│   │   └── pyproject.toml
│   └── api/
│       ├── philfacilities_api/
│       │   ├── api/                     one router module per endpoint family
│       │   ├── services/                query, search, statistics, coverage services
│       │   ├── schemas/                 response models, split by domain
│       │   ├── config.py
│       │   ├── db.py
│       │   ├── errors.py
│       │   ├── middleware.py
│       │   ├── pagination.py
│       │   ├── csv_safety.py
│       │   ├── examples.py
│       │   ├── scalar_theme.py
│       │   ├── mcp_mount.py             thin optional mount of packages/mcp
│       │   └── main.py
│       ├── migrations/                  Alembic history (applied by the API deployable)
│       ├── alembic.ini
│       ├── tests/
│       ├── scripts/                     API benchmark, probe, example capture
│       └── pyproject.toml
├── packages/
│   ├── core/
│   │   ├── philfacilities_core/
│   │   │   ├── domain/
│   │   │   │   ├── taxonomy.py
│   │   │   │   ├── rights.py
│   │   │   │   ├── corrections.py
│   │   │   │   ├── text.py              normalization and SQL folding
│   │   │   │   └── uuid7.py
│   │   │   ├── db/
│   │   │   │   ├── base.py
│   │   │   │   ├── models/              split by schema domain
│   │   │   │   ├── publication.py       SQL predicates over models + rights
│   │   │   │   ├── materialized_views.py
│   │   │   │   └── search_terms.py      shared MV name/SQL
│   │   │   └── __init__.py
│   │   ├── tests/
│   │   └── pyproject.toml
│   ├── mcp/
│   │   ├── philfacilities_mcp/
│   │   │   ├── client.py
│   │   │   ├── http.py
│   │   │   ├── server.py
│   │   │   ├── settings.py
│   │   │   ├── instructions.py
│   │   │   └── tools/
│   │   ├── tests/
│   │   └── pyproject.toml
│   └── api-client/
│       ├── openapi.json
│       ├── src/schema.ts
│       └── package.json
├── data/                                source research inputs, read-only
├── docs/                                guides, ADRs, operations/evidence
├── infra/                               Compose and deployment support
├── scripts/                             repository-level checks/operations only
├── tests/                               cross-app contract/integration/repository tests only
├── var/                                 generated reports/raw releases (gitignored)
├── .github/
├── AGENTS.md
├── README.md
├── justfile
├── package.json
├── pnpm-workspace.yaml
├── pyproject.toml
├── uv.lock
└── pnpm-lock.yaml
```

## 3. Ownership matrix

| Path | Owns | May import | Must not import |
|---|---|---|---|
| `apps/website` | Routes, UI, browser/server API calls | `@philfacilities/api-client`, public HTTP API | Python packages, PostgreSQL, ingestion internals |
| `apps/ingestion` | Acquisition, parsing, validation, matching, fusion, releases, reports | `philfacilities_core` | `philfacilities_api`, `philfacilities_mcp`, FastAPI |
| `apps/api` | HTTP contract, query/response services, middleware, OpenAPI, Alembic history | `philfacilities_core`, `philfacilities_mcp` (optional mount) | `philfacilities_ingest`, acquisition or parser code |
| `packages/core` | Shared schema, vocabularies, publication predicates | SQLAlchemy, GeoAlchemy, stdlib | FastAPI, Typer, HTTP clients, Alembic, any app package |
| `packages/mcp` | Read-only MCP tools and transports over HTTP | HTTP client, MCP SDK | Any app package, SQLAlchemy, database driver |
| `packages/api-client` | OpenAPI document and generated TS schema | OpenAPI generator | App runtime code |

The MCP mount is the only intentional `api -> mcp` edge. It is a hosting decision, not a data
dependency. MCP still calls the public API over HTTP; it does not import API code.

## 4. Runtime flows after the reset

### Ingestion

```text
official source / permitted API
  -> apps/ingestion acquisition
  -> apps/ingestion source adapter (parse -> validate -> normalize)
  -> apps/ingestion pipeline
  -> packages/core models + publication predicates
  -> PostgreSQL/PostGIS
  -> raw releases in var/raw or object storage
```

### API

```text
PostgreSQL/PostGIS
  -> packages/core models + publication predicates
  -> apps/api query/response services
  -> FastAPI /v1
  -> downloads, statistics, coverage, OpenAPI
```

### Website and MCP

```text
apps/website  -> @philfacilities/api-client types -> /v1
packages/mcp  -> HTTP client -> /v1
```

Neither client reads PostgreSQL, imports ingestion, or reimplements the publication gate.

## 5. Why `packages/core` is necessary

A strict "three folders only" reading could put shared models in the API and keep ingestion
importing them. That fails three tests:

1. **Ownership** — ingestion would still depend on the API distribution to run.
2. **Boundary** — a change to an API response module could break ingestion.
3. **Documentation** — the docs would keep claiming the API owns a schema that ingestion writes.

`packages/core` is the smallest honest shared unit. It contains no HTTP, no CLI, and no app
orchestration. It can be tested on its own and both apps consume the same definitions.

The `domain/` and `db/` subpackages are intentional:

- `core.domain` is pure Python: taxonomy, rights, correction allowlist, text normalization, UUIDv7.
  It must not import SQLAlchemy.
- `core.db` owns SQLAlchemy models, publication predicates, and materialized-view helpers. It may
  import `core.domain`.

This lets a parser or a test use the vocabulary without loading the ORM.

### 5.1 Why Alembic stays in `apps/api`

The API deployable applies migrations, and several historical migrations generate their DDL from
API read-model definitions (`services/coverage_mv.py`, `search_terms_sql.py`). Moving the migration
history into `packages/core` would make core import app code or force a large, behavior-risky freeze
of generated SQL. Instead:

- `packages/core` owns the model metadata, vocabularies, and shared view definitions;
- `apps/api/migrations` owns the ordered history and the runner;
- migrations import `philfacilities_core`, never the reverse.

This is a one-way `apps/api -> packages/core` edge and keeps a single schema history.

## 6. Why MCP is a package, not a fourth app

MCP is a read-only protocol adapter. It is deployed in two ways: stdio for local clients and
Streamable HTTP at `/mcp` for hosted clients. The API currently co-hosts the HTTP transport to save a
second always-on process. Making MCP a package:

- keeps the requested three-app layout;
- makes the `api -> mcp` host dependency explicit;
- preserves the ADR 0009 boundary (public API only, no database, no second rights gate);
- lets MCP tests and entry points stay together without pretending it is a product app.

If MCP later becomes a standalone deployment, no code move is needed; only the deployment manifest
changes.

## 7. Renames and path changes

| Current | Target | Kind |
|---|---|---|
| `apps/web` | `apps/website` | Move + package rename |
| `apps/ingest` | `apps/ingestion` | Move; Python import package stays `philfacilities_ingest` |
| `apps/mcp` | `packages/mcp` | Move to package; import package stays `philfacilities_mcp` |
| `crates/philfacilities-native` | `apps/ingestion/rust/philfacilities-native` | Move into app-local Cargo workspace |
| `apps/api/migrations` | `apps/api/migrations` | Keep; update imports to `philfacilities_core` |
| `apps/api/alembic.ini` | `apps/api/alembic.ini` | Keep; the API deployable runs migrations |
| `apps/api/philfacilities_api/models.py` | `packages/core/philfacilities_core/db/models/` | Move + split by schema domain |
| `apps/api/philfacilities_api/taxonomy.py` | `packages/core/philfacilities_core/domain/taxonomy.py` | Move |
| `apps/api/philfacilities_api/rights.py` | `packages/core/philfacilities_core/domain/rights.py` | Move |
| `apps/api/philfacilities_api/publication.py` | `packages/core/philfacilities_core/db/publication.py` | Move; it is a SQL predicate over models |
| `apps/api/philfacilities_api/corrections.py` (allowlist) | `packages/core/philfacilities_core/domain/corrections.py` | Split vocabulary from application |
| `apps/api/philfacilities_api/uuid7.py` | `packages/core/philfacilities_core/domain/uuid7.py` | Move |
| `apps/api/philfacilities_api/text_normalization.py` | `packages/core/philfacilities_core/domain/text.py` | Move |
| `apps/api/philfacilities_api/search_terms_sql.py` | `packages/core/philfacilities_core/db/search_terms.py` | Move shared MV SQL |
| `apps/api/philfacilities_api/services/mv.py` | `packages/core/philfacilities_core/db/materialized_views.py` | Move shared refresh helper |
| `apps/api/philfacilities_api/services/coverage_mv.py` (MV name only) | `packages/core/philfacilities_core/db/materialized_views.py` | Extract name; API keeps view builder |
| `database/fixtures` | `apps/ingestion/fixtures` | Move to the app that generates and uses them |

Historical ADRs and dated evidence may keep old paths. Live guides, commands, CI, and code must not.

## 8. What stays at the repository root

Some files are root-level by convention or platform requirement. These are allowed:

| Root item | Reason |
|---|---|
| `AGENTS.md`, `README.md`, `LICENSE`, `NOTICE`, `SECURITY.md`, `CONTRIBUTING.md`, `DATA-LICENSES.md` | Repository-level documentation and policy |
| `pyproject.toml`, `uv.lock` | uv workspace definition and lockfile |
| `package.json`, `pnpm-workspace.yaml`, `pnpm-lock.yaml` | pnpm workspace definition and lockfile |
| `justfile` | Developer command facade |
| `Procfile`, `bin/post_compile` | Heroku build/run contract |
| `.github/` | CI and repository automation |
| `data/` | Canonical source research inputs, not app code |
| `docs/`, `infra/`, `scripts/`, `tests/`, `var/` | Repository support, as defined above |

Forbidden at the root after the reset:

```text
crates/
Cargo.toml
Cargo.lock
target/
rust/
```

App-local Rust workspaces under `apps/*/rust/` are the only Rust roots.
