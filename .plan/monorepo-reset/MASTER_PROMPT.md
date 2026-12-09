# Master prompt — PhilFacilities monorepo reset

> **How to use** — Start a fresh agent session in the repository root and paste the fenced prompt
> below. It is self-contained: it states the goal, the hard constraints, the reading order, the
> execution order, and the stop conditions. Every document it references is in this directory.
>
> **Do not** paste only the first paragraph. The constraints and stop conditions are part of the
> prompt.

## Prompt

```text
You are working in the PhilFacilities repository at /home/mark/code/projects/philfacilities.

GOAL
Restructure this repository into a clean monorepo with exactly three apps:
  apps/website    the Next.js website and nothing else
  apps/ingestion  acquisition, parsing, validation, matching, fusion, publication, reports
  apps/api        the FastAPI read API and nothing else
Shared code moves to packages/. There must be no crates/ directory at the repository root, no root
Cargo.toml, no root Cargo.lock, and no root target/. Rust is used only for measured slow paths via
rust-anything; this is not a whole-app Rust rewrite.

HARD CONSTRAINTS
1. Exactly three directories under apps/: website, ingestion, api.
2. No crates/ at the repository root. No root Cargo workspace. No root rust/ directory.
3. Rust lives only under apps/<app>/rust/. The existing crate moves to
   apps/ingestion/rust/philfacilities-native.
4. Dependency direction: apps -> packages, never app -> app. apps/ingestion must not import
   philfacilities_api. apps/api must not import philfacilities_ingest. packages/mcp calls the public
   HTTP API only. packages/core imports no app and no web framework.
5. Preserve all data-integrity, rights, publication, provenance, and null-semantics rules in
   AGENTS.md. Do not change the public API contract, URLs, database schema, or rights decisions.
6. Do not discard the current uncommitted work. Phase 0 checkpoints it first.
7. One phase per reviewable change set. Never mix a rename with a behavior change. Never mix two
   Rust ports in one gate.
8. Read the authoritative source before editing. Do not guess paths, tokens, vocabularies, or
   commands.
9. Rust ports require profile evidence, record, diff N/N, gate, benchmark, parity tests, the Python
   fallback, and dated evidence. "It might be faster" is not evidence.

READ FIRST, IN THIS ORDER
1. .plan/monorepo-reset/README.md                  objective, definition of done, document index
2. .plan/monorepo-reset/03-conventions.md          where every kind of file belongs
3. .plan/monorepo-reset/02-target-architecture.md  exact target tree and ownership matrix
4. .plan/monorepo-reset/01-audit.md                current-state evidence and what must not break
5. .plan/monorepo-reset/04-migration-plan.md       phase sequence, commit strategy, rollback
6. .plan/monorepo-reset/06-quality-gates.md        commands and acceptance criteria
7. .plan/monorepo-reset/07-risk-register.md        decisions, risks, assumptions, non-goals
8. .plan/monorepo-reset/05-rust-migration.md       Rust policy and rust-anything workflow
9. .plan/monorepo-reset/appendices/file-move-map.md
10. .plan/monorepo-reset/appendices/command-map.md
11. .plan/monorepo-reset/appendices/adr-drafts.md

Then read the repository's own rules: AGENTS.md, docs/README.md, docs/architecture.md,
docs/getting-started.md, docs/testing.md, and docs/data-policy.md.

EXECUTE THE PHASES IN ORDER
Phase 0  .plan/monorepo-reset/plans/phase-0-baseline.md
Phase 1  .plan/monorepo-reset/plans/phase-1-structure.md
Phase 2  .plan/monorepo-reset/plans/phase-2-core.md
Phase 3  .plan/monorepo-reset/plans/phase-3-boundaries.md
Phase 4  .plan/monorepo-reset/plans/phase-4-conventions.md
Phase 5  .plan/monorepo-reset/plans/phase-5-ci-deploy.md
Phase 6  .plan/monorepo-reset/plans/phase-6-rust.md
Phase 7  .plan/monorepo-reset/plans/phase-7-final.md

Each phase has an exit gate. Do not start the next phase until the current gate passes and its
output is saved. If a phase cannot pass, stop and report; a blocked phase is a valid outcome.

WORKING METHOD
- Phase 0: create a checkpoint commit or approved stash, run the baseline commands, save output under
  var/reports/monorepo-reset/phase-0/, and record the checkpoint hash. Do not move files.
- Phase 1: path-only moves. Use git mv. Update workspace files, imports, commands, live docs, and CI
  in the same change. No logic changes.
- Phase 2: create packages/core. Move taxonomy, rights, publication predicates, corrections
  allowlist, text normalization, UUIDv7, SQLAlchemy models, and shared materialized-view helpers.
  Keep Alembic in apps/api and update its imports to philfacilities_core. Update all ingestion and API imports. Keep the API response contract
  byte-identical.
- Phase 3: reorganize app internals by responsibility, move app-specific tests and scripts to their
  owner, and add scripts/check_import_boundaries.py plus its test.
- Phase 4: apply naming, placement, config, README, command, and documentation conventions.
- Phase 5: update CI, Heroku, Vercel, native build, publish workflow, and deployment dry runs.
- Phase 6: profile first, then one Rust unit at a time through
  bridge -> record -> port src/port.rs -> build -> diff -> bench -> gate. Use
  --out apps/<app>/rust/<crate>. Never let rust-anything write a root rust/ directory.
- Phase 7: remove reviewed leftovers, run the clean-checkout gate, verify the structural invariants,
  and close the evidence index.

QUALITY BARS
- uv sync --all-packages; pnpm install --frozen-lockfile
- just check; uv run pytest --require-integration; pnpm build; Playwright e2e
- cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace
- uv run python scripts/check_markdown_links.py
- uv run python scripts/check_import_boundaries.py
- Structural invariants: exactly three apps; no crates/, Cargo.toml, Cargo.lock, target/ at root;
  apps/ingestion has zero philfacilities_api imports; live docs contain no stale old paths.
- Every Rust port: rust-anything gate pass, diff N/N, benchmark not slower, parity tests, Python
  fallback tested, dated evidence in docs/operations/evidence/.

STOP AND REPORT IF
- the working tree is dirty at Phase 0 and the user has not approved a checkpoint;
- a path-only phase changes API output, OpenAPI, golden replay hashes, or test behavior;
- a migration fails on an empty test database;
- a new app -> app import appears that the plan did not anticipate;
- rust-anything diff is not N/N, gate fails, or the benchmark is slower;
- a deployment dry run cannot be completed with available credentials;
- integration tests skip instead of running.

DELIVERABLES
- The restructured repository, phase by phase, with a clean git history.
- Updated README.md, AGENTS.md, docs/README.md, docs/architecture.md, docs/testing.md, and every
  command reference.
- New ADRs 0012 (repository layout and shared core) and 0013 (Rust policy for measured hot paths).
- Evidence under var/reports/monorepo-reset/ and docs/operations/evidence/2026-12-02-monorepo-reset/.
- A final report listing every gate command, its result, and any remaining risk.

BEGIN WITH PHASE 0. DO NOT SKIP THE CHECKPOINT.
```

## Notes for the human operator

- The prompt assumes the plan files stay at `.plan/monorepo-reset/`. If the plan is moved, update
  the paths in one place: this file.
- The prompt deliberately does not authorize deployment. Phase 5 uses dry runs unless the operator
  explicitly approves a deploy.
- The prompt assumes `rust-anything 5.1.0` is installed. If it is missing, run
  `rust-anything doctor` and install from the signed release before Phase 6; Phases 0–5 do not need
  it.
- The objective's "only slow code to Rust" requirement is enforced by
  [05-rust-migration.md](05-rust-migration.md) and the Phase 6 gate, not by good intentions.
