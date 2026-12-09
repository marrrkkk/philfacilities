# Baseline: what exists, what is missing, and the UPLB case

> **Status**: Measured 2026-12-03 against the local `philfacilities` database.
> **Evidence**: [`var/reports/data-integrity/baseline-counts-2026-12-03.txt`](../../var/reports/data-integrity/baseline-counts-2026-12-03.txt)
> holds the core counts (generated, gitignored). The profiling measures below (geometry, names,
> duplicates) were measured in the same snapshot; Phase 0 re-runs the full query set and saves the
> complete record. The numbers below are a snapshot, not canonical documentation.
> **Rule**: do not copy these counts into public docs as if they were stable. Re-run the queries
> before quoting them.

## 1. Snapshot

| Measure | Value |
|---|---:|
| Canonical facilities | 248,436 |
| `facility_unit` records | 1,861 |
| `site` records | 238 |
| Facilities with no geometry | 55,883 |
| `map_geocoded` locations | 161,377 |
| Unclassified facilities | 72,947 |
| Facilities sharing an exactly equal current point | 2,571 in 1,225 groups |
| `PARENT_OF` edges | 19 |
| Parent facilities with children | 2 |
| Children with a parent | 19 |
| Children with a PSGC code | 0 |
| `HIGHER_EDUCATION_INSTITUTION` subtype | 6,563 |
| Broad HEI-like candidates (subtype or name) | 9,922 |
| Facilities linked to CHED HEI directory | 2,642 |
| School names containing `campus` | 897 |
| School names containing `annex`/`extension` | 1,651 |
| `attribute_assertions` | 6,684,746 |
| `facility_attribute_fusions` | 0 |
| Public facilities with no source link | 0 |
| Duplicate normalized-name groups (broad HEI-like) | 1,488 groups / 3,710 facilities |

The duplicate-name count is deliberately broad and name-only. It is a review queue, not a
duplicate estimate. Many groups are different campuses of the same university system, different
LGUs, or generic names such as "College of Education".

## 2. What already works

The repository already has the hard parts of a provenance system. The plan should reuse them, not
replace them.

| Capability | Where it lives | What it guarantees |
|---|---|---|
| Preserved releases and checksums | `apps/ingestion/philfacilities_ingest/pipeline/release.py`, `pipeline/replay.py` | A replay verifies the recorded SHA-256 and reprocesses the existing release instead of creating a duplicate |
| Raw source truth | `source.records`, `source.releases` | The source's own value is never overwritten by a correction |
| Field claims | `core.attribute_assertions` | Every canonical field can point at the source record and source field that supplied it |
| Deterministic finishing | `pipeline/finalize.py::finalize_data` | OSM location fill, PSGC fill, identity passes, slug/name normalization, subtype refinement, fusion rebuild |
| Conservative identity | `domain/aggregation.py::consolidate_facilities`, `domain/matching.py` | Complete evidence clusters merge; ambiguity becomes a `quality.match_candidates` row |
| Parent/child edges | `pipeline/canonical.py::_upsert_parent_relationship` | Idempotent `PARENT_OF` write with parent subject and child object; exact `ParentRef` resolution |
| Campus adapter | `sources/adapters/wikipedia_campus.py` | Curated Wikipedia campus pages, `enrichment_only=True`, `link_only=True`, exact crosswalks, unresolved parents recorded as issues |
| Reviewed corrections | `domain/corrections.py`, `quality.correction_suggestions` | A human-reviewed correction becomes a new assertion plus a change event; the source value stays intact |
| Publication gates | `pipeline/release.py`, `quality.publication_gates` | Only approved datasets and releases can publish |
| Rollback | `pipeline/release_rollback.py` | A release can be quarantined and canonical state restored conservatively |
| Manifest | `pipeline/release.py::write_release_manifest` | Versioned list of published releases, exclusions, gaps, and a checksum |

The gap is not provenance. The gap is that corrections, campus hierarchy, and determinism are not
yet a repeatable system.

## 3. Measured gaps

### 3.1 Campus hierarchy is effectively two universities

There are only 19 `PARENT_OF` edges:

- 10 children under `University of Santo Tomas`
- 9 children under the CHED/Wikipedia record for `University of the Philippines-Los Baños`

Only 2 parent facilities have children. 1,861 `facility_unit` records exist, but only 9 carry a
parent edge. 6,563 facilities have the `HIGHER_EDUCATION_INSTITUTION` subtype. The hierarchy
mechanism works; it is barely used.

A name-prefix probe (a queue signal, not a link rule) found:

- 17 HEI-like parents with at least one `facility_unit` whose normalized name starts with the
  parent's normalized name;
- 204 candidate parent/unit pairs;
- 149 `facility_unit` records with a matching parent name.

This is not a coverage estimate. Many units do not repeat the parent's name, and a shared prefix is
not identity. It does show that the explicit, name-aligned unit clusters are a small first batch,
not the whole universe.

### 3.2 UPLB has two parents and duplicate children

| Record | Slug | Kind | Source ref | Children |
|---|---|---|---|---:|
| University of the Philippines Los Baños | `university-of-the-philippines-los-ba-os` | `facility` | `osm:way/517120243` | 0 |
| University of the Philippines-Los Baños | `university-of-the-philippines-los-ba-os-2` | `facility` | `CHED-HEI:4:04129:UNIVERSITY-OF-THE-PHILIPPINES-LOS-BA-OS:52841bb0` | 9 |
| University of the Philippines-Los Baños | `university-of-the-philippines-los-ba-os-2` | `facility` | `wikipedia:en:719152` | 9 |

The CHED and Wikipedia refs resolve to the same canonical parent. The OSM parent is a second
canonical record with its own location and no children.

The linked children are:

1. College of Agriculture and Food Science
2. College of Arts and Sciences
3. College of Development Communication
4. College of Economics and Management
5. College of Engineering and Agro-Industrial Technology
6. College of Forestry and Natural Resources
7. College of Human Ecology
8. College of Veterinary Medicine
9. School of Environmental Science and Management

The College of Arts and Sciences has three canonical records: one linked Wikipedia child and two
unlinked OSM records.

| Record | Slug | Kind | Source ref | Parent edge |
|---|---|---|---|---|
| University of the Philippines Los Baños College of Arts and Sciences | `...-college-of-arts-and-sciences` | `facility` | `osm:relation/3018368` | none |
| University of the Philippines Los Baños College of Arts and Sciences | `...-college-of-arts-and-sciences-2` | `facility_unit` | `wikipedia:en:17747734` | yes |
| UPLB College of Arts and Sciences | `uplb-college-of-arts-and-sciences` | `facility` | `osm:way/227117664` | none |

Both OSM records are tagged `amenity=college`, carry PSGC `0403411012`, and overlap spatially: the
relation is the larger CAS grounds polygon and the way is a smaller feature inside the same
institution. They are two source representations of one unit, so both merge into the Wikipedia
child. Merging only the relation would leave a second duplicate outside the hierarchy.

The official UPLB unit list has 11 degree-granting units: the 9 above plus the **College of Public
Affairs and Development** and the **Graduate School**. Both already exist as public OSM records but
have no parent edge:

| Record | Source ref | Point | PSGC |
|---|---|---|---|
| UPLB College of Public Affairs and Development | `osm:relation/10758935` | `14.160310, 121.237609` | `0403411004` |
| UPLB Graduate School | `osm:way/37331969` | `14.163693, 121.239325` | `0403411012` |

They are link targets, not create targets. UPLB describes itself as nine colleges and two schools;
the Graduate School and SESAM are the two schools, and CPAf is the ninth college.

All 19 children have `psgc_code IS NULL`. The OSM parent has PSGC `0403411012` and point
`14.160489, 121.243888`; the CHED/Wikipedia parent has point `14.165050, 121.241542` and no PSGC.
After a parent merge, the surviving parent needs a PSGC before children can inherit one.

### 3.3 Merging does not move relationships

`apps/ingestion/philfacilities_ingest/domain/matching.py` defines `_MERGE_MODELS` as assertions,
profiles, licences, accreditations, and quality issues. `FacilityRelationship` is not in the list.
`merge_match_candidate` moves source links, locations, and those models, then tombstones the source.
Nothing moves `PARENT_OF`, `LOCATED_WITHIN`, `SHARED_SITE`, `HOSTED_AT`, `SUCCESSOR_OF`, or
`REPLACED_BY` edges.

Consequence: merging the OSM UPLB parent into the CHED parent would leave any OSM children attached
to a tombstone, or the merge would be refused by a uniqueness collision. Merging a child into
another child can leave the parent pointing at the tombstone. This must be fixed before any
campus consolidation is safe.

### 3.4 Corrections are single-record and manual

`packages/core/philfacilities_core/domain/corrections.py` allowlists exactly five attributes:
`facility_subtype`, `ownership`, `ownership_type`, `operator_type`, `record_status`.
`quality.correction_suggestions` is an intake queue. Accepting and applying a suggestion is a
per-record CLI action with a reviewer and an evidence URL.

This is correct for an anonymous report. It is not a batch correction system:

- there is no versioned file of accepted corrections;
- there is no conflict detection across corrections;
- there is no way to replay a correction after a clean rebuild;
- names, coordinates, PSGC, and relationships are outside the allowlist;
- a correction that changes a name cannot preserve a stable slug alias.

### 3.5 Fusion is unbuilt in the snapshot

`core.facility_attribute_fusions` has 0 rows against 6,684,746 assertions. The fusion code exists
and is exercised by tests, but the local snapshot has not had a full fusion pass. Any correction
design that assumes fusion is already materialised is wrong. The pipeline must build it
deterministically and check it.

`AUTHORITY_WEIGHTS` currently has `official=3.0`, `unknown=1.5`, `community=1.0`,
`synthetic=0.5`, and `source.datasets.authority_level` only allows
`official|community|synthetic|unknown`. A reviewed correction has no authority level and no weight.

### 3.6 Campus seeds are code, not reviewed data

`CAMPUS_SEEDS` in `sources/adapters/wikipedia_campus.py` contains two campuses (UPLB and UST).
Adding a campus is a Python code change. The adapter is a good template, but the registry cannot
scale to thousands of campuses as a code tuple.

### 3.7 Coverage is unmeasured

There is no campus coverage metric. The registry cannot answer:

- how many multi-facility campuses exist;
- how many have children;
- how many are genuinely single-unit;
- how many are blocked on missing official unit lists;
- how many child units are still unlinked.

## 4. Code map

Read these before changing behaviour.

| Path | Why it matters |
|---|---|
| `apps/ingestion/philfacilities_ingest/contracts.py` | `FacilityCandidate`, `FacilityRef`, `ParentRef`, `LocationData`, enrichment flags |
| `apps/ingestion/philfacilities_ingest/pipeline/canonical.py` | candidate application, slug allocation, `_upsert_parent_relationship`, parent resolution |
| `apps/ingestion/philfacilities_ingest/pipeline/aggregation.py` | `consolidate_facilities`, cluster merge rules, 100 m same-campus rule |
| `apps/ingestion/philfacilities_ingest/pipeline/finalize.py` | ordered finishing passes; the template for a deterministic build |
| `apps/ingestion/philfacilities_ingest/pipeline/runner.py` | `run_ingestion`, release lifecycle, publication decisions |
| `apps/ingestion/philfacilities_ingest/pipeline/replay.py` | manifest replay, checksum verification |
| `apps/ingestion/philfacilities_ingest/domain/matching.py` | `merge_match_candidate`, `_MERGE_MODELS`, `_move_children_set`, `undo_match_merge` |
| `apps/ingestion/philfacilities_ingest/domain/fusion.py` | `build_attribute_fusions`, `AUTHORITY_WEIGHTS`, conflict handling |
| `apps/ingestion/philfacilities_ingest/domain/corrections.py` | reviewed correction application |
| `apps/ingestion/philfacilities_ingest/sources/adapters/wikipedia_campus.py` | the only campus adapter; seed list, crosswalks, parent/child candidates |
| `apps/ingestion/philfacilities_ingest/sources/registry_data.py` | source definitions, rights, authority, coverage scope |
| `packages/core/philfacilities_core/db/models/facility.py` | `Facility`, `FacilityLocation`, `FacilityRelationship`, unique key and check constraint |
| `packages/core/philfacilities_core/db/models/evidence.py` | `AttributeAssertion`, `FacilityAttributeFusion`, `QualityIssue`, `CorrectionSuggestion`, `MatchCandidate` |
| `packages/core/philfacilities_core/domain/corrections.py` | `CORRECTABLE_ATTRIBUTES`, the single source of truth for the five-field allowlist |
| `apps/api/migrations/versions/` | migration history; head is `0043_location_current_psgc` at baseline |
| `apps/ingestion/tests/test_facility_relationships.py` | the existing parent/child replay and crosswalk test pattern |

## 5. Baseline queries

The core evidence file was produced with the first query. Phase 0 extends it with the profiling
queries for geometry, name patterns, and duplicate groups, then keeps the full set in the phase-0
record. Re-run the set after every phase.

```sql
-- Counts
select 'facilities', count(*) from core.facilities
union all select 'facility_unit', count(*) from core.facilities where facility_kind='facility_unit'
union all select 'site', count(*) from core.facilities where facility_kind='site'
union all select 'relationships', count(*) from core.facility_relationships
union all select 'parent_edges', count(*) from core.facility_relationships where relationship_type='PARENT_OF'
union all select 'parents_with_children', count(distinct subject_facility_id) from core.facility_relationships where relationship_type='PARENT_OF'
union all select 'children_with_parent', count(distinct object_facility_id) from core.facility_relationships where relationship_type='PARENT_OF'
union all select 'hei_subtype', count(*) from core.facilities where facility_subtype='HIGHER_EDUCATION_INSTITUTION'
union all select 'assertions', count(*) from core.attribute_assertions
union all select 'fusions', count(*) from core.facility_attribute_fusions;

-- Profile counts
select
  (select count(*) from core.facilities f
   where not exists (
     select 1 from core.facility_locations l
     where l.facility_id=f.id and l.is_current and l.geom is not null
   )) as facilities_without_geometry,
  (select count(*) from core.facility_locations
   where is_current and precision='map_geocoded') as map_geocoded_current,
  (select count(*) from core.facilities
   where inclusion_class='DISCOVERY_CANDIDATE') as unclassified,
  (select count(*) from core.facilities
   where facility_type='school'
     and (facility_subtype='HIGHER_EDUCATION_INSTITUTION'
          or display_name ~* '(university|college|institute)')) as broad_hei,
  (select count(*) from core.facilities
   where facility_type='school' and display_name ilike '%campus%') as campus_names,
  (select count(*) from core.facilities
   where facility_type='school'
     and (display_name ilike '%annex%' or display_name ilike '%extension%')) as annex_names;

-- Facilities with an exactly equal current point
with p as (
  select facility_id, latitude, longitude
  from core.facility_locations
  where is_current and latitude is not null and longitude is not null
), g as (
  select latitude, longitude, count(*) n
  from p group by 1,2 having count(*) > 1
)
select count(*) as groups, coalesce(sum(n),0) as facilities from g;

-- CHED HEI directory links
select count(distinct l.facility_id)
from source.facility_source_links l
join source.records r on r.id=l.source_record_id
join source.releases rel on rel.id=r.release_id
join source.datasets d on d.id=rel.dataset_id
where d.slug='ched-heida-hei-directory';

-- Facilities with repeated link rows for the same source ref
select count(distinct facility_id) as facilities_with_duplicate_link_rows,
       max(copies) as max_copies_of_one_ref
from (
  select l.facility_id, a.short_code, l.source_entity_id, count(*) as copies
  from source.facility_source_links l
  join source.records r on r.id=l.source_record_id
  join source.releases rel on rel.id=r.release_id
  join source.datasets d on d.id=rel.dataset_id
  join source.agencies a on a.id=d.agency_id
  group by 1,2,3
) x
where copies > 1;

-- UPLB parent records
select f.display_name, f.slug, f.facility_kind, a.short_code, lk.source_entity_id,
       (select count(*) from core.facility_relationships r
        where r.subject_facility_id=f.id and r.relationship_type='PARENT_OF') children
from core.facilities f
left join source.facility_source_links lk on lk.facility_id=f.id
left join source.records r on r.id=lk.source_record_id
left join source.releases rel on rel.id=r.release_id
left join source.datasets d on d.id=rel.dataset_id
left join source.agencies a on a.id=d.agency_id
where f.display_name in ('University of the Philippines Los Baños',
                         'University of the Philippines-Los Baños')
order by 1,4;

-- UPLB children
select o.display_name, o.slug, o.facility_kind, a.short_code, lk.source_entity_id
from core.facility_relationships r
join core.facilities o on o.id=r.object_facility_id
left join source.facility_source_links lk on lk.facility_id=o.id
left join source.records rec on rec.id=lk.source_record_id
left join source.releases rel on rel.id=rec.release_id
left join source.datasets d on d.id=rel.dataset_id
left join source.agencies a on a.id=d.agency_id
where r.relationship_type='PARENT_OF'
  and r.subject_facility_id in (
    select id from core.facilities
    where display_name = 'University of the Philippines-Los Baños')
order by 1,4;
```

## 6. What this baseline implies

1. **Fix merge first.** Any campus consolidation will merge a parent or a child. Without
   relationship remapping, the merge either fails or orphans children.
2. **Curated inputs must be data, not code.** A Python tuple cannot be reviewed, diffed, or audited
   like a JSON file.
3. **UPLB is a four-part repair, not one link.** Merge the two parents, merge the two extra CAS
   records into the Wikipedia child, link the two previously unlinked units, and link all 11. Each
   part needs its own acceptance check.
4. **Coverage is a classification problem.** The target is not "every campus has children"; it is
   "every candidate is linked, single-unit, or unresolved, and the reason is recorded".
5. **Fusion must be built and checked.** Zero fusion rows means the derived layer cannot currently
   show why a value won. Building it is part of the correction phase, not an afterthought.
6. **Identity keys must use distinct refs.** 95,757 facilities have repeated link rows for the same
   `(agency, source_entity_id)` across releases, with up to 15 copies of one ref. A key built from
   link rows would change on replay; it must be built from the set of distinct refs.
