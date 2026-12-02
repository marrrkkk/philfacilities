# 04 — Migration plan

> **Purpose** — Sequence the reset so every step is reversible and independently reviewable.
> **Rule** — A phase is not "mostly done"; its exit gate passes or the next phase does not start.
> **Baseline** — The current tree is dirty. Phase 0 exists specifically to avoid losing work.

## 1. Strategy

The reset is split into three kinds of change:

1. **Path-only changes** (Phase 1). Rename and move files; no logic changes.
2. **Ownership changes** (Phases 2–4). Move shared code, reorganize internals, move tests/scripts.
3. **Behavioral changes** (Phase 6 only). Rust ports, one measured unit at a time.

Keeping these separate makes a failure easy to classify:

- if a path-only commit breaks, the move map or an unresolved reference is wrong;
- if an ownership commit breaks, an import or migration path is wrong;
- if a Rust commit breaks, a port or fallback is wrong.

Do not combine a rename with a refactor. Do not combine a module split with a behavior fix. Do not
combine two Rust units in one gate.

## 2. Phase sequence

| Phase | Change type | Main outcome | Depends on |
|---|---|---|---|
| 0 | None | Checkpoint, baseline, reproducible measurements | — |
| 1 | Path-only | `website`, `ingestion`, `api`; MCP package; app-local Rust; fixtures moved | 0 |
| 2 | Ownership | `packages/core` owns models, vocabularies, publication predicates | 1 |
| 3 | Structure | App internals reorganized; tests/scripts moved; import boundaries enforced | 2 |
| 4 | Conventions | Naming, config, docs, commands, file placement | 3 |
| 5 | Delivery | CI, Heroku, Vercel, native build, publish pipeline | 4 |
| 6 | Performance | Measured Rust ports, one unit at a time | 1 for placement; 5 for CI |
| 7 | Cleanup | Remove leftovers, final verification, close evidence | 6 |

Phase 6 can begin after Phase 1 if a hot path is urgent, but the default order is after Phase 5 so
the CI and benchmark commands are stable. If Phase 6 starts early, it must still use the final
paths from Phase 1 and must not touch files that Phases 2–4 are moving.

## 3. Branch and worktree strategy

1. Phase 0 creates a checkpoint commit or an explicitly approved stash. Do not proceed on a dirty
   tree.
2. Create a long-lived branch: `refactor/monorepo-reset`.
3. Use one commit per logical step inside a phase; a phase may be a short commit series.
4. If a phase becomes risky, create a git worktree for it:

   ```bash
   git worktree add ../philfacilities-phase-2 -b refactor/phase-2-core
   ```

5. Do not rewrite published history. If a phase is reverted, use `git revert` on the phase commits.
6. Phase 7 is the only phase allowed to remove empty directories and build artifacts.

## 4. Phase summaries

Detailed checklists are in the phase plans.

### Phase 0 — Baseline

- Checkpoint the current work.
- Install and verify the toolchain.
- Save baseline test, build, benchmark, and analysis output under `var/reports/monorepo-reset/`.
- Record the exact commit and working-tree state.
- Draft ADR 0012 and ADR 0013 from the appendix.

Exit: checkpoint exists, baseline reports exist, no source move.

### Phase 1 — Structure

- `apps/web` → `apps/website`; package name `@philfacilities/website`.
- `apps/ingest` → `apps/ingestion`.
- `apps/mcp` → `packages/mcp`.
- `crates/philfacilities-native` → `apps/ingestion/rust/philfacilities-native`.
- Delete root `Cargo.toml`, root `Cargo.lock`, root `target/`.
- `database/fixtures` → `apps/ingestion/fixtures`.
- Update workspace files, paths, commands, live docs, and CI in the same change.
- No Python import changes other than package-name/filter updates.

Exit: exactly three apps, no root Cargo, all tests pass.

### Phase 2 — Shared core

- Create `packages/core` with `domain/` and `db/`.
- Move taxonomy, rights, publication predicates, correction allowlist, text normalization, UUIDv7.
- Move SQLAlchemy models and split them by schema domain.
- Keep Alembic in `apps/api`; update migration imports to `philfacilities_core`. Do not move the
  history or rewrite a migration's behavior.
- Move shared materialized-view names/helper.
- Update all 93 ingestion import sites and all API imports.
- Add core tests for the moved vocabularies, public predicate, and UUIDv7.
- Keep the public API response contract byte-identical.

Exit: `apps/ingestion` has zero imports from `philfacilities_api`; `apps/api` migrations run against
core models and the schema head is unchanged.

### Phase 3 — Boundaries

- Reorganize ingestion into `acquisition/`, `domain/`, `sources/adapters/`, `pipeline/`,
  `reporting/`, `commands/`, and a single optional `native.py` wrapper.
- Split API `schemas.py` by domain; keep routers/services cohesive.
- Group website components by feature; centralize API access and env parsing.
- Move app-specific root tests and scripts into their app/package.
- Leave root `tests/` only for cross-app/repository checks.
- Add `scripts/check_import_boundaries.py` and a test that runs it.

Exit: import graph matches the ownership matrix; full suite passes.

### Phase 4 — Conventions

- Apply the naming and placement rules in [03-conventions.md](03-conventions.md).
- Add short `README.md` files for each app/package: purpose, entry points, tests, env.
- Normalize command names and `just` recipes.
- Update all live documentation and the repository map.
- Remove stale path references; leave historical ADRs/evidence intact.

Exit: convention audit and link check pass.

### Phase 5 — CI and deployment

- Update GitHub Actions paths, caches, jobs, and the `ci-ok` aggregate.
- Add the native Rust job and the import-boundary job.
- Update Heroku `Procfile`, `bin/post_compile`, migration command, and publish workflow.
- Update Vercel root directory to `apps/website`.
- Update `scripts/build_public_projection.py`, `apps/ingestion/scripts/ingest_benchmark.py`, and
  smoke checks.
- Verify a deployment dry run and a clean checkout install.
Exit: CI green; deployment dry runs succeed.

### Phase 6 — Rust

- Profile first. Use `rust-anything profile` on a real workload.
- Select one unit with a measured benefit.
- `bridge` into `apps/<app>/rust/<crate>` using `--out`; never let it write a root `rust/`.
- `record`, port only `src/port.rs`, `build`, `diff`, `bench`, `gate`.
- Integrate behind the existing optional-native fallback pattern.
- Run parity, golden replay, full suite, and a before/after benchmark.
- Keep the Python fallback for at least one release.
- Save evidence under `docs/operations/evidence/`.

Exit: every port has a passing gate, benchmark, parity, fallback, and evidence. No whole-app lift.

### Phase 7 — Final

- Remove empty old directories and build artifacts after review.
- Run the complete verification matrix from a clean checkout.
- Run structural invariant checks.
- Confirm docs, ADRs, AGENTS, README, and commands.
- Record the final commit and evidence index.
- Close the plan.

## 5. Commit message convention

Use the repository's existing conventional style:

```text
refactor(repo): move web to apps/website
refactor(repo): move mcp to packages/mcp
refactor(ingestion): move native crate under apps/ingestion/rust
refactor(core): extract taxonomy and rights from api
refactor(ingestion): group acquisition modules
test(repo): enforce app import boundaries
ci: update workspace paths and add native job
perf(ingestion): port EBEIS table normalization to rust
docs: update repository map for monorepo reset
```

One commit should state one move or one behavior. A commit that both moves files and changes logic is
not reviewable against this plan.

## 6. Evidence capture

For every phase, save:

```text
var/reports/monorepo-reset/
  phase-0/
    baseline-commit.txt
    baseline-status.txt
    baseline-tests.txt
    baseline-build.txt
    ingest-analysis.json
    api-analysis.json
  phase-1/
    moves.txt
    test-output.txt
    link-check.txt
  ...
```

Durable, dated evidence that should survive goes under:

```text
docs/operations/evidence/2026-12-02-monorepo-reset/
  README.md
  phase-1-tests.txt
  phase-2-migrations.txt
  phase-3-boundaries.txt
  phase-6-rust-<unit>/
    REPORT.md
    bench-before-after.json
    parity.txt
```

Generated reports belong in `var/reports/`; only curated evidence belongs in `docs/`.

## 7. Rollback plan by phase

| Phase | Rollback | Data risk |
|---|---|---|
| 0 | No code change | None |
| 1 | Revert the move commits; restore old paths | None; no schema or data writes |
| 2 | Revert core commits; restore API imports | Low; migrations are untouched, but test on a scratch DB |
| 3 | Revert module-grouping commits | None if no logic changed |
| 4 | Revert naming/docs commits | None |
| 5 | Revert CI/deploy commits; restore previous workflow paths | Deployment only |
| 6 | `rust-anything disable <crate>` and restore the Python path; keep the crate for investigation | Low; fallback exists |
| 7 | Revert cleanup commit | None; artifacts are regenerable |

For Phase 2, the model relocation is the riskiest step. Test it on a fresh `_test`/`_bench` database:

```bash
DATABASE_URL=postgresql+psycopg://.../philfacilities_test \
  uv run alembic -c apps/api/alembic.ini upgrade head
```

Do not run a downgrade against a working database without a backup.

## 8. Stop conditions

Stop and report instead of forcing a phase if:

- the working tree is dirty at Phase 0 and cannot be checkpointed;
- a path-only phase changes API output or golden replay hashes;
- a migration fails on an empty test database;
- the import-boundary check finds a new cycle that the plan did not anticipate;
- a Rust `diff` is not N/N and the cause is not understood;
- a Rust benchmark is slower and the batch/caller advice is not resolved;
- a deployment dry run cannot be completed with available credentials.

A blocked phase is a valid outcome. A green-looking phase with skipped integration tests is not.
