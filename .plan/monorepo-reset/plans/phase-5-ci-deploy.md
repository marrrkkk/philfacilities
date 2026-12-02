# Phase 5 — CI and deployment

> **Goal** — Make the new layout the one CI and both hosts actually build, and prove it with dry runs.
> **Change type** — CI, build, migration, and deployment configuration. No product behavior changes.
> **Depends on** — Phase 4 exit gate.
> **Exit gate** — CI is green on the branch; native tests run in CI; Heroku and Vercel dry runs
> succeed; no workflow references an old path.

## 1. Preconditions

- All code, tests, scripts, and docs use the new paths.
- `just check` passes locally.
- The import-boundary check is part of the local gate.
- You have the Heroku/Vercel configuration access needed for a dry run, or you document the blocked
  step.

## 2. Add a layout check

Create `scripts/check_repo_layout.py` so the structural invariants are enforceable, not a checklist
someone forgets.

It must assert:

```text
apps/ has exactly website, ingestion, api
crates/ does not exist
Cargo.toml, Cargo.lock, target/ do not exist at the root
apps/ingestion/rust/Cargo.toml exists
apps/ingestion/rust/philfacilities-native/Cargo.toml exists
packages/core, packages/mcp, packages/api-client exist
apps/web, apps/ingest, apps/mcp do not exist
database/fixtures does not exist
```

It should also reject a root `rust/` directory and a root Python package other than the allowed
`conftest.py`.

Output:

```text
repository layout: ok (apps: api, ingestion, website; root rust: none)
```

Exit non-zero with one line per violation. Add `tests/repo/test_repository_layout.py` that runs it,
following the pattern in Phase 3.

Run:

```bash
uv run python scripts/check_repo_layout.py
```

## 3. Update GitHub Actions

`.github/workflows/ci.yml` changes:

### 3.1 Quality job

```yaml
      - name: Repository layout
        run: uv run python scripts/check_repo_layout.py

      - name: Import boundaries
        run: uv run python scripts/check_import_boundaries.py

      - name: Markdown links
        run: uv run python scripts/check_markdown_links.py
```

Keep Ruff, format, and mypy. Add `packages/core` to mypy only when its modules are typed; do not add
an untyped package to a strict gate and call it coverage.

### 3.2 Python tests

The test commands do not change, but the workspace member paths do. Confirm:

```bash
uv sync --locked --all-packages
uv run pytest --require-integration
```

`pyproject.toml` `testpaths` must include:

```toml
testpaths = [
  "apps/api/tests",
  "apps/ingestion/tests",
  "packages/core/tests",
  "packages/mcp/tests",
  "tests",
]
```

Do not weaken `--require-integration` or the coverage floor.

### 3.3 New native job

Add a job that proves the app-local Rust workspace builds and tests:

```yaml
  native:
    name: Native extension
    runs-on: ubuntu-24.04
    timeout-minutes: 20
    steps:
      - uses: actions/checkout@v4

      - uses: dtolnay/rust-toolchain@stable
        with:
          components: rustfmt, clippy

      - uses: Swatinem/rust-cache@v2
        with:
          workspaces: apps/ingestion/rust

      - name: Cargo tests
        run: cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace

      - name: Cargo fmt
        run: cargo fmt --manifest-path apps/ingestion/rust/Cargo.toml --all -- --check

      - name: Cargo clippy
        run: cargo clippy --manifest-path apps/ingestion/rust/Cargo.toml --workspace --all-targets -- -D warnings
```

If the existing crate's clippy baseline is not clean, fix warnings in a separate commit or scope the
gate to the crate and document the exception. Do not add `-A warnings` to make the job green.

Add `native` to `ci-ok.needs`.

### 3.4 Web job

Paths and filters:

```diff
-        run: pnpm --filter @philfacilities/web test:e2e
+        run: pnpm --filter @philfacilities/website test:e2e
```

Keep the generated-client drift check:

```bash
pnpm typegen
git diff --exit-code -- packages/api-client/openapi.json packages/api-client/src/schema.ts
```

### 3.5 E2E job

- Migration command stays `apps/api/alembic.ini`.
- Demo command stays `philfacilities-ingest demo load --reset`.
- Artifact path becomes `apps/website/playwright-report`.
- Start command becomes `pnpm --filter @philfacilities/website start`.
- Playwright install/test filters become `@philfacilities/website`.

### 3.6 Path filters

If you add `paths:` filters, use the new directories only:

```yaml
paths:
  - "apps/api/**"
  - "apps/ingestion/**"
  - "apps/website/**"
  - "packages/**"
  - "pyproject.toml"
  - "uv.lock"
  - "package.json"
  - "pnpm-lock.yaml"
  - "pnpm-workspace.yaml"
  - ".github/workflows/ci.yml"
```

A filter that still names `apps/web`, `apps/ingest`, `apps/mcp`, or `crates/` is a failure.

### 3.7 Aggregate check

`ci-ok.needs` must include every required job:

```yaml
needs: [quality, python-tests, native, web, e2e]
```

A skipped or failed job still fails `ci-ok`.

## 4. Heroku

The API remains the Heroku app. The root files stay at the root because the buildpack expects them.

### 4.1 `Procfile`

No change:

```text
web: uvicorn philfacilities_api.main:app --host 0.0.0.0 --port $PORT
```

The import package did not move, so the process type is unchanged.

### 4.2 `bin/post_compile`

No path change is required if it runs workspace sync from the root. Confirm it still installs the API
and MCP members:

```bash
uv sync --locked --all-packages --no-default-groups
```

`packages/core` is now a member and must be installed as a dependency of the API. Confirm the build
log shows it.

### 4.3 Migrations

The command remains:

```bash
DATABASE_URL="$PHILFACILITIES_DATABASE_URL" alembic -c apps/api/alembic.ini upgrade head
```

Update every copy in:

- `docs/operations/hosting-heroku-vercel.md`;
- `scripts/build_public_projection.py`;
- `apps/ingestion/scripts/ingest_benchmark.py`;
- any runbook.

The migration files now import `philfacilities_core`, so the release slug must install core. It does,
because `philfacilities-api` depends on `philfacilities-core`.

### 4.4 Publish workflow

`.github/workflows/publish-heroku.yml`:

- projection scripts stay at `scripts/`;
- no crate or app path is used;
- the release manifest's `source_revision` must match the new head after a migration is applied;
- verify the workflow still downloads `public-*.dump` and runs
  `scripts/verify_public_projection.py`.

### 4.5 Heroku dry run

Do not deploy to production. Build a slug locally or use a review app if available:

```bash
# From a clean checkout.
uv sync --locked --all-packages --no-default-groups
uv run alembic -c apps/api/alembic.ini heads
uv run uvicorn philfacilities_api.main:app --host 127.0.0.1 --port 8010 &
curl -fsS http://127.0.0.1:8010/healthz
```

If the buildpack cannot be run locally, record the exact commands and the blocked reason. Do not claim
a deployment dry run that did not happen.

## 5. Vercel

The website remains the Vercel project.

### 5.1 Project root

Set the Vercel project Root Directory to `apps/website`.

- Install command: `pnpm install --frozen-lockfile` (pnpm resolves the workspace root).
- Build command: `pnpm build`.
- Output directory: `.next`.
- Framework preset: Next.js.

If the dashboard setting cannot be changed in this phase, keep the root directory at the repository
root and use an explicit filter:

```bash
pnpm --filter @philfacilities/website build
```

Either way, the build must use `apps/website` and the generated `@philfacilities/api-client` package.

### 5.2 `apps/website/vercel.json`

Keep:

```json
{
  "$schema": "https://openapi.vercel.sh/vercel.json",
  "framework": "nextjs",
  "installCommand": "pnpm install --frozen-lockfile",
  "buildCommand": "pnpm build",
  "outputDirectory": ".next",
  "redirects": [
    { "source": "/", "destination": "/facilities", "permanent": false }
  ]
}
```

Do not change the base path, redirect, or API proxy.

### 5.3 Vercel dry run

```bash
pnpm install --frozen-lockfile
pnpm --filter @philfacilities/website build
pnpm --filter @philfacilities/website start &
curl -fsS http://127.0.0.1:3000/facilities > /dev/null
curl -fsS http://127.0.0.1:3000/ > /dev/null
```

The root redirect must land on `/facilities`, not `/facilities/facilities`.

## 6. Update operational scripts

Check every path-bearing script:

```bash
grep -RIn --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.venv \
  --exclude-dir=target --exclude-dir=var \
  -E 'apps/(web|ingest|mcp)\b|crates/|database/fixtures' \
  scripts bin infra .github justfile Procfile
```

Expected: no output.

Specific checks:

- `scripts/build_public_projection.py` — Alembic path unchanged, imports still valid.
- `apps/ingestion/scripts/ingest_benchmark.py` — Alembic path unchanged, benchmark module paths updated.
- `scripts/smoke_check.sh` — API URL and website URL unchanged.
- `apps/ingestion/scripts/parser_parity.py` — command updated in docs.
- `apps/api/scripts/api_benchmark.py` — command updated in docs.

## 7. CI gate

Open a pull request and require:

```text
quality
python-tests (3.12)
python-tests (3.14)
native
web
e2e
ci-ok
```

All must pass. A skipped integration test, a skipped native job, or a failed `ci-ok` is a failure.

Save:

```bash
gh pr checks --watch
gh run view --log > var/reports/monorepo-reset/phase-5/ci.log
```

If GitHub CLI is unavailable, save the run URL and the job summary.

## 8. Deployment evidence

Create:

```text
docs/operations/evidence/2026-12-02-monorepo-reset/
  README.md
  phase-5-ci.txt
  phase-5-heroku-dry-run.txt
  phase-5-vercel-dry-run.txt
  phase-5-stale-paths.txt
```

The README states what was run, what passed, what was blocked, and the exact commands. Do not include
secrets or full environment values.

## 9. Commit series

```text
test(repo): enforce repository layout invariants
ci: update paths for the three-app layout
ci: add the native extension job
ci: run import-boundary and layout checks
docs(ops): update Heroku and Vercel paths
chore(vercel): point the project at apps/website
```

## 10. Rollback

Revert the CI/deploy commits. The previous workflow and project settings remain valid until the
branch merges. Do not deploy a rollback to production without the normal release process.

## 11. Do not

- Do not deploy to production as part of this phase without explicit approval.
- Do not change the Procfile process type or the public URL.
- Do not disable the native or integration job to get a green build.
- Do not add a path filter that hides a broken app.
- Do not commit Vercel or Heroku secrets.
