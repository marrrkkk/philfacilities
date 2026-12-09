# Phase 2: curated corrections

> **Status**: Complete 2026-12-03. Evidence: `var/reports/data-integrity/phase-2/`.
> **Parent plan**: [../04-implementation-plan.md](../04-implementation-plan.md) §5.
> **Depends on**: Phase 1.
> **Schema**: `0044_curated_authority`.

## Goal

Make a reviewed field correction a versioned, replayable input with a source record, an assertion,
and a change event. A clean rebuild must reapply it.

## Preconditions

- Phase 1 hash and verify commands work.
- The baseline release manifest is saved.
- The user has approved a migration.

## Migration

`apps/api/migrations/versions/0044_curated_authority.py`:

```python
revision = "0044_curated_authority"
down_revision = "0043_location_current_psgc"

def upgrade():
    op.drop_constraint(
        "ck_datasets_authority_level_allowed",
        "datasets",
        schema="source",
        type_="check",
    )
    op.create_check_constraint(
        "ck_datasets_authority_level_allowed",
        "datasets",
        "authority_level IN ('official', 'community', 'synthetic', 'unknown', 'curated')",
        schema="source",
    )

def downgrade():
    # Refuse if curated rows exist; otherwise restore the four-value check.
    ...
```

Test upgrade and downgrade on a scratch database. The downgrade must not silently delete curated
rows.

## Curated source metadata

Add to `sources/registry_data.py`:

| Key | Agency | Dataset slug | Authority | Rights |
|---|---|---|---|---|
| `curated-corrections` | `curated` | `curated-corrections` | `curated` | Internal review record; evidence URL + short quote |
| `curated-identity` | `curated` | `curated-identity` | `curated` | Same |
| `curated-campuses` | `curated` | `curated-campuses` | `curated` | Same |

Agency name: "PhilFacilities maintainers". `publisher_type='internal'`. `coverage_scope` is
`DIRECTORY_SUBSET` or `UNKNOWN_COVERAGE`; this is not a national inventory.

## Files

New:

- `data/curated/README.md`
- `data/curated/schema/correction.schema.json`
- `data/curated/corrections/2026-12-03-pilot.jsonl`
- `apps/ingestion/philfacilities_ingest/domain/curated.py`
- `apps/ingestion/philfacilities_ingest/commands/curated.py`
- `apps/ingestion/tests/test_curated_corrections.py`

Changed:

- `packages/core/philfacilities_core/db/models/source.py` (constraint text includes `curated`)
- `apps/ingestion/philfacilities_ingest/domain/fusion.py` (`curated: 4.0`, `confirmed`)
- `apps/ingestion/philfacilities_ingest/sources/registry_data.py`
- `apps/ingestion/philfacilities_ingest/cli.py`
- `docs/ingestion.md`, `docs/data-model.md`, `docs/data-policy.md`

## Correction semantics

### Attribute corrections

- Resolve the target by exact ref, comparing the stored `source_entity_id` verbatim, including any
  prefix the value carries.
- Require `observed_value`, `proposed_value`, `reason`, evidence URL, reviewer role, reviewed date.
- Check the current value:
  - equals `proposed_value` → no-op (idempotent);
  - equals `observed_value` → apply;
  - anything else → fail `CURATED_OBSERVED_MISMATCH`.
- Write a curated source record and an `AttributeAssertion` with
  `review_status='confirmed'`.
- Update the canonical field and write one `FacilityChangeEvent` with
  `changed_by='curated:<correction_id>'`.
- Rebuild fusion for the facility.

### Name corrections

- Apply `display_name`.
- Do not change the slug.
- Insert the old slug into `core.facility_slug_aliases` if it is not already there.
- Write a change event.

### Location corrections

- Accept latitude/longitude, precision, method, PSGC, address, or a subset.
- Create a new current `FacilityLocation` with the curated source record.
- Demote the old current row (`is_current=false`, `valid_to=today`), do not delete it.
- Require `precision` and `method` when coordinates are supplied.
- Do not accept coordinates without an official evidence URL.
- Write a change event.

### Conflicts and supersession

- Two active records for the same target and attribute → `CURATED_CONFLICT`.
- A record with `supersedes` must name an existing record; the superseded record becomes inactive.
- A correction ID is unique forever.
- A changed correction is a new record, never an in-place edit of an applied file. The file may be
  edited before it is applied; after it is applied, add a superseding record.

## Release behaviour

- `release_label = CURATED-<sha256(payload)[:12]>`.
- Reuse the release when the checksum matches; create a new one when it changes.
- The payload is the canonical JSON of the sorted records, not the raw file bytes, so formatting
  changes do not create releases.
- Store the raw file hash separately in the build manifest.

## Tests

| Test | Assertion |
|---|---|
| `test_schema_rejects_missing_evidence` | Validation fails |
| `test_schema_rejects_unknown_attribute` | Validation fails |
| `test_duplicate_id_fails` | Validation fails |
| `test_conflict_fails_before_write` | No canonical change |
| `test_observed_mismatch_fails` | No canonical change |
| `test_attribute_writes_assertion_and_event` | Exactly one of each |
| `test_attribute_idempotent` | Second apply adds nothing |
| `test_name_keeps_slug_and_adds_alias` | Slug unchanged; alias exists |
| `test_location_demotes_old_current` | One current row; old row retained |
| `test_correction_survives_replay` | Replay + apply restores the value |
| `test_release_reused_on_identical_content` | No duplicate release |

## Gate

```bash
uv run pytest apps/ingestion/tests/test_curated_corrections.py -q
philfacilities-ingest curated validate --path data/curated
philfacilities-ingest curated apply --path data/curated --only corrections --apply
# run again; counts unchanged
```

## Outcome (2026-12-03)

- `0044_curated_authority` is applied to the local database and tested for clean
  downgrade/upgrade on the test database. The downgrade refuses while a curated dataset
  exists.
- The pilot correction (`corr-2026-0001`) changed the OSM Cebu Technological University
  point from `ownership=unknown` to `government` and is idempotent: the second apply
  reported `applied: 0`, `noops: 1`, and reused release `CURATED-bae4b3b79de0`.
- The curated dataset is `authority_level='curated'`, publication `approved`, gate
  `approved`, with one confirmed assertion and one `curated_correction` change event.
- `build manifest` reports 1 curated input and logical hash
  `sha256:a25ca44269ef1a01fa0d8d68040fab48d7b14f42028cbaf2ef61bf9cad1fb9fd`;
  `build verify` returns `ok: true`.
- 36 targeted tests pass (build manifest, curated corrections, existing corrections).

Two implementation details differ from the draft above:

- Alembic needs `op.f(...)` on both the drop and create of
  `ck_datasets_authority_level_allowed`; without it the metadata naming convention
  double-prefixes the constraint.
- `build_manifest` excludes `data/curated/schema/` from `inputs.curated`; the schema is
  documentation, not an input record.

## Rollback

- Code: revert the phase.
- Migration: only after deleting the curated release rows; otherwise the downgrade refuses.
- Data: a correction is reverted by a superseding curated record, not by deleting the assertion.

## Handoff

Phase 3 gets:

- exact-ref resolution;
- the curated release mechanism;
- the assertion/change-event pattern;
- the validation and conflict rules.
