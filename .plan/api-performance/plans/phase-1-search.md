# Phase 1: Search and suggest

> **Parent**: [../03-implementation-plan.md](../03-implementation-plan.md) §5
> **Status**: Not started.
> **Goal**: Stop scanning trigrams at the wrong threshold, stop evaluating the scored set
> twice on a first page, and stop running the full relevance plan for typeahead.
> **Depends on**: Phase 0.
> **Contract impact**: suggest behavior changes; `/v1` parameters and response fields do not.

## Files

| File | Change |
|---|---|
| `apps/api/philfacilities_api/config.py` | add validated trigram threshold setting |
| `apps/api/philfacilities_api/db.py` | apply the setting on new connections |
| `apps/api/philfacilities_api/api/facilities.py` | window count on first relevance page |
| `apps/api/philfacilities_api/api/search.py` | name-first suggest with fallback |
| `apps/api/philfacilities_api/services/search_terms.py` | name lookup helper, escaping, trigram fallback |
| `tests/test_smart_search.py` | suggest golden cases, publication gate |
| `tests/test_search_query.py` | count-window and cursor semantics |
| `tests/test_search_threshold.py` | setting and place-recall parity |
| `docs/api.md`, `docs/getting-started.md` | threshold setting and suggest behavior |
| `docs/decisions/` | ADR for the search changes |

## Task 1.1: Trigram threshold

### Implementation

Add to `Settings`:

```python
search_trigram_threshold: float = 0.55
```

Use a Pydantic constraint (`Field(ge=0.0, le=1.0)`) so the value can be safely interpolated
or passed to `set_config`. In `db.py`, after creating the engine, register a connection hook:

```python
from sqlalchemy import event

@event.listens_for(engine, "connect")
def _set_search_threshold(dbapi_connection, _record):
    cursor = dbapi_connection.cursor()
    try:
        cursor.execute(
            "SELECT set_config('pg_trgm.similarity_threshold', %s, false)",
            (str(settings.search_trigram_threshold),),
        )
    finally:
        cursor.close()
```

`set_config(..., false)` is session-scoped for that pooled connection. Do not use `SET` with
string interpolation. Do not use `SET LOCAL` here; the setting must be in force before the
statement is planned.

### Place-recall check

`lookup_places()` and `did_you_mean()` also use `%`. Add
`tests/test_search_threshold.py`:

1. `SELECT current_setting('pg_trgm.similarity_threshold')` on a `db_session` equals the
   configured value.
2. For a fixture list of place queries and misspellings, call `lookup_places()` and
   `did_you_mean()` with `SET LOCAL pg_trgm.similarity_threshold = '0.3'` and `'0.55'`;
   assert the 0.55 result is not missing an expected match. If it is, the plan switches to a
   facility-search-scoped `SET LOCAL` instead of the connection hook.

Do not ship a global threshold without this comparison.

### Tests

- `test_search_threshold_is_applied`
- `test_place_lookup_parity_at_thresholds`
- `test_did_you_mean_parity_at_thresholds`

### Acceptance

Search/suggest SQL plans show the trigram index with a much smaller row count than the 5,088
rows measured at 0.3. Golden search queries still resolve.

## Task 1.2: Single-pass count on the first relevance page

### Implementation

In `list_facilities` (`apps/api/philfacilities_api/api/facilities.py`):

- Compute `use_window_count = bool(total and relevance and score_column is not None and cursor is None)`.
- When true, add `func.count().over().label("total_count")` to the page select and skip the
  separate `count_query`.
- When false, keep the existing separate count for cursor pages, non-relevance browse, and
  `total=false` (no count).
- After fetching rows, read `total_count` from the first row; do not expose the column in the
  response.
- Keep `limit + 1` for `has_more`; the window count is evaluated before `LIMIT`, so it is the
  full filtered total.

Sketch:

```python
use_window_count = bool(
    total and relevance and score_column is not None and cursor is None
)
count_over = func.count().over().label("total_count") if use_window_count else None

if score_column is not None:
    columns = [Facility, score_column]
    if count_over is not None:
        columns.append(count_over)
    query = select(*columns).outerjoin(...)
...
rows = list(db.execute(query.limit(selected_limit + 1)).all())
if use_window_count and rows:
    total_count = int(rows[0][-1])
facilities = [row[0] for row in rows]
scores = [row[1] for row in rows]
```

Be careful with the existing tuple shape: the score column is always second; the count is
third only in the window branch.

### Tests

Add to `tests/test_search_query.py` or `tests/test_smart_search.py`:

- `test_relevance_first_page_total_matches_separate_count`
- `test_relevance_cursor_page_total_is_overall_total` (the separate count ignores the cursor)
- `test_relevance_total_false_skips_count`
- `test_relevance_first_page_emits_one_scored_statement`: attach a SQLAlchemy
  `before_cursor_execute` listener, call the route once, assert only one statement contains
  the scored relation/`UNION ALL`; assert a cursor page still emits two.
- `test_relevance_scores_and_order_unchanged`: compare the first page before/after on the
  fixture database.

### Acceptance

First-page relevance SQL time roughly halves; response `total`, `scores`, `items`, and cursor
are unchanged. Cursor pages remain correct and may cost the extra count.

## Task 1.3: Name-first suggest

### Implementation

Add a helper to `services/search_terms.py`:

```python
def suggest_facilities_by_name(session, parsed, limit):
    tokens = [token for token in parsed.tokens if len(token) >= 3]
    if not tokens:
        return []
    conditions = list(public_facility_index_filter())
    for token in tokens:
        escaped = token.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
        conditions.append(
            Facility.display_name.ilike(f"%{escaped}%", escape="\\")
        )
    normalized = normalize_query(" ".join(parsed.tokens))
    score = func.similarity(Facility.display_name, normalized)
    rows = session.execute(
        select(
            Facility.id,
            Facility.slug,
            Facility.display_name,
            Facility.facility_type,
            score,
        )
        .where(*conditions)
        .order_by(score.desc(), Facility.display_name.asc())
        .limit(limit)
    ).all()
    if rows:
        return rows
    # Typo fallback: trigram operator at the configured threshold.
    return session.execute(
        select(
            Facility.id,
            Facility.slug,
            Facility.display_name,
            Facility.facility_type,
            func.similarity(Facility.display_name, normalized),
        )
        .where(
            *public_facility_index_filter(),
            Facility.display_name.op("%")(normalized),
        )
        .order_by(func.similarity(Facility.display_name, normalized).desc(),
                  Facility.display_name.asc())
        .limit(limit)
    ).all()
```

Route change in `apps/api/philfacilities_api/api/search.py`:

1. Parse with `strip_intent=False` as today.
2. Call `suggest_facilities_by_name(db, parsed, max(1, limit // 2))`.
3. If non-empty, build facility suggestions from those rows.
4. If empty, run the existing `facility_search_scores(q, parsed=parsed, session=db)` plan as
   the fallback so typeahead keeps the `strip_intent=False` parse it already performed.
5. Always keep `lookup_places` for place suggestions and `did_you_mean`.
6. If `did_you_mean` dominates the new latency, compute it only when the facility lookup is
   empty; document that change. Measure first.

Do not interpolate raw user text into SQL. `ILIKE` escaping is mandatory: `%`, `_`, and `\`
must be escaped.

### Tests

Add to `tests/test_smart_search.py`:

- exact: `Silliman University` returns the facility;
- partial: `sill` returns it;
- multi-token: `Silliman Univ` returns it;
- typo: `Sillman` returns it through the trigram fallback;
- place-only: `Synthetic City A1-1` still returns a place;
- no-result gibberish returns an empty list, not an error;
- wildcard input `%` does not match every facility;
- internal facility never appears (existing test must keep passing);
- fallback: a query that the name lookup cannot match but the full plan can
  (source-record/address fixture) still returns a facility.

Add a SQL-shape test: a successful name-first request emits no scored `UNION ALL`; a
fallback request emits it.

### Acceptance

Suggest p95 ≤ 150 ms, typo and place queries still work, no restricted row appears, and the
response schema is unchanged.

## Measurement

Run after each sub-task, not only at the end:

```bash
for run in 1 2 3; do
  just benchmark-api --samples 20 --timeout 30 --json \
    > "var/reports/api-perf/phase1-${run}.json"
done
```

Also capture:

```bash
uv run python apps/api/scripts/check_api_plans.py \
  --capture-dir var/reports/api-perf/phase1-plans
```

Compare medians against the Phase 0 baseline. The expected SQL-level result from the research
is 400–421 ms → 45–47 ms for the suggest plan and roughly half the scored work for a
first-page relevance request.

## Exit gate

- [ ] Threshold applied and verified; place-recall parity checked.
- [ ] First relevance page emits one scored statement; cursor pages still correct.
- [ ] Suggest uses the name lookup first and the full plan only as a fallback.
- [ ] Golden search/suggest tests pass; internal records never appear.
- [ ] Suggest p95 ≤ 150 ms; relevance p95 ≤ 400 ms on the local benchmark.
- [ ] `docs/api.md` and the ADR describe the suggest tradeoff and the threshold setting.
- [ ] No `/v1` parameter or response field changed.

## Rollback

- Remove the connection hook and the config field; search returns to the default threshold.
- Remove the window count and restore the separate count.
- Restore the suggest route's `facility_search_scores` call.

All three are code-only; no schema or data change.

## Time estimate

One to two days, including the place-recall comparison and golden tests.
