# 0012 — Three apps, shared core, and app-local Rust

- **Status:** Accepted
- **Date:** 2026-12-02
- **Supersedes:** Repository-layout details of [ADR 0001](0001-monorepo-service-boundaries.md) — Monorepo with independently deployable services

### Context

The repository is a monorepo, but its boundaries are only partially real. It has four app
directories (`web`, `api`, `ingest`, `mcp`), a root Cargo workspace with one ingestion-only crate, and
93 import sites where ingestion imports the API package for models, vocabularies, rights, and
publication predicates. The documentation describes the API as the owner of a schema that ingestion
also writes.

The requested layout is three product apps:

- a website that only presents data;
- an ingestion pipeline that acquires, validates, and publishes data;
- an API that only serves the public contract.

Shared facts need one owner that is neither app. MCP is a read-only protocol adapter over the public
API, not a fourth product surface. Rust is a performance tool for measured hot paths, not an
application language for this repository.

### Decision

1. `apps/` contains exactly three apps:

   ```text
   apps/website    Next.js
   apps/ingestion  Python ETL + app-local Rust
   apps/api        FastAPI
   ```

2. Shared code lives in `packages/`:

   ```text
   packages/core        SQLAlchemy models, taxonomy, rights, publication predicates, corrections,
                        text normalization, UUIDv7, shared materialized-view helpers
   packages/mcp         read-only MCP adapter over the public HTTP API
   packages/api-client  committed OpenAPI document and generated TypeScript
   ```

3. Dependencies point inward:

   ```text
   apps/website   -> packages/api-client -> public HTTP API
   apps/api       -> packages/core
   apps/api       -> packages/mcp (optional mount only)
   apps/ingestion -> packages/core
   packages/mcp   -> public HTTP API only
   packages/core  -> SQLAlchemy/PostGIS; no app, HTTP, or CLI dependency
   ```

   No app imports another app.

4. Alembic history stays in `apps/api/migrations`. The API deployable applies migrations, and several
   migrations generate DDL from API read-model definitions. `packages/core` owns the model metadata;
   migrations import `philfacilities_core`, never the reverse.

5. Rust is app-local:

   ```text
   apps/ingestion/rust/    existing PyO3 crate and future ingestion ports
   apps/api/rust/          only if an API profile justifies a port
   ```

   There is no root `crates/`, root `Cargo.toml`, root `Cargo.lock`, root `target/`, or root `rust/`.

6. Python import package names stay stable (`philfacilities_api`, `philfacilities_ingest`,
   `philfacilities_mcp`) even when the workspace folder is renamed. The folder and the import package
   are allowed to differ; the exception is documented in each app README.

7. The public contract does not change: `/v1`, `/mcp`, `/facilities`, downloads, cursors, error
   envelopes, environment prefixes, database schema, and rights decisions stay as they are.

### Consequences

Positive:

- Ingestion no longer depends on the API distribution to run.
- API changes cannot break ingestion through a shared import that was never a public contract.
- The schema and vocabularies have one honest owner.
- MCP remains a package and can become a separate deployment without a code move.
- Rust build output is owned by the app that uses it; the repository root stays clean.
- New contributors can answer "where does this file go?" from the layout alone.

Negative and costs:

- One mechanical migration touches roughly 139 import sites and many paths.
- The model module splits into several files; import discipline is required to avoid cycles.
- `packages/core` adds a distribution and a dependency edge to both apps.
- Migrations remain in the API app, so the schema is not fully self-contained in core. This is a
  deliberate trade to avoid a core -> app dependency.
- The reset is a large diff and must be landed in phases.

### Alternatives considered

- **Keep models in the API and let ingestion import them.** Rejected: it preserves the app -> app
  dependency and the false ownership.
- **Move migrations to core.** Rejected: several migrations generate SQL from API read-model code;
  moving them would force core to import the API or freeze generated SQL.
- **Make MCP a fourth app.** Rejected by the three-app constraint; a package preserves the runtime
  boundary without a fourth product surface.
- **A root Rust workspace.** Rejected: Rust is an app-local performance detail, not a repository-wide
  product.
- **A wholesale Rust rewrite.** Rejected: the product is Python/TypeScript and the measured hot paths
  are narrow.

### References

- [02-target-architecture.md](../../.plan/monorepo-reset/02-target-architecture.md)
- [04-migration-plan.md](../../.plan/monorepo-reset/04-migration-plan.md)
- [05-rust-migration.md](../../.plan/monorepo-reset/05-rust-migration.md)
- [ADR 0001](0001-monorepo-service-boundaries.md) — Monorepo with independently deployable services
- [ADR 0009](0009-mcp-server-boundary.md) — MCP is a public-API-only read adapter
