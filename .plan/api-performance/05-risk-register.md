# 05: Risk register

> **Purpose**: Name what can go wrong before implementation, how it will be detected, and
> how it is reversed.
> **Rule**: A risk without a detection signal and a rollback is not managed.

## 1. Scoring

| Level | Likelihood | Impact |
|---|---|---|
| High | Likely without action | User-visible wrong data, outage, or unrecoverable state |
| Medium | Possible under normal conditions | Slower endpoint, stale display, extra review work |
| Low | Unlikely or caught by tests | Local inconvenience |

## 2. Register

### R1. Uncommitted user work is overwritten

**Likelihood**: high (the checkout was already dirty when this plan was written).
**Impact**: high (lost work, broken review base).
**Detection**: `git status` before every phase; compare the paths in this plan with the dirty
paths.
**Mitigation**: Phase 0 checkpoints or explicitly accounts for every dirty file. Re-read each
file before editing. Do not use `git checkout --`, `git reset --hard`, or a stale patch.
**Rollback**: restore from the checkpoint or the user's own stash; never reconstruct from
memory.

### R2. Global trigram threshold reduces place or did-you-mean recall

**Likelihood**: medium.
**Impact**: medium (typo searches or place chips stop appearing).
**Detection**: fixture comparison at 0.3 vs 0.55 for `lookup_places`, `did_you_mean`, and the
golden search set; user-facing suggest tests.
**Mitigation**: prefer a facility-search-scoped `SET LOCAL` if place recall regresses. Keep
the threshold configurable. Do not change the default without the comparison.
**Rollback**: set the threshold back to 0.3 or remove the connection event; no schema change.

### R3. Name-first suggest drops useful recall

**Likelihood**: high (it deliberately drops source-record and address matches).
**Impact**: medium (typeahead feels narrower; results page is unaffected).
**Detection**: golden suggest cases; product review of common queries; a fallback trigger
count in logs or tests.
**Mitigation**: keep the full scored plan as a fallback when the name lookup returns nothing;
keep place suggestions; document the tradeoff in `docs/api.md` and the ADR.
**Rollback**: restore the route's `facility_search_scores` call; no data change.

### R4. Single-pass window count changes cursor semantics

**Likelihood**: medium.
**Impact**: high (wrong `total` or duplicate/missing pages).
**Detection**: equality test against the separate count for first page, cursor page, filtered
query, and `total=false`; cursor v1/v2 tests.
**Mitigation**: use the window count only on the first page with no cursor; keep the separate
count for cursor pages and non-relevance browse. Do not carry a total in the cursor.
**Rollback**: remove the window column and restore the separate count.

### R5. Materialized views drift from live data

**Likelihood**: medium.
**Impact**: high (statistics, coverage, or map counts lie).
**Detection**: reconciliation tests comparing every projection to the live query; a
freshness check comparing `refreshed_at` to the latest publication; monitoring on refresh
failures.
**Mitigation**: one view definition per domain, generated from the same source as the live
query where possible; unique index; refresh after publication; fallback to live when the view
is missing or stale.
**Rollback**: drop the view; the endpoint uses the existing live query.

### R6. Projection build blocks or times out a migration

**Likelihood**: medium (statistics build measured 5.3 s; map cells 2–3 s; coverage larger).
**Impact**: medium (deploy delay; lock contention).
**Detection**: migration timing on a production-sized copy; lock waits in `pg_stat_activity`.
**Mitigation**: create `WITH NO DATA`, build indexes, then refresh outside the migration
transaction or in a controlled maintenance step. Keep the API fallback available until the
view is populated. Do not run `REFRESH ... CONCURRENTLY` inside a transaction.
**Rollback**: drop the unpopulated view; the endpoint stays on the live path.

### R7. Refreshing five views in parallel overloads the database

**Likelihood**: medium.
**Impact**: medium (publication slows; read queries contend).
**Detection**: refresh duration and DB CPU/IO during a demo or staging publication;
`ThreadPoolExecutor(max_workers=2)` currently caps concurrency.
**Mitigation**: measure; raise the worker cap only with evidence. Consider refreshing the
cheap views serially and the expensive ones with a small cap. Keep failures non-fatal.
**Rollback**: reduce the worker count or refresh serially; no canonical data changes.

### R8. Map cell approximation changes counts or positions

**Likelihood**: medium.
**Impact**: medium (markers shift within a cell; counts wrong at a boundary).
**Detection**: reconciliation for several bboxes and zooms; exact count equality; centroid
tolerance of half a cell.
**Mitigation**: store `count`, `sum(lat)`, `sum(lon)`; aggregate with `sum(n)` and weighted
means; fall back to live for filters or resolutions finer than the stored grid.
**Rollback**: remove the cell path and use the live query; the response shape is unchanged.

### R9. Map cells become stale after publication

**Likelihood**: medium.
**Impact**: medium (stale map until refresh).
**Detection**: `refreshed_at` exposed or logged; reconciliation test after a fixture
publication; ETag change after refresh.
**Mitigation**: refresh in the existing publication hook; expose the data version/time in the
response or headers if the product needs it; fall back to live when stale beyond the
documented threshold.
**Rollback**: disable the cell path; live query is always correct.

### R10. `/within sort=none` breaks a client that relied on ordering

**Likelihood**: low (the parameter is additive, default unchanged).
**Impact**: medium (map markers jump or pagination assumption breaks).
**Detection**: contract test that the default is `updated`; web e2e; docs review.
**Mitigation**: default `updated`; no first-party client opts into `none` in this phase;
document that `none` is unordered and not cursor-stable.
**Rollback**: remove the client opt-in; keep the parameter unused.

### R11. KNN plan is not chosen or under-returns in sparse areas

**Likelihood**: medium.
**Impact**: high (slow nearby query or missing results).
**Detection**: `check_api_plans.py`; exact-set comparison against `ST_Distance` on dense and
sparse coordinates; a test that a rural point still returns all facilities within the radius.
**Mitigation**: use the lateral KNN with a scoped `SET LOCAL enable_bitmapscan=off`, or an
adaptive inner limit with growth and a final exact fallback. Never return fewer rows than the
exact query when enough candidates exist.
**Rollback**: restore the `ST_Distance` order; correctness is unchanged, only speed.

### R12. `SET LOCAL` leaks to another request on a pooled connection

**Likelihood**: low (transaction-local; the read route does not commit).
**Impact**: medium (a later query uses an unexpected plan).
**Detection**: test two sequential requests on the same pooled connection; inspect
`pg_settings` after the request; assert the transaction is closed.
**Mitigation**: execute `SET LOCAL` inside the request transaction only; never use `SET` at
session scope; do not share the session across threads.
**Rollback**: remove the setting; use the adaptive inner-limit form.

### R13. New index creation locks writes or exhausts disk

**Likelihood**: low-medium.
**Impact**: high (publication blocked; disk full).
**Detection**: index size estimate; `pg_stat_activity` during `CREATE INDEX CONCURRENTLY`;
free disk before the migration.
**Mitigation**: `CONCURRENTLY` in an autocommit block; one index per migration; monitor
`pg_index.indisvalid`; keep the partial predicate narrow.
**Rollback**: `DROP INDEX CONCURRENTLY IF EXISTS`; the query falls back to the old plan.

### R14. Pending migration 0036 changes the spatial index or UUID defaults

**Likelihood**: medium (the measured database was at revision 0035).
**Impact**: medium-high (the duplicate GiST index disappears; UUID defaults change for
future inserts; plans may shift).
**Detection**: `alembic current`; before/after plans for map, within, and nearby; index
definition comparison; a fresh ingest test for UUIDv7 defaults.
**Mitigation**: apply 0036 and 0037 before the implementation baseline, then re-measure.
Confirm the remaining `ix_core_facility_locations_geom` and the partial current-location
index serve every measured query. Do not add a second drop migration.
**Rollback**: 0036's downgrade intentionally does not restore the duplicate index; restore it
manually with `CREATE INDEX CONCURRENTLY` only if evidence shows a regression.

### R15. `as_of` semantic change breaks clients or tests

**Likelihood**: medium.
**Impact**: medium (clients compare timestamps; tests assert near-now).
**Detection**: contract tests; web display; grep for `as_of` consumers; docs review.
**Mitigation**: document the new meaning (projection refresh time) and keep the field name;
if the team rejects the semantic change, exclude `as_of` from the ETag hash instead and keep
request-time semantics.
**Rollback**: restore `datetime.now(UTC)`; ETags become unstable again, which is the current
behavior.

### R16. Detail bundle changes response bytes or serves stale data

**Likelihood**: low-medium.
**Impact**: high (provenance or profile data missing).
**Detection**: golden full/compact response tests; statement-count guard; source-evidence
tests for restricted records.
**Mitigation**: bundle only request-scoped reads; keep the same serializer and ordering; do
not cache across requests.
**Rollback**: revert the detail commit; the old loader path is unchanged.

### R17. Single JSON encode changes response bytes or headers

**Likelihood**: low.
**Impact**: medium (client cache keys or tests break).
**Detection**: byte-for-byte comparison for representative payloads; ETag equality; 304
framing test; `Content-Type` assertion.
**Mitigation**: serialize with the same `json.dumps` arguments the current helper uses, then
return `Response` with the bytes. Do not change `sort_keys`, separators, or `default=str`.
**Rollback**: restore `JSONResponse(content=json.loads(body))`.

### R18. Noisy host produces a false regression or false win

**Likelihood**: high.
**Impact**: medium (wrong decision, wasted work).
**Detection**: `uptime`; 2–10× spread across samples; inconsistent plan/buffer evidence.
**Mitigation**: three runs, median comparison, plan and buffer gates, repeat on a quiet host.
Do not tune to one sample. Record the caveat in the evidence README.
**Rollback**: none needed; re-measure.

### R19. OpenAPI and generated client drift

**Likelihood**: medium (new `sort` parameter, docs changes).
**Impact**: medium (CI failure, broken typed client).
**Detection**: `just openapi-export`, `just typegen`, `git diff --exit-code` on generated
files; contract tests.
**Mitigation**: regenerate in the same commit as the route change; update `docs/api.md` in the
same change.
**Rollback**: revert the route and generated files together.

### R20. No concurrency improvement; pool/worker tuning is mistaken for a fix

**Likelihood**: medium (not measured).
**Impact**: medium (effort spent without a user-visible gain; pool exhaustion risk).
**Detection**: a real concurrent load test, not the serial benchmark; DB connection counts;
queueing latency.
**Mitigation**: keep pool and uvicorn worker changes out of this plan. Measure concurrency
separately before changing `pool_size`, `max_overflow`, or worker counts.
**Rollback**: none; the plan does not change them.

### R21. Refresh hook failure is silent and leaves projections stale

**Likelihood**: medium.
**Impact**: medium (stale aggregates; no canonical corruption).
**Detection**: logged warnings; `refreshed_at` age; a monitoring check or a `/healthz`
detail; reconciliation test after a simulated failure.
**Mitigation**: keep the existing best-effort semantics (publication must not fail), but add
an explicit stale signal and document the fallback. Do not swallow failures without a log.
**Rollback**: refresh manually with `REFRESH MATERIALIZED VIEW CONCURRENTLY`; no code change.

### R22. New projection becomes a second source of truth

**Likelihood**: low-medium.
**Impact**: high (violates the repository's data model rules).
**Detection**: code review; `tests/repo/` import and publication-gate checks; reconciliation
tests; docs review.
**Mitigation**: projections are read-only, derived from canonical tables, rebuilt after
publication, and never written by clients. The live query remains the correctness reference.
**Rollback**: drop the projection; no canonical data is touched.

## 3. Open decisions

| ID | Decision | Options | Default in this plan |
|---|---|---|---|
| D1 | Trigram threshold scope | global connection setting vs facility-search `SET LOCAL` | global 0.55, fall back to scoped if place recall regresses |
| D2 | Suggest recall tradeoff | name-first + fallback vs keep full plan | name-first + fallback |
| D3 | `as_of` semantics | refresh time vs request time with ETag excluding `as_of` | refresh time |
| D4 | KNN forcing | scoped `SET LOCAL` vs adaptive inner limit | scoped `SET LOCAL` with exact fallback |
| D5 | Map projection scope | unfiltered cells only vs filter dimensions | unfiltered only; filters use live |
| D6 | Feed index cleanup | keep both feed indexes vs replace `public_feed` with a partial index | keep until a measured window exists |
| D7 | Migration population | refresh inside migration vs `WITH NO DATA` + separate refresh | `WITH NO DATA` + controlled refresh for large views |
| D8 | Client count opt-in | keep `total=true` default vs change default | keep default; clients opt into `total=false` |

Record the final choice for each in the ADR and the evidence README. Do not leave a decision
implicit in code.

## 4. Assumptions to re-check before implementation

1. The working database still has roughly 248k public facilities and the same 5.2 GB size.
2. `infra/compose.yaml` still carries the measured PostgreSQL tuning.
3. PostgreSQL supports `NULLS NOT DISTINCT` (15+) if the statistics view uses it; otherwise
   use a `COALESCE` expression index.
4. PostGIS supports the KNN `<->` operator on the deployed version (it does on the measured
   version).
5. No first-party client calls `/within` today; the website map uses `/v1/facilities/map`.
   External consumers may use `/within`, but its default ordering stays unchanged.
6. No external consumer depends on `as_of` being request time; grep the clients and docs.
7. The MCP adapter does not expose `/within` parameters beyond its curated surface.
8. The refresh hook is called once per publication batch; a per-release call would multiply
   refresh cost.

If any assumption is false, stop and update the plan before writing code.
