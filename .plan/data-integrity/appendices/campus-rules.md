# Appendix: campus rules

> **Status**: Proposed 2026-12-03.
> **Used by**: Phase 4 (`campus ingest`, `campus reconcile`, `campus coverage`) and Phase 5.
> **Rule**: a campus link needs an exact ref and evidence. Name similarity may open a review, never
> write a `PARENT_OF` edge.

## 1. What a campus is

A campus is a parent facility with one or more child facilities inside it. The parent represents the
campus or institution. The children are its degree-granting or equivalent academic units:

- college
- school
- institute with degree programs
- graduate school
- faculty or department only when it is the official unit named by the institution

A child is an ordinary published facility. It has its own slug, source links, location (possibly
null), publication status, and history. `PARENT_OF` is a directed edge: parent is subject, child is
object.

Not children in this program:

- individual buildings;
- libraries, hospitals, research centers, administrative offices;
- student organizations;
- system-level offices.

Those may be linked later with `LOCATED_WITHIN` or `HOSTED_AT`, but they are not `PARENT_OF`
children.

## 2. One-level rule

A parent may have many children. A child has at most one `PARENT_OF` parent. A system with several
campuses is several manifests, one per campus, not a multi-level tree. Multi-level hierarchy is out
of scope until the one-level model is stable.

## 3. Manifest shape

```json
{
  "campus_key": "uplb",
  "parent": {
    "display_name": "University of the Philippines Los Baños",
    "refs": [
      {"agency_code": "ched", "source_entity_id": "CHED-HEI:..."},
      {"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:719152"},
      {"agency_code": "osm", "source_entity_id": "osm:way/517120243"}
    ],
    "psgc_code": "0403411012"
  },
  "units": [],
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

### Parent

- `refs` is one or more exact refs. They must resolve to one facility after identity decisions.
  Resolution compares the stored `source_entity_id` verbatim: some values carry an agency prefix
  (`osm:way/...`, `wikipedia:en:...`, `CHED-HEI:...`), some are bare IDs. Never strip, add, or
  normalize a prefix.
- `display_name` is a human label. It does not overwrite the canonical name.
- `psgc_code` is optional; if present, it must be supported by evidence.

### Unit

```json
{
  "unit_key": "cas",
  "display_name": "University of the Philippines Los Baños College of Arts and Sciences",
  "refs": [{"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:17747734"}]
}
```

or, when the unit has no canonical record (illustrative shape only):

```json
{
  "unit_key": "new-unit",
  "display_name": "Official name of the new unit",
  "create": {
    "facility_kind": "facility_unit",
    "facility_type": "school",
    "facility_subtype": "HIGHER_EDUCATION_INSTITUTION",
    "ownership": "government",
    "ownership_type": "PUBLIC_EDUCATIONAL_INSTITUTION",
    "operator_type": "PUBLIC_EDUCATIONAL_INSTITUTION",
    "record_status": "active_in_registry",
    "inherit": ["facility_type", "ownership", "ownership_type", "operator_type"]
  },
  "evidence": [
    {"url": "https://example.edu/colleges", "retrieved_at": "2026-12-03", "quote": "Official unit name"}
  ]
}
```

A unit has `refs` or `create`, never both. A `create` unit must have evidence and an official list
that names it.

### Official list

- `url` is the institution's own list, not a third-party directory.
- `as_of` is the date the list was published or retrieved.
- `complete` is `true` only when the list is the institution's complete list.
- `unit_count` must equal the number of units in the manifest.
- `secondary` is optional and may be community evidence (for example Wikipedia). It never replaces
  the official list.

### Status

| Status | Meaning |
|---|---|
| `linked` | At least two units, or one unit plus a reason the campus is single-unit |
| `single_unit` | The official list has one unit, or evidence shows no separate unit |
| `unresolved` | Multiple units are suspected but the exact refs or official list are missing |

An `unresolved` manifest may contain `missing_evidence` and `suspected_units` but no links.

## 4. Evidence hierarchy

Strongest to weakest:

1. **Exact official unit list** with a URL and an as-of date.
2. **Structural membership**: an OSM relation/site or a campus boundary that contains the unit,
   plus the unit's own name.
3. **Official unit page**: the unit's own page says it belongs to the parent.
4. **Existing canonical parent/child edge** with a source record.
5. **Name prefix + same PSGC/point**: a queue signal only.
6. **Name similarity alone**: never a link.

A `create` unit requires level 1 or 3. An existing unit can be linked with level 1, 2, or 3. Level 5
creates an `unresolved` candidate, not an edge.

## 5. Parent resolution

1. Resolve every ref through `source.facility_source_links`.
2. If all refs resolve to one facility, use it.
3. If refs resolve to more than one facility, fail `CAMPUS_PARENT_AMBIGUOUS` and require a curated
   identity decision.
4. Never choose a parent by name, slug, or recency.
5. If the parent has no PSGC, `campus reconcile` adds it from `parent.psgc_code` as a new current
   location row, preserving the parent's existing point. This uses the same write path as a curated
   location correction and records `method='campus_manifest_psgc'`; no separate manual correction is
   required. If the manifest has no PSGC, children that need one stay unresolved.

## 6. Child resolution and creation

1. Resolve every `refs` entry.
2. If a unit's refs resolve to one facility, link that facility.
3. If they resolve to more than one, fail `CAMPUS_CHILD_AMBIGUOUS`; use an identity decision.
4. If a unit has no refs and a `create` block:
   - create it through the curated campus source;
   - give it a release, source record, assertions, slug, and publication decision;
   - never insert a bare `core.facilities` row;
   - create it once; replay must find it by its curated record key.
5. If a unit has neither refs nor `create`, fail validation.
6. If two units resolve to the same facility, fail `CAMPUS_UNIT_DUPLICATE`.

## 7. Inheritance

| Field | Rule |
|---|---|
| `facility_type` | Inherit only if listed in `inherit` |
| `ownership` | Inherit only if listed; record `inherited_from_parent` |
| `ownership_type` | Same |
| `operator_type` | Same |
| `record_status` | Explicit; do not inherit "active" blindly |
| `psgc_code` | May inherit from the parent campus only when missing; record `method='campus_parent_psgc'`. An existing child PSGC wins. |
| `latitude`/`longitude` | Never inherit |
| `display_name` | Official unit name. The established parent-prefix convention may be applied for consistency, with the raw official name kept in the assertion evidence; never invent a suffix |

Inherited claims are transparent: the assertion's `raw_value` says
`inherited_from_parent:<parent_key>`, and the reviewer can see it in the manifest.

## 8. Location and PSGC

- A created child with no official point has `latitude=null`, `longitude=null`, and a
  `CAMPUS_LOCATION_UNSUPPORTED` warning.
- A child with a point gets a new current location row when PSGC is added:
  - same point;
  - parent PSGC;
  - `method='campus_parent_psgc'`;
  - `review_status='confirmed'`;
  - source record = the campus unit record.
- A child with no point gets an administrative-only location row:
  - `latitude=null`, `longitude=null`;
  - `precision='unknown'`;
  - `method='campus_parent_psgc'`;
  - `review_status='confirmed'`;
  - parent PSGC. The method identifies the row as administrative, not a point.
- An existing child PSGC is never overwritten. If it differs from the parent PSGC, keep it and
  record a `CAMPUS_CHILD_PSGC_DIFFERS` warning in the coverage report.
- The parent's existing PSGC is never overwritten. If it differs from `parent.psgc_code`, fail
  `CAMPUS_PSGC_CONFLICT` and require review.
- The old current row is demoted (`is_current=false`, `valid_to=today`), never deleted.
- Do not copy the parent's coordinates to the child. A campus point is not a building point.

## 9. Duplicate handling

- Merge duplicate parents before linking children (Phase 3).
- Merge duplicate children before linking (Phase 3).
- If a merge changes a parent or child, `campus reconcile` resolves the manifest refs again and
  rewrites the edge to the survivor.
- If a child ends up with two parents, fail `CAMPUS_MULTI_PARENT`.
- If a merge would collapse a parent and child into one record, the edge is removed as a self-loop;
  record the decision.

## 10. Retraction and supersession

- A campus manifest is never deleted after it is applied. A changed manifest is a new file version
  (same `campus_key`, new `reviewed_at` / manifest hash).
- To retract a unit, set `status: unresolved` or add the unit to `retracted_units` with a reason.
  The reconcile step removes only edges that the new manifest explicitly retracts.
- A retracted child stays a published facility; it just loses the parent edge.
- A created child that was created in error is marked `internal` with a reason if it has source
  links. Do not delete source-linked records.

## 11. Coverage classification

Every candidate gets one class:

| Class | Rule |
|---|---|
| `linked` | A manifest or official list exists and at least one child edge is present |
| `single_unit` | The official list has one unit, or evidence shows no separate unit |
| `unresolved` | Multiple units are suspected but the exact refs or official list are missing |
| `not_a_campus` | The candidate is a false positive |

A candidate with no class fails the build.

## 12. Validation checklist

Before a manifest is merged:

- [ ] `campus_key` is unique and stable.
- [ ] Parent refs resolve to one facility.
- [ ] Every unit has refs or a `create` block, not both.
- [ ] Every unit name appears on the official list.
- [ ] `official_list.url` is the institution's own page.
- [ ] `official_list.as_of` is recorded.
- [ ] `unit_count` equals the number of units.
- [ ] Every `create` unit has evidence.
- [ ] No unit is a duplicate of another.
- [ ] No coordinates are invented.
- [ ] Reviewer is a role.
- [ ] `status` matches the evidence.
- [ ] The manifest has a content hash.
- [ ] A second reviewer has checked a sample of at least 3 units.

## 13. UPLB expected result

After Phase 4:

- 1 parent: `University of the Philippines-Los Baños` (CHED/Wikipedia survivor, OSM link moved).
- 11 children:
  1. College of Agriculture and Food Science
  2. College of Arts and Sciences
  3. College of Development Communication
  4. College of Economics and Management
  5. College of Engineering and Agro-Industrial Technology
  6. College of Forestry and Natural Resources
  7. College of Human Ecology
  8. College of Veterinary Medicine
  9. School of Environmental Science and Management
  10. College of Public Affairs and Development (existing OSM record, linked)
  11. Graduate School (existing OSM record, linked)
- 1 College of Arts and Sciences (both OSM links moved to the Wikipedia child).
- Parent PSGC `0403411012` on the current location.
- 11/11 children with PSGC.
- 11/11 children with a point; UPLB creates no child and fabricates no coordinate.

## 14. UST expected result

After the Phase 5 manifest migration:

- 1 parent: University of Santo Tomas, PSGC `1380606076`.
- 14 children linked by exact ref, all 14 with a PSGC and a point.
- 7 official higher-education units remain unresolved and named in `missing_evidence`:
  Graduate School, Graduate School of Law, College of Nursing, Faculty of Pharmacy, College of
  Rehabilitation Sciences, Institute of Religion, and College of Science.
- No duplicate edge.
- The manifest, not the code seed, is the source of the relationships.
