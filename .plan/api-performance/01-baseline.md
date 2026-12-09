# 01: Baseline and findings

> **Purpose**: Record what is slow, where it is implemented, and what was measured, so each
> phase has a concrete target and a regression check.
> **Evidence source**: `var/reports/api-performance-research-2026-12-03.md` and
> `var/reports/api-performance-research-2026-12-03.json` (generated 2026-12-03).
> **Caveat**: the host was under heavy unrelated load. Plans, buffers, and repeated relative
> comparisons are reliable; absolute wall times are directional.

## 1. Environment measured

| Item | Value |
|---|---|
| API | `http://127.0.0.1:8010`, FastAPI, one uvicorn process |
| Database | PostgreSQL/PostGIS, local container `philfacilities-db-1` |
| Schema revision at measurement | `0035_purge_stale_attributes`; `0036` and `0037` were pending |
| Facilities | 248,436, all `publication_status='public'` |
| Database size | 5.2 GB |
| DB settings | `shared_buffers=1GB`, `work_mem=32MB`, `random_page_cost=1.1`, `max_parallel_workers_per_gather=4` (from `infra/compose.yaml`) |
| Maintenance | `VACUUM (ANALYZE)` on `core.facilities` and `core.facility_locations` |
| Benchmark | serial loopback requests; not a load test |

Before the compose settings were applied, the container used PostgreSQL defaults
(`shared_buffers=128MB`, `work_mem=4MB`, `random_page_cost=4`, 2 workers). Recreating it
with `cd infra && docker compose up -d db` changed the plans and reduced heap fetches to 0
on the relevant index-only scans. Phase 0 must assert the settings rather than assume them.

The working database was at revision `0035` during the research, so migration `0036`
(drop the duplicate GiST index, UUIDv7 defaults) and `0037` (single-pass search-terms fold)
were not applied. Apply them before the implementation baseline and re-measure; do not
attribute their effect to a Phase 1–4 change.

## 2. Endpoint baseline

Tuned database, p50/p95 in milliseconds, `api_benchmark.py`-style serial requests:

| Endpoint | p50 | p95 |
|---|---:|---:|
| `/v1/statistics` | 969 | 1,053 |
| `/v1/facilities?limit=20` | 175 | 294 |
| `/v1/facilities?limit=100&view=compact` | 258 | 397 |
| `/v1/facilities/{id}` | 97 | 121 |
| `/v1/facilities/{id}?view=compact` | 59 | 68 |
| `/v1/facilities?q=Silliman%20University&sort=relevance` | 939 | 997 |
| `/v1/facilities?q=Silliman%20Univesity` (typo) | 560 | 627 |
| `/v1/search/suggest?q=Silliman` | 565 | 798 |
| `/v1/facilities/within?bbox=120.9,14.4,121.1,14.7` | 694 | 1,033 |
| `/v1/sources` | 61 | 110 |
| `/v1/fields` | 32 | 105 |

Per-query share from a traced run (absolute values inflated by host load):

| Route | Dominant SQL | Share |
|---|---|---:|
| `/v1/statistics` | current-location aggregation (423k rows scanned, 247k kept) | 68% |
| | facilities dimension aggregation | 28% |
| `/v1/coverage` | facilities ⟕ current-location dimension aggregation | 62% |
| | second location region aggregation | 25% |
| | `count(*) FROM core.facilities` | 11% |
| `/v1/quality/summary` | five separate count/group scans | ~95% |
| `/v1/fields` | freshness check (`max(updated_at)`) | 62% |

## 3. Findings

Each finding has an ID used by the phase plans. `F1` is the highest return on effort.

### F1. Trigram searches scan at 0.3, then filter at 0.55

**Where**: `apps/api/philfacilities_api/services/search.py` (scored branches),
`apps/api/philfacilities_api/api/search.py:33-89` (suggest),
`apps/api/philfacilities_api/services/search_terms.py:22`
(`MIN_SUGGESTION_SIMILARITY = 0.55`).

`pg_trgm.similarity_threshold` defaults to 0.3. The query then adds
`similarity(...) >= 0.55`. For `silliman`, the display-name trigram index returned **5,088
rows** and only 1 survived the explicit filter.

| Query | Threshold 0.3 | Threshold 0.55 |
|---|---:|---:|
| Suggest scored SQL | 400–421 ms | 45–47 ms |
| Search page (school intent) | 374–637 ms | 43–51 ms |
| Search count (plain `Silliman`) | 389–397 ms | 109–166 ms |
| Search page (plain `Silliman`) | 381–540 ms | 143–205 ms |

**Decision**: set the threshold to 0.55 for API sessions, or scope it to the facility-search
queries if place typo recall regresses. `lookup_places()` and `did_you_mean()` also use `%`,
so test both at 0.3 and 0.55 before making it global.

### F2. Relevance search evaluates the scored `UNION ALL` twice

**Where**: `apps/api/philfacilities_api/api/facilities.py:204-209` (count) and `:252`
(page); `apps/api/philfacilities_api/services/search.py:335`
(`facility_search_scores`).

| Variant | 0.3 | 0.55 |
|---|---:|---:|
| Count only | 389–397 ms | 109–166 ms |
| Page only | 381–540 ms | 143–205 ms |
| Page + `count(*) OVER ()` (one pass) | 367–431 ms | 134–146 ms |

A single pass is roughly half the work. The window count must preserve cursor semantics:
on a cursor page it counts the remaining filtered rows unless the count is computed before
the cursor predicate. See [02-design.md](02-design.md) §3.2.

### F3. Suggest runs the full relevance plan

**Where**: `apps/api/philfacilities_api/api/search.py:45-62`.

The route runs the six-branch scored plan and keeps `limit // 2` facility rows. A name-only
prototype measured:

| Query | Warm time |
|---|---:|
| Full scored suggest SQL | ~400 ms |
| `display_name ILIKE '%silliman%'` | 1.6–2.1 ms |
| Multi-token (`%silliman%` AND `%university%`) | 3.4 ms |
| Trigram fallback at 0.55 for typo `sillman` | 8.0–11.5 ms |

The tradeoff is recall: a name-only lookup drops source-record and address matches. Keep the
full plan as a fallback and for the results page.

### F4. Filtered facility lists lack a matching index

**Where**: `apps/api/philfacilities_api/api/facilities.py:177-252`.

`?type=school` scanned 7,308 rows and filtered them: **6,689 ms**. With a temporary partial
index:

```sql
CREATE INDEX ix_core_facilities_type_feed_probe
ON core.facilities (facility_type, updated_at DESC, id DESC)
INCLUDE (slug)
WHERE publication_status = 'public';
```

the same page became an index-only scan: **9.45 ms**, 0 heap fetches, 22 MB. A composite
`(publication_status, facility_type, updated_at, id)` index was 5.5 ms but 24 MB and carries a
non-selective status column.

### F5. Map clustering scans every current location

**Where**: `apps/api/philfacilities_api/api/facilities.py:499-539`.

| Plan | Time |
|---|---:|
| Live national cluster query | 1.2–3.6 s |
| National cluster query on a 247k-row points projection | 722–759 ms |
| 0.25° cell table (768 cells, 120 kB), national | **16.3 ms** |
| 0.01° cell table (55,591 cells, 5.3 MB), Manila viewport | **44.8–66.3 ms** |

Build times were 1.97 s and 2.62 s respectively. The cell table stores `count`, `sum(lat)`,
and `sum(lon)`, so weighted averages are possible.

### F6. `/within` sorts every match before limiting

**Where**: `apps/api/philfacilities_api/api/facilities.py:360-372`.

| Predicate | With `ORDER BY updated_at` | Without ordering |
|---|---:|---:|
| Geography `ST_Intersects` | 1.27 s, ~71k buffers, ~87k probes | 213 ms, 3,546 buffers |
| Numeric lat/lon bounds | 3.43 s, ~51k buffers, 12,738 PK lookups | **9.18 ms, 2,016 buffers** |

`/within` is a map viewport endpoint. The API must not silently change its documented
ordering; add a `sort` parameter with `updated` as the default and let the map client opt
into `none`/`distance`.

### F7. Aggregate routes rescan large tables; `as_of=now()` defeats ETags

**Where**: `apps/api/philfacilities_api/api/statistics_routes.py:63-186` and `:189-449`;
`apps/api/philfacilities_api/api/quality_routes.py:40-120`; `as_of` at lines 142, 409, 106.

- `/statistics`: the location pass reads 423k rows / 17,751 buffers / ~139 MB to keep 247k
  current rows and hash-joins 248k facilities. Share: 68% of SQL.
- `/coverage`: dimension join 62%, second region join 25%, `count(*)` 11%.
- `/quality/summary`: five separate scans (synthetic 468 ms, issues 421 ms, precision 265 ms,
  published 189 ms, total 157 ms under load).
- A 95-row statistics MV built in **5.295 s** and read in **0.47–1.18 ms**.
- `/v1/statistics`, `/v1/coverage`, and `/v1/quality/summary` return **200** on
  `If-None-Match`; `/v1/sources` returns **304**.

The `as_of=datetime.now(UTC)` value changes the body and ETag every request. Use the
projection's `refreshed_at` (or a data-version timestamp) instead.

### F8. `/nearby` sorts by exact distance instead of using KNN

**Where**: `apps/api/philfacilities_api/api/facilities.py:619-630`.

| Plan | Time |
|---|---:|
| `ST_Distance` + sort (planner chose parallel bitmap) | 394 ms |
| `ORDER BY geom <-> point` with KNN index scan | **27.6 ms** |
| Lateral KNN + `SET LOCAL enable_bitmapscan=off` | **31.4 ms** |
| Inner `ORDER BY <-> LIMIT 500` without radius filter | **31.2 ms** |

The planner chose bitmap + sort by default even with `<->`; adding the operator alone is not
enough. Use the lateral form with a scoped `SET LOCAL`, or an adaptive inner limit with a
fallback. The inner-limit form can under-return in sparse areas.

### F9. Detail re-queries data it already loaded

**Where**: `apps/api/philfacilities_api/services/detail.py:233-255`;
`build_summaries` at `:87-143`.

A traced full detail request had 11 statements, 6 distinct, 4 repeated; ~25 ms redundant
warm. The locations query ran twice (106 ms cold, 2 ms warm), the source-evidence CTE three
times (~20 ms), functions twice (~9 ms), and source-record IDs twice (~7 ms). Full detail p50
is 97 ms.

### F10. `conditional_json` encodes the body twice

**Where**: `apps/api/philfacilities_api/middleware.py:158-172`.

`json.dumps` → `json.loads` → `JSONResponse` encodes again. Benchmarked on the real 145,253-
byte `/v1/sources` payload: **6.86 ms** current vs **1.78 ms** single encode — **5.08 ms
(74%)** saved per response.

### F11. Index hygiene

| Index | Size | Observation |
|---|---:|---|
| `core.ix_core_facility_locations_geom` | 31 MB | full GiST on `geom`, 0 scans |
| `core.idx_facility_locations_geom` | 30 MB | identical full GiST, 3 scans |
| `core.ix_core_facility_locations_current_geom` | 23 MB | partial `WHERE is_current`, the useful one |
| `core.ix_core_facilities_official_name_trgm` | 26 MB | 0 scans in the stats window; verify before dropping |
| `core.ix_core_facilities_public_feed` | 22 MB | `(publication_status, updated_at, id)` |
| `core.ix_core_facilities_updated_feed` | 18 MB | `(updated_at, id)` |

Drop one exact GiST duplicate. Treat the trigram and feed indexes as measured decisions, not
assumptions.

## 4. What is already fine

Do not spend a phase on these without a new measurement:

- `/v1/fields` is already MV-backed; wall ~86 ms, data read ~5.5 ms. The freshness check is
  ~53 ms and can be deferred.
- `/v1/taxonomy` is static and warm in ~33 ms.
- `/v1/sources` SQL is ~11.5 ms; its cost is mostly serialization.
- `/v1/facilities/{id}?view=compact` is ~59 ms p50; the full view is the one with duplicate
  loaders.
- `/v1/geographies?level=region` is ~89 ms warm; not a priority.
- The database is already using the compose tuning; the remaining DB work is verification,
  not re-tuning.

## 5. Measurement commands

```bash
# Baseline (run against a live API)
just benchmark-api --samples 20 --json > var/reports/api-perf-baseline.json

# Query plan for the filtered list
docker exec philfacilities-db-1 psql -U philfacilities -d philfacilities -c "
SET jit=off;
EXPLAIN (ANALYZE, BUFFERS)
SELECT id FROM core.facilities
WHERE publication_status='public' AND facility_type='school'
ORDER BY updated_at DESC, id DESC
LIMIT 21;"

# Settings actually in force
docker exec philfacilities-db-1 psql -U philfacilities -d philfacilities -c "
SELECT name, setting, unit FROM pg_settings
WHERE name IN ('shared_buffers','work_mem','random_page_cost',
               'max_parallel_workers_per_gather','pg_trgm.similarity_threshold');"
```

Capture the plan text and buffer counts, not only wall times. Store the durable subset under
`docs/operations/evidence/2026-12-03-api-performance/`.
