# Derived category functions at ingest — short design

## Intent

Facilities whose source records no function show "No function recorded" on the
profile even when the category is obvious (live API: sampled schools return
`functions: []`; DepEd adapters emit no function row, unlike CHED which emits
`EDUCATION`). Derive the primary function from the category at ingest time so
the recorded classification carries its implied function.

## Approach chosen

- **Where:** ingestion, in the shared canonical apply path
  (`_apply_facility_functions` in
  `apps/ingestion/philfacilities_ingest/pipeline/canonical_profiles.py`), not
  per-adapter and not in the API/web. One derivation covers every source.
- **Rule:** when a candidate carries no functions and its `facility_type` has
  an unambiguous primary function in the taxonomy map, write one derived
  `FacilityFunction` row tied to the candidate's source record (the record
  that asserted the category).
- **Honesty:** derived rows use `designation_status="unknown"` (not
  `source_listed`) with evidence `{"derived_from": "facility_type=<type>"}`,
  following the CHED adapter's existing pattern. Candidates that already carry
  functions are untouched.
- **Vocabulary home:** the category→function map lives in
  `packages/core/philfacilities_core/domain/taxonomy.py`
  (`CATEGORY_PRIMARY_FUNCTIONS`), beside `FUNCTION_CODES`/`CATEGORY_LABELS`.

## Scope (approved)

Derived only for unambiguous categories:

| Category | Function |
|---|---|
| `school` | `EDUCATION` |
| `health_facility` | `HEALTHCARE` |
| `library` | `PUBLIC_LIBRARY` |
| `museum` | `MUSEUM` |
| `social_welfare_facility` | `SOCIAL_WELFARE` |
| `environmental_monitoring` | `ENVIRONMENTAL_MONITORING` |
| `public_space` | `PUBLIC_SPACE` |
| `housing_service` | `HOUSING_SERVICE` |
| `justice_facility` | `JUSTICE_SERVICE` |

Excluded as ambiguous at category level: `government_office`,
`community_facility`, `emergency_facility`, `transport_facility`,
`utility_facility`, `cultural_facility`, `agricultural_facility`,
`public_market`, `other_qualifying_facility`.

## Effects and limits

- New/replayed ingests gain the row; existing live data changes only after a
  re-ingest/republish of the projection. No API or web change.
- Replay stays idempotent via the existing per-source-record existence check.
- Docs: `docs/data-dictionary.md` (`functions` row) notes category-derived
  rows; `docs/ingestion.md` if it describes function application.

## Rejected

- Web/API display synthesis: fabricates a "recorded" claim in clients and
  desyncs from `/v1/fields` DB counts (user choice, 2026-12-16).
- Per-adapter functions: many school/health adapters; central rule is smaller.
