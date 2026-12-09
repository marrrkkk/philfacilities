# 01 — Current-state audit

> **Purpose** — Establish why the reset is needed and what must not break.
> **Method** — Read the repository, docs, tests, and dated evidence; run counts and import searches
> on 2026-12-02 against commit `f1e16c8` plus the current uncommitted work.
> **Rule** — This is a diagnosis, not permission to rewrite behavior.

## 1. Snapshot

| Measure | Value |
|---|---|
| Git HEAD | `f1e16c8` (`chore(web): serve app under /facilities for philapi.tech`) |
| Working tree | 295 porcelain entries; 208 tracked files modified; untracked app, test, script, and crate directories |
| Python under `apps/` | ~79,733 lines, including tests |
| TypeScript/TSX under `apps/web/src` | ~14,538 lines |
| App directories | 4: `apps/web`, `apps/api`, `apps/ingest`, `apps/mcp` |
| Root Rust | `Cargo.toml`, `Cargo.lock`, `target/`, `crates/philfacilities-native` |
| Root Python tests | 36 `tests/test_*.py` files |
| Ingestion package | 47 top-level Python modules, 46 modules directly under `sources/` |
| API package | 21 top-level Python modules, 21 route modules, 11 service modules |
| Documentation | 43 Markdown files under `docs/`, plus root `README.md` and `AGENTS.md` |
| Rust tooling | `rust-anything 5.1.0`, OpenCode MCP and skill registered |

The current working tree is not a clean checkout. It contains a large in-progress refactor that has
already introduced `apps/` and `crates/`. **Do not discard it.** Phase 0 must checkpoint it before any
move.

## 2. Top-level tree today

```text
.
├── apps/
│   ├── api/                    FastAPI + migrations + models + taxonomy + rights
│   ├── ingest/                 Python ETL + sources + pipeline
│   ├── mcp/                    MCP server
│   └── web/                    Next.js
├── crates/
│   └── philfacilities-native/  PyO3 native encoders used only by ingestion
├── packages/
│   └── api-client/             OpenAPI + generated TS schema
├── database/fixtures/          synthetic fixtures used by the ingestion demo command
├── data/sources/               source research inputs
├── docs/                       guides, ADRs, operations evidence
├── infra/                      Compose
├── scripts/                    mixed API, ingestion, and repository scripts
├── tests/                      mixed API, ingestion, and repository tests
├── bin/                        Heroku post-compile hook
├── var/                        generated reports and raw releases
├── Cargo.toml                  root workspace with one member
├── Cargo.lock
├── package.json
├── pnpm-workspace.yaml
├── pyproject.toml
└── target/                     root Cargo build output
```

The target tree is in [02-target-architecture.md](02-target-architecture.md).

## 3. Findings

### F1 — The app set does not match the requested three apps

Current: `web`, `api`, `ingest`, `mcp`.

Requested: `website`, `ingestion`, `api`.

The mismatch is not only naming. `apps/mcp` is a separate deployable package, but the API also
depends on it and mounts it at `/mcp`. That makes the API package depend on a fourth "app" while the
requested layout has only three app directories. The plan resolves this by moving MCP to
`packages/mcp` and keeping the API mount as a thin integration point.

Evidence:

```text
apps/web
apps/api
apps/ingest
apps/mcp
```

### F2 — A root Cargo workspace owns an ingestion-only crate

`Cargo.toml` at the repository root is:

```toml
[workspace]
members = ["crates/philfacilities-native"]
resolver = "2"
```

`philfacilities-native` is imported only by ingestion's `native.py` wrapper. A root workspace and a
root `target/` make Rust look like a repository-wide concern when it is an app-local performance
detail. The root `Cargo.lock` and `target/` also add top-level clutter and are not ignored by the
current `.gitignore`.

### F3 — Ingestion imports the API package in 93 places

The coupling is broad and includes both data definitions and API service internals:

| API module imported by ingestion | Import sites |
|---|---:|
| `philfacilities_api.models` | 62 |
| `philfacilities_api.rights` | 14 |
| `philfacilities_api.taxonomy` | 9 |
| `philfacilities_api.corrections` | 3 |
| `philfacilities_api.uuid7` | 1 |
| `philfacilities_api.publication` | 1 |
| `philfacilities_api.services.mv` | 1 |
| `philfacilities_api.services.coverage_mv` | 1 |
| `philfacilities_api.search_terms_sql` | 1 |
| **Total** | **93** |

This means "ingestion folder is for ingestion only" is not true today: ingesting a source requires
the API distribution to be installed. It also means an API refactor can break ingestion even when
the public API contract has not changed.

The shared pieces are genuine: SQLAlchemy models, taxonomic vocabularies, rights states, publication
predicates, correction field allowlists, UUIDv7, and materialized-view names. They belong in a shared
`packages/core`, not in either app.

### F4 — API and MCP have a package-level dependency in both directions of concern

`apps/api/pyproject.toml` depends on `philfacilities-mcp`, and
`apps/api/philfacilities_api/main.py` imports `mcp_lifespan` and `mount_mcp` from
`philfacilities_api/mcp_mount.py`. The MCP code itself correctly calls only the public HTTP API and
has no database dependency.

The boundary is sound, but the packaging is not: a separate app is embedded in the API process.
Moving MCP to `packages/mcp` keeps the runtime behavior (one process, `/mcp` mount) while making the
dependency direction explicit: `apps/api -> packages/mcp`, never the reverse.

### F5 — Tests and scripts are organized by history, not by owner

- `tests/` contains 36 test files spanning API contract, API integration, ingestion pipeline,
  identity, rights, population, rollback, scheduling, storage, and repository harness checks.
- `apps/ingest/tests/` already contains 52 test files.
- `apps/mcp/tests/` contains 4 test files.
- `apps/web/e2e/` contains the Playwright suite.
- `scripts/` contains 17 files: API benchmarks, ingestion benchmarks, parser parity, database
  backup/restore, public projection, smoke checks, link checks, and deployment helpers.

This makes it hard to answer "what tests belong to this app?" and forces every contributor to know
the whole repository. App-specific tests and scripts should live with their app. Only cross-app
contract/integration tests and repository-level checks should remain at the root.

### F6 — Ingestion is a flat package with very large modules

The ingestion package has 47 modules at its top level. The largest modules are:

| File | Size |
|---|---:|
| `apps/ingest/philfacilities_ingest/rebuild_reports.py` | 147 KB |
| `apps/ingest/philfacilities_ingest/sources/registry_data.py` | 119 KB |
| `apps/ingest/tests/test_parsers.py` | 95 KB |
| `apps/ingest/philfacilities_ingest/pipeline/canonical.py` | 85 KB |
| `apps/ingest/philfacilities_ingest/aggregation.py` | 83 KB |
| `apps/ingest/philfacilities_ingest/matching.py` | 62 KB |
| `apps/ingest/philfacilities_ingest/source_report.py` | 56 KB |

Some size is legitimate: source adapters and report builders contain many field mappings. The
problem is discoverability, not line count alone. Modules should be grouped by responsibility
(`acquisition`, `domain`, `pipeline`, `reporting`, `sources`) so a contributor can find the right
layer without reading the whole package.

### F7 — Root-level configuration mixes three workspaces

One repository currently has:

- a uv workspace rooted at `pyproject.toml` with members `apps/api`, `apps/ingest`, `apps/mcp`;
- a pnpm workspace rooted at `pnpm-workspace.yaml` with `apps/web` and `packages/api-client`;
- a Cargo workspace rooted at `Cargo.toml` with `crates/philfacilities-native`.

Each workspace is valid. The problem is that every workspace reaches into a different top-level
directory convention, and the root `justfile` and CI encode all of them. The reset keeps three
workspace managers but gives each a clear, app-local ownership rule.

### F8 — Deployment and environment paths are mixed into the root

- `Procfile` runs `uvicorn philfacilities_api.main:app`; it is an API deployment file at the root.
- `bin/post_compile` is a Heroku hook at the root.
- `.vercel/` is a website deployment artifact at the root.
- `scripts/build_public_projection.py` and `scripts/verify_public_projection.py` are deployment
  operations, not API request code.
- `apps/web` is mounted under `/facilities`; the public URL must not change when the folder becomes
  `apps/website`.

Some root files must remain at the root because the hosting platform expects them (`Procfile`,
`bin/post_compile`). The plan documents those exceptions instead of pretending they are app code.

### F9 — Documentation paths will drift immediately after any move

There are over 100 references to `apps/web`, `apps/ingest`, `apps/mcp`, and `crates/` across live
docs, README, AGENTS, justfile, pyproject, package metadata, and CI. The docs are unusually good and
are part of the product. A rename without a docs update would make the repository less trustworthy
than it is today.

The plan treats documentation updates as part of every phase, not a cleanup phase at the end.

### F10 — The working tree and build artifacts need hygiene

- `git status --short` reports 295 entries.
- `target/` is untracked and not covered by `.gitignore`.
- `apps/web/.next/`, `apps/web/node_modules/`, `apps/web/test-results/`, and
  `apps/web/playwright-report/` exist locally.
- `__pycache__`, `.pytest_cache`, `.ruff_cache`, and `.mypy_cache` exist at multiple levels.

The reset must not "clean" these with a destructive command while the refactor is uncommitted. Phase 0
checkpoints first; Phase 7 performs a reviewed cleanup.

### F11 — Schema and vocabulary ownership is documented in the wrong place

`docs/README.md` currently says the API owns the database shape and the controlled vocabularies:

- `apps/api/philfacilities_api/models.py`
- `apps/api/philfacilities_api/taxonomy.py`
- `apps/api/philfacilities_api/rights.py`
- Alembic migrations under `apps/api/migrations/versions/`

That is no longer an honest description once ingestion imports those same modules. Moving the models
and vocabularies to `packages/core` makes the documentation match reality: core owns the shared
schema and vocabulary; API and ingestion consume it. Alembic history stays in `apps/api` because the
API deployable applies it and several migrations generate DDL from API read models; moving it would
create a reverse dependency. A new ADR records the layout change; accepted ADRs are not rewritten.

## 4. What is already good and must be preserved

1. **Clear runtime architecture.** The API is read-only, the website consumes the public API, and
   the MCP adapter has no database credentials. The target keeps these boundaries.
2. **A real publication gate.** Public exposure is decided once in code and applied to queries,
   detail, statistics, and downloads. The reset must not fork that logic.
3. **Provenance and null semantics.** Source values, missing-vs-zero, coordinate precision, PSGC
   leading zeros, and synthetic labels are explicit invariants. Structural moves must not touch them.
4. **A committed OpenAPI contract.** `packages/api-client/openapi.json` is generated and checked for
   drift. The reset keeps the contract stable.
5. **A working native fallback pattern.** `philfacilities_ingest/native.py` uses Rust when available
   and pure Python otherwise, with parity tests. This is the model for every future Rust port.
6. **Strong test coverage.** The suite covers parser behavior, idempotency, rights, identity, and the
   API contract. The plan moves tests; it does not discard them.
7. **Dated operational evidence.** Performance and data-repair evidence is retained. The plan adds
   new evidence rather than rewriting old results.

## 5. Performance baseline relevant to the Rust decision

These are measured results already recorded in the repository, not new claims:

| Workload | Recorded result | Source |
|---|---:|---|
| DepEd EBEIS first bulk load (83,218 rows) | 573.0 s after refactor; 3.67x faster than before | [Ingestion performance evidence](../../docs/operations/evidence/2026-11-16-ingest-performance/README.md) |
| HOT/OSM six-layer first write (100,772 parsed) | 914.8 s after refactor; 2.57x faster than before | same |
| EBEIS stale-duplicate reparse | 35.8 s; 7.31x faster than before | same |
| API exact search p95, real snapshot | 1,271 ms | [Search evidence](../../docs/operations/evidence/2026-11-24-search-improvement/README.md) |
| API browse list p95 | 204 ms | same |
| API statistics p95 | 631 ms | same |

Interpretation for Rust:

- Ingestion still spends minutes per large workload. CPU-bound parsing, normalization, row
  projection, and encoding are plausible candidates, but **must be profiled** before porting.
- API search is likely dominated by PostgreSQL planning/execution, not Python. A Rust port of a
  Python scoring function would not fix a 1.2 s database query. Profile first; do not port the API
  request path by default.
- The existing native crate already covers canonical JSON/hash, PostgreSQL COPY frames, EWKB,
  UUIDv7, GeoParquet, XLSX, HTML tables, and PDF helpers. Future work should extend it only where a
  profile shows a gap, not duplicate it.

The full policy is in [05-rust-migration.md](05-rust-migration.md).

## 6. Tooling audit

`rust-anything` was installed from the signed GitHub release `v5.1.0` (the npm registry was not
reachable from this environment), checksum-verified, and installed at
`/home/mark/.local/bin/rust-anything`.

```text
rust-anything 5.1.0
```

`rust-anything setup --agent opencode` added:

- an MCP server entry in `~/.config/opencode/opencode.json`;
- the workflow skill at `~/.config/opencode/skills/rust-anything/SKILL.md`.

`rust-anything doctor` confirms the checks that matter for this repository:

```text
ok  cargo
ok  node
ok  python3
ok  cc
ok  mcp server (28 tools)
ok  sandbox (/usr/sbin/bwrap)
ok  OpenCode mcp
ok  OpenCode skill
```

Other language runtimes (Go, Ruby, Java, Kotlin, PHP, .NET, PowerShell, Swift, Android) are absent;
they are not needed for this Python/TypeScript repository.

`rust-anything analyze` was run on the current tree:

- `apps/ingestion`: 119 source files, 46,838 LOC, 5 coarse units, all `caution`; 49 test files
  import the package directly.
- `apps/api`: 92 source files, 12,025 LOC; the route and app units are `blocked` because FastAPI,
  Starlette, and Uvicorn have no Rust equivalent; only `services/` is a plausible unit and still
  needs profiling.

This confirms the policy: **do not use `analyze --whole-app` or `app lift` for PhilFacilities.**
Use `profile` to find a hot unit, then `bridge`/`record`/`diff`/`gate` on that unit.

## 7. Audit conclusion

The repository does not need a rewrite. It needs a smaller number of real boundaries:

1. Three apps with plain names.
2. One shared core for the schema and vocabularies that both API and ingestion genuinely need.
3. MCP as a package, not a fourth app.
4. Rust inside the app that uses it, not at the root.
5. Tests, scripts, and docs owned by the thing they describe.

The rest of this plan turns those five statements into ordered, reversible changes.
