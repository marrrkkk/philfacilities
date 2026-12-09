# Phase 4: Conventions: naming, placement, commands, docs

> **Goal**: Make the clean layout the default for the next contributor, not a one-time cleanup.
> **Change type**: Naming, placement, documentation, and command normalization. No behavior changes.
> **Depends on**: Phase 3 exit gate.
> **Exit gate**: The convention audit passes, docs links resolve, and every documented command works.

## 1. Preconditions

- Apps and packages are in their final locations.
- Internal modules and tests are grouped by owner.
- The import-boundary check passes.
- Read [../03-conventions.md](../03-conventions.md) in full.

## 2. Convention audit

Run the audit before changing anything. Save the output:

```bash
mkdir -p var/reports/monorepo-reset/phase-4

{
  echo "== app dirs =="
  find apps -mindepth 1 -maxdepth 1 -type d | sort

  echo "== package dirs =="
  find packages -mindepth 1 -maxdepth 1 -type d | sort

  echo "== python modules =="
  find apps packages -name '*.py' -not -path '*/.venv/*' | sort

  echo "== typescript files =="
  find apps/website/src -type f \( -name '*.ts' -o -name '*.tsx' \) | sort

  echo "== root python files =="
  find . -maxdepth 1 -name '*.py' -printf '%f\n' | sort

  echo "== stale paths =="
  grep -RIn --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.venv \
    --exclude-dir=target --exclude-dir=var \
    -E 'apps/(web|ingest|mcp)\b|crates/|database/fixtures' \
    README.md AGENTS.md docs justfile pyproject.toml package.json pnpm-workspace.yaml .github \
    || true
} | tee var/reports/monorepo-reset/phase-4/convention-audit.txt
```

## 3. Naming rules to apply

### 3.1 App and package names

| Kind | Rule | Current targets |
|---|---|---|
| App folder | lowercase noun | `website`, `ingestion`, `api` |
| Python distribution | `philfacilities-<noun>` | `philfacilities-api`, `philfacilities-ingest`, `philfacilities-core`, `philfacilities-mcp` |
| Python import package | `philfacilities_<noun>` | `philfacilities_api`, `philfacilities_ingest`, `philfacilities_core`, `philfacilities_mcp` |
| JS package | `@philfacilities/<noun>` | `@philfacilities/website`, `@philfacilities/api-client` |
| Rust crate | kebab-case | `philfacilities-native` |

The folder `apps/ingestion` and the import package `philfacilities_ingest` are intentionally
different. Do not rename the import package to `philfacilities_ingestion`; it would touch every
source adapter and test for no boundary benefit. Record the exception in the app README.

### 3.2 Files

| Kind | Rule | Example |
|---|---|---|
| Python module | snake_case | `source_report.py` |
| Python test | `test_<subject>.py` | `test_publication_gate.py` |
| TypeScript module | kebab-case | `facility-card.tsx` |
| React component export | PascalCase | `FacilityCard` |
| Playwright spec | `<feature>.spec.ts` | `directory.spec.ts` |
| Doc | lowercase-hyphenated | `data-policy.md` |
| ADR | `NNNN-kebab-title.md` | `0012-repository-layout-and-shared-core.md` |
| Evidence | `YYYY-MM-DD-slug` | `2026-12-02-monorepo-reset` |

Rename a file only when it violates the rule or its name describes the wrong responsibility. Do not
rename files for taste during this phase.

### 3.3 Public identifiers are frozen

Do not rename:

- API routes, query parameters, response fields, error codes;
- environment variables (except adding new ones with the documented prefix);
- database tables, columns, constraints, indexes, schemas;
- source keys, dataset keys, release labels;
- Python console entry points (`philfacilities-api`, `philfacilities-ingest`, `philfacilities-mcp`);
- the website base path `/facilities`.

A structural rename that changes a public identifier is a failed change.

## 4. App and package READMEs

Add a short `README.md` to each app and package. Keep it to one screen:

```markdown
# apps/ingestion

Acquisition, parsing, validation, matching, fusion, publication, and reports.

## Entry points
- `philfacilities-ingest` (CLI)
- `philfacilities_ingest.cli:app`

## Layout
- `acquisition/`: HTTP, storage, manifests
- `domain/`: identity, matching, fusion, labels
- `sources/adapters/`: one adapter per source
- `pipeline/`: release, staging, canonical writes
- `reporting/`: reports and inventory
- `rust/`: app-local native extension

## Tests
`uv run pytest apps/ingestion/tests -q`

## Rules
- Never import `philfacilities_api`.
- Preserve source values and raw releases.
- Missing is not zero.
```

Do the same for:

- `apps/website/README.md`: routes, components, API access, env, e2e;
- `apps/api/README.md`: routers, services, schemas, migrations, OpenAPI;
- `packages/core/README.md`: domain vs db, what may import it, what it must not import;
- `packages/mcp/README.md`: HTTP-only client, no database, mount;
- `packages/api-client/README.md`: generated files, regeneration command.

Link each README from `docs/README.md` and the root `README.md`. Do not duplicate the full docs.

## 5. Normalize commands

The command map is in [../appendices/command-map.md](../appendices/command-map.md). Apply it in one
change.

### 5.1 `justfile`

Target recipes:

```text
just install
just setup
just api
just website
just mcp
just mcp-http
just migrate
just fixtures
just demo
just demo-status
just test
just test-required
just lint
just typecheck
just build
just e2e
just typegen
just openapi-export
just check
just native-test
just native-build
just benchmark-api
just benchmark-ingest
just smoke
just publish
just verify-public
```

Three recipes in this phase plan were not added: `benchmark-api`, `benchmark-ingest`, and
`verify-public`. Run `uv run python apps/api/scripts/api_benchmark.py`,
`uv run python apps/ingestion/scripts/ingest_benchmark.py`, and
`uv run python scripts/verify_public_projection.py` directly instead.

Rules:

- One recipe per action; no near-duplicate aliases.
- A recipe with a path uses the new app path.
- `just check` runs lint, typecheck, tests, build, link check, and the import-boundary check.
- A recipe that needs a database says so in a comment.
- Keep `just` optional: every recipe must map to a plain command documented in the README.

### 5.2 Root `package.json`

```json
{
  "scripts": {
    "dev": "pnpm --filter @philfacilities/website dev",
    "build": "pnpm --filter @philfacilities/website build",
    "start": "pnpm --filter @philfacilities/website start",
    "lint": "pnpm --filter @philfacilities/website lint",
    "typecheck": "pnpm --filter @philfacilities/website typecheck",
    "test:e2e": "pnpm --filter @philfacilities/website test:e2e",
    "typegen": "pnpm --filter @philfacilities/api-client generate"
  }
}
```

### 5.3 Python scripts

If a console script or module entry point moved, update `[project.scripts]` and the command docs.
Do not keep two entry points for the same action.

## 6. Configuration and environment

### 6.1 `.env.example`

Update the root `.env.example` and `apps/website/.env.example`:

- every variable the app reads;
- the owner (api, ingestion, website);
- a safe local default or an explicit `# required` marker;
- no secrets.

Run a drift check:

```bash
rg -o --no-filename 'PHILFACILITIES_[A-Z0-9_]+' apps packages scripts | sort -u
rg -o --no-filename 'NEXT_PUBLIC_[A-Z0-9_]+' apps/website | sort -u
```

Every variable must appear in an example file or be documented as internal.

### 6.2 Settings

- API settings stay in `apps/api/philfacilities_api/config.py`.
- Ingestion settings stay in `apps/ingestion/philfacilities_ingest/config.py`.
- The website reads env only in `src/lib/env.ts` (plus `next.config.ts`).
- Core has no settings module; it is a library.
- MCP settings stay in `packages/mcp/philfacilities_mcp/settings.py`.

Do not create a global settings package. Each deployable owns its runtime configuration.

## 7. Generated files and ignores

Update `.gitignore`:

```gitignore
# Rust build output
target/
**/target/

# Website build output
apps/website/.next/
apps/website/playwright-report/
apps/website/test-results/
apps/website/public/vendor/maplibre-gl/
apps/website/public/map-style.json

# Python caches
__pycache__/
*.pyc
.pytest_cache/
.ruff_cache/
.mypy_cache/
*.egg-info/
.coverage
coverage/

# Local env
.env*
!.env.example
```

Remove old `apps/web` entries. Keep `var/` ignored.

Generated files that stay committed:

- `packages/api-client/openapi.json`;
- `packages/api-client/src/schema.ts`;
- `apps/ingestion/rust/Cargo.lock`;
- Alembic migrations.

Generated files that stay ignored:

- Rust `target/`;
- Next.js `.next/`;
- Playwright reports;
- MapLibre worker copies;
- `var/reports/` and `var/raw/`.

## 8. Documentation pass

Update in this order:

1. `README.md`; repository map, quick start, commands.
2. `AGENTS.md`; read-first table, commands, non-negotiable rules that reference paths.
3. `docs/README.md`; documentation map and canonical sources.
4. `docs/architecture.md`; services, dependency direction, repository tree.
5. `docs/getting-started.md`; setup, workspace paths, commands.
6. `docs/testing.md`; test locations and gates.
7. `docs/ingestion.md`, `docs/adding-a-source.md`; module map and adapter location.
8. `docs/api.md`, `docs/data-model.md`; core ownership and migration location.
9. `docs/web.md`, `docs/design-system.md`; component/lib layout.
10. `docs/operations/hosting-heroku-vercel.md`; deploy paths.
11. `docs/decisions/README.md`; add ADR 0012 and 0013.

Rules:

- Historical ADRs and dated evidence keep their original paths. Add a note only if a reader would be
  misled about the current tree.
- Do not rewrite a measurement.
- Every new doc is linked from `docs/README.md`.
- Run the link checker after each group.

## 9. ADRs

Add the drafts from [../appendices/adr-drafts.md](../appendices/adr-drafts.md):

- `docs/decisions/0012-repository-layout-and-shared-core.md`
- `docs/decisions/0013-rust-for-measured-hot-paths.md`

Update `docs/decisions/README.md` with the two rows. Do not edit ADR 0001; ADR 0012 supersedes its
repository-layout details.

## 10. Convention gate

```bash
uv run python scripts/check_markdown_links.py
uv run python scripts/check_import_boundaries.py

# Stale live paths.
grep -RIn --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.venv \
  --exclude-dir=target --exclude-dir=var \
  -E 'apps/(web|ingest|mcp)\b|crates/|database/fixtures' \
  README.md AGENTS.md docs justfile pyproject.toml package.json pnpm-workspace.yaml .github

# Every app/package has a README.
for d in apps/website apps/ingestion apps/api packages/core packages/mcp packages/api-client; do
  test -f "$d/README.md" || echo "missing $d/README.md"
done
```

Expected: no stale live paths, no missing README, all links resolve.

Also run the full gate from [../06-quality-gates.md](../06-quality-gates.md) section 2.

## 11. Commit series

```text
docs(repo): add app and package READMEs
chore(repo): normalize just recipes and package scripts
chore(repo): update env examples and ignores
docs: update repository map and guides for the new layout
docs(adr): record repository layout and shared core
docs(adr): record Rust policy for measured hot paths
```

## 12. Rollback

Revert the documentation/command commits. No runtime behavior is involved. If an env example change
is wrong, fix it forward; do not restore a stale variable name.

## 13. Do not

- Do not rename a public route, field, table, source key, or entry point.
- Do not adopt a `src/` layout or a new test framework in this phase.
- Do not rewrite historical ADRs or evidence.
- Do not add a global settings module.
- Do not commit generated build output.
