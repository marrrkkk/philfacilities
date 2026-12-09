# Phase 7: Final verification and cleanup

> **Goal**: Prove the reset is complete, remove only reviewed leftovers, and leave a closeout record.
> **Change type**: Cleanup and verification. No behavior changes.
> **Depends on**: Phase 6 exit gate.
> **Exit gate**: The clean-checkout gate passes, structural invariants hold, and the evidence index
> is complete.

## 1. Preconditions

- Every phase gate has passed and its output is saved.
- No open port, migration, or docs task is half-finished.
- The working tree contains only intended changes.
- You have reviewed the list of untracked files before deleting anything.

## 2. Inventory first

```bash
git status --short
git clean -ndX          # dry run: ignored files that would be removed
git clean -nd           # dry run: untracked files that would be removed
```

Do **not** run `git clean -fdX` or `git clean -fd` blindly. Review the dry-run output. Remove only:

- build output (`target/`, `.next/`, `dist/`, caches);
- empty directories left by a move;
- generated reports that are reproducible and not evidence.

Never remove:

- `var/raw/` preserved releases;
- `var/reports/` evidence that is not reproducible;
- `data/` source research;
- untracked user work;
- `.env` files.

## 3. Remove old empty directories

After `git mv`, Git leaves empty directories. Remove only paths that are confirmed empty and no longer
part of the plan:

```bash
find apps packages -type d -empty -print
rmdir apps/web apps/ingest apps/mcp 2>/dev/null || true
rmdir database 2>/dev/null || true
rmdir crates 2>/dev/null || true
```

If `rmdir` fails, the directory is not empty. Inspect it; do not `rm -rf` it.

## 4. Remove build artifacts

```bash
# Rust app-local output.
rm -rf apps/ingestion/rust/target
rm -rf apps/api/rust/target 2>/dev/null || true

# Website build output.
rm -rf apps/website/.next
rm -rf apps/website/playwright-report
rm -rf apps/website/test-results
rm -rf apps/website/tsconfig.tsbuildinfo

# Python caches.
find . -path './.venv' -prune -o -type d -name '__pycache__' -print -exec rm -rf {} +
find . -path './.venv' -prune -o -type d -name '.pytest_cache' -print -exec rm -rf {} +
find . -path './.venv' -prune -o -type d -name '.ruff_cache' -print -exec rm -rf {} +
find . -path './.venv' -prune -o -type d -name '.mypy_cache' -print -exec rm -rf {} +
```

Do not remove `.venv/` or `node_modules/` unless you are about to reinstall them for the clean gate.

## 5. Stale-path audit

Run the audit over every live file:

```bash
grep -RIn --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.venv \
  --exclude-dir=target --exclude-dir=var --exclude-dir=.next \
  -E 'apps/(web|ingest|mcp)\b|crates/|database/fixtures' \
  . | tee var/reports/monorepo-reset/phase-7/stale-paths.txt
```

Allowed hits:

- `docs/decisions/0001-*` and other historical ADRs;
- dated evidence under `docs/operations/evidence/`;
- this plan directory;
- `.plan/` historical notes.

Everything else must be fixed. If a historical file is genuinely misleading, add a one-line
"historical path" note; do not rewrite the record.

Also check for orphaned imports and names:

```bash
grep -RIn --include='*.py' -E 'philfacilities_api' apps/ingestion packages/core packages/mcp
grep -RIn --include='*.py' -E 'philfacilities_ingest' apps/api packages/core packages/mcp
grep -RIn --include='*.py' -E 'philfacilities_core' apps/website
```

Expected: no output.

## 6. Structural invariants

```bash
uv run python scripts/check_repo_layout.py
uv run python scripts/check_import_boundaries.py
```

Manual confirmation:

```bash
find apps -mindepth 1 -maxdepth 1 -type d | sort
# apps/api
# apps/ingestion
# apps/website

test ! -e crates
test ! -e Cargo.toml
test ! -e Cargo.lock
test ! -e target
test ! -e rust

test -f apps/ingestion/rust/Cargo.toml
test -f apps/ingestion/rust/Cargo.lock
test -d packages/core
test -d packages/mcp
test -d packages/api-client
```

## 7. Clean-checkout gate

Use a fresh clone or a fresh worktree so no local cache hides a missing file:

```bash
git worktree add /tmp/philfacilities-final HEAD
cd /tmp/philfacilities-final

uv sync --all-packages
pnpm install --frozen-lockfile

uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest --require-integration
uv run python scripts/check_repo_layout.py
uv run python scripts/check_import_boundaries.py
uv run python scripts/check_markdown_links.py

pnpm lint
pnpm typecheck
pnpm build
pnpm --filter @philfacilities/website test:e2e

cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace
cargo fmt --manifest-path apps/ingestion/rust/Cargo.toml --all -- --check
cargo clippy --manifest-path apps/ingestion/rust/Cargo.toml --workspace --all-targets -- -D warnings

# Native-enabled and fallback paths, if a port shipped.
uv run --group native maturin develop --release \
  --manifest-path apps/ingestion/rust/philfacilities-native/Cargo.toml --features python
uv run pytest --require-integration -q
# Fallback: run with the extension absent so HAS_NATIVE=False.
uv run pytest -q
```

If a service is required for e2e, start it exactly as CI does. Save the log.

Remove the worktree after the gate:

```bash
cd /home/mark/code/projects/philfacilities
git worktree remove /tmp/philfacilities-final
```

## 8. Database verification

On a throwaway database:

```bash
DATABASE_URL=postgresql+psycopg://philfacilities:philfacilities@localhost:54330/philfacilities_test \
  uv run alembic -c apps/api/alembic.ini upgrade head

DATABASE_URL=postgresql+psycopg://philfacilities:philfacilities@localhost:54330/philfacilities_test \
  uv run alembic -c apps/api/alembic.ini current
```

Confirm:

- `current` equals the expected head;
- a second `upgrade head` is a no-op;
- the golden replay test matches the baseline counts and hash;
- the publication gate tests pass;
- no migration file changed its revision, down revision, or DDL.

Do not run `downgrade` against a database with real data.

## 9. API and URL verification

```bash
# API
curl -fsS http://127.0.0.1:8010/healthz
curl -fsS 'http://127.0.0.1:8010/v1/facilities?limit=1' > /dev/null
curl -fsS http://127.0.0.1:8010/openapi.json > /dev/null

# Website
curl -fsS http://127.0.0.1:3000/facilities > /dev/null
curl -fsS http://127.0.0.1:3000/ > /dev/null

# MCP mount (if enabled)
curl -fsS http://127.0.0.1:8010/mcp > /dev/null || true
```

Confirm:

- the root redirect lands on `/facilities`;
- the browser API proxy works at `/facilities/api/...`;
- the MCP mount still answers;
- downloads and statistics endpoints still respond.

Compare the OpenAPI document with the committed contract:

```bash
just openapi-export
git diff --exit-code -- packages/api-client/openapi.json packages/api-client/src/schema.ts
```

## 10. Documentation verification

```bash
uv run python scripts/check_markdown_links.py
```

Manual spot checks:

- `README.md` repository map matches the tree.
- `AGENTS.md` commands work.
- `docs/README.md` links every guide and ADR.
- `docs/architecture.md` shows three apps and the dependency direction.
- `docs/testing.md` test locations match `testpaths`.
- `docs/getting-started.md` setup commands work from a clean checkout.
- `docs/operations/hosting-heroku-vercel.md` paths match the deploy files.
- ADR 0012 and 0013 are in `docs/decisions/README.md`.

## 11. Evidence index

Create or finish:

```text
docs/operations/evidence/2026-12-02-monorepo-reset/
  README.md
  phase-0-baseline.txt
  phase-1-moves.txt
  phase-1-tests.txt
  phase-2-core.txt
  phase-2-migrations.txt
  phase-3-boundaries.txt
  phase-4-conventions.txt
  phase-5-ci.txt
  phase-5-heroku-dry-run.txt
  phase-5-vercel-dry-run.txt
  phase-6-rust/                (if any port shipped)
  phase-7-final.txt
  final-tree.txt
  final-gate.txt
```

`README.md` must state:

- the starting commit and checkpoint commit;
- the final commit;
- every gate command and result;
- what was not run and why;
- any accepted risk or follow-up;
- links to each Rust port's evidence.

## 12. Final report

Write `var/reports/monorepo-reset/FINAL.md`:

```markdown
# Monorepo reset: final report

## Result
- Apps: website, ingestion, api
- Root Rust: none
- Shared core: packages/core
- MCP: packages/mcp
- Rust ports: <none | list with speedups>

## Gates
| Gate | Command | Result |
|---|---|---|
| Layout | check_repo_layout.py | pass |
| Boundaries | check_import_boundaries.py | pass |
| Python | pytest --require-integration | pass |
| Web | pnpm build + e2e | pass |
| Native | cargo test | pass |
| Links | check_markdown_links.py | pass |

## Evidence
- docs/operations/evidence/2026-12-02-monorepo-reset/README.md
- var/reports/monorepo-reset/

## Remaining risks
- ...
```

## 13. Close the plan

Update `.plan/monorepo-reset/README.md` status from "Proposed plan" to "Executed" with the final
commit and date. Do not delete the plan; it is the record of how the repository got here.

If a phase was intentionally skipped or changed, record the deviation and why. A plan that pretends
nothing changed is less useful than an honest closeout.

## 14. Commit series

```text
chore(repo): remove build artifacts and empty legacy directories
docs(evidence): add monorepo reset closeout
docs(plan): mark the monorepo reset executed
```

## 15. Rollback

There is no meaningful rollback for the cleanup commit beyond restoring deleted artifacts, which are
regenerable. If the final gate fails, fix the cause; do not re-tag the repository as done.

## 16. Do not

- Do not delete `var/raw/`, `data/`, or evidence to make the tree look clean.
- Do not rewrite historical ADRs or dated measurements.
- Do not claim a gate passed if it was skipped.
- Do not close the plan with a known app -> app import or a root Cargo file.
- Do not deploy as part of the closeout without explicit approval.
