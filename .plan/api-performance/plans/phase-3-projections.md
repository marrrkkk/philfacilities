# Phase 3: Aggregate projections and ETags

> **Parent**: [../03-implementation-plan.md](../03-implementation-plan.md) §7
> **Status**: Not started.
> **Goal**: Remove repeated national scans from `/v1/statistics`, `/v1/coverage`, and
> `/v1/quality/summary`, and make their conditional requests return 304 instead of a new body
> every second.
> **Depends on**: Phase 0.
> **Contract impact**: `as_of` becomes the read-side projection refresh time, not request time.

## Files

| File | Change |
|---|---|
| `apps/api/migrations/versions/0040_*.py` | statistics and coverage projections |
| `apps/api/migrations/versions/0041_*.py` | `stats.api_read_state` |
| `apps/api/philfacilities_api/services/statistics_mv.py` | read/fallback helper (new) |
| `apps/api/philfacilities_api/services/coverage_stats_mv.py` | read/fallback helper (new) |
| `apps/api/philfacilities_api/api/statistics_routes.py` | read projections, stable `as_of` |
| `apps/api/philfacilities_api/api/quality_routes.py` | one-pass counts, stable `as_of` |
| `apps/ingestion/philfacilities_ingest/pipeline/coverage_refresh.py` | refresh all projections, update read state |
| `tests/test_read_projections.py` | reconciliation, fallback, refresh (new) |
| `tests/test_api_integration.py` | statistics/coverage/quality equality and 304 |
| `docs/api.md`, `docs/data-model.md`, `docs/ingestion.md`, `docs/operations.md` | semantics |

Revision numbers are indicative.

## Task 3.1: Statistics projection

### View

`stats.api_statistics` has one row per dimension group and one per location group:

| Column | Dimension row | Location row |
|---|---|---|
| `kind` | `'dimension'` | `'location'` |
| `inclusion_class` | value | null |
| `ownership_type` | value | null |
| `facility_type` | value | null |
| `is_synthetic` | value | null |
| `precision` | null | value |
| `region_prefix` | null | value |
| `facility_count` | count | count |
| `coordinate_count` | null | count with numeric coordinates |
| `refreshed_at` | timestamp | timestamp |

Build from the same publication gate and current-location predicate as the live endpoint.
Use two `SELECT`s joined by `UNION ALL`, then a unique index over all grouping columns with
`NULLS NOT DISTINCT` (PostgreSQL 15+). If the deployment is older, use `COALESCE` expressions
and document why.

### Read path

`services/statistics_mv.py`:

- `statistics_mv_available(session)`: view exists and is populated;
- `read_statistics_mv(session)`: returns a payload equivalent to `StatisticsOut`, including
  `by_precision`, `by_region`, `by_inclusion_class`, `by_ownership_type`, `by_category`,
  totals, and `with_coordinates`;
- region names and `source_releases` stay live (small queries);
- `as_of` comes from `stats.api_read_state`; if the row is absent, use `utcnow()`.

In `statistics`, try the projection first. On any missing/unpopulated view or read error,
fall back to the existing live queries. Do not half-merge projection and live counters.

### Tests

- `test_statistics_mv_reconciles_with_live`: call the live query and the projection reader;
  assert every count and every list entry matches on the fixture database.
- `test_statistics_falls_back_when_view_missing`: monkeypatch availability to false; the
  endpoint still returns the live result.
- `test_statistics_publication_gate`: a restricted facility added to the fixture never appears.
- `test_statistics_as_of_is_stable_across_requests`.
- `test_statistics_etag_returns_304` (see Task 3.4).

## Task 3.2: Coverage projection

Two views are clearer than one:

- `stats.api_coverage_dimensions`:
  `(inclusion_class, ownership_type, facility_type, facility_subtype, facility_count,
  coordinate_count, refreshed_at)`.
- `stats.api_coverage_regions`:
  `(region_prefix, facility_count, coordinate_count, refreshed_at)`.

Unique indexes over the grouping columns with `NULLS NOT DISTINCT`.

The read path joins the projection rows with the live source/dataset/release metadata and
returns the same `CoverageOut` shape. `registry_records` stays a live `count(*)` (small and
needed for the “includes non-public records” caveat). Source coverage, LGU buckets, and
freshness stay live.

### Tests

- `test_coverage_mv_reconciles_with_live`: counters, coordinate counts, subtypes, and regions.
- `test_coverage_source_rows_stay_live`: a dataset/release change is visible without a view
  refresh.
- `test_coverage_falls_back_when_views_missing`.
- `test_coverage_as_of_stable`.

### Performance note

The research traced the live route at ~8.5 s of SQL under load: dimension join 62%, region
join 25%, `count(*)` 11%. The projection removes the two national joins. If `registry_records`
still dominates, add a small registry-total projection later; do not guess.

## Task 3.3: Quality summary one-pass counts

Replace the three separate facility counts:

```python
row = db.execute(
    select(
        func.count().label("total"),
        func.count().filter(Facility.publication_status == "public").label("published"),
        func.count().filter(Facility.is_synthetic.is_(True)).label("synthetic"),
    ).select_from(Facility)
).one()
```

Keep the precision, issue, match, dataset, and ingestion-run queries separate; they are small.
Add a projection only if the route still misses its target after this change.

`as_of` comes from `stats.api_read_state`, with a `utcnow()` fallback. This makes the ETag
stable until a refresh.

### Tests

- `test_quality_counts_match_previous_queries`
- `test_quality_as_of_stable`
- `test_quality_etag_returns_304`
- Existing `test_quality_summary_is_measured_not_editorial` must keep passing.

## Task 3.4: Read state and ETags

### Table

Migration `0041`:

```sql
CREATE TABLE stats.api_read_state (
    singleton boolean PRIMARY KEY DEFAULT true CHECK (singleton),
    refreshed_at timestamptz NOT NULL
);
INSERT INTO stats.api_read_state (singleton, refreshed_at) VALUES (true, now());
```

Helper:

```python
def read_state_timestamp(session) -> datetime | None:
    ...
```

Endpoints use the timestamp for `as_of`; if the table is absent or empty, they fall back to
`datetime.now(UTC)` (current behavior).

### Why a single row

Statistics, coverage, and quality share one “data version”. Update it only after every
projection refresh succeeds. If one view fails, the timestamp stays old: conservative, not
false. The endpoints still return correct data because each has its own fallback or its own
refreshed view.

### Refresh flow

Modify `refresh_all_mvs`:

- add the new views to the tuple (`api_statistics`, `api_coverage_dimensions`,
  `api_coverage_regions`, plus `api_map_cells` from Phase 2);
- collect failures instead of only logging them;
- return `True` only when every view refreshed;
- when true, update `stats.api_read_state` on a short-lived autocommit connection;
- never fail publication because a refresh failed.

Start with the existing worker cap; if six views make publication latency unacceptable,
raise it to at most 4 after measuring DB CPU/IO. Do not open one connection per view without a
cap.

### Tests

- `test_read_state_updates_after_successful_refresh`
- `test_read_state_not_updated_when_one_view_fails` (monkeypatch one refresh to raise)
- `test_statistics_coverage_quality_as_of_match_read_state`
- `test_conditional_requests_return_304` for all three endpoints
- `test_etag_changes_after_refresh`

Use the existing field-coverage hook test as the pattern:
`tests/test_api_integration.py::test_publication_refresh_hook_updates_field_coverage`.

### ETag caveat

`conditional_json` hashes the serialized body. If `as_of` is stable, the ETag is stable. If
the team rejects the semantic change, the alternative is to exclude `as_of` from the hash and
keep request-time `as_of`; that makes the ETag stable but the body still changes. Choose one
and document it in the ADR. Do not mix the two.

## Task 3.5: Docs

- `docs/api.md`: `as_of` is the projection refresh time; ETag/304 behavior.
- `docs/data-model.md`: view definitions, unique indexes, fallback.
- `docs/ingestion.md`: refresh hook, order, cost, failure behavior.
- `docs/operations.md`: how to refresh manually, how to detect staleness, rollback.
- `docs/decisions/`: ADR for read projections and `as_of`.

## Exit gate

- [ ] Statistics and coverage projections reconcile with the live queries.
- [ ] Quality summary uses one facility scan.
- [ ] `/v1/statistics`, `/v1/coverage`, and `/v1/quality/summary` return 304 on a matching
      `If-None-Match`.
- [ ] `as_of` is stable across requests and changes after a refresh.
- [ ] Refresh hook updates read state only after all views succeed; failures are logged and
      non-fatal.
- [ ] Fallbacks work when a view is missing or unpopulated.
- [ ] Targets: statistics ≤ 200 ms, coverage ≤ 300 ms, quality ≤ 300 ms p95 (local, serial).
- [ ] Docs and ADR updated.

## Rollback

- Downgrade drops the views and read-state table; endpoints fall back to live queries.
- If only the `as_of` change is rejected, restore `datetime.now(UTC)` while keeping the
  projections.
- No canonical data is modified.

## Time estimate

Three to four days: one for statistics, one to two for coverage, half a day for quality and
ETags, half a day for refresh tests.
