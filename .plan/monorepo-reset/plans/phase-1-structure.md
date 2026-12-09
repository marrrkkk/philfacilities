# Phase 1: Structure: three apps, MCP package, app-local Rust

> **Goal**: Reach the requested folder shape with path-only changes.
> **Change type**: Moves and path references only. No logic, schema, or API changes.
> **Depends on**: Phase 0 checkpoint and baseline.
> **Exit gate**: `apps/` contains exactly `website`, `ingestion`, `api`; no root Cargo; the full
> suite, native tests, web build, and link check pass.

## 1. Preconditions

- Phase 0 checkpoint exists and is recorded.
- The working tree is clean (`git status --short` is empty) or contains only Phase 0 report files
  that are intentionally ignored.
- You are on `refactor/monorepo-reset`.
- Read [../appendices/file-move-map.md](../appendices/file-move-map.md) and
  [../appendices/command-map.md](../appendices/command-map.md).

## 2. Move the apps

Use `git mv` so history follows the files.

```bash
mkdir -p packages
git mv apps/web apps/website
git mv apps/ingest apps/ingestion
git mv apps/mcp packages/mcp
```

Verify:

```bash
find apps -mindepth 1 -maxdepth 1 -type d | sort
# apps/api
# apps/ingestion
# apps/website
```

## 3. Rename the website workspace package

`apps/website/package.json`:

```diff
-  "name": "@philfacilities/web",
+  "name": "@philfacilities/website",
```

Root `package.json` scripts:

```diff
-    "dev": "pnpm --filter @philfacilities/web dev",
-    "build": "pnpm --filter @philfacilities/web build",
-    "start": "pnpm --filter @philfacilities/web start",
-    "lint": "pnpm --filter @philfacilities/web lint",
-    "typecheck": "pnpm --filter @philfacilities/web typecheck",
-    "test:e2e": "pnpm --filter @philfacilities/web test:e2e",
+    "dev": "pnpm --filter @philfacilities/website dev",
+    "build": "pnpm --filter @philfacilities/website build",
+    "start": "pnpm --filter @philfacilities/website start",
+    "lint": "pnpm --filter @philfacilities/website lint",
+    "typecheck": "pnpm --filter @philfacilities/website typecheck",
+    "test:e2e": "pnpm --filter @philfacilities/website test:e2e",
```

`pnpm-workspace.yaml`:

```diff
 packages:
-  - "apps/web"
+  - "apps/website"
   - "packages/api-client"
```

`apps/website/next.config.ts` does not change: the public base path stays `/facilities`.

The pnpm lockfile records workspace importers by path. After the rename, regenerate it once:

```bash
pnpm install
git diff -- pnpm-lock.yaml
```

Commit the lockfile change. CI still uses `--frozen-lockfile`; a stale importer path will fail there.

## 4. Update the Python workspace

Root `pyproject.toml`:

```diff
 [tool.uv.workspace]
-members = ["apps/api", "apps/ingest", "apps/mcp"]
+members = ["apps/api", "apps/ingestion", "packages/core", "packages/mcp"]
```

`packages/core` does not exist until Phase 2. For Phase 1 only, use:

```toml
members = ["apps/api", "apps/ingestion", "packages/mcp"]
```

Add `philfacilities-core = { workspace = true }` in Phase 2.

Update the remaining path-bearing sections:

```diff
 [tool.ruff]
-extend-exclude = ["apps/web", "packages", ".venv", "var"]
+extend-exclude = ["apps/website", ".venv", "var"]
```

Do not exclude all of `packages/` once `packages/core` exists; it is first-party Python. Only the
TypeScript package should be excluded, and it contains no Python.

```diff
 [tool.pytest.ini_options]
-testpaths = ["apps/ingest/tests", "apps/mcp/tests", "tests"]
+testpaths = ["apps/ingestion/tests", "packages/mcp/tests", "tests"]
```

```diff
 [tool.coverage.run]
-source = ["apps/api/philfacilities_api", "apps/ingest/philfacilities_ingest", "apps/mcp/philfacilities_mcp"]
+source = ["apps/api/philfacilities_api", "apps/ingestion/philfacilities_ingest", "packages/mcp/philfacilities_mcp"]
```

```diff
 [tool.mypy]
 files = [
-  "apps/ingest/philfacilities_ingest/contracts.py",
-  "apps/ingest/philfacilities_ingest/storage.py",
-  "apps/ingest/philfacilities_ingest/replay.py",
-  "apps/ingest/philfacilities_ingest/pipeline/locking.py",
+  "apps/ingestion/philfacilities_ingest/contracts.py",
+  "apps/ingestion/philfacilities_ingest/storage.py",
+  "apps/ingestion/philfacilities_ingest/replay.py",
+  "apps/ingestion/philfacilities_ingest/pipeline/locking.py",
 ]
```

Python import package names do **not** change:

- `philfacilities_ingest` stays;
- `philfacilities_api` stays;
- `philfacilities_mcp` stays.

Only workspace paths change. Regenerate the uv lockfile once and review it:

```bash
uv lock
git diff -- uv.lock
```

Commit the lockfile change with the workspace change.

## 5. Move the native crate under ingestion

```bash
mkdir -p apps/ingestion/rust
git mv crates/philfacilities-native apps/ingestion/rust/philfacilities-native
git mv Cargo.lock apps/ingestion/rust/Cargo.lock
```

Create `apps/ingestion/rust/Cargo.toml`:

```toml
[workspace]
members = ["philfacilities-native"]
resolver = "2"
```

Delete the root workspace file after the move:

```bash
git rm Cargo.toml
```

Do **not** delete root `target/` with `git rm`; it is untracked build output. Remove it only after
confirming it contains no source:

```bash
test -d target && rm -rf target
```

Add to `.gitignore`:

```gitignore
# Rust build output (app-local workspaces)
target/
**/target/
*.rs.bk
```

Update every native path reference. At minimum:

```text
justfile
pyproject.toml (comment only)
.github/workflows/*.yml (if it references the crate)
docs/architecture.md
docs/getting-started.md
docs/testing.md
README.md
```

The command mapping is in [../appendices/command-map.md](../appendices/command-map.md).

Verify from the new location:

```bash
cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace
```

## 6. Move the synthetic fixtures

```bash
git mv database/fixtures apps/ingestion/fixtures
```

Update the demo command:

```diff
-        "database/fixtures/synthetic"
+        "apps/ingestion/fixtures/synthetic"
```

Use a path relative to the repository root, consistent with how the command currently resolves it.
Run:

```bash
uv run philfacilities-ingest demo load --reset
```

Update `docs/README.md`, `docs/architecture.md`, `docs/testing.md`, and any fixture reference.

Remove the now-empty `database/` directory:

```bash
rmdir database 2>/dev/null || true
```

## 7. Keep Alembic where it is

Alembic migrations remain under `apps/api` in Phase 1:

```text
apps/api/alembic.ini
apps/api/migrations/
```

The models move to `packages/core` in Phase 2. Migrations stay in `apps/api` with only their import
lines updated. Moving them in Phase 1 would mix a path move with a schema-ownership change and
force a migration-command rewrite before the core package exists.

Update only the path strings caused by the app renames. There should be none for the API, but check:

```bash
grep -RIn --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.venv \
  'apps/ingest\|apps/web\|apps/mcp\|crates/' .
```

## 8. Update commands and CI paths

Update `justfile` so every recipe points at the new location:

```diff
-native-test:
-    cargo test --manifest-path crates/philfacilities-native/Cargo.toml
+native-test:
+    cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace

-native-build:
-    uv run --group native maturin develop --release --manifest-path crates/philfacilities-native/Cargo.toml --features python
+native-build:
+    uv run --group native maturin develop --release --manifest-path apps/ingestion/rust/philfacilities-native/Cargo.toml --features python

-web:
-    pnpm --filter @philfacilities/web dev
+web:
+    pnpm --filter @philfacilities/website dev

-mcp-test:
-    uv run pytest apps/mcp/tests -q
+mcp-test:
+    uv run pytest packages/mcp/tests -q
```

Also update:

- `e2e` filter;
- any `apps/ingest` path;
- report paths that mention `apps/ingest`;
- root `package.json` (section 3).

Update `.github/workflows/ci.yml` paths so the pipeline still works:

```diff
-        run: uv run pytest apps/mcp/tests -q
+        run: uv run pytest packages/mcp/tests -q
```

```diff
-          path: apps/web/playwright-report
+          path: apps/website/playwright-report
```

```diff
-          pnpm --filter @philfacilities/web start
+          pnpm --filter @philfacilities/website start
```

```diff
-        run: pnpm --filter @philfacilities/web exec playwright install --with-deps chromium
+        run: pnpm --filter @philfacilities/website exec playwright install --with-deps chromium
```

```diff
-        run: pnpm --filter @philfacilities/web test:e2e
+        run: pnpm --filter @philfacilities/website test:e2e
```

Keep the Alembic path as `apps/api/alembic.ini`; Phase 2 updates migration imports, not the path.

Also update the workflow path filters, if any. The current workflow has none, so only commands and
artifact paths need changes.

## 9. Update live documentation

Update every live reference to the old paths:

```bash
grep -RIn --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.venv \
  --exclude-dir=target --exclude-dir=var \
  -E 'apps/(web|ingest|mcp)\b|crates/' \
  README.md AGENTS.md docs justfile pyproject.toml package.json pnpm-workspace.yaml .github
```

Expected files include:

- `README.md`: repository map;
- `AGENTS.md`: command list and read-first table;
- `docs/README.md`: repository map and canonical sources;
- `docs/architecture.md`: service table and tree;
- `docs/getting-started.md`: setup and commands;
- `docs/testing.md`: test locations;
- `docs/web.md`, `docs/api.md`, `docs/ingestion.md`, `docs/adding-a-source.md` where paths appear;
- `docs/operations/hosting-heroku-vercel.md`: deploy paths (Alembic stays for now);
- `docs/decisions/README.md` only if it indexes paths; historical ADRs keep their text.

Do not rewrite historical ADRs or dated evidence. If a live doc quotes a historical command, update
it to the new path and note the rename.

Run:

```bash
uv run python scripts/check_markdown_links.py
```

## 10. Verify the move

Run the full path-only gate:

```bash
uv sync --all-packages
pnpm install --frozen-lockfile

uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run pytest --require-integration

pnpm lint
pnpm typecheck
pnpm build
pnpm --filter @philfacilities/website test:e2e

cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace
uv run python scripts/check_markdown_links.py
```

The OpenAPI contract must be unchanged:

```bash
just openapi-export
git diff --exit-code -- packages/api-client/openapi.json packages/api-client/src/schema.ts
```

If there is an OpenAPI diff, the move changed an import or app name that leaked into the contract.
Stop and find it; do not commit the regenerated file.

## 11. Structural checks

```bash
test -d apps/website
test -d apps/ingestion
test -d apps/api
test "$(find apps -mindepth 1 -maxdepth 1 -type d | wc -l)" -eq 3

test ! -e crates
test ! -e Cargo.toml
test ! -e Cargo.lock
test ! -e target

test -f apps/ingestion/rust/Cargo.toml
test -d apps/ingestion/rust/philfacilities-native
test -d packages/mcp
test -d apps/ingestion/fixtures
test ! -d apps/web
test ! -d apps/ingest
test ! -d apps/mcp
```

## 12. Commit series

Use separate commits so a failure is attributable:

```text
refactor(repo): move web app to apps/website
refactor(repo): move ingest app to apps/ingestion
refactor(repo): move mcp adapter to packages/mcp
refactor(ingestion): move native crate into app-local rust workspace
refactor(ingestion): move synthetic fixtures into the ingestion app
chore(repo): update workspace paths and commands
docs: update repository paths after app moves
ci: update paths for renamed apps
```

If a commit breaks tests, fix it before the next commit. Do not squash the whole phase into one
opaque change.

## 13. Rollback

```bash
git revert <phase-1-commits>
```

No schema or data writes occur in this phase. If only the crate move fails, revert that commit and
restore the root workspace temporarily; do not leave a half-moved crate.

## 14. Do not

- Do not move models or shared vocabularies. That is Phase 2. Migrations stay in `apps/api`.
- Do not reorganize ingestion modules. That is Phase 3.
- Do not rename Python import packages.
- Do not change the API base path, routes, or response models.
- Do not run a destructive ingestion workload.
- Do not delete `var/`, `data/`, or any untracked user work.
