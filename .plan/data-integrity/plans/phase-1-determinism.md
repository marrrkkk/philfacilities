# Phase 1: determinism harness

> **Status**: Complete 2026-12-03. Evidence:
> [`var/reports/data-integrity/phase-1/README.md`](../../../var/reports/data-integrity/phase-1/README.md).
> **Parent plan**: [../04-implementation-plan.md](../04-implementation-plan.md) §4.
> **Depends on**: Phase 0.

## Goal

Prove that the same preserved releases plus the same curated inputs produce the same canonical
content, before adding corrections or campus data.

## Design

A stable facility key replaces UUIDs:

```text
facility_key = "|".join(sorted({f"{agency_code}:{source_entity_id}" for each link}))
```

Use the set of distinct `(agency_code, source_entity_id)` refs, not one entry per link row. The
snapshot has 95,757 facilities with duplicate link rows for the same ref across releases, with up to
15 copies of one ref; counting rows would make the key change on replay.

`source_entity_id` is stored verbatim (`osm:way/...`, `wikipedia:en:...`, `CHED-HEI:...`, but also
bare values such as DepEd's numeric ID). The key includes `agency_code` because the stored ID is not
guaranteed to be unique across agencies; do not strip a prefix that is already part of the value.

A facility with no link is `unlinked:<slug>` and fails the publication gate. The baseline has zero
published unlinked facilities, so a valid build should never emit that key.

The logical hash is SHA-256 over canonical JSON Lines:

```text
facility row
location row
relationship row
fusion row
```

Rows are sorted by stable key, then by attribute or relationship endpoints. Canonical JSON uses
`sorted_keys=True`, separators `(",", ":")`, and no trailing whitespace.

## Files

New:

- `apps/ingestion/philfacilities_ingest/pipeline/build_manifest.py`
- `apps/ingestion/philfacilities_ingest/commands/build.py`
- `apps/ingestion/tests/test_build_manifest.py`

Changed:

- `apps/ingestion/philfacilities_ingest/cli.py` (register `manifest`, `verify`)
- `docs/testing.md` (hash scope and determinism gate)
- `justfile` (optional `build-verify` recipe)

No migration.

## Steps

1. Implement `facility_key_map(session)` as a batched query over `source.facility_source_links`,
   selecting distinct `(facility_id, agency_code, source_entity_id)` refs. Do not count duplicate
   link rows and do not query per facility.
2. Implement `iter_facility_rows`, `iter_location_rows`, `iter_relationship_rows`,
   `iter_fusion_rows` with deterministic ordering.
3. Implement `canonical_json_line(row)`.
4. Implement `logical_content_hash(session)`.
5. Implement `build_manifest(session, output_path, replay_manifest=None)`:
   - code commit and dirty flag;
   - migration head;
   - algorithm versions;
   - release checksums from the existing release manifest;
   - curated file hashes (empty in this phase);
   - counts;
   - logical hash.
6. Implement `verify_manifest(session, manifest_path)`:
   - recompute the hash;
   - compare every input checksum;
   - check published unlinked facilities = 0;
   - check relationship endpoints are public and not tombstones;
   - return a structured result and exit nonzero on failure.
7. Register the commands in `cli.py` in the existing order.
8. Add tests.

## Tests

| Test | Assertion |
|---|---|
| `test_same_inputs_same_hash` | Two builds of the fixture have equal hashes |
| `test_changed_value_changes_hash` | One changed canonical field changes the hash |
| `test_uuid_and_timestamp_ignored` | New UUIDs/timestamps leave the hash unchanged |
| `test_duplicate_source_links_do_not_change_key` | Repeated link rows for the same ref produce one key component |
| `test_published_unlinked_facility_fails` | Build fails with `BUILD_UNLINKED_FACILITY` |
| `test_manifest_lists_inputs` | Every release and curated file is listed with a hash |
| `test_verify_detects_changed_input` | A changed curated file makes `verify` fail |
| `test_relationship_endpoint_must_be_public` | An edge to a tombstone fails verify |

## Gate

```bash
uv run pytest apps/ingestion/tests/test_build_manifest.py -q
philfacilities-ingest build manifest --output var/reports/data-integrity/phase-1/a.json
philfacilities-ingest build manifest --output var/reports/data-integrity/phase-1/b.json
philfacilities-ingest build verify --manifest var/reports/data-integrity/phase-1/a.json
```

The two `logical_hash` values must be equal. `verify` must exit 0.

## Rollback

Remove the new module, commands, tests, and doc changes. No schema or data change.

## Handoff

Phase 2 gets:

- the stable key function;
- the manifest and verify commands;
- the test fixture;
- the documented hash scope.
