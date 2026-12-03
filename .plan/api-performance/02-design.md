# 02: Target design

> **Purpose**: Define the query shapes, indexes, projections, and contract decisions before
> any code is written. If an implementation detail is not specified here, measure it in a
> spike before committing.
> **Rule**: Every fast path must have a correctness fallback and a publication-gate
> equivalent. No read projection may become a second source of truth.

## 1. Design principles

1. **Prefer one pass over two.** The database should evaluate the expensive scored set once
   per request. Counts, pages, and projections should be derived from that pass or from a
   refreshed projection.
2. **Prefer a projection over a repeated national scan.** Statistics, coverage, map cells, and
   field coverage are read-side projections. They are rebuilt after publication and never
   write canonical tables.
3. **Keep `/v1` additive.** New query parameters default to existing behavior. Faster
   behavior is opt-in at the client or invisible at the storage layer.
4. **Use the smallest index that serves the measured query.** A partial index on the public
   set is smaller than a composite index that carries a non-selective status column.
5. **Measure the plan, not only the clock.** A change is accepted only when the plan shows
   the intended access path and the repeated timing improves.
6. **Fallbacks are mandatory.** Missing MVs, stale MVs, and unusual filter combinations must
   still return the correct public result.

## 2. Configuration: trigram threshold

**Setting**: `PHILFACILITIES_SEARCH_TRIGRAM_THRESHOLD`, default `0.55`.

**Where**:

- `apps/api/philfacilities_api/config.py`: add `search_trigram_threshold: float = 0.55`.
- `apps/api/philfacilities_api/db.py`: on the SQLAlchemy `connect` event, execute
  `SET pg_trgm.similarity_threshold = :threshold` (use a literal from the validated settings,
  not string interpolation).
- Document the setting in `docs/getting-started.md` and `docs/api.md`.

**Why not only in the query?** The `%` operator is evaluated by the index scan; setting the
GUC after the statement starts is too late. A connection-level setting applies to every
search statement on that connection and is reset when the connection is returned/recreated.

**Place-lookup risk**: `lookup_places()` and `did_you_mean()` also use `%`. Phase 1 includes a
spike over a fixture set of place names. If a global 0.55 reduces place typo recall below the
agreed golden set, scope the setting to the facility-search transaction with `SET LOCAL`
instead of the connection event. Do not ship a global change without that comparison.

## 3. Search

### 3.1 Scored set

Keep `facility_search_scores()` as the single definition of the six branches. Do not duplicate
the scoring SQL in the API route. The following changes are query-shape changes around it.

### 3.2 Count and page in one pass

**Current**: `list_facilities` runs `count(*)` over the scored set, then the page query over
the same set (`apps/api/philfacilities_api/api/facilities.py:204-209`, `:252`).

**Target**:

- **First page, relevance, `total=true`, no cursor**: add
  `func.count().over().label("total_count")` to the page `SELECT`. Read the count from the
  first row. One scored-set evaluation.
- **Cursor page, relevance, `total=true`**: keep the existing separate count query. A window
  count after the cursor predicate counts only the remaining rows; carrying the original total
  in the cursor would change the cursor contract. The extra count is rare and correct. Revisit
  only if profiling shows cursor pages are hot.
- **`total=false`**: no count, no window column.
- **Non-relevance browse**: keep the existing separate count. It uses the feed indexes and is
  already cheap; do not complicate the browse path.

**SQL shape** (first page):

```sql
SELECT f.*, scores.score, count(*) OVER () AS total_count
FROM core.facilities f
JOIN (<scored union all>) scores ON scores.facility_id = f.id
WHERE f.publication_status = 'public' AND <conditions>
ORDER BY scores.score DESC, f.updated_at DESC, f.id DESC
LIMIT :limit_plus_one;
```

The route must not include `total_count` in the response; it only populates `total`. Keep the
response schema unchanged.

**Client opt-in**: the API default stays `total=true`. Clients that do not render a count can
pass `total=false`; the website directory and MCP list views should be evaluated in Phase 5
before changing. This keeps the `/v1` default and avoids a client change that is not measured.

### 3.3 Suggest

**Current**: full `facility_search_scores` plan (`apps/api/philfacilities_api/api/search.py:45-62`).

**Target**: a name-first helper in `apps/api/philfacilities_api/services/search_terms.py`
(or `services/search.py`), used by the route before the full-plan fallback.

Algorithm:

1. Parse the query with `parse_query(q, strip_intent=False)`; use `parsed.tokens`.
2. Keep tokens of length ≥ 3. If none, return place suggestions only.
3. Build an AND-ed substring predicate:
   `display_name ILIKE '%' || escaped(token) || '%'` for each token.
   Escape `%`, `_`, and `\` in the token; never interpolate raw user text.
4. Rank by `similarity(display_name, normalized_query) DESC, display_name ASC` and limit
   `max(1, limit // 2)` to leave room for places.
5. Apply `public_facility_index_filter()`.
6. If no rows, retry with the trigram operator at 0.55 on the full normalized query or the
   longest token. If still no rows, fall back to the existing `facility_search_scores` plan.
7. Keep `lookup_places()` and `did_you_mean()` as they are.

**Why ILIKE first**: the GIN trigram index supports `ILIKE '%...%'` and the measured warm
query was 1.6–2.1 ms. Trigram similarity at 0.55 is the typo fallback (8–11.5 ms). The full
plan is the last resort, not the first.

**Recall note**: this drops source-record and address matches from typeahead. That is an
accepted product tradeoff for the suggestion surface; the results page keeps the full plan.
Record the decision in `docs/api.md` and the ADR.

## 4. Indexes

### 4.1 Partial feed index for filtered lists

**Migration**: next free revision after `0037` (indicative `0038_api_perf_indexes.py`).

```sql
CREATE INDEX CONCURRENTLY ix_core_facilities_public_type_feed
ON core.facilities (facility_type, updated_at DESC, id DESC)
WHERE publication_status = 'public';
```

- Start without `INCLUDE (slug)`. The measured probe included it for an index-only `SELECT id`;
  the real list selects the full `Facility` entity and fetches 21 heap rows, so the include is
  not needed. Add it only if a covering list projection is introduced and re-measured.
- The partial predicate is valid as restricted records are added; it is not a "today all rows
  are public" shortcut.
- Add indexes for `inclusion_class`, `ownership_type`, or other filters only after measuring
  those endpoints. Do not create a speculative index per filter.
- Use `with op.get_context().autocommit_block():` for `CONCURRENTLY`; the migration must not
  run it inside a transaction.
- Downgrade: `DROP INDEX CONCURRENTLY IF EXISTS core.ix_core_facilities_public_type_feed`.

### 4.2 Feed index review (optional, measured)

`ix_core_facilities_public_feed` is 22 MB and leads with `publication_status`;
`ix_core_facilities_updated_feed` is 18 MB. Evaluate replacing the former with a partial
`(updated_at DESC, id DESC) WHERE publication_status='public'` after the Phase 0 workload
capture. Do not drop either until `pg_stat_user_indexes` shows no use over a representative
window and the unfiltered list plan is unchanged.

### 4.3 Duplicate GiST index

`ix_core_facility_locations_geom` (31 MB) and `idx_facility_locations_geom` (30 MB) are
identical full GiST indexes. Migration `0036_uuidv7_and_geom_index` already drops the
GeoAlchemy-generated `idx_facility_locations_geom`; it was pending on the measured database
(revision `0035`). Apply `0036` before the implementation baseline and verify the remaining
index serves any non-current geometry query. Do not add a second drop migration.

## 5. Geospatial endpoints

### 5.1 `/within`: explicit sort modes and a numeric fast path

**Contract**: add `sort: Literal["updated", "none", "distance"] = "updated"`. The default
preserves today's ordering. No first-party client currently calls `/within`; the website map
uses `/v1/facilities/map`. The parameter is therefore additive for external API consumers,
and the website does not need a client change in this phase.

- `sort=updated`: existing behavior; keep as the compatibility path.
- `sort=none`: no `ORDER BY`. Use numeric bounds on `FacilityLocation.latitude/longitude`
  (`BETWEEN min_lat AND max_lat`, `BETWEEN min_lon AND max_lon`) with
  `is_current IS NOT NULL` and `geom IS NOT NULL`; this is the measured 9.18 ms path. If a
  location has no numeric coordinates, fall back to the geography predicate for that request.
- `sort=distance`: KNN ordering with the same lateral pattern as `/nearby`, or
  `ORDER BY geom <-> point` if the planner chooses the index scan. Distance is measured in
  metres from the geography point.

The route still validates the bbox with `_parse_bbox()` and `max_bbox_area_deg2`; the fast path
does not weaken bbox validation or the publication gate.

### 5.2 `/nearby`: KNN with a scoped plan setting

Keep the response ordered by distance. Use a lateral subquery:

```sql
SELECT f.id, s.distance
FROM (VALUES (ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography)) p(pt)
CROSS JOIN LATERAL (
    SELECT l.facility_id, l.geom <-> p.pt AS distance
    FROM core.facility_locations l
    JOIN core.facilities f2 ON f2.id = l.facility_id
    WHERE l.is_current
      AND l.geom IS NOT NULL
      AND ST_DWithin(l.geom, p.pt, :radius_m)
      AND f2.publication_status = 'public'
    ORDER BY l.geom <-> p.pt
    LIMIT :limit_plus_one
) s
JOIN core.facilities f ON f.id = s.facility_id
ORDER BY s.distance;
```

Before the query, execute `SET LOCAL enable_bitmapscan = off` in the request transaction to
select the GiST KNN path. The setting is transaction-local; the read route never commits, and
the session is closed at request end. Add a test that the setting does not leak to the next
request on a pooled connection.

**Fallback**: if reviewers reject the `SET LOCAL`, use an inner `ORDER BY <-> LIMIT :n`
without the radius filter and an adaptive `:n` (start at `limit * 4`, grow while the outer
result has fewer than `limit` rows), or run the exact `ST_Distance` query. The fallback must
never return fewer rows than the exact query when enough candidates exist.

### 5.3 Map cells

**Projection**: `stats.api_map_cells` with one row per occupied cell per resolution:

| Column | Type | Meaning |
|---|---|---|
| `resolution_deg` | `numeric` | 0.01, 0.05, 0.25, 1.0 |
| `ix` | `integer` | `floor(longitude / resolution_deg)` |
| `iy` | `integer` | `floor(latitude / resolution_deg)` |
| `n` | `bigint` | facility count |
| `sy` | `numeric` | sum of latitude |
| `sx` | `numeric` | sum of longitude |
| `refreshed_at` | `timestamptz` | refresh timestamp |

- Build from public facilities with current locations and non-null coordinates.
- Unique index `(resolution_deg, ix, iy)` for `REFRESH CONCURRENTLY`.
- The API chooses the finest resolution with `resolution_deg <= cell_deg / 2` and aggregates
  cells into the requested dynamic grid using `sum(n)`, `sum(sy)/sum(n)`, `sum(sx)/sum(n)`.
- If no resolution is fine enough (very high zoom), fall back to the live query.
- If any non-bbox filter is present (`type`, `q`, `ownership`, etc.), use the live query; the
  first projection is intentionally unfiltered. Add filter dimensions later only with measured
  demand.
- Keep the existing probe and retry loop. `total` is `sum(n)`; `truncated` is true when the
  grouped cell count exceeds `max_map_clusters`.

**Accuracy**: centroids are cell centers/weighted sums, not exact point averages. The error is
bounded by `resolution_deg`; tests compare counts exactly and centroids within half a cell.

## 6. Aggregate projections

### 6.1 Statistics

Projection `stats.api_statistics`:

- One row per facility dimension group and one per location `(precision, region_prefix)` group,
  matching the current two aggregations.
- Columns: `kind`, `inclusion_class`, `ownership_type`, `facility_type`, `is_synthetic`,
  `precision`, `region_prefix`, `facility_count`, `coordinate_count`, `refreshed_at`.
- Unique index over all grouping columns with nulls treated as equal. Prefer
  `NULLS NOT DISTINCT` (PostgreSQL 15+) after confirming the deployment version; otherwise use
  `COALESCE(..., '')` in the index expression.
- Read path: `read_statistics_mv()` returns the same `StatisticsOut` shape. Fall back to the
  existing live queries if the view is missing or stale.

### 6.2 Coverage

Two projections are clearer than one wide view:

- `stats.api_coverage_dimensions`: `(inclusion_class, ownership_type, facility_type,
  facility_subtype, facility_count, coordinate_count, refreshed_at)`.
- `stats.api_coverage_regions`: `(region_prefix, facility_count, coordinate_count,
  refreshed_at)`.

Source/dataset/release rows are small and can stay live. The read path joins the projection
rows with the live source metadata and returns the same `CoverageOut` shape. This also removes
the duplicate current-location join: the dimension view already counts coordinates, and the
region view is separate.

### 6.3 Quality summary

Start with one facility scan:

```sql
SELECT count(*) AS total,
       count(*) FILTER (WHERE publication_status = 'public') AS published,
       count(*) FILTER (WHERE is_synthetic) AS synthetic
FROM core.facilities;
```

Keep the precision, issue, match, dataset, and ingestion-run queries as separate small
aggregations. If the route is still above the target, add a small quality projection; do not
build an MV by default.

### 6.4 Stable `as_of` and ETags

Add a small `stats.api_read_state` table (or equivalent) with a `refreshed_at` timestamp,
updated by the refresh hook after all read projections succeed. Aggregate endpoints use that
timestamp as `as_of`; if it is absent, fall back to `datetime.now(UTC)` (current behavior).

Why a shared state row: it gives statistics, coverage, and quality one consistent freshness
value without scanning `max(facilities.updated_at)` on every request. The value changes only
when data is republished/refreshed, so the existing `conditional_json` ETag becomes stable and
`If-None-Match` can return 304.

If reviewers require `as_of` to keep meaning "request time", the alternative is to compute the
ETag over a payload with `as_of` excluded. That keeps 304 working without changing the field
semantics, but the body still changes every request. Prefer the truthful refresh-time
semantics and document it.

### 6.5 Refresh flow

Extend `apps/ingestion/philfacilities_ingest/pipeline/coverage_refresh.py`:

- Add the new view names to `refresh_all_mvs`.
- One worker/connection per view (the existing pattern); do not share a session across threads.
- Update `stats.api_read_state` only after all refreshes succeed.
- Keep the function best-effort: a failed projection refresh never fails publication or rolls
  back canonical data.
- Keep `refresh_coverage_after_publication` as the public hook name; add an alias with a
  broader name only if callers need it.

## 7. Serialization

`apps/api/philfacilities_api/middleware.py:158-172`:

- Serialize once to bytes.
- Compute the ETag from those bytes.
- Return `Response(content=body, media_type="application/json", headers=headers)`.
- Keep the 304 branch and its `Content-Length: 0` framing behavior.
- Verify `Content-Type`, `ETag`, and body equality for a normal response; verify 304 for a
  matching `If-None-Match`.

## 8. Detail loader bundle

`apps/api/philfacilities_api/services/detail.py`:

- Add a request-scoped bundle that loads locations, source evidence, functions, parent links,
  and geography once.
- `build_summaries` and `build_facility_detail` both consume the bundle. The detail path must
  not call `load_source_evidence` or `load_functions` again.
- Keep `build_facility_detail`'s public return shape byte-identical.
- Add a statement-count guard in the integration test: normalize SQL, assert no statement is
  executed twice for one detail request (or assert ≤ 6 distinct statements).

## 9. Contract decisions

| Change | Compatibility | Documentation | Test |
|---|---|---|---|
| `sort` on `/within` (`updated` default, `none`, `distance`) | additive; default unchanged | `docs/api.md` | contract + integration |
| Clients that do not render a count may pass `total=false` | additive; default unchanged | `docs/api.md` | contract + optional client test |
| `as_of` becomes projection/read-state refresh time | semantic clarification | `docs/api.md`, ADR | ETag/304 |
| Suggest is name-first with full-plan fallback | behavior change on suggest only | `docs/api.md`, ADR | golden queries |
| New indexes and MVs | invisible | `docs/data-model.md`, `docs/operations.md` | integration + reconciliation |
| Single JSON encode | invisible | none | response equality |

## 10. Non-goals

- No `/v2`, no removal of response fields, no changed default ordering.
- No external search engine, vector search, or LLM at query time.
- No changes to `taxonomy.py`, `rights.py`, or the publication gate.
- No source-value rewriting or backfill.
- No speculative Rust port; the bottlenecks are SQL and serialization.
- No pool/worker tuning until a concurrency benchmark exists.
