# 07 — Risks, decisions, assumptions, and non-goals

> **Purpose** — Make the irreversible-looking choices explicit and give each risk a trigger and a
> mitigation.
> **Rule** — These decisions are defaults for execution. Do not re-litigate them unless new evidence
> shows they break a non-negotiable rule in `AGENTS.md`.

## 1. Decisions

### D1 — Exactly three apps

`apps/` contains only `website`, `ingestion`, and `api`. MCP becomes a package because it is a
protocol adapter over the public API, not a fourth product surface. The API may host the MCP HTTP
transport at `/mcp`; that is a deployment choice, not an app boundary.

### D2 — `packages/core` owns shared schema and vocabulary

SQLAlchemy models, taxonomy, rights, publication predicates, correction allowlists, UUIDv7, text
normalization, and materialized-view names live in `packages/core`. API and ingestion both consume
them. This removes the 93 ingestion->API import sites and makes the documented "one source of truth"
true. Alembic history stays in `apps/api` for the reason in D3.

### D3 — Migrations stay with the API deployable

Alembic history remains in `apps/api/migrations`, because the API deployable applies it and several
migrations generate DDL from API read-model definitions (`services/coverage_mv.py`, and before
extraction `search_terms_sql.py`). `packages/core` owns the model metadata and vocabularies;
migrations import `philfacilities_core`, never the reverse. Moving the history into core would either
create a core -> app dependency or require freezing generated SQL, which is a behavior risk with no
boundary benefit.

This still leaves one schema history and one schema owner for the models. The API is the migration
runner, not a second source of truth.

### D4 — MCP is a package, not a fourth app

`packages/mcp` keeps the stdio and Streamable HTTP entry points. The API mount remains a thin
integration file. MCP still has no database driver and no second publication gate, as required by
ADR 0009.

### D5 — Python import package names stay stable

The folder becomes `apps/ingestion`, but the import package remains `philfacilities_ingest` and the
CLI remains `philfacilities-ingest`. Renaming the import package would touch every source adapter,
test, and command for no structural gain. This is documented as a naming exception, not an
inconsistency to clean up later.

The website package does rename to `@philfacilities/website` because it is a workspace package name,
not a Python import, and the change is mechanical.

### D6 — Flat Python package layout, no `src/` move

Python packages stay directly under their app/package directory:

```text
apps/api/philfacilities_api/
apps/ingestion/philfacilities_ingest/
packages/core/philfacilities_core/
packages/mcp/philfacilities_mcp/
```

A `src/` layout is a valid convention, but adding it in the same reset would be a second mechanical
move with no boundary benefit. The plan prioritizes real ownership boundaries over layout fashion.
If the team later wants `src/`, that is a separate, mechanical change.

### D7 — Fixtures move to ingestion

`database/fixtures` becomes `apps/ingestion/fixtures`. Ingestion generates and consumes the
synthetic fixtures; the API and e2e suites use them through the ingestion demo command. Removing the
root `database/` directory removes a one-purpose top-level folder.

### D8 — App-local Rust workspaces

The existing native crate moves under `apps/ingestion/rust/`. Future ports use
`apps/<app>/rust/<crate>` and `rust-anything bridge --out`. There is no root `Cargo.toml`, no root
`Cargo.lock`, no root `target/`, and no root `rust/`.

### D9 — Rust only after profiling

No Rust port starts from a hunch. `rust-anything profile` must show a CPU-bound unit with a
meaningful share of the workload. A port that does not improve the product metric is not shipped.
The full policy is in [05-rust-migration.md](05-rust-migration.md).

### D10 — One phase, one change type

Path-only phases do not change behavior. Ownership phases do not change performance. Rust phases do
not move modules. This is the main defense against an unreviewable diff.

### D11 — Keep the root conftest

The root `conftest.py` remains the shared database/test harness until a dedicated testkit package is
justified. Moving it into one app would force the other app's tests to duplicate destructive database
setup. This is a documented exception to "tests live with their owner."

### D12 — Public contract and URLs are frozen

`/v1`, `/mcp`, `/facilities`, downloads, cursors, error envelopes, and environment prefixes do not
change. A path move that changes a public URL is a failed move.

## 2. Risks

| ID | Risk | Likelihood | Impact | Mitigation | Trigger to stop |
|---|---|---|---|---|---|
| R1 | The 295-entry dirty tree is lost or partially committed | High | High | Phase 0 checkpoint commit/stash with explicit approval; never `git clean` before it | Dirty tree remains after Phase 0 |
| R2 | A path move breaks imports, CI, or deployment | High | Medium | `git mv`, codemod, full suite, link check, deployment dry run | Any test failure caused by an unresolved old path |
| R3 | Ingestion and API coupling is deeper than the 93 import sites | Medium | High | Move domain modules first, then models, then migration imports; run golden replay after each | A new app->app import appears or replay hashes change |
| R4 | Moving models changes the schema or API output | Medium | High | No model edits during the move; compare OpenAPI and a response fixture; migrate a fresh DB | OpenAPI diff or schema diff that is not purely cosmetic |
| R5 | Publication/rights semantics are accidentally forked | Low | Critical | One `core.db.publication` predicate; rights tests; no duplicate predicate in either app | A second publication predicate appears |
| R6 | Test moves lose integration coverage | Medium | High | Keep `--require-integration`; move by owner; root tests only for cross-app; coverage floor | Integration tests skip or coverage drops below the floor |
| R7 | Rust port changes behavior | High | High | `record`/`diff`/`gate`, parity tests, Python fallback, one unit at a time | `diff` not N/N or parity mismatch |
| R8 | Rust port is slower after the bridge | Medium | Medium | `bench`; batch or include callers; keep Python if no end-to-end win | Benchmark regression without a resolved plan |
| R9 | The reset becomes a whole-app Rust rewrite | Medium | High | Explicit non-goals; no `app lift`; only `profile`-selected units | A proposal to port FastAPI, SQLAlchemy, or the website |
| R10 | CI/deploy paths break after renames | Medium | Medium | Phase 5 dedicated to delivery; dry runs; path grep | Workflow or Procfile still references an old path |
| R11 | Docs drift and lose trust | Medium | Medium | Docs updated in every phase; link checker; stale-path audit | Link checker fails or live docs cite old paths |
| R12 | Build artifacts and caches pollute the tree | High | Low | `.gitignore` updates; clean-checkout gate; cleanup only in Phase 7 | `git status` shows `target/`, `.next/`, or caches |
| R13 | Package boundaries add import overhead | Low | Low | Measure import time and request latency; keep core imports lean | A measured regression above 5% |
| R14 | Deployment credentials are unavailable | Medium | Low | Dry-run locally; document the blocked step; do not deploy to production without approval | A required credential is missing |
| R15 | A contributor keeps adding files to old locations | Medium | Medium | `AGENTS.md`, app READMEs, import-boundary check, PR checklist | New file under a removed path |

## 3. Assumptions

These are believed true from the current tree. Validate them in Phase 0/1; if false, adjust the plan
before moving code.

1. The current working-tree refactor is wanted and should be preserved, not discarded.
2. The public deployment remains Heroku for the API and Vercel for the website.
3. MCP remains co-hosted in the API process for the near term; it can be split later without a code
   move.
4. PostgreSQL/PostGIS remains the canonical store; no database engine change is in scope.
5. The website continues to consume the public API through generated types, not a direct database
   connection.
6. Python 3.12–3.14 and Node 22+ remain the supported runtimes.
7. The existing data-integrity and rights rules remain non-negotiable.
8. `rust-anything` remains installed in the developer/CI environment; if CI cannot install it, ports
   are still gated locally and the generated crates are committed.

## 4. Non-goals

- Rewriting the application in Rust.
- Porting FastAPI, SQLAlchemy, PostgreSQL queries, or the Next.js app.
- Changing the public API contract or URLs.
- Changing the database schema, rights rules, publication gate, or data semantics.
- Re-ingesting sources or rewriting historical evidence.
- Redesigning the website or moving it off Next.js.
- Adding new sources or endpoints.
- Splitting MCP into a separate deployment.
- Introducing a new package manager or build system.
- Adopting a `src/` layout, a new test framework, or a new lint stack in this reset.

## 5. Open questions that do not block execution

These can be answered during the phase that needs them:

1. Should the website package be named `@philfacilities/website` or remain `@philfacilities/web`?
   Default: rename for consistency with the folder.
2. Should `packages/core` split into `core-domain` and `core-db` later? Default: keep one package
   with subpackages until a second consumer or a dependency-weight problem justifies a split.
3. Should MCP eventually run as its own deployment? Default: keep the mount; revisit after the
   reset.
4. Should root `tests/` become a `packages/testkit`? Default: keep the root conftest and move only
   cross-app tests.
5. Should the API `services/` be split into domain subpackages? Default: do it only where a service
   module is genuinely multi-domain; do not split for symmetry.

## 6. Review checklist

A reviewer should be able to answer "yes" to all of these before approving a phase:

- Does the diff match the phase's declared change type?
- Are old paths removed from live code, commands, CI, and docs?
- Did any public URL, OpenAPI schema, or data-rights behavior change? If yes, why is that in this
  phase?
- Do the owning tests run, including integration tests?
- Is the new file in the right app/package according to [03-conventions.md](03-conventions.md)?
- Is there a single owner for every shared fact?
- For Rust: did `gate` pass, is the benchmark honest, and is the fallback tested?
- Is the evidence saved and linked?
