# PhilFacilities monorepo reset

> **Status** — Executed 2026-12-02. Structural commit `45fb666`; final code commit `ab088b6` (G7 clean-checkout gate fully green).
> **Date** — 2026-12-02.
> **Baseline** — commit `f1e16c8` plus a large uncommitted workspace refactor, checkpointed as `e5c3b835`.
> **Tooling** — `rust-anything 5.1.0`, installed and registered with OpenCode.

## Objective

Turn the current tree into a deliberately boring monorepo:

```text
apps/
  website/      the Next.js website and nothing else
  ingestion/    acquisition, parsing, validation, matching, fusion, publication, reports
  api/          the FastAPI read API and nothing else
packages/
  core/         shared domain vocabulary, SQLAlchemy models, publication predicates
  mcp/          read-only MCP adapter over the public API
  api-client/   committed OpenAPI document and generated TypeScript types
```

Hard constraints:

1. Exactly three directories under `apps/`: `website`, `ingestion`, `api`.
2. No `crates/` directory at the repository root.
3. No root `Cargo.toml`, root `Cargo.lock`, or root `target/`.
4. Rust lives only inside the app that uses it, under `apps/<app>/rust/`.
5. Shared code moves to `packages/`; apps never import another app.
6. Rust is used only for measured, CPU-bound hot paths. This is not a whole-app Rust rewrite.
7. The data-integrity, rights, publication, and provenance rules in `AGENTS.md` do not change.

## Why this plan exists

The repository already describes itself as a monorepo, and large parts of the structure are good.
The problem is that the boundaries are only partially real:

- There are four app directories (`apps/web`, `apps/api`, `apps/ingest`, `apps/mcp`), not three.
- Ingestion imports the API package at 93 sites for models, vocabularies, and publication rules.
- The API depends on the MCP package and mounts it inside the API process.
- A root Cargo workspace and `crates/` exist for a crate that is only used by ingestion.
- Root tests and root scripts mix app-specific work with repository-level work.
- The ingestion package has 47 modules at its top level, and several very large modules.

The full evidence is in [01-audit.md](01-audit.md).

## Target in one screen

```text
.
├── apps/
│   ├── website/                  Next.js: routes, components, browser-facing code
│   ├── ingestion/                Python ETL + app-local Rust native extensions
│   │   └── rust/                 Cargo workspace, no root crates
│   └── api/                      FastAPI: routers, services, response schemas
├── packages/
│   ├── core/                     shared schema, taxonomy, rights, publication predicates
│   ├── mcp/                      MCP server package (stdio + Streamable HTTP)
│   └── api-client/               OpenAPI + generated TypeScript schema
├── data/                         source research inputs (read-only product data)
├── docs/                         guides, ADRs, operations evidence
├── infra/                        Compose and deployment support
├── scripts/                      repository-level checks and operations only
├── tests/                        cross-app contract/integration/repository tests only
├── var/                          generated reports and raw releases (gitignored)
├── .github/
├── AGENTS.md
├── README.md
├── justfile
├── package.json
├── pnpm-workspace.yaml
├── pyproject.toml
└── uv.lock
```

There is intentionally no root `Cargo.toml`, no `crates/`, and no root `target/`.

## Documents

| Document | What it answers |
|---|---|
| [MASTER_PROMPT.md](MASTER_PROMPT.md) | Copy-paste prompt that drives the whole reset and links every plan |
| [01-audit.md](01-audit.md) | What is messy now, with measured evidence |
| [02-target-architecture.md](02-target-architecture.md) | Exact target tree, ownership, and dependency rules |
| [03-conventions.md](03-conventions.md) | Naming, file placement, tests, config, docs, and generated files |
| [04-migration-plan.md](04-migration-plan.md) | Phase sequence, commit strategy, rollback, and evidence capture |
| [05-rust-migration.md](05-rust-migration.md) | Rust policy, candidate selection, rust-anything workflow, and gates |
| [06-quality-gates.md](06-quality-gates.md) | Commands and acceptance criteria for every phase |
| [07-risk-register.md](07-risk-register.md) | Risks, mitigations, decisions, assumptions, and non-goals |
| [appendices/file-move-map.md](appendices/file-move-map.md) | Old path to new path mapping |
| [appendices/command-map.md](appendices/command-map.md) | Old command to new command mapping |
| [appendices/adr-drafts.md](appendices/adr-drafts.md) | Draft ADR 0012 (layout) and ADR 0013 (Rust policy) |

## Plans

| Phase | Plan | Goal | Exit gate |
|---|---|---|---|
| 0 | [Baseline](plans/phase-0-baseline.md) | Freeze, measure, and make the current tree reproducible | Clean checkpoint, baseline reports saved, no code moves |
| 1 | [Structure](plans/phase-1-structure.md) | Rename apps, move MCP to packages, remove root crates, move fixtures | Three apps, no root Cargo, all tests pass with path-only changes |
| 2 | [Shared core](plans/phase-2-core.md) | Extract models, vocabularies, and publication rules | Ingestion no longer imports the API package; migrations still run |
| 3 | [Boundaries](plans/phase-3-boundaries.md) | Reorganize app internals, tests, and scripts; enforce import rules | Import-boundary check passes; no app imports another app |
| 4 | [Conventions](plans/phase-4-conventions.md) | Apply file, naming, config, and documentation conventions | Convention audit passes; docs links resolve |
| 5 | [CI and deploy](plans/phase-5-ci-deploy.md) | Update CI, Heroku, Vercel, native builds, and commands | CI green and deployment dry runs succeed |
| 6 | [Rust](plans/phase-6-rust.md) | Port only measured hot paths with rust-anything | Every port passes `gate`, parity, benchmark, and rollback checks |
| 7 | [Final](plans/phase-7-final.md) | Remove leftovers, verify invariants, and close the plan | Final checklist and evidence complete |

Phase 1 is path-only. Phase 2 is ownership-only. Phase 6 is the only phase allowed to change
performance-critical behavior, and only one unit at a time.

## How to use this plan

1. Read [MASTER_PROMPT.md](MASTER_PROMPT.md) first. It is written for a fresh agent session and
   links every document below it.
2. Execute phases in order. Do not start Phase 2 before Phase 1's exit gate passes.
3. One phase is one reviewable change set. Do not mix a rename, a module extraction, and a Rust
   port in the same commit.
4. Save command output under `var/reports/monorepo-reset/` and durable evidence under
   `docs/operations/evidence/`.
5. Stop and report if the working tree is dirty at Phase 0 or if a data-integrity test changes
   behavior unexpectedly.

## Definition of done for the reset

The reset is done only when all of the following are true:

- `apps/` contains exactly `website`, `ingestion`, and `api`.
- `crates/`, root `Cargo.toml`, root `Cargo.lock`, and root `target/` do not exist.
- `apps/ingestion` does not import `philfacilities_api`.
- `apps/api` does not import `philfacilities_ingest`.
- `packages/mcp` does not import either app or any database driver.
- `packages/core` does not import FastAPI, Typer, HTTP clients, or any app package.
- The website has no Python or database dependency.
- `uv sync --all-packages`, `pnpm install --frozen-lockfile`, `just check`, the full integration
  suite, the native tests, and the web build all pass.
- Every Rust port has a passing `rust-anything gate`, a benchmark that is not slower, a Python
  fallback, parity tests, and dated evidence.
- `docs/README.md`, `docs/architecture.md`, `AGENTS.md`, `README.md`, and every command reference
  point at the new paths.
- The final tree contains no generated build artifacts and no stale old-path references outside
  historical ADRs and dated evidence.

## Scope

In scope: repository structure, package boundaries, import direction, test placement, scripts,
commands, CI, deployment paths, documentation, and measured Rust ports.

Out of scope: new sources, new API features, data re-ingestion, rights decisions, UI redesign,
database schema changes, and a whole-application Rust rewrite.
