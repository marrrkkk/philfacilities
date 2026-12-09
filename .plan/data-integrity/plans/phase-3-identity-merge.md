# Phase 3: identity decisions and relationship-safe merge

> **Status**: Complete 2026-12-03. Evidence: `var/reports/data-integrity/phase-3/`.
> **Parent plan**: [../04-implementation-plan.md](../04-implementation-plan.md) §6.
> **Depends on**: Phase 2.

## Goal

Merge duplicate parents and children with a reviewed decision, without losing or orphaning
`PARENT_OF` edges. Fix UPLB's two parent records and the three College of Arts and Sciences records
as the first real case.

## Preconditions

- Phase 2 exact-ref resolution works.
- The merge audit and undo path are understood (`domain/matching.py`).
- The UPLB before-state is saved.

## Part A: relationship-safe merge

`merge_match_candidate` currently moves source links, locations, assertions, profiles, licences,
accreditations, and issues, but not `core.facility_relationships`.

Implement this before tombstoning the source:

```text
for each edge where subject=source or object=source:
    new_subject = survivor if subject=source else subject
    new_object  = survivor if object=source  else object

    if new_subject == new_object:
        delete edge; record it as collapsed
    elif an edge (new_subject, new_object, type) exists:
        merge evidence into the existing edge; delete edge; record it as deduplicated
    else:
        repoint edge; append merged_from evidence; record it as moved
```

Additional rules:

- A child must not end with two distinct `PARENT_OF` parents. Fail `RELATIONSHIP_MULTI_PARENT`.
- Do not merge relationships of different types into one.
- Preserve `valid_from`, `valid_to`, `source_record_id`, and evidence. On a dedupe, keep the
  earliest `valid_from` and the surviving record's evidence plus a `merged_from` list.
- Record every pre-merge edge in the merge audit.
- Extend `undo_match_merge` to delete moved edges, recreate deduplicated/collapsed edges on the
  retired facility, and restore endpoints.
- If the audit cannot restore an edge exactly, the undo fails closed.

Tests:

| Test | Assertion |
|---|---|
| `test_merge_moves_parent_of_edge` | Child follows the survivor |
| `test_merge_deduplicates_edge` | One edge remains; evidence has `merged_from` |
| `test_merge_collapses_self_loop` | No self-edge |
| `test_merge_refuses_second_parent` | `RELATIONSHIP_MULTI_PARENT` |
| `test_undo_restores_relationships` | Original endpoints and edges restored |
| `test_apply_merges_every_duplicate_and_is_idempotent` | Re-running the decision is a no-op |

## Part B: curated identity decisions

New:

- `data/curated/identity/2026-12-03-uplb.jsonl`
- `data/curated/schema/identity.schema.json`
- `apps/ingestion/philfacilities_ingest/domain/curated_identity.py`
- `apps/ingestion/tests/test_curated_identity.py`

Algorithm:

1. Load and validate records: unique `decision_id`, `action='merge'`, survivor ref, at least one
   duplicate ref, reason, evidence, reviewer, reviewed date.
2. Resolve each ref through `source.facility_source_links`.
3. Fail `CURATED_REF_NOT_FOUND` or `CURATED_REF_AMBIGUOUS`.
4. If every ref resolves to the survivor, no-op.
5. For each distinct duplicate, find or create an accepted `quality.match_candidates` row:
   - `source_facility_id = duplicate`
   - `candidate_facility_id = survivor`
   - `match_method = 'curated_identity'`
   - `match_status = 'accepted'`
   - evidence contains `decision_id`
6. Call `merge_match_candidate` with `reviewer='role:data-maintainer'`.
7. Commit per decision so a failure names the exact decision.

No name comparison. No fuzzy match. No automatic survivor choice.

## Part C: UPLB decisions

### Decision 1: parent merge

```json
{
  "decision_id": "id-2026-12-03-uplb-parent",
  "action": "merge",
  "survivor": {
    "agency_code": "ched",
    "source_entity_id": "CHED-HEI:4:04129:UNIVERSITY-OF-THE-PHILIPPINES-LOS-BA-OS:52841bb0"
  },
  "duplicates": [
    {"agency_code": "osm", "source_entity_id": "osm:way/517120243"}
  ],
  "reason": "The OSM campus point and the CHED institution are the same Los Baños campus.",
  "evidence": [
    {"url": "https://uplb.edu.ph/", "retrieved_at": "2026-12-03", "quote": "University of the Philippines Los Baños"}
  ],
  "reviewer": "role:data-maintainer",
  "reviewed_at": "2026-12-03"
}
```

The survivor is the CHED/Wikipedia record because it has the official CHED institution record, the
Wikipedia parent link, and the 9 children. The OSM parent contributes its source link and its
PSGC `0403411012` through the campus manifest; because the survivor already has a current point,
the OSM location is moved as demoted history, not promoted. `campus reconcile` adds the PSGC to
the survivor's current location with `method='campus_manifest_psgc'`.

### Decision 2: CAS merge

```json
{
  "decision_id": "id-2026-12-03-uplb-cas",
  "action": "merge",
  "survivor": {
    "agency_code": "wikipedia",
    "source_entity_id": "wikipedia:en:17747734"
  },
  "duplicates": [
    {"agency_code": "osm", "source_entity_id": "osm:relation/3018368"},
    {"agency_code": "osm", "source_entity_id": "osm:way/227117664"}
  ],
  "reason": "Both OSM features describe the same College of Arts and Sciences as the Wikipedia article: one relation for the grounds and one way inside it.",
  "evidence": [
    {"url": "https://uplb.edu.ph/", "retrieved_at": "2026-12-03", "quote": "College of Arts and Sciences"}
  ],
  "reviewer": "role:data-maintainer",
  "reviewed_at": "2026-12-03"
}
```

The survivor is the Wikipedia child because it already carries the `PARENT_OF` edge. Both OSM
records contribute their source links; their points and PSGC-bearing locations are moved as demoted
history because the survivor already has a current point. `campus reconcile` fills the child PSGC
from the parent, not from the demoted OSM locations. A merge that moves only one OSM ref leaves the
other duplicate outside the hierarchy and fails acceptance.

### After the merges

- UPLB parent count: 1.
- UPLB child edges: 9 (the 9 existing children).
- CAS count: 1, carrying the Wikipedia ref and both OSM refs.
- No edge on a tombstone.
- The surviving parent needs a PSGC. `campus reconcile` fills it from the manifest's
  `parent.psgc_code` on a new current location, preserving the survivor's existing point. If the
  manifest has no PSGC, the parent stays unresolved; do not hand-edit the database.

## Gate

```bash
uv run pytest apps/ingestion/tests/test_curated_identity.py apps/ingestion/tests/test_relationship_merge.py -q
philfacilities-ingest curated apply --path data/curated --only identity --apply
# second run: no-op
```

SQL:

```sql
-- 1 parent, 9 children, 1 CAS, 0 tombstone edges
-- (9 children is correct here; Phase 4 links the existing CPAf and Graduate School records)
-- one UPLB parent, one CAS child carrying all three refs
select count(*) from core.facilities
where display_name in ('University of the Philippines Los Baños',
                       'University of the Philippines-Los Baños')
  and record_status <> 'merged';

select count(*) from core.facility_relationships r
join core.facilities s on s.id=r.subject_facility_id
join core.facilities o on o.id=r.object_facility_id
where s.record_status='merged' or o.record_status='merged';
```

## Stop conditions

- A duplicate ref resolves to more than one facility.
- The merge would give a child two parents.
- The undo test fails.
- The survivor's source links do not include the expected refs after the merge.

## Rollback

Use the audited undo path. Do not delete the tombstone or rewrite the source links. If undo fails,
stop and report; the database is in an inconsistent state until resolved.

## Handoff

Phase 4 gets:

- one UPLB parent;
- one CAS child;
- a merge path that preserves relationships;
- an exact-ref resolver reusable by campus manifests.

## Result (2026-12-03)

Delivered:

- `_MERGE_MODELS` still excludes relationships, but `merge_match_candidate` now plans and applies
  relationship remapping before any canonical row moves, records the pre-merge and final snapshots
  in `resolution.relationship_merge`, and `undo_match_merge` restores them. A child with two
  distinct `PARENT_OF` parents fails `RELATIONSHIP_MULTI_PARENT`.
- `data/curated/schema/identity.schema.json`, `data/curated/identity/2026-12-03-uplb.jsonl`,
  `domain/curated_identity.py`, `commands/curated.py` (`--only identity`), and
  `apps/ingestion/tests/test_curated_identity.py`.
- `apps/ingestion/tests/test_relationship_merge.py` covers move, dedupe, self-loop collapse,
  multi-parent refusal, and undo. Replaying an applied identity decision is a no-op and is covered
  by `test_apply_merges_every_duplicate_and_is_idempotent`.

Local apply:

| Step | Result |
|---|---|
| `curated validate --only identity` (before) | 2 decisions, 2 would apply |
| `curated apply --only identity --apply` | `applied: 2`; release `CURATED-07eae9abd07c` |
| same apply again | `applied: 0`, `noops: 2`, no new release |
| UPLB parents | 1 (`680d2633-2152-4a96-887b-e84497eeb120`) |
| UPLB children | 9, still under the CHED/Wikipedia parent |
| College of Arts and Sciences | 1 (`7eedd05d-...`), refs `wikipedia:en:17747734`, `osm:relation/3018368`, `osm:way/227117664` |
| edges on merged tombstones | 0 |
| UST children | 10, unchanged |
| build manifest | `sha256:b5759d0dee6fe5f0a8574b8c2012ee7a09008f8b7b4c87c0b9889b013ab94fa0` |
| build verify | `ok: true`, `errors: []` |

Counts after the merge: 248,433 published facilities, 247,566 current locations, 19 relationships,
19 `PARENT_OF` edges, 2 parents, 19 children, 11 fusions, 2 curated inputs.

Test gate: `test_curated_identity.py`, `test_relationship_merge.py`, `test_matching_merge.py` pass
(22 tests). Evidence: `identity-apply.txt`, `identity-replay.txt`, `after.txt`, `pytest.txt`,
`build-manifest.txt`, `build-verify.txt`.

Handoff to Phase 4: one UPLB parent, one CAS child carrying all three refs, relationship-safe merge
and undo, and the exact-ref resolver reused by campus manifests. UPLB still needs CPAf and Graduate
School links, the 11 official units, and parent/child PSGC inheritance.
