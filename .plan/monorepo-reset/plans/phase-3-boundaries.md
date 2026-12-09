# Phase 3 — Boundaries: app internals, tests, scripts, import rules

> **Goal** — Make each app navigable by responsibility and enforce the dependency direction in code.
> **Change type** — Module grouping, test/script relocation, and a new boundary check. No behavior
> changes except import paths.
> **Depends on** — Phase 2 exit gate.
> **Exit gate** — `scripts/check_import_boundaries.py` passes; app-specific tests and scripts live
> with their owner; the full suite passes.

## 1. Preconditions

- `packages/core` exists and both apps import it.
- `apps/ingestion` has zero `philfacilities_api` imports.
- The tree is clean and the Phase 2 gate output is saved.
- Read [../03-conventions.md](../03-conventions.md) sections 2 and 5.

## 2. Work in slices

Phase 3 is large. Land it as five reviewable slices:

| Slice | Scope | Behavior change |
|---|---|---|
| 3A | Ingestion module grouping | None |
| 3B | API schemas/services tidy | None |
| 3C | Website feature grouping and API/env centralization | None |
| 3D | Tests and scripts move to owners | None |
| 3E | Import-boundary check and CI wiring | None |

Do not combine slices. If 3A breaks, 3B should not be in the same diff.

## 3. Slice 3A — Group the ingestion package

The package has 47 top-level modules. Group by responsibility. A suggested mapping:

```text
apps/ingestion/philfacilities_ingest/
  acquisition/
    __init__.py
    acquisition.py
    scraper.py
    probe.py
    storage.py
    manifest.py
    ocr.py
  domain/
    __init__.py
    assertions.py
    compare.py
    corrections.py
    discovery.py
    eligibility.py
    fusion.py
    identity.py
    matching.py
    location_fill.py
    location_preference.py
    psgc_fill.py
    psgc_spatial_fill.py
    display_names.py
    slugs.py
    school_labels.py
    school_refinement.py
    health_labels.py
    health_refinement.py
    taxonomy_labels.py
    validators.py
    skip_reasons.py
  pipeline/
    __init__.py
    aggregation.py
    bulk_copy.py
    bulk_rebuild.py
    canonical.py
    common.py
    coverage_refresh.py
    finalize.py
    geography.py
    lgu_inventory.py
    locking.py
    osm_boundaries.py
    release.py
    release_rollback.py
    replay.py
    runner.py
    staging.py
    stats.py
  reporting/
    __init__.py
    reporting.py
    source_report.py
    rebuild_reports.py
    source_inventory.py
  sources/
    __init__.py
    catalog.py
    checks.py
    common.py
    definitions.py
    registry.py
    registry_data.py
    adapters/
      __init__.py
      bettergov.py
      bettergov_stats.py
      bir.py
      bucor.py
      cainta.py
      ched_heida.py
      deped.py
      deped_bukas.py
      deped_ebeis.py
      deped_mapaaralan.py
      deped_masterlist.py
      deped_masterlist_detail.py
      deped_shs_arcgis.py
      doe_power.py
      doh.py
      doh_nhfr.py
      dswd_crcf.py
      dti_negosyo.py
      lrta.py
      mandaluyong.py
      mrt3.py
      national_museum.py
      nbi.py
      nha_wfs.py
      nlp.py
      nmis_naris.py
      osm_facilities.py
      osm_pbf.py
      pagasa_aws.py
      pasay.py
      philhealth.py
      philhealth_offices.py
      phlpost.py
      ppa.py
      prc.py
      psgc.py
      quezon_city.py
      quezon_city_places.py
      sss_branch.py
      wikipedia_campus.py
  commands/
    ... existing command modules
  native.py
  cli.py
  config.py
  contracts.py
  fixtures.py
  source_candidates.py
  source_runner.py
```

Adjust the mapping if a module's imports show it belongs elsewhere. The rule is responsibility, not
symmetry.

### 3A.1 Move with `git mv`

```bash
mkdir -p apps/ingestion/philfacilities_ingest/{acquisition,domain,reporting,sources/adapters}

# Example; repeat for each module in the mapping.
git mv apps/ingestion/philfacilities_ingest/acquisition.py \
  apps/ingestion/philfacilities_ingest/acquisition/acquisition.py
```

A package cannot have both `acquisition.py` and `acquisition/`; move the module first, then create
the package `__init__.py` that re-exports the intended public names.

### 3A.2 Fix imports mechanically, then by hand

Relative imports break in two ways:

- `from .models import X` becomes `from ..models import X` or an absolute core import;
- `from .acquisition import X` becomes `from ..acquisition import X` if the caller moved deeper.

Use absolute imports for cross-subpackage references:

```python
from philfacilities_ingest.acquisition.storage import RawStore
from philfacilities_ingest.domain.matching import score_candidate
```

Rules:

- Inside the same subpackage, relative imports are fine.
- Across subpackages, absolute imports make the dependency visible.
- Never import `philfacilities_api`.
- `sources/adapters/**` may import `domain`, `acquisition`, and core, but not `commands`, `pipeline`,
  or another adapter.
- `pipeline/**` may import `domain`, `sources` metadata, and core. It must not import `commands`.
- `commands/**` may import everything in the app; it is the top of the dependency graph.

Add a short docstring to each new `__init__.py` describing the subpackage's responsibility. Do not
re-export the world; keep `__init__.py` minimal.

### 3A.3 Keep external import paths working where justified

`philfacilities_ingest.cli:app` is the console entry point and must not change. If a public helper is
imported by tests or scripts outside the package, either:

- update the importer to the new path; or
- add a narrow re-export in the package `__init__.py` with a comment.

Prefer updating the importer. Re-exports are for stable external surfaces only.

### 3A.4 Verify

```bash
uv run pytest apps/ingestion/tests -q
uv run pytest --require-integration -q
uv run philfacilities-ingest --help
```

Run one read-only command that exercises imports, for example:

```bash
uv run philfacilities-ingest source list
```

## 4. Slice 3B — API schemas and services

### 4B.1 Split `schemas.py`

Create a package:

```text
apps/api/philfacilities_api/schemas/
  __init__.py
  common.py          envelopes, pagination, links, errors
  facilities.py      list/detail/profile responses
  search.py          search and suggestions
  geography.py       administrative units, map, coverage
  statistics.py      statistics and population
  sources.py         source/dataset/release metadata
  quality.py         quality and corrections
  reference.py       taxonomy, fields, examples
```

Rules:

- Move models; do not rename fields or change validation.
- Keep `schemas/__init__.py` re-exporting the names routers import today, so the move is mechanical.
- A router imports from `..schemas` or a specific module; it should not define response models
  inline.
- `model_config`, aliases, examples, and serialization settings move unchanged.

Verify the OpenAPI document is unchanged:

```bash
just openapi-export
git diff --exit-code -- packages/api-client/openapi.json packages/api-client/src/schema.ts
```

### 4B.2 Tidy services

Keep one module per cohesive service. Do not split for symmetry. Suggested structure:

```text
services/
  __init__.py
  detail.py
  downloads.py?          only if a service exists to extract
  field_coverage.py
  coverage_mv.py
  filters.py
  loaders.py
  quality.py
  search.py
  search_query.py
  search_terms.py
```

If `services/__init__.py` re-exports a large surface, reduce it to the names routers actually use.
Avoid service -> router imports.

### 4B.3 Router hygiene

- A router validates input, calls a service, and returns a schema.
- No SQLAlchemy query is built in a router.
- No response model is defined in a router.
- Shared query parameters live in `api/common.py` or a small `api/params.py`.

## 5. Slice 3C — Website feature grouping

### 5C.1 Components

Group by feature, keeping file names:

```text
src/components/
  atlas/            existing
  data/             api-reference.tsx, dataset-resources.tsx
  directory/        directory-*.tsx, facility-card.tsx, search-form.tsx
  facility/         correction-form.tsx
  layout/           site-header.tsx, site-footer.tsx, breadcrumbs.tsx, hydration-marker.tsx
  map/              existing
  methodology/      existing
  ui/               existing primitives
```

Move with `git mv`. Update imports. Do not rewrite component internals in this slice.

### 5C.2 API access

Create `src/lib/api/`:

```text
src/lib/api/
  client.ts         fetch wrapper, base URL, cache, error handling
  endpoints.ts      typed endpoint builders
  query.ts          query-string helpers
```

Move `api.ts`, `api-endpoints.ts`, and `query.ts` into it. Keep a small `src/lib/api/index.ts` that
exports the public surface. Components must not build API URLs by hand.

### 5C.3 Environment

Create `src/lib/env.ts` as the only module that reads `process.env` for runtime public values:

```ts
function required(name: string): string { /* ... */ }
function optional(name: string): string | undefined { /* ... */ }

export const env = {
  apiBaseUrl: optional("NEXT_PUBLIC_API_URL"),
  basePath: optional("NEXT_PUBLIC_BASE_PATH") ?? "/facilities",
  mapTileUrl: optional("NEXT_PUBLIC_MAP_TILE_URL"),
  // ...
} as const;
```

Rules:

- `next.config.ts` may still read `process.env` because Next.js loads it before the app runtime.
- Server-only values use `API_BASE_URL`; browser values use `NEXT_PUBLIC_*`.
- Do not change the fallback values. The public base path stays `/facilities`.
- Do not move secrets into `NEXT_PUBLIC_*`.

### 5C.4 Verify

```bash
pnpm --filter @philfacilities/website lint
pnpm --filter @philfacilities/website typecheck
pnpm --filter @philfacilities/website build
pnpm --filter @philfacilities/website test:e2e
```

The URL, base path, redirect, and API proxy behavior must be unchanged.

## 6. Slice 3D — Move tests and scripts to their owners

### 6D.1 Tests

Current locations:

- root `tests/` — 36 files spanning API contract, integration, ingestion, rights, population,
  rollback, scheduling, storage, and repository harness;
- `apps/ingest/tests/` — 52 ingestion files;
- `apps/mcp/tests/` — 4 MCP files;
- `apps/web/e2e/` — Playwright specs.

Target:

| Test | New home |
|---|---|
| API contract (`test_api_contract.py`) | `apps/api/tests/contract/` |
| API intake, integration, mount (`test_api_intake.py`, `test_api_integration.py`, `test_mcp_mount.py`) | `apps/api/tests/integration/` |
| Ingestion pipeline, identity, rights application, storage, scheduling | `apps/ingestion/tests/` |
| Core vocabulary/publication/uuid7 | `packages/core/tests/` |
| MCP client/tools/http | `packages/mcp/tests/` |
| Public projection, release URLs, markdown links, repository layout | `tests/repo/` |
| Cross-app end-to-end | `tests/integration/` |

Move a file only after checking its imports:

```bash
head -40 tests/test_example.py
grep -n '^from philfacilities_\|^import philfacilities_' tests/test_example.py
```

A test that imports both `philfacilities_api` and `philfacilities_ingest` is a cross-app test. Keep it
at the root unless it is really an API-only or ingestion-only scenario; do not split behavior to make
the folder look tidy.

Update `pyproject.toml` `testpaths` after the move. Keep the root `conftest.py`; it is the shared
database harness (see [../07-risk-register.md](../07-risk-register.md) D11).

### 6D.2 Scripts

| Script | New home | Reason |
|---|---|---|
| `api_benchmark.py` | `apps/api/scripts/` | API performance |
| `api_dx_audit.py` | `apps/api/scripts/` | API field coverage audit |
| `api_probe.py` | `apps/api/scripts/` | API probing |
| `capture_api_examples.py` | `apps/api/scripts/` | API examples |
| `ingest_benchmark.py` | `apps/ingestion/scripts/` | Ingestion performance |
| `parser_parity.py` | `apps/ingestion/scripts/` | Rust/native parity |
| `generate_data_reports.py` | `apps/ingestion/scripts/` | Ingestion reports |
| `refresh_approved_sources.sh` | `apps/ingestion/scripts/` | Ingestion operations |
| `check_markdown_links.py` | `scripts/` | Repository check |
| `check_import_boundaries.py` | `scripts/` | Repository check |
| `db_*.sh` | `scripts/` | Database operations |
| `build_public_projection.py` | `scripts/` | Deployment/projection |
| `verify_public_projection.py` | `scripts/` | Deployment verification |
| `publish_deploy.sh` | `scripts/` | Release operations |
| `smoke_check.sh` | `scripts/` | Deployment smoke check |
| `verify_release_urls.py` | `scripts/` | Release verification |

Update every command in `justfile`, CI, docs, and shell scripts. Do not leave a root script that
imports an app package.

## 7. Slice 3E — Enforce import boundaries

Create `scripts/check_import_boundaries.py`. It must parse Python files with `ast`, not grep, so a
string or comment cannot cause a false positive.

Rules:

| Source tree | Forbidden imports |
|---|---|
| `apps/website/**` | any Python package, `sqlalchemy`, `psycopg` (the website has no Python) |
| `apps/ingestion/**` | `philfacilities_api`, `philfacilities_mcp`, `fastapi` |
| `apps/api/**` | `philfacilities_ingest` |
| `packages/core/philfacilities_core/domain/**` | `sqlalchemy`, `fastapi`, `typer`, `httpx`, app packages |
| `packages/core/**` | `philfacilities_api`, `philfacilities_ingest`, `philfacilities_mcp`, `fastapi`, `typer` |
| `packages/mcp/**` | `philfacilities_api`, `philfacilities_ingest`, `philfacilities_core`, `sqlalchemy`, `psycopg` |

Also enforce:

- no import path containing `apps.<name>` across app boundaries;
- no `from ..` escape from an app package into another app (the app packages are separate
  distributions, so this is mostly a syntax check);
- no new root-level Python package.

Output format:

```text
apps/ingestion/philfacilities_ingest/foo.py:12 imports philfacilities_api.models (forbidden: ingestion -> api)
packages/core/philfacilities_core/domain/taxonomy.py:9 imports sqlalchemy (forbidden: domain must stay ORM-free)
import boundaries: 2 violation(s)
```

Exit non-zero on any violation. Print a clean `import boundaries: ok` on success.

Add `tests/repo/test_import_boundaries.py`:

```python
from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def test_import_boundaries() -> None:
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, str(root / "scripts" / "check_import_boundaries.py")],
        cwd=root,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
```

Run it:

```bash
uv run python scripts/check_import_boundaries.py
uv run pytest tests/repo/test_import_boundaries.py -q
```

A documented exception must be a small allowlist entry in the script with a reason and a test. Do not
add a blanket `# noqa` mechanism.

## 8. Update documentation

In the same phase, update:

- `docs/architecture.md` — module groups and dependency direction;
- `docs/ingestion.md` — new ingestion package map;
- `docs/api.md` — schemas package if it changes import guidance;
- `docs/web.md` — component/lib layout;
- `docs/testing.md` — test locations;
- `README.md` and `AGENTS.md` — commands that moved;
- `docs/README.md` — repository map.

Run the link checker.

## 9. Full gate

```bash
uv sync --all-packages
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run pytest --require-integration
uv run python scripts/check_import_boundaries.py
uv run python scripts/check_markdown_links.py

pnpm lint
pnpm typecheck
pnpm build
pnpm --filter @philfacilities/website test:e2e
```

Plus the OpenAPI drift check.

## 10. Commit series

```text
refactor(ingestion): group acquisition modules
refactor(ingestion): group domain and pipeline modules
refactor(ingestion): group source adapters
refactor(ingestion): group reporting modules
refactor(api): split response schemas by domain
refactor(web): group components by feature
refactor(web): centralize API access and env parsing
test(repo): move tests to their owning app
chore(repo): move app scripts to their owning app
test(repo): enforce import boundaries
docs: document the new module layout
```

## 11. Rollback

Each slice is independent. Revert the failing slice only. Because no behavior changed, rollback is a
path restore; run the owning tests afterward.

## 12. Do not

- Do not rename a source adapter's source key or registration name.
- Do not change a parser, matcher, fusion rule, or publication predicate while moving it.
- Do not split a module just to hit a line count.
- Do not move the root `conftest.py`.
- Do not move a cross-app test into one app and weaken its coverage.
- Do not add an import-boundary exception without a reason and a test.
