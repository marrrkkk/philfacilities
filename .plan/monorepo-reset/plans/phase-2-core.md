# Phase 2 — Shared core: models, vocabularies, publication predicates

> **Goal** — Break the ingestion -> API dependency by moving genuinely shared facts into
> `packages/core`.
> **Change type** — Ownership and import changes. No schema, API contract, or data behavior changes.
> **Depends on** — Phase 1 exit gate.
> **Exit gate** — `apps/ingestion` has zero `philfacilities_api` imports; API and ingestion both use
> `philfacilities_core`; migrations still run; OpenAPI is unchanged.

## 1. Preconditions

- Phase 1 is complete: `apps/ingestion`, `apps/website`, `apps/api`, `packages/mcp`.
- The app-local Rust crate already lives under `apps/ingestion/rust/`.
- The tree is clean and tests pass.
- Read [../02-target-architecture.md](../02-target-architecture.md) section 5 and
  [../07-risk-register.md](../07-risk-register.md) D2/D3.

## 2. What moves and what stays

### Moves to `packages/core`

| Current | Target | Why |
|---|---|---|
| `apps/api/philfacilities_api/models.py` | `packages/core/philfacilities_core/db/models/` | Written by ingestion, read by API |
| `.../taxonomy.py` | `.../domain/taxonomy.py` | Controlled vocabulary used by both |
| `.../rights.py` | `.../domain/rights.py` | Rights vocabulary used by both |
| `.../corrections.py` | `.../domain/corrections.py` | Correction allowlist used by intake and fusion |
| `.../uuid7.py` | `.../domain/uuid7.py` | Model primary-key helper |
| `.../text_normalization.py` | `.../domain/text.py` | Query parsing and generated SQL |
| `.../publication.py` | `.../db/publication.py` | SQL predicates over models and rights |
| `.../search_terms_sql.py` | `.../db/search_terms.py` | Shared view definition |
| `.../services/mv.py` | `.../db/materialized_views.py` | Generic refresh helper |
| `.../services/coverage_mv.py` `MV_NAME`/`MV_INDEX` | `.../db/materialized_views.py` | Shared view names used by ingestion refresh |

### Stays in `apps/api`

| Item | Why |
|---|---|
| `services/coverage_mv.py` | Builds the view from API field-coverage definitions and response shaping |
| `services/field_coverage.py` | API read-model mapping; imports API filters/search |
| `migrations/`, `alembic.ini` | The API deployable runs migrations; several migrations import API read models |
| All routers, schemas, services, middleware | API request behavior |

Keeping Alembic in the API is deliberate. Moving it would either make `packages/core` import
`philfacilities_api.services.coverage_mv` (the dependency we are removing) or require freezing
generated SQL in historical migrations. The one-way edge is `apps/api -> packages/core`.

## 3. Create `packages/core`

```bash
mkdir -p packages/core/philfacilities_core/{domain,db}
mkdir -p packages/core/tests
```

`packages/core/pyproject.toml`:

```toml
[project]
name = "philfacilities-core"
version = "0.1.0"
description = "Shared schema, vocabularies, and publication rules for PhilFacilities"
requires-python = ">=3.12"
dependencies = [
  "geoalchemy2>=0.16",
  "sqlalchemy>=2.1.0",
]

[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[tool.hatch.build.targets.wheel]
packages = ["philfacilities_core"]
```

No FastAPI, Typer, HTTP client, Alembic, or database driver in the core dependencies. `psycopg` is a
runtime driver supplied by the app that opens a session.

Root `pyproject.toml`:

```diff
 [tool.uv.workspace]
-members = ["apps/api", "apps/ingestion", "packages/mcp"]
+members = ["apps/api", "apps/ingestion", "packages/core", "packages/mcp"]

 [tool.uv.sources]
 philfacilities-api = { workspace = true }
+philfacilities-core = { workspace = true }
 philfacilities-ingest = { workspace = true }
 philfacilities-mcp = { workspace = true }
```

Add `philfacilities-core` to the dependency lists:

```toml
# apps/api/pyproject.toml and apps/ingestion/pyproject.toml
dependencies = [
  "philfacilities-core",
  # ...
]
```

Remove `philfacilities-api` from `apps/ingestion/pyproject.toml` after the imports are clean.

Update coverage/test paths when the tests move:

```diff
 [tool.coverage.run]
-source = ["apps/api/philfacilities_api", "apps/ingestion/philfacilities_ingest", "packages/mcp/philfacilities_mcp"]
+source = [
+  "apps/api/philfacilities_api",
+  "apps/ingestion/philfacilities_ingest",
+  "packages/core/philfacilities_core",
+  "packages/mcp/philfacilities_mcp",
+]
```

## 4. Move the pure domain modules

Use `git mv` so history follows:

```bash
git mv apps/api/philfacilities_api/taxonomy.py \
  packages/core/philfacilities_core/domain/taxonomy.py
git mv apps/api/philfacilities_api/rights.py \
  packages/core/philfacilities_core/domain/rights.py
git mv apps/api/philfacilities_api/corrections.py \
  packages/core/philfacilities_core/domain/corrections.py
git mv apps/api/philfacilities_api/uuid7.py \
  packages/core/philfacilities_core/domain/uuid7.py
git mv apps/api/philfacilities_api/text_normalization.py \
  packages/core/philfacilities_core/domain/text.py
```

Rules:

- These modules must not import SQLAlchemy, FastAPI, Typer, `httpx`, or any app package.
- `taxonomy.py` and `rights.py` are already mostly standalone.
- `corrections.py` contains only the allowlist and help text; move it whole. The API intake router
  imports it from core.
- Rename `text_normalization.py` to `text.py` to match the target tree. Update every import.
- Keep `sql_fold`, `sql_fold_lowercase`, `sql_literal`, `ACCENT_FROM`, and `ACCENT_TO` public; both
  migrations and search code use them.

Create `packages/core/philfacilities_core/domain/__init__.py` with no imports, or a deliberately
small documented surface. Do not re-export SQLAlchemy here.

## 5. Split `models.py`

`models.py` is 1,094 lines and 30 mapped classes. Split by schema domain, not by line count.

```text
packages/core/philfacilities_core/db/
  base.py
  models/
    __init__.py
    source.py
    facility.py
    geography.py
    evidence.py
    profiles.py
    operations.py
```

Suggested grouping:

| Module | Classes |
|---|---|
| `base.py` | `Base`, `NAMING_CONVENTION`, `uuid_pk`, `uuid7_pk` |
| `source.py` | `Agency`, `Dataset`, `Release`, `ReleaseFacilitySnapshot`, `SourceRecord`, `PublicationGate` |
| `facility.py` | `Facility`, `FacilitySlugAlias`, `FacilityFunction`, `FacilityRelationship`, `FacilitySourceLink`, `FacilityLocation`, `FacilityChangeEvent` |
| `geography.py` | `GeographicRelease`, `AdministrativeUnit`, `OsmAdminBoundary`, `GeographyCrosswalk`, `PopulationObservation` |
| `evidence.py` | `AttributeAssertion`, `FacilityAttributeFusion`, `QualityIssue`, `CorrectionSuggestion`, `MatchCandidate` |
| `profiles.py` | `SchoolProfile`, `HealthProfile`, `UtilityProfile`, `HealthLicense`, `HealthAccreditation` |
| `operations.py` | `IngestionRun`, `SourceCheck` |

Rules:

1. Every model stays on the same `Base.metadata`. Do not create a second `Base`.
2. Use string table names in `ForeignKey` (already the pattern) or import only within `TYPE_CHECKING`.
   Avoid runtime cross-module model imports that create cycles.
3. `base.py` owns the naming convention and UUID helpers. `models.py` used `from .uuid7 import uuid7`;
   it becomes `from ..domain.uuid7 import uuid7`.
4. `models/__init__.py` re-exports every public name so callers can use one import:

   ```python
   from philfacilities_core.db.models import Dataset, Facility, Release, SourceRecord
   ```

   The re-export is a documented public surface, not a place to hide cycles.
5. Do not edit columns, constraints, indexes, defaults, or `__tablename__`. This phase is a move.
6. Do not rename a table or column. The migration head must be unchanged.

Verify the metadata is identical before and after. A practical check:

```bash
uv run python - <<'PY'
from philfacilities_core.db.models import Base
for table in sorted(Base.metadata.tables.values(), key=lambda t: f"{t.schema}.{t.name}"):
    print(f"{table.schema}.{table.name}", len(table.columns))
PY
```

Compare the output with the same script run against the pre-move `philfacilities_api.models.Base`.
Column counts and table names must match exactly.

## 6. Move publication predicates

```bash
git mv apps/api/philfacilities_api/publication.py \
  packages/core/philfacilities_core/db/publication.py
```

Edit imports:

```diff
-from .models import Dataset, Release, SourceRecord
-from .rights import PUBLIC_GATE_STATUSES, PUBLIC_RIGHTS
+from ..domain.rights import PUBLIC_GATE_STATUSES, PUBLIC_RIGHTS
+from .models import Dataset, Release, SourceRecord
```

`publication.py` is a SQL predicate module, so it lives in `db/`, not `domain/`. Do not reimplement
or simplify a predicate while moving it. The publication gate is covered by dedicated tests; a
behavior change here is a critical defect.

## 7. Move shared materialized-view code

```bash
git mv apps/api/philfacilities_api/search_terms_sql.py \
  packages/core/philfacilities_core/db/search_terms.py
git mv apps/api/philfacilities_api/services/mv.py \
  packages/core/philfacilities_core/db/materialized_views.py
```

Edits:

- `search_terms.py`: imports become `from ..domain.rights import ...` and
  `from ..domain.text import sql_fold_lowercase, sql_literal`.
- `materialized_views.py`: add `MV_NAME = "stats.api_field_coverage"` and
  `MV_INDEX = "ux_api_field_coverage_field_category"`. These names are shared: the ingestion
  coverage-refresh hook uses `MV_NAME`, and the API migrations use both.
- `coverage_mv.py` keeps the builder and response shaping, but imports the constants and refresh
  helper from core:

  ```diff
  -from ..text_normalization import sql_literal
  +from philfacilities_core.domain.text import sql_literal
  +from philfacilities_core.db.materialized_views import (
  +    MV_INDEX,
  +    MV_NAME,
  +    refresh_materialized_view,
  +)
  ```

Do not move the builder itself. It depends on API field-coverage definitions and response shaping.

## 8. Update API imports

There are 46 API-internal import sites. Update them in one mechanical pass, then review the diff.

```bash
# Run from the repository root. Review before committing; do not run blind on unrelated files.
grep -RIl --include='*.py' -E 'from \.\.?(models|taxonomy|rights|publication|corrections|uuid7|text_normalization|search_terms_sql)' \
  apps/api/philfacilities_api
```

Mapping:

| Old import | New import |
|---|---|
| `from ..models import X` | `from philfacilities_core.db.models import X` |
| `from .models import X` | `from philfacilities_core.db.models import X` |
| `from ..taxonomy import X` | `from philfacilities_core.domain.taxonomy import X` |
| `from ..rights import X` | `from philfacilities_core.domain.rights import X` |
| `from ..publication import X` | `from philfacilities_core.db.publication import X` |
| `from ..corrections import X` | `from philfacilities_core.domain.corrections import X` |
| `from ..uuid7 import X` | `from philfacilities_core.domain.uuid7 import X` |
| `from ..text_normalization import X` | `from philfacilities_core.domain.text import X` |
| `from ..search_terms_sql import X` | `from philfacilities_core.db.search_terms import X` |
| `from .mv import refresh_materialized_view` | `from philfacilities_core.db.materialized_views import refresh_materialized_view` |

Delete the old files after all imports are updated. Do not leave a shim that re-exports
`philfacilities_api.models`; it would preserve the false ownership.

Import ordering will change. Run:

```bash
uv run ruff check --select I --fix apps/api packages/core
uv run ruff format apps/api packages/core
```

## 9. Update ingestion imports

The 93 sites are concentrated in:

| Module | Sites |
|---|---:|
| `models` | 62 |
| `rights` | 14 |
| `taxonomy` | 9 |
| `corrections` | 3 |
| `uuid7` | 1 |
| `publication` | 1 |
| `services.mv` | 1 |
| `services.coverage_mv` | 1 |
| `search_terms_sql` | 1 |

Use the same mapping as section 8. For the two service imports:

- `services.mv` -> `philfacilities_core.db.materialized_views` (refresh helper).
- `services.coverage_mv` -> `philfacilities_core.db.materialized_views` for `MV_NAME`; the builder
  stays in the API. The only ingestion use is the coverage-refresh hook, so it needs the name and the
  refresh helper, not the builder.

After the pass:

```bash
grep -RIn --include='*.py' -E 'philfacilities_api|from philfacilities_api' apps/ingestion
# expected: no output

grep -RIn --include='*.py' -E 'philfacilities_api' apps/api/tests apps/ingestion/tests
# expected: API tests may import the API; ingestion tests must not.
```

Tests under `apps/ingestion/tests` that imported `philfacilities_api` must import
`philfacilities_core`. Tests that assert API response shape belong to the API or root contract suite.

Remove `philfacilities-api` from `apps/ingestion/pyproject.toml`. Run `uv lock` and commit the
lockfile change.

## 9A. Update tests and repository scripts

Deleting `philfacilities_api.models` breaks root tests and scripts even though they move to their
owners in Phase 3. Update their shared imports now; do not change an assertion.

```bash
grep -RIn --include='*.py' -E 'philfacilities_api\.(models|rights|taxonomy|corrections|publication|uuid7|text_normalization|search_terms_sql)' \
  tests scripts apps
```

Policy:

- A test that imports a model or vocabulary moves that import to `philfacilities_core`.
- A test that imports an API service (`philfacilities_api.services...`) may keep it if the test is
  API-owned. If the test is ingestion-owned and the service is really shared logic, move the shared
  function to core in this phase; otherwise keep the test API-owned and document why in Phase 3.
- `scripts/verify_release_urls.py` imports models; change it to core.
- `scripts/api_dx_audit.py` imports `philfacilities_api.db` and `field_coverage`; it is an API script
  and stays API-owned. Do not move it in this phase.
- Do not edit a test's expected values, fixtures, or assertions while changing an import.

Run the root suite after the import pass. A failure caused by a moved service is a signal to classify
the test, not to add a compatibility shim.

## 10. Update migrations, not history

`apps/api/migrations` stays where it is. Update import lines only:

```bash
grep -RIn --include='*.py' 'philfacilities_api' apps/api/migrations
```

Expected sites:

```text
env.py
0001_baseline.py
0002_match_candidates.py
0003_acquisition_rights.py
0004_population_statistics.py
0007_inclusion_model.py
0008_release_snapshots.py
0009_attribute_fusion.py
0026_api_field_coverage_mv.py
0027_correction_suggestions.py
0028_smart_search.py
0029_search_terms_rights_gate.py
0031_drop_public_access_class.py
0032_drop_school_resources.py
0033_drop_sparse_fields.py
0037_search_terms_single_pass_fold.py
```

Change:

- `from philfacilities_api.models import Base` -> `from philfacilities_core.db.models import Base`;
- old model imports -> `philfacilities_core.db.models`;
- `search_terms_sql` -> `philfacilities_core.db.search_terms`;
- `text_normalization` -> `philfacilities_core.domain.text`;
- `services.coverage_mv` imports stay (same app, allowed);
- `services.mv` -> `philfacilities_core.db.materialized_views`.

Do **not** change revision IDs, down revisions, DDL, or migration order. Do not rewrite a historical
migration's behavior to \"clean it up\". If a migration imports a helper that no longer exists, move
the helper or add a narrowly scoped compatibility function in core; do not duplicate the logic.

Verify:

```bash
uv run alembic -c apps/api/alembic.ini heads
uv run alembic -c apps/api/alembic.ini history | tail -5
```

Then run migrations on a fresh test database:

```bash
DATABASE_URL=postgresql+psycopg://philfacilities:philfacilities@localhost:54330/philfacilities_test \
  uv run alembic -c apps/api/alembic.ini upgrade head
```

Run it twice. The second run must be a no-op. Save both outputs.

## 11. Add core tests

Move or add tests that belong to the shared facts:

```text
packages/core/tests/
  test_taxonomy.py            vocabulary invariants
  test_rights.py              public/private sets and legacy mapping
  test_publication.py         predicate shape on a small fixture
  test_uuid7.py               monotonicity, version/variant bits
  test_models_metadata.py     table names and critical constraints
```

Do not duplicate the full API integration suite. Test the shared contract in core, and keep the
public API behavior tests in `apps/api/tests`.

Add a test that enumerates `Base.metadata.tables` and asserts the expected schema-qualified table
set. This catches an accidental table rename during the split.

## 12. Remove the old ownership

After imports and tests pass:

```bash
git rm apps/api/philfacilities_api/models.py
git rm apps/api/philfacilities_api/taxonomy.py
git rm apps/api/philfacilities_api/rights.py
git rm apps/api/philfacilities_api/publication.py
git rm apps/api/philfacilities_api/corrections.py
git rm apps/api/philfacilities_api/uuid7.py
git rm apps/api/philfacilities_api/text_normalization.py
git rm apps/api/philfacilities_api/search_terms_sql.py
git rm apps/api/philfacilities_api/services/mv.py
```

If a file is still imported, `git grep` first. Do not delete a module that a migration or test still
uses; update the import instead.

## 13. Verify no behavior change

### OpenAPI

```bash
just openapi-export
git diff --exit-code -- packages/api-client/openapi.json packages/api-client/src/schema.ts
```

Expected: no diff. A diff means an import path or model module leaked into the contract.

### API response

```bash
curl -s 'http://127.0.0.1:8010/v1/facilities?limit=1' > /tmp/before.json
# restart the API after the move
curl -s 'http://127.0.0.1:8010/v1/facilities?limit=1' > /tmp/after.json
diff -u /tmp/before.json /tmp/after.json
```

Normalize volatile request IDs or timestamps if the API adds them. The row content must be
identical.

### Golden replay

```bash
uv run pytest apps/ingestion/tests/test_golden_replay.py -q
```

Counts and hashes must match the baseline.

### Import boundary

```bash
grep -RIn --include='*.py' 'philfacilities_api' apps/ingestion
# expected: no output

grep -RIn --include='*.py' 'philfacilities_ingest' apps/api
# expected: no output
```

## 14. Full gate

```bash
uv sync --all-packages
uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run pytest --require-integration

pnpm lint
pnpm typecheck
pnpm build
uv run python scripts/check_markdown_links.py

cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace
```

Plus the migration checks from section 10.

## 15. Commit series

```text
feat(core): add shared package for schema and vocabularies
refactor(core): move taxonomy, rights, corrections, uuid7 and text helpers
refactor(core): split SQLAlchemy models by schema domain
refactor(core): move publication predicates and shared view helpers
refactor(api): import shared schema from philfacilities_core
refactor(ingestion): import shared schema from philfacilities_core
refactor(api): update migration imports to core models
test(core): cover vocabulary, publication and metadata invariants
chore(deps): drop ingestion dependency on the api package
```

## 16. Rollback

Revert the Phase 2 commits in reverse order. The migrations were not moved, so there is no history
rewrite to undo. Restore `apps/ingestion/pyproject.toml`'s temporary `philfacilities-api` dependency
only as part of the revert, never as a forward fix.

## 17. Do not

- Do not move Alembic history into core.
- Do not change a model's table, column, constraint, index, or default.
- Do not \"improve\" a publication predicate while moving it.
- Do not leave compatibility shims in `philfacilities_api` that re-export core.
- Do not let ingestion import an API service for a constant.
- Do not regenerate the OpenAPI document and commit the diff as if it were expected.
- Do not run a destructive ingestion workload against the working database.
