# Phase 5: Documentation, verification, and rollout

> **Parent**: [../03-implementation-plan.md](../03-implementation-plan.md) §9
> **Status**: Not started.
> **Goal**: Close the plan with a full gate, dated before/after evidence, a rehearsed
> rollback, and documentation that matches the code.
> **Depends on**: Phases 1–4.

## Files

| File | Change |
|---|---|
| `docs/api.md` | `sort` on `/within`, suggest behavior, `as_of`, ETag/304 |
| `docs/data-model.md` | indexes, projections, refresh, fallback |
| `docs/ingestion.md` | refresh hook and cost |
| `docs/operations.md` | refresh, monitoring, rollback, settings |
| `docs/testing.md` | new tests and benchmark scenarios |
| `docs/decisions/` | ADR for read projections, trigram threshold, suggest |
| `docs/operations/evidence/<date>-api-performance/` | final evidence bundle |
| `.plan/api-performance/README.md` | status and outcome |

## Task 5.1: Documentation

Write the docs before the final benchmark so the release notes are not reconstructed from
memory.

1. **`docs/api.md`**
   - `/within` accepts `sort=updated|none|distance`, default `updated`.
   - `sort=none` is unordered and not cursor-stable.
   - `/nearby` remains distance-ordered; no response shape change.
   - `/v1/search/suggest` is name-first with a full-plan fallback; state that source-record
     and address matches are no longer part of typeahead but remain on the results page.
   - `as_of` is the read-side projection refresh time; conditional requests return 304.
   - The trigram threshold is configurable; document the default and the env var.
2. **`docs/data-model.md`**
   - partial `(facility_type, updated_at, id)` index and its predicate;
   - `stats.api_map_cells`, `stats.api_statistics`, `stats.api_coverage_dimensions`,
     `stats.api_coverage_regions`, `stats.api_read_state`;
   - unique indexes, refresh order, and the fallback when a view is missing/unpopulated.
3. **`docs/ingestion.md`**
   - refresh hook refreshes the new views after publication;
   - failures are logged and non-fatal;
   - refresh cost is measured, not guessed;
   - batch runs still defer and refresh once.
4. **`docs/operations.md`**
   - how to refresh manually;
   - how to detect stale projections;
   - how to roll back a view or index;
   - the PostgreSQL settings used by the benchmark;
   - the duplicate GiST index state after `0036`.
5. **`docs/testing.md`**
   - new benchmark scenarios and the conditional probe;
   - reconciliation tests and the plan-check script;
   - the difference between a smoke benchmark and a load test.
6. **ADR** in `docs/decisions/` covering:
   - read-side projections are derived, read-only, and refreshed after publication;
   - trigram threshold scope and default;
   - suggest recall tradeoff;
   - `as_of` semantics and ETag behavior;
   - KNN forcing choice (`SET LOCAL` vs adaptive limit).

## Task 5.2: Full verification

Run from a clean checkout of the implementation branch:

```bash
just check
just test-required
just openapi-export
just typegen
git diff --exit-code packages/api-client/openapi.json packages/api-client/src/schema.ts
uv run python scripts/check_markdown_links.py
```

Then the evidence gates:

```bash
mkdir -p var/reports/api-perf/final
for run in 1 2 3; do
  just benchmark-api --samples 20 --timeout 30 --json \
    > "var/reports/api-perf/final/benchmark-${run}.json"
done
uv run python apps/api/scripts/api_conditional_probe.py --require-304 \
  --json > var/reports/api-perf/final/conditional.json
uv run python apps/api/scripts/check_api_plans.py \
  --database-url "postgresql+psycopg://philfacilities:philfacilities@localhost:54329/philfacilities" \
  --capture-dir var/reports/api-perf/final/plans \
  --json > var/reports/api-perf/final/plans.json
```

Compare medians against the Phase 0 baseline. Record both absolute values and the ratio. If a
target is missed, record the plan and buffer counts and either fix it or explicitly waive it
with a reason.

## Task 5.3: Rollback rehearsal

Use a scratch database (`*_test`) or a restored copy. Never rehearse on the working database
without a backup.

1. Apply all migrations to head.
2. Load the demo fixtures; confirm the endpoints work.
3. Downgrade `0041` and `0040`; confirm statistics/coverage/quality fall back to live queries
   and still return correct data.
4. Downgrade `0039`; confirm the map falls back to the live cluster query.
5. Downgrade `0038`; confirm filtered lists still work (slower).
6. Re-upgrade to head; confirm the projections populate and 304 works.
7. Save the transcript under `docs/operations/evidence/<date>-api-performance/rollback/`.

The API code must tolerate every intermediate state: views absent, views present but
unpopulated, read state absent, new index absent. That is the point of the fallbacks.

## Task 5.4: Rollout

Order matters:

1. **Apply pending migrations** `0036` and `0037` if the target is behind. Verify the duplicate
   GiST index is gone and search terms are rebuilt.
2. **Deploy migration `0038`** (partial index) with `CONCURRENTLY`. Confirm
   `pg_index.indisvalid`.
3. **Deploy migration `0039`** (map cells). Build and verify `ispopulated`.
4. **Deploy migrations `0040`–`0041`** (statistics/coverage projections, read state). Build
   and verify.
5. **Deploy the API code** with fallbacks. The old API ignores the new views; the new API
   tolerates missing views.
6. **Refresh all projections** via the publication hook or the manual command. Confirm the
   read-state timestamp.
7. **Enable client opt-ins** only if measured:
   - `total=false` for clients that do not render a count;
   - no `/within` client change is required today.
8. **Monitor** for at least one publication cycle:
   - p50/p95 per endpoint;
   - 5xx rate;
   - 304 ratio for statistics/coverage/quality;
   - DB CPU/IO and lock waits during refresh;
   - `pg_stat_user_indexes` for the new index;
   - projection `refreshed_at` age.

Canary gates:

- No increase in 5xx or timeout rate.
- p95 improves or stays flat for every changed endpoint.
- No restricted row or coordinate in spot checks.
- Refresh completes and updates read state.
- No long lock waits during index creation.

If a gate fails, roll back the API code first (views can stay); then drop the specific index or
view if it is the cause.

## Task 5.5: Evidence README

`docs/operations/evidence/<date>-api-performance/README.md`:

- commit and database revision before/after;
- host load caveat;
- a before/after table with p50/p95 medians and ratios;
- plan-check results;
- conditional-request results;
- migration timings;
- refresh timings;
- rollback rehearsal result;
- known gaps (concurrency, production data volume, external clients).

Keep it short. Link to the raw JSON and plan files in the same folder; do not paste huge plans
into prose.

## Task 5.6: Close the plan

Update `.plan/api-performance/README.md`:

- status: executed, with the date and final commit;
- outcome: which targets were met and which were waived;
- deviations from this plan;
- links to the evidence README and ADR.

Update `.plan/README.md` status for this plan. If the repository archives executed plans, move
the folder according to the existing convention; otherwise leave it in place.

## Exit gate

- [ ] `just check` passes.
- [ ] `just test-required` passes with integration tests actually run.
- [ ] OpenAPI and generated client are current; no drift.
- [ ] Benchmark medians meet the targets or have a documented waiver.
- [ ] Conditional probe returns 304 for statistics, coverage, quality, sources, and fields.
- [ ] Plan checks show the intended access paths.
- [ ] Rollback rehearsal transcript exists; fallbacks work in every intermediate state.
- [ ] Docs and ADR describe the final behavior.
- [ ] Evidence README is complete.
- [ ] `.plan/api-performance/README.md` and `.plan/README.md` show the final status.

## Rollback (release-level)

1. Revert the API code to the previous release. New views/indexes can remain; the old code
   ignores them.
2. If a view causes a problem, drop it; the endpoint falls back to live.
3. If the partial index causes a write problem, `DROP INDEX CONCURRENTLY`; reads use the old
   plan.
4. If read state causes stale ETags, remove its use; `as_of` returns to request time.
5. Restore from backup only for canonical data corruption, which this plan does not touch.

## Time estimate

Two to three days, including one publication-cycle observation and the rollback rehearsal.
