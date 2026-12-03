# 03: Implementation plan

> **Purpose**: Sequence the work so every change is independently reviewable, reversible, and
> measured.
> **Rule**: A phase is not "mostly done"; its exit gate passes or the next phase does not
> start. Phases 1–3 may run in parallel only when they touch disjoint files.

## 1. Branch and commit strategy

1. **Phase 0** checkpoints the current dirty tree or records exactly what is uncommitted.
   Do not start a migration on an unaccounted working tree.
2. Create a long-lived branch: `perf/api-read-path`.
3. Use one commit per logical step inside a phase. A phase may be a short series:
   - config/query change;
   - tests;
   - docs;
   - evidence.
4. Do not combine a migration, an API query rewrite, and a client change in one commit.
5. If a phase becomes risky, use a worktree:
   ```bash
   git worktree add ../philfacilities-api-perf -b perf/api-read-path
   ```
6. Do not rewrite published history. Revert a phase with `git revert` on its commits.

## 2. Migration numbering

The latest revision at planning time is `0037_search_terms_single_pass_fold`. The numbers
below are indicative; take the next free revision at implementation time.

| Phase | Indicative revision | Purpose |
|---|---|---|
| 2 | `0038_api_perf_indexes` | partial facility feed index |
| 2 | `0039_api_perf_map_cells` | `stats.api_map_cells` |
| 3 | `0040_api_perf_statistics_coverage` | statistics and coverage projections |
| 3 | `0041_api_perf_read_state` | `stats.api_read_state` |

There is no new migration for the duplicate GiST index: `0036_uuidv7_and_geom_index`
already drops it. That revision and `0037_search_terms_fold` were pending on the measured
database; apply them before the implementation baseline.

Each migration must have a working `downgrade()`. A view migration drops its view and
indexes; the API falls back to the live query.

## 3. Phase sequence

| Phase | Change type | Main outcome | Depends on |
|---|---|---|---|
| 0 | Tooling/evidence | Baseline scenarios, plans, settings, and checkpoints | none |
| 1 | Behavior/query | Threshold, single-pass count, name-first suggest | 0 |
| 2 | Schema/query | Partial index, `/within`, `/nearby`, map cells | 0 |
| 3 | Schema/query | Statistics/coverage projections, stable `as_of`, ETags | 0 |
| 4 | Query/cleanup | Single JSON encode, detail bundle, index hygiene | 1–3 |
| 5 | Delivery | Docs, full verification, canary, close-out | 1–4 |

## 4. Phase 0: Baseline and guardrails

**Goal**: make the claims reproducible and give every later phase a before/after gate.

Tasks:

1. Record `git status`, the current commit, and the dirty paths. Checkpoint or explicitly
   account for uncommitted work.
2. Verify the database settings and `pg_trgm.similarity_threshold`; save the output.
3. Extend `apps/api/scripts/api_benchmark.py` with the missing scenarios:
   - `?type=school&limit=20` (filtered list);
   - national map `bbox=116.9,4.5,126.7,21.2&zoom=5`;
   - sparse map `bbox=121.0,14.5,121.02,14.52&zoom=16`;
   - `/v1/facilities/nearby?lat=14.6&lon=121.0&radius_m=5000&limit=50`;
   - `/v1/coverage`;
   - `/v1/quality/summary`;
   - conditional requests for statistics and sources (assert 200 vs 304).
4. Save a baseline JSON with `--samples 20` under `var/reports/api-perf/`.
5. Capture `EXPLAIN (ANALYZE, BUFFERS)` for the eight hot queries in
   [04-verification.md](04-verification.md).
6. Copy the durable subset to `docs/operations/evidence/2026-12-03-api-performance/`.

Exit: baseline JSON, plans, settings, and a clean checkpoint exist. No source behavior change.

## 5. Phase 1: Search and suggest

**Goal**: stop over-scanning trigrams and stop evaluating the scored set twice.

### 5.1 Trigram threshold

- Add `search_trigram_threshold` to `config.py`.
- Set it on connection creation in `db.py`.
- Add a fixture-based place-lookup comparison at 0.3 vs 0.55. If place recall regresses,
  scope the setting to the facility-search transaction with `SET LOCAL` instead of global.
- Document the setting.

### 5.2 Single-pass count

- In `list_facilities`, add the window count only for the first page of a relevance query with
  `total=true` and no cursor.
- Keep the separate count for cursor pages and for non-relevance browse.
- Preserve the response shape; `total` stays an integer or null.
- Add a test that `total` matches the separate-count result on a fixture database, and a test
  that cursor pages still report the correct remaining/total semantics chosen in
  [02-design.md](02-design.md) §3.2.

### 5.3 Suggest

- Add the name-first helper; use `ILIKE` with escaped tokens and a trigram fallback.
- Keep `lookup_places` and `did_you_mean`.
- Use the full `facility_search_scores` plan only as a fallback when the name lookup returns
  nothing.
- Add golden suggestions for exact, partial, multi-token, typo, place-only, and no-result
  queries. Assert the publication gate and the limit.

Exit: golden queries pass; suggest p95 ≤ 150 ms; relevance search p95 ≤ 400 ms; no `/v1`
parameter or field changes.

**Rollback**: remove the config/event; restore the route's full-plan call. All changes are
backward compatible.

## 6. Phase 2: Indexes and geospatial

**Goal**: make filtered lists, map clusters, `/within`, and `/nearby` use the intended access
paths.

### 6.1 Partial feed index

- Add the migration from [02-design.md](02-design.md) §4.1.
- Use `CREATE INDEX CONCURRENTLY` in an Alembic autocommit block.
- Measure `?type=school`, `?type=library`, and an unfiltered list before/after.
- Add only the `facility_type` index in this phase; queue other filters for a measured
  follow-up.

### 6.2 `/within`

- Add `sort` with default `updated`.
- Implement `none` with numeric bounds; implement `distance` with KNN.
- No website change is required: the website map calls `/v1/facilities/map`, not `/within`.
- Add contract tests for the parameter and integration tests that compare the unordered result
  set to the ordered set (same IDs, ignoring order).

### 6.3 `/nearby`

- Replace the `ST_Distance` order with the lateral KNN query.
- Execute `SET LOCAL enable_bitmapscan = off` before the query; add a test that the setting does
  not leak across pooled requests.
- If the setting is rejected in review, implement the adaptive inner-limit fallback instead.
- Add a plan regression test or a documented `EXPLAIN` gate.

### 6.4 Map cells

- Add the `stats.api_map_cells` migration and unique index.
- Build the read path in `facilities_map`; use cells only when the request has no non-bbox
  filters.
- Extend the refresh hook.
- Add reconciliation tests: for several bboxes/zooms, cell counts equal the live count and
  centroids are within half a cell.

Exit: filtered list uses the partial index (no 7k-row filter scan); `/within?sort=none` p95
≤ 300 ms; `/nearby` p95 ≤ 150 ms; national map p95 ≤ 300 ms; filtered map still correct via the
fallback.

**Rollback**: drop the index/view; keep the `sort` parameter (default behavior unchanged);
revert the query shape to `ST_Distance` if KNN is rejected.

## 7. Phase 3: Aggregate projections and ETags

**Goal**: remove repeated national scans and make conditional requests work.

### 7.1 Statistics projection

- Add `stats.api_statistics` with the two aggregations from the research.
- Add a unique index that supports `REFRESH CONCURRENTLY`.
- Read it in `statistics_routes.statistics`; fall back to the live queries if missing/stale.
- Reconcile the projection with the live result in an integration test.

### 7.2 Coverage projection

- Add `stats.api_coverage_dimensions` and `stats.api_coverage_regions`.
- Read them; keep source/dataset/release rows live.
- Reconcile counts and coordinate counts.

### 7.3 Quality summary

- Replace the three facility counts with one `count(*) FILTER` scan.
- Keep the other groups separate; add a projection only if the target is still missed.

### 7.4 Stable `as_of`

- Add `stats.api_read_state` (or an equivalent shared timestamp).
- Update it after all refreshes succeed.
- Use it for statistics, coverage, and quality `as_of`.
- Add ETag/304 tests: first request 200 with an ETag; second with `If-None-Match` returns 304;
  a payload change produces a new ETag.

### 7.5 Refresh hook

- Add the new views to `refresh_all_mvs`.
- Use one connection per view; never share a session across threads.
- Keep failures non-fatal for publication.
- Document the refresh cost and the fallback behavior in `docs/operations.md`.

Exit: statistics p95 ≤ 200 ms; coverage p95 ≤ 300 ms; quality p95 ≤ 300 ms; 304 works; all
projections reconcile with live queries on fixtures and the working database.

**Rollback**: downgrade drops the views/indexes; endpoints fall back to live queries. The read
state row can remain unused.

## 8. Phase 4: Serialization, detail, and index hygiene

**Goal**: remove the remaining per-request overhead without changing response bytes.

### 8.1 Single JSON encode

- Change `conditional_json` to return `Response(content=body, ...)`.
- Add a test that the body is byte-identical to the current JSON (modulo key order if the
  existing serializer sorts keys) and that the ETag is unchanged for the same payload.
- Verify 304 and `Content-Length: 0`.

### 8.2 Detail bundle

- Add the request-scoped loader bundle.
- Make `build_facility_detail` consume the summary/evidence it already loaded.
- Add a statement-count guard and a golden response test.

### 8.3 Index hygiene

- Verify migration `0036_uuidv7_and_geom_index` is applied and
  `core.idx_facility_locations_geom` is gone. It already drops the duplicate; do not add a
  second drop migration.
- Verify the remaining full index and the partial current index still serve the map/within
  queries.
- Defer the trigram/feed index decisions until a representative `pg_stat_user_indexes` window
  exists.

Exit: `/v1/sources` p95 ≤ 60 ms; detail p95 ≤ 80 ms; response bytes unchanged; no duplicate
statements in a detail trace; only one full GiST index on `core.facility_locations.geom`.

**Rollback**: revert the middleware/detail commit; if a dropped index is needed, recreate it
with `CREATE INDEX CONCURRENTLY` after evidence shows the regression.

## 9. Phase 5: Docs, verification, rollout

1. Update:
   - `docs/api.md`: `sort` on `/within`, suggest behavior, `as_of` semantics, ETag/304.
   - `docs/data-model.md`: new indexes/views, refresh and fallback.
   - `docs/ingestion.md`: refresh hook and cost.
   - `docs/operations.md`: refresh/rollback, settings.
   - `docs/testing.md`: new benchmark scenarios and gates.
   - `docs/decisions/`: new ADR for read projections and the trigram threshold.
2. Run the full gate:
   ```bash
   just check
   uv run pytest --require-integration
   just openapi-export
   just typegen
   just benchmark-api --samples 20 --json
   ```
3. Compare p50/p95 against the Phase 0 baseline; record the comparison.
4. Rehearse rollback on a scratch database:
   - downgrade the new migrations;
   - confirm the API still serves from fallbacks;
   - confirm no restricted rows are exposed.
5. Deploy order:
   - migration (indexes/views first, `WITH NO DATA` then refresh);
   - API code with fallbacks;
   - refresh all projections;
   - optional client opt-ins (`total=false` where a client does not render a count);
   - monitor.
6. Close the plan with dated evidence and a short “what changed / what was measured” note.

Exit: all checks pass, targets met or explicitly waived with evidence, docs updated, rollback
rehearsed.

## 10. Stop conditions

Stop and report instead of forcing a phase when:

- the working tree contains uncommitted user work that overlaps the phase;
- a projection cannot be reconciled with the live query;
- a query plan changes to a sequential scan on a national table without an explained reason;
- a change would remove or rename a `/v1` field or change a default;
- a migration cannot be reversed;
- the benchmark host is too noisy to distinguish the change (repeat later; do not tune to a
  single sample).
