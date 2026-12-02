# Appendix — ADR drafts

> **Purpose** — Ready-to-copy records for the two decisions the reset introduces.
> **Rule** — In Phase 4, copy these into `docs/decisions/` with status `Accepted` if the phase is
> approved. Keep the numbers and filenames:
>
> - `0012-repository-layout-and-shared-core.md`
> - `0013-rust-for-measured-hot-paths.md`
>
> Add both rows to `docs/decisions/README.md`. Do not edit ADR 0001; ADR 0012 supersedes its
> repository-layout details.
>
> **When copying into `docs/decisions/`:**
> - rewrite plan references from `../...` to `../../.plan/monorepo-reset/...`;
> - rewrite sibling ADR references to relative filenames such as `0001-monorepo-service-boundaries.md`;
> - rewrite the two evidence links to `../operations/evidence/...`.
> The draft keeps the paths that resolve from this appendix so the plan's own link check passes.

---

## 0012 — Three apps, shared core, and app-local Rust

- **Status:** Proposed (accept in Phase 4)
- **Date:** 2026-12-02
- **Supersedes:** Repository-layout details of ADR 0001 — Monorepo with independently deployable services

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

- [02-target-architecture.md](../02-target-architecture.md)
- [04-migration-plan.md](../04-migration-plan.md)
- [05-rust-migration.md](../05-rust-migration.md)
- ADR 0001 — Monorepo with independently deployable services
- ADR 0009 — MCP is a public-API-only read adapter

---

## 0013 — Rust only for measured hot paths

- **Status:** Proposed (accept in Phase 4)
- **Date:** 2026-12-02

### Context

The repository already has a successful optional native extension (`philfacilities-native`) for
canonical JSON/hash, PostgreSQL COPY frames, EWKB, UUIDv7, GeoParquet, XLSX, HTML tables, and PDF
helpers. It has a pure-Python fallback and parity tests.

Ingestion still takes minutes for large sources (573 s for an 83,218-row EBEIS load, 914.8 s for a
100,772-row OSM load). API search p95 is 1,271 ms, but that is likely dominated by PostgreSQL, not
Python. A broad Rust rewrite would add risk to the data-integrity, rights, and publication rules that
are the product.

The request is explicit: use rust-anything to migrate only code that is slow.

### Decision

Rust is used only for a unit that passes all of these:

1. CPU-bound, not I/O- or database-bound.
2. Deterministic, or with a pinned clock/randomness.
3. Called in a hot loop or over a large batch.
4. At least 20% of a measured stage or p95 (10% of total ingestion wall time), or at least 2x faster
   in isolation for a batch unit.
5. A simple value contract or a small generated wrapper.
6. Tests or recorded cases covering edge cases.
7. A practical Python fallback.

The workflow is:

```text
profile -> brief -> bridge -> record -> port src/port.rs -> build -> diff -> bench -> gate
        -> integrate behind native flag -> parity -> end-to-end benchmark -> evidence
```

Rules:

- `rust-anything analyze` runs per app, never `--whole-app`.
- `bridge` always uses `--out apps/<app>/rust/<crate>`. The default root `rust/` is forbidden.
- `diff` must be N/N. `gate` must pass.
- The port must not be slower on the recorded cases or the end-to-end workload.
- The Python implementation stays for at least one release. `enable`/`disable` or the existing
  try/except native wrapper must restore it.
- No `unsafe` without isolation, a `// SAFETY:` comment, and explicit review.
- Do not port FastAPI, SQLAlchemy, PostgreSQL, migrations, HTTP acquisition, the rights/publication
  gate, identity/merge decisions, Pydantic contract models, the website, or the MCP server.
- A rejected port with evidence is a success.

### Consequences

Positive:

- Performance work is justified by measurements, not enthusiasm.
- The data-integrity and rights paths stay in the language and tests where they are understood.
- The existing native fallback pattern is reused, so a build failure is not an outage.
- Rust output stays inside the app, keeping the root clean.

Negative and costs:

- Profiling, recording, and parity work take longer than a speculative rewrite.
- The Python and Rust paths must both be maintained until retirement.
- A port that only wins in a microbenchmark is rejected, which can feel slow.
- rust-anything must be installed in the developer/CI environment for the port workflow; the
  generated crate and recording are committed.

### Alternatives considered

- **Rewrite the ingestion pipeline in Rust.** Rejected: most time may be I/O, parsing libraries, or
  database writes; the decision rules would be rewritten for no measured reason.
- **Port the API request path.** Rejected: search latency is likely PostgreSQL planning/execution.
  Profile first; do not port a Python scoring function to fix a database query.
- **Use Rust for the website.** Rejected: Next.js is the product surface and has no measured
  CPU-bound bottleneck that justifies it.
- **Keep everything in Python.** Rejected for the measured bulk paths where the existing native crate
  already proves a parity-tested win is possible.

### References

- [05-rust-migration.md](../05-rust-migration.md)
- [06-quality-gates.md](../06-quality-gates.md)
- [Phase 6](../plans/phase-6-rust.md)
- [Ingestion performance evidence](../../../docs/operations/evidence/2026-11-16-ingest-performance/README.md)
- [Search improvement evidence](../../../docs/operations/evidence/2026-11-24-search-improvement/README.md)

---

## Index rows

Add to `docs/decisions/README.md`:

```markdown
| ADR | Decision | Status |
|---|---|---|
| `0012` | Three apps, shared core, and app-local Rust | Accepted |
| `0013` | Rust only for measured hot paths | Accepted |
```
