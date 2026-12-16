# PSGC Polygon Validation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Barangay-level PSGC codes that contradict PSA/COD-AB barangay polygons are corrected (or downgraded to municipality) by a finalize pass, fixing e.g. Mulanay Central Elementary School's Buenavista stamp.

**Architecture:** New pass `fill_location_psgc_from_polygons` in `psgc_spatial_fill.py` reusing `BoundaryIndex` + `classify(prefer_map=True)` over atlas geojson polygons grouped by municipality; wired into `finalize_data` after `psgc_spatial_fill` behind a `polygons_path` option (CLI default: repo atlas dir).

**Tech Stack:** Python 3.12+, shapely, SQLAlchemy, pytest.

**Spec:** `docs/superpowers/specs/2026-12-16-psgc-polygon-validation-design.md`

## Global Constraints

- Source claims are never erased: every change writes a derived `AttributeAssertion` (`psgc-polygon-v1`).
- Only barangay-level codes with coordinates are examined; conflicts/missing files leave rows unchanged.
- No API/OpenAPI shape change; no new dependency (shapely already used).

## Review Focus

- A point on a polygon border between two barangays must not flip-flop codes between runs (idempotent: same-code → unchanged).
- A municipality file missing from the polygons dir must skip only that municipality, not abort the pass.
- Downgrade must never produce a code outside the current municipality (`code[:7] + "000"`).
- Dry run (`apply=False`) must plan identical stats without writing assertions.
- Codeless or municipality-level locations are untouched by this pass (other passes own them).

---

### Task 1: Polygon loading + validation pass + finalize wiring

**Files:**
- Modify: `apps/ingestion/philfacilities_ingest/domain/psgc_spatial_fill.py`
- Modify: `apps/ingestion/philfacilities_ingest/pipeline/finalize.py` (param + run after `psgc_spatial_fill`)
- Modify: `apps/ingestion/philfacilities_ingest/commands/pipeline.py` (`--polygons-path`, default repo atlas dir)
- Test: `apps/ingestion/tests/test_psgc_spatial_fill.py` (unit), `apps/ingestion/tests/test_psgc_spatial_fill_sql.py` (integration)
- Modify docs: `docs/ingestion.md` (finalize pass list), `docs/web.md` only if it names finalize passes

**Interfaces:**
- Produces: `POLYGON_RESOLUTION_VERSION = "psgc-polygon-v1"`; `load_barangay_polygons(polygons_dir: Path, municipality_code: str) -> list[BoundaryFeature]`; `fill_location_psgc_from_polygons(session, polygons_dir, apply=False) -> SpatialFillStats`.
- Consumes: `BoundaryIndex`, `classify`, `GeographyIndex`, `_latest_real_release`, `_existing_psgc_claims` (existing, same module/`psgc_fill`).

- [ ] **Step 1: Write failing tests**

Unit (`test_psgc_spatial_fill.py`): tmp dir with `405628000.json`-style file (features: Buenavista box x0–1, Barangay 2 box x1–2). Assert `load_barangay_polygons` returns features with 10-digit codes (`0405628013`, `0405628008`), admin_level 10. Assert decision helper/pass dry-run logic via a fake-free pure path: containing-other → target containing code; outside-all → municipality code; same → unchanged.

Integration (`test_psgc_spatial_fill_sql.py`): units/facility/location stamped Buenavista at a point inside the Barangay 2 box; run pass with `apply=True`; assert code becomes Barangay 2 and a `psgc-polygon-v1` assertion exists. Second location outside every box → municipality code.

- [ ] **Step 2: Run tests to verify failure**

Run: `uv run --all-packages pytest apps/ingestion/tests/test_psgc_spatial_fill.py -k polygon -q`
Expected: FAIL (functions missing). Integration leg skips without DB locally.

- [ ] **Step 3: Implement**

In `psgc_spatial_fill.py`:
- `load_barangay_polygons(polygons_dir, municipality_code)`: file = `polygons_dir / f"{municipality_code[1:]}.json"` (`0405628000` → `405628000.json`); missing → `[]`. Each feature: `BoundaryFeature(psgc_code=id.zfill(10), admin_level=10, geographic_level="barangay", parent_psgc_code=parent.zfill(10), geom=shape(geometry))`, skipping invalid/empty geoms.
- `fill_location_psgc_from_polygons(session, polygons_dir, *, apply=False)`: latest real release + `GeographyIndex` (same as `fill_location_psgc_from_map`); iterate current locations with coordinates and barangay-level code (`len==10 and code[7:] != "000"`) via partitioned query; group by municipality (`code[:7]+"000"`), lazily load that municipality's features into a `BoundaryIndex`; lookup point:
  - resolved & code != current → `classify(current, lookup, geography, prefer_map=True)`; write if outcome in `WRITE_OUTCOMES` (assertion version `POLYGON_RESOLUTION_VERSION` — parameterize `_apply_decision` with a `version` kwarg defaulting to `SPATIAL_RESOLUTION_VERSION`).
  - `NO_BOUNDARY` → downgrade decision to municipality code when the loaded feature list is non-empty (file existed); skip when no file.
  - `POLYGON_CONFLICT`/`INCONSISTENT` → unchanged.
  Return `SpatialFillStats` with rows/outcomes like the existing pass.
- `finalize.py`: add `polygons_path: Path | None = None` param; after spatial fill, `run("psgc_polygon_validation", fill_location_psgc_from_polygons, polygons_dir=polygons_path, apply=apply)` guarded like curated (skip when `polygons_path is None`).
- `commands/pipeline.py`: `--polygons-path` option defaulting to `REPO_ROOT/apps/website/public/atlas/geo/m` (import the constant from finalize), pass through.

- [ ] **Step 4: Run tests to verify pass**

Run: `uv run --all-packages pytest apps/ingestion/tests/test_psgc_spatial_fill.py apps/ingestion/tests/test_psgc_spatial_fill_sql.py apps/ingestion/tests/test_finalize.py -q` plus `ruff check`/`ruff format --check` on touched files.
Expected: PASS (DB legs skip without a test database).

- [ ] **Step 5: Docs**

`docs/ingestion.md`: add `psgc_polygon_validation` to the finalize pass sequence with its input (`--polygons-path`, COD-AB atlas polygons) and override/downgrade rules.

- [ ] **Step 6: Commit**

```bash
git add apps/ingestion/philfacilities_ingest/domain/psgc_spatial_fill.py apps/ingestion/philfacilities_ingest/pipeline/finalize.py apps/ingestion/philfacilities_ingest/commands/pipeline.py apps/ingestion/tests/test_psgc_spatial_fill.py apps/ingestion/tests/test_psgc_spatial_fill_sql.py docs/ingestion.md docs/superpowers/specs/2026-12-16-psgc-polygon-validation-design.md docs/superpowers/plans/2026-12-16-psgc-polygon-validation.md
git commit -m "feat(ingest): validate barangay PSGC codes against PSA/COD-AB polygons"
```
