# Appendix: File move map

> **Purpose**: One old-path to new-path table for the whole reset.
> **Rule**: `git mv` every tracked file. Paths in this table are relative to the repository root.
> **Note**: Python import package names do not change when only the workspace folder changes.

## 1. Apps and packages

| Current | Target | Notes |
|---|---|---|
| `apps/web/` | `apps/website/` | Next.js app; package name becomes `@philfacilities/website` |
| `apps/ingest/` | `apps/ingestion/` | Import package stays `philfacilities_ingest` |
| `apps/mcp/` | `packages/mcp/` | Import package stays `philfacilities_mcp` |
| `packages/api-client/` | `packages/api-client/` | No move |
| none | `packages/core/` | New shared package |

## 2. Shared core

| Current | Target |
|---|---|
| `apps/api/philfacilities_api/models.py` | `packages/core/philfacilities_core/db/models/` (split) |
| `apps/api/philfacilities_api/taxonomy.py` | `packages/core/philfacilities_core/domain/taxonomy.py` |
| `apps/api/philfacilities_api/rights.py` | `packages/core/philfacilities_core/domain/rights.py` |
| `apps/api/philfacilities_api/corrections.py` | `packages/core/philfacilities_core/domain/corrections.py` |
| `apps/api/philfacilities_api/uuid7.py` | `packages/core/philfacilities_core/domain/uuid7.py` |
| `apps/api/philfacilities_api/text_normalization.py` | `packages/core/philfacilities_core/domain/text.py` |
| `apps/api/philfacilities_api/publication.py` | `packages/core/philfacilities_core/db/publication.py` |
| `apps/api/philfacilities_api/search_terms_sql.py` | `packages/core/philfacilities_core/db/search_terms.py` |
| `apps/api/philfacilities_api/services/mv.py` | `packages/core/philfacilities_core/db/materialized_views.py` |
| `apps/api/philfacilities_api/services/coverage_mv.py` | Stays in `apps/api`; only shared names may move |
| `apps/api/migrations/` | Stays in `apps/api/migrations/`; imports update to core |
| `apps/api/alembic.ini` | Stays in `apps/api/alembic.ini` |

The model split is described in [../plans/phase-2-core.md](../plans/phase-2-core.md) section 5.

## 3. Ingestion module grouping

Current top-level modules (47) and their target:

| Current module | Target |
|---|---|
| `acquisition.py` | `acquisition/acquisition.py` |
| `scraper.py` | `acquisition/scraper.py` |
| `probe.py` | `acquisition/probe.py` |
| `storage.py` | `acquisition/storage.py` |
| `manifest.py` | `acquisition/manifest.py` |
| `ocr.py` | `acquisition/ocr.py` |
| `assertions.py` | `domain/assertions.py` |
| `compare.py` | `domain/compare.py` |
| `corrections.py` | `domain/corrections.py` |
| `discovery.py` | `domain/discovery.py` |
| `eligibility.py` | `domain/eligibility.py` |
| `fusion.py` | `domain/fusion.py` |
| `identity.py` | `domain/identity.py` |
| `matching.py` | `domain/matching.py` |
| `location_fill.py` | `domain/location_fill.py` |
| `location_preference.py` | `domain/location_preference.py` |
| `psgc_fill.py` | `domain/psgc_fill.py` |
| `psgc_spatial_fill.py` | `domain/psgc_spatial_fill.py` |
| `display_names.py` | `domain/display_names.py` |
| `slugs.py` | `domain/slugs.py` |
| `school_labels.py` | `domain/school_labels.py` |
| `school_refinement.py` | `domain/school_refinement.py` |
| `health_labels.py` | `domain/health_labels.py` |
| `health_refinement.py` | `domain/health_refinement.py` |
| `taxonomy_labels.py` | `domain/taxonomy_labels.py` |
| `validators.py` | `domain/validators.py` |
| `skip_reasons.py` | `domain/skip_reasons.py` |
| `aggregation.py` | `pipeline/aggregation.py` |
| `bulk_copy.py` | `pipeline/bulk_copy.py` |
| `bulk_rebuild.py` | `pipeline/bulk_rebuild.py` |
| `finalize.py` | `pipeline/finalize.py` |
| `lgu_inventory.py` | `pipeline/lgu_inventory.py` |
| `osm_boundaries.py` | `pipeline/osm_boundaries.py` |
| `release_rollback.py` | `pipeline/release_rollback.py` |
| `replay.py` | `pipeline/replay.py` |
| `reporting.py` | `reporting/reporting.py` |
| `source_report.py` | `reporting/source_report.py` |
| `rebuild_reports.py` | `reporting/rebuild_reports.py` |
| `source_inventory.py` | `reporting/source_inventory.py` |
| `native.py` | `native.py` (stays; single optional wrapper) |
| `cli.py` | `cli.py` (stays; console entry point) |
| `config.py` | `config.py` (stays) |
| `contracts.py` | `contracts.py` (stays) |
| `fixtures.py` | `fixtures.py` (stays) |
| `source_candidates.py` | `source_candidates.py` (stays) |
| `source_runner.py` | `source_runner.py` (stays) |

Already grouped:

| Current | Target |
|---|---|
| `commands/` | `commands/` (no move) |
| `pipeline/canonical.py`, `common.py`, `coverage_refresh.py`, `geography.py`, `locking.py`, `release.py`, `runner.py`, `staging.py`, `stats.py` | `pipeline/` (add the moved modules) |
| `sources/catalog.py`, `checks.py`, `common.py`, `definitions.py`, `registry.py`, `registry_data.py` | `sources/` (metadata and registry) |
| `sources/<source>.py` (all source-specific modules) | `sources/adapters/<source>.py` |

Source adapter list to move into `sources/adapters/`:

```text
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
```

## 4. Rust

| Current | Target |
|---|---|
| `Cargo.toml` (root workspace) | Delete |
| `Cargo.lock` (root) | `apps/ingestion/rust/Cargo.lock` |
| `crates/philfacilities-native/` | `apps/ingestion/rust/philfacilities-native/` |
| `target/` (root) | Delete; each app-local workspace has its own `target/` |
| none | `apps/ingestion/rust/Cargo.toml` (new workspace) |

Future rust-anything crates:

```text
apps/ingestion/rust/<unit>-rs/
apps/api/rust/<unit>-rs/        only if an API profile justifies it
```

Never:

```text
crates/
rust/
Cargo.toml
Cargo.lock
target/
```

## 5. Fixtures and data

| Current | Target |
|---|---|
| `database/fixtures/` | `apps/ingestion/fixtures/` |
| `database/` | Remove when empty |
| `data/sources/` | Stays |
| `var/raw/`, `var/reports/` | Stays, gitignored |

## 6. Tests

| Current | Target |
|---|---|
| `tests/test_api_contract.py` | `apps/api/tests/contract/test_api_contract.py` |
| `tests/test_api_intake.py` | `apps/api/tests/integration/test_api_intake.py` |
| `tests/test_api_integration.py` | `apps/api/tests/integration/test_api_integration.py` |
| `tests/test_mcp_mount.py` | `apps/api/tests/integration/test_mcp_mount.py` |
| `tests/test_public_projection.py` | `tests/repo/test_public_projection.py` |
| `tests/test_scheduling.py` | `apps/ingestion/tests/test_scheduling.py` |
| `tests/test_storage.py` | `apps/ingestion/tests/test_storage.py` |
| `tests/test_rights.py` | `packages/core/tests/test_rights.py` if it tests vocabulary; otherwise keep with its consumer |
| `tests/test_uuid7.py` | `packages/core/tests/test_uuid7.py` |
| Ingestion pipeline/identity/parser/rights-application tests | `apps/ingestion/tests/` |
| MCP tests | `packages/mcp/tests/` |
| `apps/ingest/tests/` | `apps/ingestion/tests/` |
| `apps/mcp/tests/` | `packages/mcp/tests/` |
| `apps/web/e2e/` | `apps/website/e2e/` |
| `conftest.py` | Stays at root |

The full root test list must be inspected one file at a time; the table is a guide, not permission to
move a cross-app test into one app.

## 7. Scripts

| Current | Target |
|---|---|
| `scripts/api_benchmark.py` | `apps/api/scripts/api_benchmark.py` |
| `scripts/api_dx_audit.py` | `apps/api/scripts/api_dx_audit.py` |
| `scripts/api_probe.py` | `apps/api/scripts/api_probe.py` |
| `scripts/capture_api_examples.py` | `apps/api/scripts/capture_api_examples.py` |
| `scripts/ingest_benchmark.py` | `apps/ingestion/scripts/ingest_benchmark.py` |
| `scripts/parser_parity.py` | `apps/ingestion/scripts/parser_parity.py` |
| `scripts/generate_data_reports.py` | `apps/ingestion/scripts/generate_data_reports.py` |
| `scripts/refresh_approved_sources.sh` | `apps/ingestion/scripts/refresh_approved_sources.sh` |
| `scripts/check_markdown_links.py` | Stays |
| `scripts/check_import_boundaries.py` | New |
| `scripts/check_repo_layout.py` | New |
| `scripts/db_*.sh` | Stay |
| `scripts/build_public_projection.py` | Stays |
| `scripts/verify_public_projection.py` | Stays |
| `scripts/publish_deploy.sh` | Stays |
| `scripts/smoke_check.sh` | Stays |
| `scripts/verify_release_urls.py` | Stays |

## 8. Root files that do not move

| File | Reason |
|---|---|
| `README.md`, `AGENTS.md`, `CONTRIBUTING.md`, `SECURITY.md`, `LICENSE`, `NOTICE`, `DATA-LICENSES.md` | Repository-level docs and policy |
| `pyproject.toml`, `uv.lock` | uv workspace |
| `package.json`, `pnpm-workspace.yaml`, `pnpm-lock.yaml` | pnpm workspace |
| `justfile` | Developer command facade |
| `Procfile`, `bin/post_compile` | Heroku contract |
| `conftest.py` | Shared test harness |
| `.github/` | CI |
| `data/`, `docs/`, `infra/`, `scripts/`, `tests/`, `var/` | Repository support |

## 9. Move commands

Run in order, one slice at a time:

```bash
# Phase 1
git mv apps/web apps/website
git mv apps/ingest apps/ingestion
mkdir -p packages
git mv apps/mcp packages/mcp
mkdir -p apps/ingestion/rust
git mv crates/philfacilities-native apps/ingestion/rust/philfacilities-native
git mv Cargo.lock apps/ingestion/rust/Cargo.lock
git rm Cargo.toml
git mv database/fixtures apps/ingestion/fixtures

# Phase 2
mkdir -p packages/core/philfacilities_core/{domain,db}
git mv apps/api/philfacilities_api/taxonomy.py packages/core/philfacilities_core/domain/taxonomy.py
# ... continue per the mapping

# Phase 3
mkdir -p apps/ingestion/philfacilities_ingest/{acquisition,domain,reporting,sources/adapters}
# ... continue per the mapping
```

After every slice, run the owning tests before starting the next one.
