# Phase 4: campus registry and the UPLB slice

> **Status**: Complete 2026-12-03.
> **Parent plan**: [../04-implementation-plan.md](../04-implementation-plan.md) §7.
> **Depends on**: Phase 3.
> **First real case**: UPLB.

## Goal

Make a reviewed campus manifest the source of `PARENT_OF` edges, finish UPLB (one parent, 11
children, one CAS), and generate a coverage report that classifies every campus candidate.

## Preconditions

- UPLB has one parent and one CAS after Phase 3.
- The surviving parent has a current location and PSGC, or a curated location/PSGC correction is
  ready.
- The 9 existing child refs resolve to the expected facilities.

## Manifest

Create `data/curated/campuses/uplb.json`:

```json
{
  "campus_key": "uplb",
  "parent": {
    "display_name": "University of the Philippines Los Baños",
    "refs": [
      {"agency_code": "ched", "source_entity_id": "CHED-HEI:4:04129:UNIVERSITY-OF-THE-PHILIPPINES-LOS-BA-OS:52841bb0"},
      {"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:719152"},
      {"agency_code": "osm", "source_entity_id": "osm:way/517120243"}
    ],
    "psgc_code": "0403411012"
  },
  "units": [
    {
      "unit_key": "cafs",
      "display_name": "University of the Philippines Los Baños College of Agriculture and Food Science",
      "refs": [{"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:17747052"}]
    },
    {
      "unit_key": "cas",
      "display_name": "University of the Philippines Los Baños College of Arts and Sciences",
      "refs": [{"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:17747734"}]
    },
    {
      "unit_key": "cdc",
      "display_name": "University of the Philippines Los Baños College of Development Communication",
      "refs": [{"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:12576466"}]
    },
    {
      "unit_key": "cem",
      "display_name": "University of the Philippines Los Baños College of Economics and Management",
      "refs": [{"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:17762192"}]
    },
    {
      "unit_key": "ceat",
      "display_name": "University of the Philippines Los Baños College of Engineering and Agro-Industrial Technology",
      "refs": [{"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:18443880"}]
    },
    {
      "unit_key": "cfnr",
      "display_name": "University of the Philippines Los Baños College of Forestry and Natural Resources",
      "refs": [{"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:12320470"}]
    },
    {
      "unit_key": "che",
      "display_name": "University of the Philippines Los Baños College of Human Ecology",
      "refs": [{"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:18444207"}]
    },
    {
      "unit_key": "cvm",
      "display_name": "University of the Philippines Los Baños College of Veterinary Medicine",
      "refs": [{"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:17764015"}]
    },
    {
      "unit_key": "sesam",
      "display_name": "University of the Philippines Los Baños School of Environmental Science and Management",
      "refs": [{"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:18457266"}]
    },
    {
      "unit_key": "cpaf",
      "display_name": "UPLB College of Public Affairs and Development",
      "refs": [{"agency_code": "osm", "source_entity_id": "osm:relation/10758935"}]
    },
    {
      "unit_key": "graduate-school",
      "display_name": "UPLB Graduate School",
      "refs": [{"agency_code": "osm", "source_entity_id": "osm:way/37331969"}]
    }
  ],
  "official_list": {
    "url": "https://uplb.edu.ph/college/",
    "as_of": "2026-12-03",
    "complete": true,
    "unit_count": 11,
    "secondary": "https://en.wikipedia.org/wiki/University_of_the_Philippines_Los_Ba%C3%B1os"
  },
  "status": "linked",
  "reviewer": "role:campus-reviewer",
  "reviewed_at": "2026-12-03"
}
```

The `secondary` Wikipedia URL is community evidence, not official. It is used only to confirm the
unit count; the official UPLB pages and the individual unit pages are the primary evidence.

The last two units are not missing. The snapshot already has public OSM records for CPAf
(`osm:relation/10758935`) and the Graduate School (`osm:way/37331969`), each with a point and a
PSGC, but no parent edge. The manifest links them by exact ref. UPLB therefore exercises zero
`create` units; the `create` path stays for genuinely missing units at other campuses.

## Implementation

### 1. Manifest loader and validator

`domain/campus.py`:

- `load_campus_manifest(path)`;
- `validate_campus_manifest(record)`:
  - unique `campus_key`;
  - `status` in `linked|single_unit|unresolved`;
  - `linked` requires at least two units or a single-unit explanation;
  - every unit has `refs` or a `create` block, not both;
  - `create` has the required fields and evidence;
  - `official_list.url` is `https://`;
  - reviewer is a role;
  - no duplicate `unit_key`;
  - no duplicate exact ref across units.
- Reject a unit whose name is only the parent name plus a guessed suffix when there is no official
  evidence.

### 2. Curated campus adapter

`sources/adapters/curated_campus.py`:

- reads the manifests;
- emits a parent candidate with `link_only=True` and `enrichment_only=True`;
- emits existing child candidates with `link_only=True` (do not rename);
- emits created child candidates with the inherited fields;
- sets `parent=ParentRef(...)` on each child;
- uses a deterministic record key: `campus_key:parent` or `campus_key:unit:<unit_key>`;
- release label `CURATED-CAMPUS-<sha256[:12]>`.

The adapter must not create a second parent when a parent ref resolves. It must fail if the refs
resolve to different facilities.

### 3. Reconcile

`campus reconcile` runs after all merges:

1. Resolve the parent and unit refs again.
2. For a created unit, resolve by its curated source record key; if missing, fail (do not create a
   second time).
3. If the parent's current location has no PSGC and the manifest supplies `parent.psgc_code`, add a
   new current location row with the parent's existing point, the manifest PSGC,
   `method='campus_manifest_psgc'`, `review_status='confirmed'`, and the parent campus source
   record; demote the old current row. If the parent has no current location, create an
   administrative-only row with no coordinates and `precision='unknown'`; never invent a point.
   Never move the parent's existing point. If the current location already has a different PSGC,
   fail `CAMPUS_PSGC_CONFLICT`; do not overwrite it.
4. Ensure the `PARENT_OF` edge exists, with evidence:
   - `campus_key`, `unit_key`;
   - `official_list_url`, `as_of`, `manifest_sha256`;
   - the exact parent/child refs.
5. Enforce one `PARENT_OF` parent per child. If another parent exists and is not in the manifest,
   fail `CAMPUS_MULTI_PARENT`.
6. Fill child PSGC:
   - if the child has a point and no PSGC, create a new current location with the same point,
     parent PSGC, `method='campus_parent_psgc'`, `review_status='confirmed'`, source record =
     campus unit record;
   - if the child has no point, create an administrative-only location with no coordinates, parent
     PSGC, `precision='unknown'`, `method='campus_parent_psgc'`, `review_status='confirmed'` (the
     method identifies it as administrative, not a point);
   - an existing child PSGC always wins; if it differs from the parent PSGC, record a
     `CAMPUS_CHILD_PSGC_DIFFERS` warning in the coverage report, do not change the value;
   - demote the old current row; keep it as history.
7. Do not invent coordinates. A created child with no official point stays null and gets
   `CAMPUS_LOCATION_UNSUPPORTED` as a warning.
8. Do not reclassify existing children's `facility_kind`.

### 4. Coverage

`campus coverage` builds the candidate universe and classifies it. Phase 4 only needs the UPLB and
UST rows plus the obvious candidates; Phase 5 completes the universe.

For each candidate, record:

- candidate key and display name;
- class (`linked`, `single_unit`, `unresolved`, `not_a_campus`);
- reason;
- evidence (manifest, official list, unit count, missing evidence);
- parent and child counts.

Write `var/reports/data-integrity/campus-coverage-<build>.json`.

### 5. Retire the UPLB code seed

After the manifest passes parity, the code seed must stop writing the UPLB hierarchy:

1. Keep the Wikipedia campus adapter's factual enrichment and its exact crosswalks.
2. Remove the UPLB `parent`/child relationship writes from `CAMPUS_SEEDS`; do not delete the
   resolved source links.
3. Add a replay test: re-running the pinned Wikipedia release and the curated campus adapter
   creates no second UPLB parent, no duplicate child, and no duplicate `PARENT_OF` edge.
4. Re-run `campus reconcile`; the edge count is unchanged.

Phase 5 applies the same retirement to UST after its manifest reaches parity. The reviewed
manifest is the only source of parent/child relationships.

## Tests

| Test | Assertion |
|---|---|
| `test_manifest_requires_official_list` | Missing URL fails |
| `test_manifest_rejects_unit_without_ref_or_create` | Fails |
| `test_manifest_rejects_duplicate_ref` | Fails |
| `test_parent_refs_resolve_to_one_facility` | Ambiguous parent fails |
| `test_child_refs_resolve_to_one_facility` | Ambiguous child fails |
| `test_ref_to_tombstone_fails` | A merged tombstone ref fails `CAMPUS_REF_TOMBSTONE` |
| `test_created_child_has_release_and_source_record` | Fixture-created child has a release and source record; no bare insert |
| `test_created_child_is_idempotent` | Second ingest creates no additional fixture child |
| `test_child_psgc_inherits_from_parent` | New location row with `method='campus_parent_psgc'` |
| `test_parent_psgc_conflict_fails` | A differing parent PSGC fails `CAMPUS_PSGC_CONFLICT` |
| `test_existing_child_psgc_wins` | An existing child PSGC is kept; a differing value records a warning |
| `test_child_without_point_has_no_coordinate` | Fixture child has null lat/lon and a warning |
| `test_uplb_has_eleven_children` | 11 units linked, including CPAf and Graduate School |
| `test_uplb_existing_units_linked_not_created` | CPAf and Graduate School resolve by OSM ref; zero created units |
| `test_uplb_has_one_parent` | One non-merged parent |
| `test_uplb_has_one_cas` | One CAS child |
| `test_uplb_children_have_psgc` | 11/11 |
| `test_reconcile_idempotent` | No new edge/location/child |
| `test_uplb_code_seed_retired` | A Wikipedia replay creates no second UPLB parent or edge |
| `test_ust_unchanged` | 10 UST children remain; no regression |

## Gate

```bash
uv run pytest apps/ingestion/tests/test_campus_manifest.py apps/ingestion/tests/test_campus_uplb.py -q
philfacilities-ingest campus ingest --path data/curated/campuses
philfacilities-ingest campus reconcile --path data/curated/campuses --apply
philfacilities-ingest campus coverage --output var/reports/data-integrity/campus-coverage.json
```

Acceptance query: `parents=1, children=11, cas=1, parent_with_psgc=1,
children_with_psgc=11, children_with_point=11`.

## Stop conditions

- A parent or child ref is ambiguous.
- A created child would have no source record or no release.
- A child would get two parents.
- A coordinate would have to be invented.
- UST's 10 children change unexpectedly.

## Rollback

- Remove the UPLB manifest edges with a superseding manifest (`status: unresolved` plus a
  `retracted_units` list), or undo the Phase 3 merges.
- A created child that was created in error is marked `internal` with a reason; do not delete a
  record that has source links.

## Completion evidence

Local database, 2026-12-03:

| Check | Result |
|---|---|
| `campus validate` | 1 manifest, 11 units, SHA-256 `eb74db47…4323108` |
| `campus ingest --apply` | 0 created facilities, 12 curated links, release `CURATED-CAMPUS-bf87830d201a` |
| `campus reconcile --apply` | 10 new locations (parent + 9 children), 2 new edges, `CAMPUS_CHILD_PSGC_DIFFERS` for CPAf |
| Repeat reconcile | 0 new facilities, links, locations, or edges |
| UPLB acceptance query | parents=1, children=11, cas=1, parent_with_psgc=1, children_with_psgc=11, children_with_point=11 |
| Tombstone edges | 0 |
| UST | 10 children unchanged |
| `campus coverage` | 2 candidates, both `linked` (UPLB manifest, UST existing hierarchy) |
| Build manifest | `sha256:c2a4814ca8de47c8ab85dfe5512755d01ad1c0c94fff6cd1a92d610ba3270219`, verify `ok: true` |
| Targeted tests | 23 passed (`test_campus_manifest.py`, `test_campus_uplb.py`) |
| `just check` | 789 passed; ruff, format, mypy, links, boundaries, layout green |

Implementation note: the reviewed manifest is applied by `domain/campus.py` and
`commands/campus.py` rather than a separate source adapter. The adapter contract normalizes
per-row candidates, while a campus plan must resolve every ref and check parent/child conflicts
before any row moves; sharing `ensure_curated_release` keeps the same release and provenance
machinery. Evidence is in `var/reports/data-integrity/phase-4/`.

## Handoff

Phase 5 gets:

- the manifest schema and validator;
- the campus adapter and reconcile command;
- the UPLB and UST coverage rows;
- the candidate classification interface.
