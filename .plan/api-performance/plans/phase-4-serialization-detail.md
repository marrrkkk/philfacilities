# Phase 4: Serialization, detail, and index hygiene

> **Parent**: [../03-implementation-plan.md](../03-implementation-plan.md) §8
> **Status**: Not started.
> **Goal**: Remove the remaining per-request overhead without changing response semantics:
> encode JSON once, stop loading detail data twice, and verify the duplicate spatial index is
> gone through migration `0036`.
> **Depends on**: Phases 1–3 (query shapes settle first).

## Files

| File | Change |
|---|---|
| `apps/api/philfacilities_api/middleware.py` | single encode in `conditional_json` |
| `apps/api/philfacilities_api/services/detail.py` | request-scoped loader bundle |
| `apps/api/philfacilities_api/services/loaders.py` | reusable loader helpers if needed |
| `apps/api/tests/contract/test_api_contract.py` | body/ETag/304 tests |
| `tests/test_api_integration.py` | detail golden and statement-count guard |
| `apps/api/scripts/check_api_plans.py` | add final plan assertions (if not already) |
| `docs/operations.md` | index hygiene note |

## Task 4.1: Encode JSON once

### Implementation

Current helper (`middleware.py:158-172`):

```python
body = json.dumps(payload, default=str, separators=(",", ":"), sort_keys=True).encode()
...
return JSONResponse(content=json.loads(body), headers=headers)
```

Change to:

```python
body = json.dumps(
    payload,
    default=str,
    separators=(",", ":"),
    sort_keys=True,
    ensure_ascii=False,
    allow_nan=False,
).encode("utf-8")
etag = '"' + hashlib.sha256(body).hexdigest()[:32] + '"'
...
return Response(content=body, media_type="application/json", headers=headers)
```

Why `ensure_ascii=False`: the current final `JSONResponse` emits raw UTF-8, so this keeps the
response bytes equal for non-ASCII names while making the ETag hash the bytes actually sent.
The old ETag hashed the escaped intermediate body, so it was inconsistent for non-ASCII
payloads. ETag values will change once; they were never content-addressed correctly for those
payloads. Do not preserve the old hash.

Keep the 304 branch exactly as it is: empty body, `Content-Length: 0`, same ETag.

### Tests

- `test_conditional_json_body_is_byte_identical`: for an ASCII payload and a payload with
  `ñ`, compare against the previous `JSONResponse(json.loads(body))` bytes.
- `test_conditional_json_etag_hashes_the_response_body`: `sha256(response.content)` prefix
  equals the ETag.
- `test_conditional_json_304_has_empty_body`: existing contract test must pass.
- `test_sources_content_type_and_length_unchanged`.
- `test_non_ascii_payload_is_valid_utf8_json`.

### Benchmark

`/v1/sources` (145,253 bytes): research measured 6.86 ms → 1.78 ms for the helper, a 5.08 ms
(74%) saving. Route target p95 ≤ 60 ms.

## Task 4.2: Detail loader bundle

### Problem

`build_facility_detail` calls `build_summaries`, which loads locations, evidence, functions,
parent links, and geography. It then calls `load_source_evidence` again for `sources`, and
`load_functions` again for `function_details`, and `load_current_locations` again for quality.
A traced request had 11 statements, 6 distinct, and ~25 ms of redundant warm work.

### Implementation

Add a request-scoped bundle in `services/detail.py`:

```python
@dataclass
class DetailBundle:
    locations: dict[uuid.UUID, FacilityLocation]
    evidence: dict[uuid.UUID, list[SourceEvidence]]
    functions: dict[uuid.UUID, list[FacilityFunction]]
    parent_links: dict[uuid.UUID, FacilityParentOut]
    geographies: dict[str, GeographyOut]
```

- `load_detail_bundle(session, facility_ids, geography_release=None)` loads each set once.
- `build_summaries(session, facilities, geography_release=None, *, bundle=None)` uses the
  bundle when supplied; otherwise it builds one (so list routes keep their current behavior).
- `build_facility_detail` builds the bundle once, passes it to `build_summaries`, and uses
  `bundle.evidence[facility.id]`, `bundle.functions[facility.id]`, and
  `bundle.locations.get(facility.id)` instead of re-querying.
- `relative_evidence` for parent/child links remains a separate query for the related IDs; it
  is not the same set as the current facility's evidence.
- Keep the response shape, field order, and serializer unchanged.

Do not cache the bundle across requests. It is a per-request object.

### Tests

Add to `tests/test_api_integration.py`:

- `test_detail_full_response_is_unchanged`: compare against a golden JSON captured in
  Phase 0 for the synthetic demo facility (ignore only timestamps that already vary, if any).
- `test_detail_does_not_repeat_statements`: attach `before_cursor_execute`, normalize
  whitespace, ignore `SET`/transaction statements, and assert no normalized `SELECT` appears
  twice. This is stronger than a raw statement count and catches the specific regression.
- `test_detail_restricted_evidence_not_exposed`: existing publication tests must pass.
- `test_detail_compact_still_skips_full_profile_queries`: compact route unchanged.
- `test_detail_parent_and_child_sections`: existing relationship assertions.

### Benchmark

Full detail p95 ≤ 80 ms; compact unchanged. Research p50 was 97 ms full and 59 ms compact.

## Task 4.3: Verify index hygiene

Migration `0036_uuidv7_and_geom_index` already drops the duplicate GeoAlchemy GiST index.
The measured database was at revision `0035`, so this was still present during the research.
Do not add a new drop migration.

Verify:

```bash
docker exec philfacilities-db-1 psql -U philfacilities -d philfacilities -c "
SELECT indexname, indexdef FROM pg_indexes
WHERE schemaname='core' AND tablename='facility_locations'
  AND indexdef ILIKE '%gist%' ORDER BY indexname;"
```

Expected:

- `ix_core_facility_locations_geom` (full GiST);
- `ix_core_facility_locations_current_geom` (partial `WHERE is_current`);
- **not** `idx_facility_locations_geom`.

Then run the map/within/nearby plan checks and confirm no sequential scan. If `0036` has not
been applied, stop and apply it; do not hand-drop the index outside Alembic.

Defer trigram and feed-index removal until a representative `pg_stat_user_indexes` window
exists. The research showed 0 scans in a short window, which is not sufficient evidence.

### Tests

- `test_only_one_full_gist_index_on_facility_locations`
- `test_partial_current_geom_index_exists`
- Plan check: map, within, nearby still use a spatial index after `0036`.

## Task 4.4: Final plan assertions

If not already added in Phases 1–3, extend `apps/api/scripts/check_api_plans.py` with:

- filtered list uses `ix_core_facilities_public_type_feed`;
- nearby has no `Sort` over the candidate set;
- national map scans `stats.api_map_cells`;
- statistics scans `stats.api_statistics`;
- coverage scans the coverage views;
- search first page does not evaluate the scored set twice (SQL-shape test is authoritative;
  the plan check is supplementary).

The script is an evidence gate, not part of the unit test suite. Run it before the final
benchmark and save the JSON.

## Exit gate

- [ ] `conditional_json` encodes once; body bytes unchanged (including non-ASCII); ETag hashes
      the response body; 304 framing correct.
- [ ] Detail uses one loader bundle; no normalized `SELECT` repeats; golden response unchanged.
- [ ] Only one full GiST index remains; partial current index present.
- [ ] Map/within/nearby plans still use the intended index.
- [ ] Sources p95 ≤ 60 ms; detail p95 ≤ 80 ms.
- [ ] `docs/operations.md` notes the index state and the pending index decisions.

## Rollback

- Restore `JSONResponse(content=json.loads(body))`; ETags return to the previous (incorrect
  for non-ASCII) values.
- Revert the detail bundle; the old loader path is unchanged.
- Do not restore the duplicate GiST index unless a measured query regresses; `0036` is the
  intended state.

## Time estimate

One to two days.
