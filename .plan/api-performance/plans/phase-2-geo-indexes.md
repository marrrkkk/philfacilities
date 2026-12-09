# Phase 2: Indexes and geospatial paths

> **Parent**: [../03-implementation-plan.md](../03-implementation-plan.md) §6
> **Status**: Not started.
> **Goal**: Make filtered lists use a matching index, make `/within` stop sorting every match,
> make `/nearby` use a KNN index scan, and make national map clustering read pre-aggregated
> cells instead of scanning every current location.
> **Depends on**: Phase 0.
> **Contract impact**: `/within` gains an additive `sort` parameter; defaults stay unchanged.

## Files

| File | Change |
|---|---|
| `apps/api/migrations/versions/0038_*.py` | partial facility-type feed index |
| `apps/api/migrations/versions/0039_*.py` | `stats.api_map_cells` |
| `apps/api/philfacilities_api/api/facilities.py` | `/within` sort, `/nearby` KNN, map cell read path |
| `apps/api/philfacilities_api/services/map_cells.py` | view availability/read helper (new) |
| `apps/ingestion/philfacilities_ingest/pipeline/coverage_refresh.py` | refresh map cells |
| `tests/test_api_integration.py` | sort equivalence, nearby order, map reconciliation |
| `tests/test_map_cells.py` | projection reconciliation and fallback (new) |
| `apps/api/tests/contract/test_api_contract.py` | `sort` parameter and docs contract |
| `docs/api.md`, `docs/web.md`, `docs/data-model.md` | parameter, map cells, index |

Revision numbers are indicative; take the next free revision at implementation time. The
working database may already be at `0037` after Phase 0.

## Task 2.1: Partial feed index for filtered lists

### Migration

Create the next revision, then:

```python
def upgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            """
            CREATE INDEX CONCURRENTLY IF NOT EXISTS
              ix_core_facilities_public_type_feed
            ON core.facilities (facility_type, updated_at DESC, id DESC)
            WHERE publication_status = 'public'
            """
        )


def downgrade() -> None:
    with op.get_context().autocommit_block():
        op.execute(
            "DROP INDEX CONCURRENTLY IF EXISTS "
            "core.ix_core_facilities_public_type_feed"
        )
```

Notes:

- Start without `INCLUDE (slug)`. The list selects the full entity, so a covering column is
  not needed; add it only if a later measured query projects only `slug`.
- The partial predicate is correct as restricted records are added; it is not an “all rows are
  public today” shortcut.
- One index, one migration. Do not add speculative indexes for every filter.

### Tests

- `test_public_type_feed_index_exists`: query `pg_indexes.indexdef`, assert the name, columns,
  and `WHERE` clause. The test database runs Alembic to head, so the index is present.
- `test_filtered_list_order_unchanged`: compare IDs and `updated_at` order before/after on the
  fixture database for `type=school`, `type=school&subtype=...`, and a combined filter.
- `test_unfiltered_list_plan_unchanged`: no regression for the browse path.

### Benchmark

```bash
just benchmark-api --samples 20 --timeout 30 --json > var/reports/api-perf/phase2-index.json
```

Compare `filtered list` and `list full`. The expected SQL result is 6.69 s → 9.45 ms for the
type-filtered page, but the route target is p95 ≤ 250 ms including serialization.

## Task 2.2: `/within` explicit sort modes

### Contract

Add:

```python
sort: Literal["updated", "none", "distance"] = Query("updated")
```

Default `updated` preserves today's behavior. Update `docs/api.md` and regenerate OpenAPI and
the TypeScript client in the same change. No first-party client calls `/within`; the website
map uses `/v1/facilities/map`.

### Implementation

In `facilities_within`:

- `sort="updated"`: keep the existing geography `ST_Intersects` query and
  `ORDER BY Facility.updated_at DESC`.
- `sort="none"`: no `ORDER BY`. Use numeric bounds:

  ```python
  FacilityLocation.is_current.is_(True),
  FacilityLocation.latitude.is_not(None),
  FacilityLocation.longitude.is_not(None),
  FacilityLocation.latitude.between(min_lat, max_lat),
  FacilityLocation.longitude.between(min_lon, max_lon),
  ```

  The existing partial index `ix_core_facility_locations_current_lat_lon` serves this path.
  Do not add a new index. Preserve the bbox validation, filters, and publication gate.
- `sort="distance"`: order by distance from the bbox center using the same KNN form as
  `/nearby`. If the plan check shows a bitmap + sort, use the scoped `SET LOCAL
  enable_bitmapscan = off` pattern there too. Distance is meters; the response shape does not
  add a distance field.

The response remains `FacilityMapResponse`; `truncated` still means “more than `limit` matched”.
For `sort="none"`, document that the order is unspecified and not cursor-stable.

### Correctness guard

Add an integration test that all current locations with `geom IS NOT NULL` have numeric
latitude/longitude. The numeric fast path must not silently drop a mappable point:

```sql
SELECT count(*) FROM core.facility_locations
WHERE is_current AND geom IS NOT NULL
  AND (latitude IS NULL OR longitude IS NULL);
```

Expected 0. If it is ever non-zero, fall back to the geography path for that request and open
a data-quality issue; do not invent coordinates.

### Tests

- `test_within_sort_default_is_updated`
- `test_within_sort_none_returns_same_ids` (compare sets, ignore order)
- `test_within_sort_distance_is_monotonic` (compute haversine from bbox center)
- `test_within_invalid_sort_is_422`
- `test_within_filters_survive_all_sorts`
- `test_within_bbox_limit_still_applies`
- `test_within_default_order_unchanged`
- Contract test: `/within` parameters include `sort` with the three values and default
  `updated`; `docs/api.md` mentions it.

### Benchmark

`/within?bbox=120.9,14.4,121.1,14.7&sort=none&limit=500` should be p95 ≤ 300 ms. The research
measured 1.27 s → 213 ms for the geography path and 3.43 s → 9.18 ms for the numeric path
(SQL only).

## Task 2.3: `/nearby` KNN

### Implementation

Replace the `ST_Distance` + sort query with a lateral KNN:

```python
point = cast(func.ST_SetSRID(func.ST_MakePoint(lon, lat), 4326), Geography)
distance = FacilityLocation.geom.op("<->")(point)
nearest = (
    select(FacilityLocation.facility_id, distance.label("distance"))
    .join(Facility, Facility.id == FacilityLocation.facility_id)
    .where(
        *conditions,
        FacilityLocation.is_current.is_(True),
        FacilityLocation.geom.is_not(None),
        func.ST_DWithin(FacilityLocation.geom, point, radius_m),
    )
    .order_by(distance)
    .limit(selected_limit + 1)
    .lateral("nearest")
)
query = (
    select(Facility)
    .join(nearest, nearest.c.facility_id == Facility.id)
    .order_by(nearest.c.distance)
)
db.execute(text("SET LOCAL enable_bitmapscan = off"))
rows = list(db.scalars(query).all())
```

The publication filter and all caller filters go inside the lateral so the limit counts only
eligible rows. The outer join only materializes the entities in distance order.

`SET LOCAL` is transaction-scoped. The read route never commits. Add a test that the next
request on the same pooled connection does not inherit it:

```python
assert session.scalar(text("SELECT current_setting('enable_bitmapscan')")) == "on"
```

after the request transaction is closed.

**Fallback**: if reviewers reject `SET LOCAL`, use the adaptive inner-limit form: order by
`<->` without the radius filter, limit `limit * 4`, apply `ST_DWithin` outside, and grow while
fewer than `limit` rows are returned. Never return fewer rows than the exact query when enough
candidates exist.

### Tests

- `test_nearby_is_distance_ordered` (existing, keep)
- `test_nearby_returns_exact_set_for_dense_point`: compare IDs to the old `ST_Distance` query
  for a radius that returns fewer than the limit.
- `test_nearby_returns_exact_set_for_sparse_point`: a rural coordinate; assert all expected
  rows, not just some.
- `test_nearby_respects_radius_and_limit`
- `test_nearby_filters_and_publication_gate`
- `test_nearby_setting_does_not_leak`
- Plan check: no `Sort` node over the candidate set; index scan on
  `ix_core_facility_locations_current_geom`.

### Benchmark

`nearby` p95 ≤ 150 ms. Research SQL: 394 ms → 27.6 ms; lateral with `SET LOCAL` 31.4 ms.

## Task 2.4: Map cell projection

### Migration

Create `stats.api_map_cells`:

```sql
CREATE MATERIALIZED VIEW stats.api_map_cells AS
WITH points AS (
    SELECT l.latitude::float8 AS lat, l.longitude::float8 AS lon
    FROM core.facility_locations l
    JOIN core.facilities f ON f.id = l.facility_id
    WHERE l.is_current
      AND l.latitude IS NOT NULL
      AND l.longitude IS NOT NULL
      AND f.publication_status = 'public'
),
resolutions(resolution_deg) AS (
    VALUES (0.01::numeric), (0.05::numeric), (0.25::numeric), (1.0::numeric)
)
SELECT r.resolution_deg,
       floor(p.lon / r.resolution_deg)::int AS ix,
       floor(p.lat / r.resolution_deg)::int AS iy,
       count(*) AS n,
       sum(p.lat) AS sy,
       sum(p.lon) AS sx,
       now() AS refreshed_at
FROM points p
CROSS JOIN resolutions r
GROUP BY r.resolution_deg, ix, iy;
```

Create a unique index on `(resolution_deg, ix, iy)` so `REFRESH CONCURRENTLY` works, then
populate:

```python
op.execute(f"{MAP_CELLS_SQL} WITH NO DATA")
op.execute("CREATE UNIQUE INDEX ... ON stats.api_map_cells (resolution_deg, ix, iy)")
op.execute("REFRESH MATERIALIZED VIEW stats.api_map_cells")
```

The view definition must match the live `/map` cluster predicate. If the live predicate
changes, change both in the same commit. Add a reconciliation test so a divergence fails.

### Read path

Add `services/map_cells.py`:

- `map_cells_available(session)`: view exists and `ispopulated`.
- `read_map_cells(session, resolution_deg, bbox)`: returns rows in the bbox index range.

In `facilities_map`:

1. Keep the existing point probe. If it returns ≤ `max_map_points`, return points as today.
2. If any non-bbox filter is present (`type`, `q`, `psgc`, `source`, precision, dates, etc.),
   use the existing live cluster query. The projection is unfiltered by design.
3. Otherwise compute `cell_deg` as today. Choose the finest stored resolution
   `res <= cell_deg / 2`; if none, use the live query.
4. Read stored cells overlapping the bbox:
   `ix BETWEEN floor(min_lon/res) AND floor(max_lon/res)`, same for `iy`.
5. Aggregate in Python into the requested grid with origin `min_lon, min_lat`:
   `target_lon = floor(((ix + 0.5) * res - min_lon) / cell_deg)`, same for latitude.
   Sum `n`, `sy`, `sx`; center is `sum(sy)/sum(n)`, `sum(sx)/sum(n)`.
6. `total = sum(n)` over all read cells. Sort target cells by count descending, take
   `max_map_clusters + 1`; `truncated` when more. Label and response shape unchanged.
7. If the view is missing, unpopulated, or returns no rows for a non-empty bbox, fall back to
   the live query. An empty bbox legitimately returns zero clusters.

The centroid error is bounded by the stored resolution, which is at most half the requested
cell. Tests assert half a cell.

### Refresh

Add `stats.api_map_cells` to `refresh_all_mvs` in
`apps/ingestion/philfacilities_ingest/pipeline/coverage_refresh.py`. Start with the existing
worker cap; if six views make publication slow, raise it to at most 4 after measuring DB load.
Failures stay non-fatal.

### Tests

`tests/test_map_cells.py`:

- view exists, is populated, has the unique index;
- for sampled bboxes and zooms, `total` equals the live count of public current locations;
- cluster centroids are within half a cell of the live weighted mean;
- forcing cluster mode (`max_map_points=1`) uses the cell path (monkeypatch a sentinel or
  inspect SQL);
- a filtered request still uses the live path and returns correct results;
- a missing/unpopulated view falls back to the live path;
- `truncated` is true when the target cell count exceeds `max_map_clusters`;
- empty bbox returns zero, not an error.

### Benchmark

National map p95 ≤ 300 ms; city cluster p95 ≤ 150 ms. Research SQL: national 722 ms on a
points projection, 16.3 ms on 0.25° cells; city 44.8–66.3 ms on 0.01° cells.

## Task 2.5: Update docs

- `docs/api.md`: `/within` `sort` values and default; map cell behavior and filter fallback.
- `docs/web.md`: confirm the website map uses `/v1/facilities/map`, not `/within`.
- `docs/data-model.md`: new partial index and map cell projection; refresh and fallback.
- `docs/operations.md`: refresh cost and rollback.
- `docs/testing.md`: new tests and benchmark scenarios.

## Exit gate

- [ ] Partial type index exists and the filtered list plan uses it; unfiltered list unchanged.
- [ ] `/within` default unchanged; `none` and `distance` tested; invalid sort is 422.
- [ ] `/nearby` exact set matches the old query on dense and sparse points; no setting leak.
- [ ] Map cell projection reconciles with live counts and centroids within half a cell.
- [ ] Filters fall back to the live map query.
- [ ] Projection refresh is wired and non-fatal.
- [ ] OpenAPI and generated client updated for `sort`.
- [ ] Targets: filtered list ≤ 250 ms, within `none` ≤ 300 ms, nearby ≤ 150 ms, national map
      ≤ 300 ms p95 (local, serial).
- [ ] No restricted row or coordinate is exposed.

## Rollback

- Drop the new index; filtered lists return to the old plan.
- Remove the `sort` parameter from the route and generated client; default behavior was
  unchanged, so clients are unaffected during rollout.
- Restore the `ST_Distance` nearby query.
- Drop `stats.api_map_cells`; the map uses the live query.
- No canonical data is modified by any of these.

## Time estimate

Three to four days: one for the index and `/within`, one to two for map cells and
reconciliation, half a day for nearby and tests.
