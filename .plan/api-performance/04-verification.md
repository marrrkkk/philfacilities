# 04: Verification and acceptance

> **Purpose**: Define how each change is proven correct, faster, and reversible.
> **Rule**: A phase passes only when its correctness tests, its plan check, and its
> repeated benchmark comparison all pass. A single fast sample is not evidence.

## 1. What “verified” means here

Every performance change needs four kinds of evidence:

| Kind | Question | Evidence |
|---|---|---|
| Correctness | Does it return the same public rows and shape? | Integration/golden tests, publication-gate tests |
| Plan | Does the database use the intended access path? | `EXPLAIN (ANALYZE, BUFFERS)` with named nodes |
| Relative speed | Is it faster on the same host and data? | Repeated p50/p95 comparison, same sample count |
| Reversibility | Can it be removed without data loss? | Migration downgrade, fallback path, rollback rehearsal |

Absolute milliseconds are recorded but not used alone. The research host was under heavy
unrelated load and individual runs varied by 2–10×. Compare medians of at least three runs,
and prefer buffer counts and plan nodes when the clock is noisy.

## 2. Test layers and files

| Layer | Location | What to add |
|---|---|---|
| Contract | `apps/api/tests/contract/test_api_contract.py`, `packages/api-client/openapi.json` | `sort` parameter on `/within`, OpenAPI field, invalid-value 422, docs example consistency |
| Smart search | `tests/test_smart_search.py`, `tests/fixtures/search_golden_queries.json` | Suggest exact/partial/multi-token/typo/place-only/no-result cases; publication gate |
| API integration | `tests/test_api_integration.py` | `/within` sort equivalence, `/nearby` distance order, statistics/quality reconciliation, conditional requests |
| Read projections | New `tests/test_read_projections.py` (or split by domain) | MV row reconciliation, refresh hook, missing-view fallback, `REFRESH CONCURRENTLY` |
| Search SQL | `tests/test_search_terms_sql.py`, new `tests/test_search_sql.py` | Single-pass count SQL shape; threshold application; no second scored evaluation |
| Detail | `tests/test_api_integration.py` | Golden full/compact response; statement-count guard |
| MCP | `packages/mcp/tests/` | Any new `/within` parameter stays outside the curated MCP surface unless explicitly added |
| Repository | `tests/repo/` | No new source of truth; import boundaries; publication predicates still used |

The test database is `philfacilities_test` on port 54330. It is rebuilt at session start by
`conftest.py`. Never point `PHILFACILITIES_TEST_DATABASE_URL` at the working database.

## 3. Correctness matrix

| Change | Correctness proof | Failure that must fail the test |
|---|---|---|
| Trigram threshold 0.55 | Golden search and place-lookup fixtures at both thresholds; typo queries still resolve | A typo or place query loses its intended result |
| Single-pass window count | `total` equals the separate-count result for first page, cursor page, filtered query, and `total=false` | Cursor page reports the wrong total or a count of remaining rows as the overall total |
| Suggest name-first | Exact, partial, multi-token, typo, place-only, no-result, internal-record cases | A restricted facility appears, or a common query returns fewer usable suggestions than today |
| Partial feed index | Same rows/order as before for `type`, `subtype`, and combined filters; migration shape test | Index excludes a public row or includes an internal row |
| `/within sort` | Same ID set for `updated`, `none`, `distance`; bbox and filters still applied; default unchanged | Default ordering changes for existing clients |
| `/nearby` KNN | Result set and radius match the exact `ST_Distance` query on dense and sparse points; distance order monotonic | Fewer rows than the exact query when enough exist; setting leaks to another request |
| Map cells | For sampled bboxes/zooms, `total` equals live count; centroid within half a cell; filters fall back | Missing or duplicated facilities; cluster count differs |
| Statistics MV | Every field equals the live aggregation on fixtures and the working DB | Drift in totals, by-category, precision, or region counts |
| Coverage MV | Counts and coordinate counts equal the live query; source/dataset/release rows still live | Drift or a missing denominator |
| Quality one-pass | Counts equal the five-query version | Synthetic/published/total mismatch |
| Stable `as_of` | Same value across requests until refresh; ETag 304; changes after a refresh | Body changes every request; 304 returns stale content after data changes |
| `conditional_json` | Byte-identical body, same ETag, 304 has empty body and `Content-Length: 0` | Extra encode changes key order, whitespace, or framing |
| Detail bundle | Golden response equality; no normalized SQL statement executed twice | Missing section or a second identical query |
| Migration 0036 drops duplicate GiST | Remaining index serves the map/within plans; no sequential scan | A spatial query regresses to a national scan, or the duplicate still exists |

## 4. Benchmark protocol

### 4.1 Before each run

```bash
# 1. Confirm the API and database are up.
curl -fsS http://127.0.0.1:8010/healthz

# 2. Confirm the tuning actually in force.
docker exec philfacilities-db-1 psql -U philfacilities -d philfacilities -c "
SELECT name, setting, unit FROM pg_settings
WHERE name IN ('shared_buffers','work_mem','random_page_cost',
               'max_parallel_workers_per_gather','pg_trgm.similarity_threshold')
ORDER BY name;"

# 3. Confirm no migration is half-applied and the database is analyzed.
docker exec philfacilities-db-1 psql -U philfacilities -d philfacilities -c "
SELECT schemaname, relname, last_vacuum, last_autovacuum, last_analyze, last_autoanalyze
FROM pg_stat_user_tables
WHERE relname IN ('facilities','facility_locations')
ORDER BY relname;"

# 4. Record host load so a noisy run is identifiable later.
uptime
```

If the host is under an unrelated heavy job, record it and repeat later. Do not “fix” a
regression by taking one lucky sample.

### 4.2 Run the benchmark

```bash
mkdir -p var/reports/api-perf
for run in 1 2 3; do
  just benchmark-api --samples 20 --json \
    > "var/reports/api-perf/after-${run}.json"
done
```

For the baseline, use the same command and store `before-1..3.json`. Compare the median of
the three p50 values and the median of the three p95 values per endpoint. Keep the raw JSON.

The current `api_benchmark.py` must gain these scenarios in Phase 0:

| Name | Path |
|---|---|
| filtered list | `/v1/facilities?type=school&limit=20` |
| map national | `/v1/facilities/map?bbox=116.9,4.5,126.7,21.2&zoom=5` |
| map city | `/v1/facilities/map?bbox=120.9,14.4,121.1,14.7&zoom=12` |
| nearby | `/v1/facilities/nearby?lat=14.6&lon=121.0&radius_m=5000&limit=50` |
| coverage | `/v1/coverage` |
| quality | `/v1/quality/summary` |
| list total=false | `/v1/facilities?q=Silliman%20University&sort=relevance&limit=20&total=false` |

Do not add a scenario with a different data volume than the working database and compare it
to the research numbers.

### 4.3 Capture plans

Use `jit=off` so JIT time does not hide the plan shape. Capture the full plan, not a grep:

```bash
docker exec -i philfacilities-db-1 psql -U philfacilities -d philfacilities \
  -v ON_ERROR_STOP=1 <<'SQL' > var/reports/api-perf/plan-filtered-list.txt
SET jit=off;
EXPLAIN (ANALYZE, BUFFERS)
SELECT id FROM core.facilities
WHERE publication_status = 'public' AND facility_type = 'school'
ORDER BY updated_at DESC, id DESC
LIMIT 21;
SQL
```

Repeat for:

1. filtered list (`type=school`);
2. relevance search page with `q='Silliman University'`;
3. relevance search count;
4. `/within` geography and numeric-bound variants, with and without ordering;
5. `/nearby` with the chosen KNN form;
6. national map live and cell-table variants;
7. statistics live and MV read;
8. coverage live and projection read.

Store each as a separate `.txt` under the evidence folder. Include the SQL and the settings.

### 4.4 Plan regression gate

Plans depend on table statistics, so do not assert plan nodes in the small fixture test
database. Add `apps/api/scripts/check_api_plans.py`:

- takes `--database-url` and an optional `--json` output;
- runs the eight hot statements with literal parameters;
- asserts a named node or index appears in the plan;
- exits non-zero with the full plan when the assertion fails;
- is run manually in Phase 5 and can be wired into a nightly job later.

Suggested assertions:

| Query | Must contain | Must not contain |
|---|---|---|
| Filtered list | `ix_core_facilities_public_type_feed` | `Seq Scan on facilities`, 7k-row filter |
| Relevance page | trigram index for the selective branch | repeated scored `UNION ALL` twice in one request |
| `/within sort=none` | numeric `latitude`/`longitude` index or bitmap | geography KNN sort over all matches |
| `/nearby` | `ix_core_facility_locations_current_geom` and no `Sort` | parallel bitmap + `Sort` over 1,765 rows |
| National map | `stats.api_map_cells` | `Seq Scan on facility_locations` |
| Statistics | `stats.api_statistics` | national facility/location aggregation |
| Coverage | projection relation | two national location joins |
| Quality | one facility scan + small groups | three separate `count(*)` scans |

If the planner legitimately chooses a different path for a smaller data volume, record the
plan and explain why; do not silently weaken the assertion.

## 5. Conditional request and ETag tests

Add to `apps/api/tests/contract/test_api_contract.py` or `tests/test_api_integration.py`:

1. `GET /v1/statistics` returns 200 and an `ETag`.
2. `GET /v1/statistics` with `If-None-Match: <etag>` returns 304, empty body,
   `Content-Length: 0`, and the same `ETag`.
3. The second request must still return 200 if a refresh changed the projection between
   requests; the ETag must change.
4. Same for `/v1/coverage` and `/v1/quality/summary`.
5. `/v1/sources` remains the reference behavior.
6. `/v1/fields` keeps its existing 304 test at
   `tests/test_api_integration.py::test_field_coverage_by_category_and_etag`.

`as_of` must be stable. If the team chooses the “exclude `as_of` from the ETag” alternative
instead, add a test that the ETag is stable while the body timestamp changes, and document the
semantic difference. Do not do both.

## 6. Migration verification

For every migration:

```bash
# Fresh database: upgrade from zero.
PHILFACILITIES_DATABASE_URL="postgresql+psycopg://philfacilities:philfacilities@localhost:54330/philfacilities_test" \
  uv run alembic -c apps/api/alembic.ini upgrade head

# Step down one revision and back up.
PHILFACILITIES_DATABASE_URL="postgresql+psycopg://philfacilities:philfacilities@localhost:54330/philfacilities_test" \
  uv run alembic -c apps/api/alembic.ini downgrade -1
PHILFACILITIES_DATABASE_URL="postgresql+psycopg://philfacilities:philfacilities@localhost:54330/philfacilities_test" \
  uv run alembic -c apps/api/alembic.ini upgrade head

# Confirm the view is populated and has a unique index.
docker exec philfacilities-db-1 psql -U philfacilities -d philfacilities_test -c "
SELECT schemaname, matviewname, ispopulated FROM pg_matviews
WHERE schemaname = 'stats' ORDER BY matviewname;"
```

For `CREATE INDEX CONCURRENTLY`, confirm the migration uses an Alembic autocommit block and
does not leave an invalid index behind on failure. Query `pg_index.indisvalid` after upgrade.

For `REFRESH MATERIALIZED VIEW CONCURRENTLY`, confirm a unique index exists on the exact
grouping key, including null handling. A view with duplicate rows cannot refresh concurrently.

## 7. Per-phase acceptance

| Phase | Correctness gate | Performance gate |
|---|---|---|
| 0 | Baseline JSON parses; settings recorded; plans captured; checkpoint recorded | None (measurement only) |
| 1 | Golden search/suggest tests; count equality; no restricted rows | Suggest p95 ≤ 150 ms; relevance p95 ≤ 400 ms; typo still resolves |
| 2 | Sort-equivalence tests; nearby exact-set test; cell reconciliation; migration up/down | Filtered list p95 ≤ 250 ms; within `none` p95 ≤ 300 ms; nearby p95 ≤ 150 ms; national map p95 ≤ 300 ms |
| 3 | Statistics/coverage/quality reconciliation; refresh hook; 304 tests | Statistics p95 ≤ 200 ms; coverage p95 ≤ 300 ms; quality p95 ≤ 300 ms; ETag 304 works |
| 4 | Byte/ETag equality; detail golden + statement guard; plan check after index drop | Sources p95 ≤ 60 ms; detail p95 ≤ 80 ms; no duplicate statements |
| 5 | Full suite, contract, typegen, link check, rollback rehearsal | All Phase 1–4 targets met or explicitly waived with evidence |

Targets are local, serial, loopback measurements on the 248k-facility database. Re-derive
production targets from the deployment baseline.

## 8. Evidence bundle

Store under `docs/operations/evidence/<date>-api-performance/`:

```text
README.md                     what changed, what was measured, host caveats
settings.txt                  postgresql.conf values and pg_trgm threshold
baseline/
  benchmark-1.json
  benchmark-2.json
  benchmark-3.json
  explain-filtered-list.txt
  explain-search-page.txt
  explain-search-count.txt
  explain-within-geography.txt
  explain-within-numeric.txt
  explain-nearby.txt
  explain-map-national.txt
  explain-statistics.txt
  explain-coverage.txt
after/
  benchmark-1.json
  benchmark-2.json
  benchmark-3.json
  explain-*.txt
  check-api-plans.json
rollback/
  downgrade.txt
  fallback-smoke.txt
```

Do not commit generated JSON under `docs/` prose. A short `README.md` that names the files
and summarizes the comparison is enough. The full raw research report stays in
`var/reports/`.

## 9. Final gate

```bash
just check
just test-required
just openapi-export
just typegen
git diff --exit-code packages/api-client/openapi.json packages/api-client/src/schema.ts
just benchmark-api --samples 20 --json > var/reports/api-perf/final.json
uv run python apps/api/scripts/check_api_plans.py \
  --database-url "postgresql+psycopg://philfacilities:philfacilities@localhost:54329/philfacilities"
```

`just check` already runs lint, format, mypy, pytest, web lint/typecheck, build, and markdown
links; run the explicit commands above when a narrower failure needs isolating.

The release is not done until:

- the before/after table is in the evidence README;
- every target is met or waived with a measured reason;
- the migration downgrade has been rehearsed;
- the fallback path has been exercised with the new views absent;
- the OpenAPI document and generated client are committed and identical to `app.openapi()`;
- no generated report is under `docs/` outside the evidence folder.
