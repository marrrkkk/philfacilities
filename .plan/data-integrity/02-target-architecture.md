# Target architecture: curated inputs, deterministic build, safe merge

> **Status**: Proposed 2026-12-03.
> **Audience**: implementers of Phases 1-4 and reviewers of the first migration.
> **Companion**: [01-baseline.md](01-baseline.md) for the measured state,
> [04-implementation-plan.md](04-implementation-plan.md) for the phase sequence.

## 1. Design stance

The registry already separates source truth, canonical values, and derived values. This plan keeps
that separation and adds three things:

1. **A reviewed input layer** under `data/curated/` that is versioned, checksummed, and replayable.
2. **A deterministic build order** that reapplies the reviewed inputs after the source-derived
   passes, so a clean rebuild cannot silently undo a correction.
3. **A campus stage** that turns a reviewed campus manifest into `PARENT_OF` edges and, when
   evidence requires it, creates the missing child facilities from the same manifest.

The canonical row remains the product. A curated correction is not a shadow copy of the registry;
it is a reviewed claim with a source record, an assertion, and a change event. The source's own
value stays in `source.records` and is never overwritten.

## 2. Build graph

```text
preserved releases ──► source replay / ingest ───────────────► source claims
                                                                    │
                                                                    ▼
                                                     finalize pass 1: consolidate,
                                                     identity, normalize, fuse
                                                                    │
data/curated/identity/*.jsonl ──► curated identity merges ─────────┤
                                                                    │  (survivor + remapped edges)
                                                                    ▼
data/curated/campuses/*.json ──► campus ingest ────────────────────┤
                                                                    │  (parent must resolve;
                                                                    │   creates missing units,
                                                                    │   emits PARENT_OF edges)
                                                                    ▼
                                                     finalize pass 2: consolidate,
                                                     identity, normalize, fuse
                                                                    │  (new units included)
                                                                    ▼
data/curated/corrections/*.jsonl ──► curated overrides ────────────┤
                                                                    │  (assertion + canonical write)
                                                                    ▼
                                                     scoped fusion rebuild
                                                                    │
data/curated/campuses/*.json ──► campus reconcile ──────────────────┤
                                                                    │  (post-merge edges,
                                                                    │   parent/child PSGC, coverage)
                                                                    ▼
                                                     publication / scan
                                                                    │
                                                     build manifest + hash
```

### 2.1 Why this order

| Stage | Why it is here |
|---|---|
| Finalize pass 1 before curated identity | The automatic passes may already have merged a record; curated refs then resolve through moved source links |
| Curated identity before campus ingest | A campus manifest's parent refs must resolve to one facility; the UPLB OSM/CHED split is merged first |
| Campus ingest before finalize pass 2 | A created child must participate in consolidation, slug/name normalization, and subtype refinement like any other facility; pass 2 is idempotent for existing rows |
| Corrections after finalize pass 2 | A correction targets a stable survivor, not a tombstone or a not-yet-normalized created child |
| Scoped fusion after corrections | The curated claim must be visible to fusion with `confirmed` status |
| Campus reconcile after all merges | Every edge must point at the surviving parent and child; the parent and child PSGC are filled there |
| Manifest last | The hash covers the final canonical content, not an intermediate state |

### 2.2 What is not changed

- `run_ingestion` still owns acquisition, parsing, validation, canonical writes, release
  publication, and issue recording.
- `finalize_data` still owns the deterministic finishing passes. It gains no network calls.
- `replay_manifest` still verifies release checksums and never re-downloads.
- The publication gate still decides whether a dataset or release may publish.
- The API contract does not change. `curated` is an internal source authority, not a new public
  field.

## 3. Curated inputs

All reviewed inputs live under `data/curated/`. The directory is committed. Generated reports live
under `var/reports/` and are gitignored.

```text
data/curated/
  README.md                     review protocol, ownership, file naming
  corrections/
    2026-12-03-classification.jsonl
    2026-12-04-names-locations.jsonl
  identity/
    2026-12-03-uplb.jsonl
  campuses/
    uplb.json
    ust.json
  schema/
    correction.schema.json
    identity.schema.json
    campus.schema.json
```

### 3.1 Common rules

1. **One record per line** for JSONL; one JSON object per file for a campus manifest.
2. **Exact refs are verbatim.** Resolution compares `(agency_code, source_entity_id)` with the
   stored `source.facility_source_links` value. `source_entity_id` is stored as ingested: it often
   includes an agency prefix (`osm:way/517120243`, `wikipedia:en:719152`, `CHED-HEI:...`), but some
   agencies use bare IDs. Never strip, add, or normalize a prefix. A mismatch is
   `CURATED_REF_NOT_FOUND`.
3. **Stable IDs.** `correction_id`, `decision_id`, and `campus_key` are unique forever. A changed
   decision is a new record that names `supersedes`.
4. **Evidence is mandatory.** Each record has at least one `https://` evidence URL, a retrieval
   date, and a short quote or field reference. A bare assertion is invalid.
5. **Reviewer is a role, not a person.** Use `role:data-maintainer`, not a personal name. The
   public change event must not carry personal data.
6. **No secrets, no personal data.** Do not paste full pages, addresses of individuals, or
   restricted content. Store the URL and the minimum quote.
7. **Content hash.** Every file is hashed into the build manifest. A change to any reviewed file
   changes the build hash by design.

### 3.2 Corrections

A correction targets one facility and one attribute. See
[appendices/correction-manifest.md](appendices/correction-manifest.md) for the full schema.

Supported attribute groups:

| Group | Attributes | Write path |
|---|---|---|
| Classification | `facility_subtype`, `ownership`, `ownership_type`, `operator_type`, `record_status` | Assertion + canonical field + change event; fusion sees `confirmed` |
| Name | `display_name` | Named override; slug stays; old slug becomes an alias |
| Location | `latitude`/`longitude`, `precision`, `method`, `psgc_code`, `address_text` | New current `facility_locations` row; old row demoted to history |
| Relationship | none | Relationships are owned by campus manifests, not corrections |

A correction must state `observed_value` (the value being corrected) so the build can detect that
the target changed since review. If the current value is neither the observed nor the proposed
value, the build fails with `CURATED_OBSERVED_MISMATCH`. That is a feature: it prevents a stale
correction from silently overwriting newer evidence.

### 3.3 Identity decisions

An identity decision is a reviewed merge:

```json
{
  "decision_id": "id-2026-12-03-uplb-parent",
  "action": "merge",
  "survivor": {"agency_code": "ched", "source_entity_id": "CHED-HEI:4:04129:UNIVERSITY-OF-THE-PHILIPPINES-LOS-BA-OS:52841bb0"},
  "duplicates": [{"agency_code": "osm", "source_entity_id": "osm:way/517120243"}],
  "reason": "The OSM point and the CHED institution are the same Los Baños campus.",
  "evidence": [{"url": "https://uplb.edu.ph/", "retrieved_at": "2026-12-03", "quote": "University of the Philippines Los Baños"}],
  "reviewer": "role:data-maintainer",
  "reviewed_at": "2026-12-03"
}
```

The pipeline:

1. Resolves every ref through `source.facility_source_links` to a canonical facility.
2. Fails if a ref is missing or ambiguous.
3. Treats already-resolved duplicates (same facility as survivor) as a no-op, which makes replay
   idempotent.
4. Creates or finds an accepted `quality.match_candidates` row with
   `match_method='curated_identity'` and the decision ID in its evidence.
5. Calls the existing `merge_match_candidate` path so the tombstone, audit, and source-link moves
   stay in one place.
6. Remaps relationships as part of the merge (Section 5).

Name-only identity decisions are rejected. A decision that would merge two facilities of
incompatible `facility_type` requires the explicit `allow_facility_type_mismatch: true` override
and a second reviewer.

### 3.4 Campus manifests

One campus per file. A campus manifest owns the parent, the official unit list, and the evidence
that a unit belongs to that campus. See [appendices/campus-rules.md](appendices/campus-rules.md).

```json
{
  "campus_key": "uplb",
  "parent": {
    "display_name": "University of the Philippines Los Baños",
    "refs": [
      {"agency_code": "ched", "source_entity_id": "CHED-HEI:4:04129:UNIVERSITY-OF-THE-PHILIPPINES-LOS-BA-OS:52841bb0"},
      {"agency_code": "osm", "source_entity_id": "osm:way/517120243"}
    ],
    "psgc_code": "0403411012"
  },
  "units": [
    {
      "unit_key": "cafs",
      "display_name": "University of the Philippines Los Baños College of Agriculture and Food Science",
      "refs": [{"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:17747052"}]
    }
  ],
  "official_list": {
    "url": "https://uplb.edu.ph/college/",
    "as_of": "2026-12-03",
    "complete": true,
    "unit_count": 11
  },
  "status": "linked",
  "reviewer": "role:data-maintainer",
  "reviewed_at": "2026-12-03"
}
```

`status` is one of `linked`, `single_unit`, or `unresolved`. A `linked` manifest must list at least
two units or explain why one unit is a campus by itself.

## 4. Curated source and authority

### 4.1 Dataset metadata

Add one agency and three datasets:

| Agency | Dataset slug | Purpose | Authority |
|---|---|---|---|
| `curated` ("PhilFacilities maintainers") | `curated-corrections` | Reviewed field corrections | `curated` |
| `curated` | `curated-identity` | Reviewed merge decisions | `curated` |
| `curated` | `curated-campuses` | Reviewed campus manifests | `curated` |

`source.datasets.authority_level` gains `curated` in a migration. `AUTHORITY_WEIGHTS` gains
`curated: 4.0`, above `official: 3.0`. This is a targeted authority, not a global licence to
overwrite: the override stage writes only the attributes named in the reviewed file, on the named
facility.

### 4.2 Release behaviour

A curated dataset release is deterministic:

- `release_label = CURATED-<sha256(payload)[:12]>`
- `filename = <dataset>-<label>.jsonl`
- if a release with the same label and checksum exists, reuse it; do not create a duplicate
- if the content changes, create a new release and keep the old one for history
- `redistribution_status = approved_public_redistribution` (the canonical value; `not_applicable`
  is a legacy alias that normalizes to it)
- the source spec requests `publication_status = approved`; the release itself still passes the
  publication gate
- rights basis: "Internal review record. Evidence URLs and short quotes only; no source page is
  republished. The correction changes a canonical value, not the source's value."

This gives every correction and campus link a real `source.records` row and a release checksum,
without pretending the maintainers are an external publisher.

### 4.3 Fusion status

A curated correction writes an `AttributeAssertion` with:

- `review_status = 'confirmed'`
- `source_field = 'curated:<attribute>'`
- `transformation_version = 'curated-v1'`

`build_attribute_fusions` treats `confirmed` as a top claim for the targeted
facility/attribute. Even if fusion selects a different value for an unrelated reason, the named
override remains the canonical value and the fusion row records the conflict. The build fails only
if the canonical value after the override is not the proposed value; a recorded fusion conflict is
expected and is not a failure.

## 5. Merge semantics and relationships

`merge_match_candidate` currently moves source links, locations, assertions, profiles, licences,
accreditations, and issues. It does not move `core.facility_relationships`. This plan adds a
relationship remap step before the source is tombstoned.

### 5.1 Remap algorithm

For every relationship where the retired facility is the subject or object:

```text
new_subject = survivor if subject == retired else subject
new_object  = survivor if object  == retired else object

if new_subject == new_object:
    delete the edge                      # the parent/child distinction collapsed
elif an edge (new_subject, new_object, type) already exists:
    merge evidence into the existing edge; delete the retired edge
else:
    repoint the edge; append merged_from evidence
```

The unique key `(subject_facility_id, object_facility_id, relationship_type)` prevents duplicates.
The remap is done in one set-based pass where possible, and the pre-merge rows are recorded in the
merge audit so `undo_match_merge` can restore them.

### 5.2 Multi-parent guard

After remap, a child must not end up with two distinct `PARENT_OF` parents. If the survivor already
has a different parent, the merge fails with `RELATIONSHIP_MULTI_PARENT`. A reviewed identity
decision must resolve which parent is correct; the merge must not pick one by name or recency.

### 5.3 Undo

`undo_match_merge` must:

- delete edges created only by the merge;
- recreate edges that were deduplicated, using the recorded pre-merge row;
- restore the retired facility's subject/object endpoints;
- leave a change event that names the undo.

If the audit cannot restore an edge exactly, the undo fails closed. A merge that cannot be undone
is not an acceptable curated operation.

## 6. Campus model

### 6.1 Parent

A campus parent is a canonical facility that represents the campus or institution. It is normally
`facility_kind='facility'`, `facility_type='school'`. A parent may carry several exact refs (for
example CHED and OSM). If the refs resolve to different facilities, a curated identity decision
must merge them first. The campus stage never merges parents by name.

### 6.2 Child

A child is a degree-granting or equivalent academic unit inside the campus:

- college
- school
- institute with degree programs
- graduate school
- a faculty or department only when it is the official unit named by the institution

A child is an ordinary canonical facility:

- its own slug
- its own source links
- its own publication status
- its own current location, which may be null
- `facility_kind='facility_unit'` for newly created children; existing children keep their kind
  unless a reviewed decision says otherwise

Research centers, hospitals, libraries, and administrative offices may be `LOCATED_WITHIN` or
`HOSTED_AT` later, but they are not `PARENT_OF` children in this program. That keeps the one-level
hierarchy meaningful.

### 6.3 Creation rules

A child may be created only when the manifest supplies:

1. an official unit list URL and `as_of` date;
2. the unit's official display name;
3. the parent campus;
4. the inherited fields, listed explicitly.

The pipeline creates the child through the curated campus source, so it gets a release record, a
source record, an assertion set, a slug, and a publication decision. It does not insert a bare
`core.facilities` row.

Inheritance rules:

| Field | Rule |
|---|---|
| `facility_type` | Inherit from parent only if the manifest says so |
| `ownership`, `ownership_type`, `operator_type` | Inherit only if the manifest says so; the claim is recorded as `inherited_from_parent`, not source-stated |
| `record_status` | `active_in_registry` only if the official list is current; otherwise the reviewed status |
| `psgc_code` | May inherit from the parent campus as an administrative area; a new location row records `method='campus_parent_psgc'` |
| `latitude`/`longitude` | Never inherit. If the manifest has no official point, the child has no point and gets a `CAMPUS_LOCATION_UNSUPPORTED` warning |
| `display_name` | The official unit name. The registry's established parent-prefix convention may be applied for consistency with existing children, with the raw official name recorded in the assertion evidence; never invent a suffix |

### 6.4 Linking

`campus ingest` resolves the parent and every child by exact ref, creates missing children, and
writes `PARENT_OF` edges through the existing `_upsert_parent_relationship` path or an equivalent
idempotent writer. `campus reconcile` re-runs after all merges and:

- resolves every manifest ref again;
- rewrites missing edges;
- removes edges that the manifest explicitly retracts (only with a superseding manifest);
- fills the parent's PSGC from the manifest when the current location lacks it, using the same
  new-current-location path as a curated location correction (`method='campus_manifest_psgc'`);
- fills child PSGC from the parent when the manifest allows it;
- updates `linked`, `single_unit`, `unresolved`, or `not_a_campus` coverage.

### 6.5 What counts as coverage

The target is not "every campus has children" by assertion. The target is:

> Every campus candidate has a classification and a reason, and every multi-facility candidate is
> either linked to its units or explicitly unresolved with the missing evidence named.

Candidate sources:

1. a curated campus manifest;
2. an HEI-like canonical facility with at least one plausible unit;
3. an existing `facility_unit` with an academic name;
4. an OSM campus feature with a name;
5. a facility whose name contains `campus`, `annex`, or `extension`.

The frame is canonical, non-merged, public facilities. A manifest that resolves a parent or unit to
a merged tombstone or an internal record fails `CAMPUS_REF_TOMBSTONE`; it is never counted as linked.

Classification:

| Class | Meaning |
|---|---|
| `linked` | A manifest or official unit list exists and at least one child edge is present |
| `single_unit` | The official list has one unit, or evidence shows no separate unit inside the campus |
| `unresolved` | Multiple units are suspected but no exact crosswalk or complete official list exists |
| `not_a_campus` | The candidate is a false positive (for example a hospital named "College") |

`unresolved` is a backlog state, not a completion state. A confirmed multi-facility campus may sit
there only with a named missing-evidence blocker and an owner. `single_unit` requires an official
list of one unit or evidence that no separate unit exists. That rule prevents a campus from being
mislabelled to make coverage look better.

The coverage report is generated, never hand-written. It includes counts by class, region, facility
type, and reason, plus the list of unresolved candidates with the missing evidence and owner.

## 7. Determinism

### 7.1 Stable facility key

UUIDs are time-ordered and change on a clean rebuild. The logical hash uses a stable key:

```text
facility_key = "|".join(sorted({f"{agency_code}:{source_entity_id}" for every source link}))
```

- Use the **set** of distinct `(agency_code, source_entity_id)` refs, not one entry per link row.
  A facility can have many link rows for the same ref across releases; the snapshot has 95,757
  such facilities, with up to 15 copies of one ref. Counting rows would make the key unstable and
  would change on a replay that adds another release.
- `source_entity_id` is stored verbatim, for example `osm:way/517120243`,
  `wikipedia:en:719152`, or `CHED-HEI:4:04129:...`; it often includes the agency prefix, but not
  always (`deped` uses a bare numeric ID, and `doh`/`nha` share `DOH...` IDs).
- The composite key includes `agency_code` because a stored `source_entity_id` is not guaranteed
  to be unique across agencies. Do not strip a prefix that is already part of the value.
- A facility with one distinct ref has one key.
- A facility with several distinct refs has a composite key; the order is sorted, so it is stable.
- A facility with no link is `unlinked:<slug>`. The build fails the publication gate if a published
  facility has no source link, so this key should not appear in a valid build.

The key is used for relationships, fusions, and the hash stream. It is not exposed through the API.

### 7.2 Hash scope

The logical content hash covers:

- published facilities: key, display name, type, subtype, kind, ownership, ownership type, operator
  type, record status, publication status;
- current locations: latitude/longitude at 6 decimal places, precision, method, PSGC, address text;
- relationships: type, subject key, object key, valid-from/valid-to dates;
- fused values: facility key, attribute, selected value, confidence, status.

It excludes:

- UUIDs;
- `created_at`, `updated_at`, `changed_at`, and any timestamp;
- evidence JSON ordering (canonicalised with sorted keys);
- internal tombstones and non-public rows;
- materialised view refresh times.

### 7.3 Manifest and verify

`build manifest` writes:

```json
{
  "schema_version": 1,
  "code": {"commit": "...", "dirty": false},
  "migrations": {"head": "<current head; 0043 at baseline, 0044 after Phase 2>"},
  "algorithm_versions": {"canonical": "...", "fusion": "...", "campus": "curated-campus-v1"},
  "inputs": {
    "releases": [{"dataset": "...", "release": "...", "sha256": "...", "records": 123}],
    "curated": [{"path": "data/curated/campuses/uplb.json", "sha256": "...", "records": 1}]
  },
  "counts": {"facilities": 0, "relationships": 0, "children": 0},
  "logical_hash": "sha256:..."
}
```

`build verify --manifest <path>` recomputes the hash and checks every input checksum. It exits
nonzero on:

- a changed source release;
- a changed curated file;
- a different logical hash;
- a published facility with no source link;
- a relationship endpoint that is not published or is a tombstone.

### 7.4 Idempotency

A stage is idempotent when running it twice on the same input produces:

- no new canonical facility;
- no new source link;
- no duplicate assertion for the same source record, attribute, and value;
- no duplicate `PARENT_OF` edge;
- no second change event for an already-applied correction;
- the same logical hash.

Every curated stage must pass this test, not only the source adapters.

## 8. Failure handling

New issue codes are written to `quality.issues` with a severity and a remediation message. A build
fails closed on `error` codes.

| Code | Severity | Meaning |
|---|---|---|
| `CURATED_SCHEMA_INVALID` | error | File does not match the schema |
| `CURATED_DUPLICATE_ID` | error | The same correction/decision ID appears twice |
| `CURATED_CONFLICT` | error | Two active records target the same facility and attribute |
| `CURATED_REF_NOT_FOUND` | error | Exact ref does not resolve to a facility |
| `CURATED_REF_AMBIGUOUS` | error | Exact ref resolves to more than one facility |
| `CURATED_OBSERVED_MISMATCH` | error | Current value is neither the reviewed old nor the proposed value |
| `CURATED_EVIDENCE_MISSING` | error | No evidence URL or retrieval date |
| `CURATED_RIGHTS_BLOCKED` | error | Evidence cannot be published or used |
| `CAMPUS_PARENT_AMBIGUOUS` | error | Parent refs resolve to different facilities without an identity decision |
| `CAMPUS_CHILD_AMBIGUOUS` | error | Child refs resolve to different facilities |
| `CAMPUS_UNIT_DUPLICATE` | error | Two units in one manifest resolve to the same facility |
| `CAMPUS_REF_TOMBSTONE` | error | A parent or unit ref resolves to a merged tombstone or an internal record |
| `CAMPUS_MULTI_PARENT` | error | A child would have two distinct `PARENT_OF` parents |
| `CAMPUS_PSGC_CONFLICT` | error | The parent's current PSGC differs from the manifest PSGC |
| `CAMPUS_CHILD_PSGC_DIFFERS` | warning | An existing child PSGC differs from the parent PSGC; the child keeps its value |
| `CAMPUS_LOCATION_UNSUPPORTED` | warning | A created child has no official point |
| `CAMPUS_OFFICIAL_LIST_STALE` | warning | The official list is older than the review window |
| `RELATIONSHIP_MULTI_PARENT` | error | Merge would give a child a second parent |
| `RELATIONSHIP_SELF_LOOP` | error | Merge would create a self-edge |
| `DETERMINISM_HASH_MISMATCH` | error | Rebuild hash differs |
| `BUILD_UNLINKED_FACILITY` | error | A published facility has no source link |

A warning does not fail the build, but it appears in the coverage report and the release notes.

## 9. Schema and migration impact

Only one schema change is required for the first four phases:

```text
0044_curated_authority.py
  alter the source.datasets authority_level check to include 'curated'
```

No new canonical tables are needed:

- curated claims use `source.records`, `core.attribute_assertions`, and
  `history.facility_change_events`;
- campus edges use `core.facility_relationships`;
- identity decisions use `quality.match_candidates` and the existing merge audit;
- coverage and build manifests are generated JSON under `var/reports/`.

If a later phase needs a campus boundary store, it is a separate additive migration and a separate
decision. The first implementation does not require polygons.

## 10. Reviewer checklist for this architecture

- Can every canonical change be traced to a `source.records` row? If not, stop.
- Can the change be replayed from `data/curated/` alone? If not, stop.
- Does the change use a name or a distance as identity? If yes, it is a candidate, not a link.
- Does a merge leave any relationship on a tombstone? If yes, stop.
- Does a child have a fabricated location? If yes, stop.
- Does a second build produce the same hash? If not, stop.
