# Phase 0: Baseline and guardrails

> **Parent**: [../03-implementation-plan.md](../03-implementation-plan.md) §4
> **Status**: Not started.
> **Goal**: Make every later claim reproducible: a clean checkpoint, known database settings,
> a benchmark that covers the hot endpoints, query-plan capture, and a dated baseline.
> **Source behavior changes**: none. This phase touches scripts, tests that assert the
> baseline, and evidence only.

## Preconditions

- The API and database are running locally.
- The database is reachable as `philfacilities-db-1` and the API answers on
  `http://127.0.0.1:8010`.
- The user has agreed how to handle the dirty working tree.

## Task 0.1: Checkpoint the tree

1. Record the exact state:

   ```bash
   git status --short
   git rev-parse HEAD
   git diff --stat
   ```

2. Compare the dirty paths with the files this plan will touch. If a dirty file is also a
   target, stop and ask the user before editing it.
3. Create a checkpoint on a branch, or record an explicitly named stash. Do not commit the
   user's unrelated work as part of this plan.

   ```bash
   git switch -c perf/api-read-path
   # With user approval, either:
   git stash push -u -m "pre-api-performance-baseline"
   # or checkpoint the current work in a WIP commit.
   ```

4. Record the chosen checkpoint in the evidence README. Every later phase starts from that
   recorded state.

**Done when**: `git status` is either clean or has a documented, intentional set of changes,
and no target file is unaccounted for.

## Task 0.2: Verify the database revision and settings

The research ran at revision `0035`; `0036` and `0037` are pending. Apply them before the
implementation baseline so their effects are not mistaken for a query rewrite.

```bash
# What revision is the working database on?
docker exec philfacilities-db-1 psql -U philfacilities -d philfacilities -c \
  "SELECT version_num FROM alembic_version;"

# Apply pending migrations, then analyze.
just migrate
docker exec philfacilities-db-1 psql -U philfacilities -d philfacilities -c \
  "VACUUM (ANALYZE) core.facilities; VACUUM (ANALYZE) core.facility_locations;"
```

Capture the settings actually in force:

```bash
docker exec philfacilities-db-1 psql -U philfacilities -d philfacilities -c "
SELECT name, setting, unit FROM pg_settings
WHERE name IN ('shared_buffers','work_mem','random_page_cost',
               'max_parallel_workers_per_gather','pg_trgm.similarity_threshold')
ORDER BY name;" | tee var/reports/api-perf/settings.txt
```

Confirm the duplicate GiST index is gone after `0036`:

```bash
docker exec philfacilities-db-1 psql -U philfacilities -d philfacilities -c "
SELECT indexname, indexdef FROM pg_indexes
WHERE schemaname='core' AND tablename='facility_locations'
  AND indexdef ILIKE '%gist%' ORDER BY indexname;"
```

Expected: `idx_facility_locations_geom` absent; `ix_core_facility_locations_geom` and
`ix_core_facility_locations_current_geom` remain.

**Done when**: `alembic_version` is the current head, the compose tuning is confirmed, and
the settings file is saved.

## Task 0.3: Extend the benchmark coverage

Edit `apps/api/scripts/api_benchmark.py` `ENDPOINTS` to add the missing scenarios. Keep the
existing names stable so historical JSON can be compared.

| Name | Path | Why |
|---|---|---|
| `filtered list` | `/v1/facilities?type=school&limit=20` | partial-index change |
| `map national` | `/v1/facilities/map?bbox=116.9,4.5,126.7,21.2&zoom=5` | cell projection |
| `map city` | `/v1/facilities/map?bbox=120.9,14.4,121.1,14.7&zoom=12` | city clustering |
| `nearby` | `/v1/facilities/nearby?lat=14.6&lon=121.0&radius_m=5000&limit=50` | KNN |
| `coverage` | `/v1/coverage` | projection |
| `quality` | `/v1/quality/summary` | one-pass counts |
| `search no total` | `/v1/facilities?q=Silliman%20University&sort=relevance&limit=20&total=false` | single-pass opt-out |

Also add `--timeout 30` guidance for the slow map/coverage scenarios. Do not add a scenario
that mutates data.

**Done when**: `just benchmark-api --samples 1` completes for every name.

## Task 0.4: Add a conditional-request probe

Create `apps/api/scripts/api_conditional_probe.py`:

- takes `--base-url` (default `http://127.0.0.1:8010`) and `--json`;
- for each path, sends a first `GET`, records status and `ETag`, then sends a second `GET`
  with `If-None-Match`;
- reports `200 -> 304` as `working`, `200 -> 200` as `unstable`, and non-200 as `error`;
- exits 0 by default; `--require-304` makes `unstable` and `error` fail.

Paths:

```text
/v1/sources
/v1/fields
/v1/statistics
/v1/coverage
/v1/quality/summary
```

Run it before any fix and save `var/reports/api-perf/conditional-before.json`. Expected
baseline from the research: `sources` and `fields` return 304; `statistics`, `coverage`, and
`quality/summary` return 200 twice because `as_of=now()` changes the body.

**Done when**: the probe runs and the baseline report is saved.

## Task 0.5: Add query-plan capture

Create `apps/api/scripts/check_api_plans.py`:

- `--database-url` (defaults to `PHILFACILITIES_DATABASE_URL`);
- `--capture-dir` writes one `.txt` per named query;
- `--json` prints a machine-readable summary;
- sets `jit=off` and, when requested, `pg_trgm.similarity_threshold`;
- does not assert plan nodes in Phase 0; assertions are added by Phases 1–3.

Queries to capture (literal sample parameters):

1. `filtered-list`: `type=school`, `ORDER BY updated_at DESC, id DESC LIMIT 21`.
2. `search-page`: relevance query for `Silliman University`, limit 21.
3. `search-count`: the counted scored set for the same query.
4. `within-geography`: bbox `120.9,14.4,121.1,14.7`, ordered and unordered.
5. `within-numeric`: the same bbox using latitude/longitude bounds, ordered and unordered.
6. `nearby`: lat 14.6, lon 121.0, radius 5000, limit 51.
7. `map-national`: bbox `116.9,4.5,126.7,21.2`, zoom 5.
8. `statistics`: the current `/v1/statistics` SQL.
9. `coverage`: the current `/v1/coverage` dimension SQL.

Keep the SQL in the script next to the name so the evidence is reproducible. The script is
not a test; it is an evidence tool. Phase 5 may wire it into a nightly job.

**Done when**: `uv run python apps/api/scripts/check_api_plans.py --capture-dir ...` writes
nine non-empty plan files.

## Task 0.6: Capture the baseline

Run three separate benchmark passes with the same sample count:

```bash
mkdir -p var/reports/api-perf/baseline
for run in 1 2 3; do
  just benchmark-api --samples 20 --timeout 30 --json \
    > "var/reports/api-perf/baseline/benchmark-${run}.json"
done
```

Run the conditional probe and plan capture:

```bash
uv run python apps/api/scripts/api_conditional_probe.py \
  --json > var/reports/api-perf/baseline/conditional.json

uv run python apps/api/scripts/check_api_plans.py \
  --capture-dir var/reports/api-perf/baseline/plans
```

Record `uptime` and any unrelated heavy job in the evidence README. If the three runs differ
by more than roughly 2× on the same endpoint, mark the baseline noisy and repeat later.

**Done when**: three benchmark JSON files, the conditional report, nine plan files, settings,
and the revision/checkpoint note exist.

## Task 0.7: Create the durable evidence folder

Create `docs/operations/evidence/2026-12-03-api-performance/` (or the implementation date)
with:

```text
README.md
settings.txt
revision.txt
baseline/benchmark-1..3.json
baseline/conditional.json
baseline/plans/*.txt
```

The README must state:

- the exact commit and database revision;
- the host-load caveat;
- which endpoints are measured and which are not;
- the expected conditional-request status for each path;
- that the research report in `var/reports/` is the exploratory source, not the release
  evidence.

Do not commit generated reports into `docs/` prose. The evidence folder is the durable copy.

## Task 0.8: Update the testing documentation

Add the new benchmark scenarios and the conditional probe to `docs/testing.md` §8. State that
`api_benchmark.py` remains a smoke benchmark, not a load test, and that `check_api_plans.py`
is an evidence tool run manually or nightly.

## Exit gate

- [ ] Working tree checkpoint recorded and no target file is unaccounted for.
- [ ] Database at current Alembic head; compose tuning confirmed.
- [ ] Benchmark covers filtered list, map national/city, nearby, coverage, quality, and
      `total=false`.
- [ ] Conditional probe baseline saved (statistics/coverage/quality expected unstable).
- [ ] Nine plan files captured with `EXPLAIN (ANALYZE, BUFFERS)`.
- [ ] Three baseline benchmark runs saved.
- [ ] Durable evidence README exists.
- [ ] No API response or query behavior changed.

## Rollback

Revert the benchmark/probe scripts and delete the evidence folder. The database migration to
head is not reverted by this phase; `0036`/`0037` are normal tracked migrations and their
downgrades are available. Do not downgrade a database that has served traffic without a
backup.

## Time estimate

Half a day, dominated by the three benchmark passes and the first plan capture.
