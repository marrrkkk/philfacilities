# Curated inputs

Reviewed, versioned inputs that correct or link the canonical registry without
editing source truth or touching the database by hand. A clean rebuild replays
the preserved releases, then reapplies these files. Generated reports belong in
`var/reports/`, not here.

## Layout

```text
data/curated/
  README.md
  corrections/<date>-<topic>.jsonl
  identity/<date>-<topic>.jsonl
  campuses/<campus-key>.json
  schema/correction.schema.json
  schema/identity.schema.json
  schema/campus.schema.json
```

## Correction files

One JSON object per line. UTF-8, LF endings. The file is append-only **after it
has been applied**: a changed decision is a new record with `supersedes`, never
an in-place edit. The filename date is the review date.

Every record has `schema_version`, `correction_id`, an exact
`{agency_code, source_entity_id}` target, `attribute`, `observed_value`,
`proposed_value`, `reason`, at least one `evidence` item (`https://` URL,
retrieval date, short quote), a `role:` reviewer, and `reviewed_at`.

Supported attributes:

- `facility_subtype`, `ownership`, `ownership_type`, `operator_type`,
  `record_status`;
- `display_name` (the slug never changes; the old slug becomes an alias);
- `location` (coordinates, precision, method, PSGC, address, or a subset).

Target resolution is exact. The stored `source_entity_id` is compared verbatim,
including any prefix it carries (`osm:way/...`, `wikipedia:en:...`,
`CHED-HEI:...`). The pipeline never strips, adds, or normalizes a prefix. A ref
that resolves to no facility is `CURATED_REF_NOT_FOUND`; a ref that resolves to
more than one facility is `CURATED_REF_AMBIGUOUS` and needs an identity decision.

## Commands

```bash
# Structural, exact-ref, vocabulary, and current-value checks; no writes.
uv run philfacilities-ingest curated validate --path data/curated

# Dry run (default). Prints the plan without creating a release.
uv run philfacilities-ingest curated apply --path data/curated --only corrections

# Apply. Creates/reuses one deterministic curated release.
uv run philfacilities-ingest curated apply --path data/curated --only corrections --apply

# Identity decisions: validate, dry run, apply, then replay as a no-op.
uv run philfacilities-ingest curated validate --path data/curated --only identity
uv run philfacilities-ingest curated apply --path data/curated --only identity
uv run philfacilities-ingest curated apply --path data/curated --only identity --apply

# Campus manifests: validate, write the curated release/links, reconcile edges/PSGC.
uv run philfacilities-ingest campus validate --path data/curated/campuses
uv run philfacilities-ingest campus ingest --path data/curated/campuses --apply
uv run philfacilities-ingest campus reconcile --path data/curated/campuses --apply
uv run philfacilities-ingest campus coverage --output var/reports/data-integrity/campus-coverage.json
```

Run the same apply twice for corrections or identity. The second run must report
`noops` and reuse the same release; it must not create a duplicate release,
assertion, candidate, or change event.

## What a correction writes

For each applied record:

1. one `source.records` row in the curated release;
2. one `core.attribute_assertions` row with `review_status='confirmed'` and
   `transformation_version='curated-v1'`;
3. one canonical field update;
4. one `history.facility_change_events` row with
   `changed_by='curated:<correction_id>'`.

The original source value is never overwritten. A location correction creates a
new current `core.facility_locations` row and demotes the old current row
(`is_current=false`, `valid_to=<review date>`); it never deletes history. A name
correction keeps the slug and adds the old slug to
`core.facility_slug_aliases`.

The curated dataset uses authority `curated`, which ranks above `official` in
fusion. The override is scoped: only the named attribute on the named facility
changes.

## Identity files

An identity file merges facilities that are the same real-world place. It is
**not** a name match and never uses fuzzy similarity:

```json
{
  "schema_version": 1,
  "decision_id": "id-2026-12-03-uplb-parent",
  "action": "merge",
  "survivor": {"agency_code": "ched", "source_entity_id": "CHED-HEI:..."},
  "duplicates": [{"agency_code": "osm", "source_entity_id": "osm:way/517120243"}],
  "reason": "The OSM campus point and the CHED institution are the same campus.",
  "evidence": [
    {"url": "https://uplb.edu.ph/", "retrieved_at": "2026-12-03", "quote": "University of the Philippines Los Baños"}
  ],
  "reviewer": "role:data-maintainer",
  "reviewed_at": "2026-12-03"
}
```

Rules:

- `survivor` and every `duplicates` entry are exact
  `(agency_code, source_entity_id)` refs. The survivor may not appear in
  `duplicates`, and a duplicate may appear only once per decision.
- Every ref must resolve to exactly one facility before any write. A missing ref
  fails `CURATED_REF_NOT_FOUND`; more than one facility fails
  `CURATED_REF_AMBIGUOUS`; a merged tombstone fails `CURATED_REF_NOT_FOUND`.
- Each duplicate becomes one accepted `quality.match_candidates` row with
  `match_method='curated_identity'` and is applied through the audited merge
  path. The retired facility stays as an internal tombstone.
- The merge moves source links, locations, assertions, profiles, and both
  endpoints of typed relationships. A duplicate edge is deduplicated with a
  `merged_from` audit list; a self-loop collapses. A child that would end with
  two distinct `PARENT_OF` parents fails `RELATIONSHIP_MULTI_PARENT`.
- Undo is the merge audit, not a delete. It restores endpoints and recreates
  deduplicated or collapsed edges, and fails closed if a row changed.
- Reapplying the file is a no-op because every duplicate ref now resolves to
  the survivor. Keep applied files append-only; a changed decision is a new
  `decision_id`.

The first identity file is `identity/2026-12-03-uplb.jsonl`. It merges the OSM
UPLB parent into the CHED/Wikipedia parent and both OSM College of Arts and
Sciences records into the Wikipedia child. The result is one UPLB parent with
nine children, one CAS child carrying the Wikipedia and both OSM refs, and no
edge on a tombstone. The reviewed UPLB campus manifest then links CPAf and the
Graduate School as the tenth and eleventh children.

## Campus manifests

A campus manifest is one reviewed parent/child hierarchy. It names every node
by exact refs and records the official unit list used for the review:

```json
{
  "schema_version": 1,
  "campus_key": "uplb",
  "parent": {
    "display_name": "University of the Philippines Los Baños",
    "refs": [
      {"agency_code": "ched", "source_entity_id": "CHED-HEI:..."},
      {"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:719152"}
    ],
    "psgc_code": "0403411012"
  },
  "units": [
    {
      "unit_key": "cas",
      "display_name": "University of the Philippines Los Baños College of Arts and Sciences",
      "refs": [{"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:17747734"}]
    },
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
    "unit_count": 2
  },
  "status": "linked",
  "reviewer": "role:campus-reviewer",
  "reviewed_at": "2026-12-03"
}
```

Rules:

- `status` is `linked`, `single_unit`, or `unresolved`. A linked manifest needs
  an official `https://` unit list; `unit_count` must match `units` when the
  list is complete. An incomplete list names missing evidence or suspected
  units even when the status is `linked`. An unresolved manifest names missing
  evidence or suspected units and links none.
- A unit has either `refs` or a `create` block, never both. `create` needs an
  evidence URL, retrieval date, and short quote. A ref or `unit_key` may not
  repeat within a manifest.
- `campus ingest` writes one deterministic `CURATED-CAMPUS-<sha256[:12]>`
  release, one source record per parent/unit, and the curated source links.
  `campus reconcile` writes the `PARENT_OF` edges and PSGC rows. Both are
  idempotent.
- A missing ref fails `CAMPUS_REF_NOT_FOUND`, an ambiguous ref fails
  `CAMPUS_REF_AMBIGUOUS`, and a merged tombstone or internal record fails
  `CAMPUS_REF_TOMBSTONE`.
- A child can have one `PARENT_OF` parent. A parent keeps its point and gains a
  current PSGC row with `method='campus_manifest_psgc'`; a child with no PSGC
  inherits the parent code with `method='campus_parent_psgc'`; an existing
  child PSGC wins and a difference is a `CAMPUS_CHILD_PSGC_DIFFERS` warning. A
  differing parent PSGC fails `CAMPUS_PSGC_CONFLICT`. Never overwrite a point or
  invent a coordinate.
- `campus coverage` classifies candidates as `linked`, `single_unit`,
  `unresolved`, or `not_a_campus` and writes the evidence, missing evidence,
  owner, regional/type breakdowns, top-500 linked share, and warnings to
  `var/reports/data-integrity/campus-coverage.json`.
- `finalize-data --apply` applies `corrections/` and `identity/`, reconciles
  `campuses/`, and rewrites the coverage report by default. A library caller
  must pass `curated_path`, `campus_path`, and `coverage_path` explicitly so a
  fixture database never resolves a production ref by accident.

`campuses/uplb.json` is one parent with eleven official units, one CAS, and a
PSGC on every child. `campuses/ust.json` is one parent with fourteen existing
units and seven official higher-education units still unresolved; its
`official_list.complete` is `false` and `missing_evidence` names the gap. The
directory holds 30 reviewed manifests in total: UST, UPLB, 23 Batch 1 campuses,
and five Batch 2 campuses (CMU, VSU, TAU, LSPU San Pablo, and UB Batangas).
They reconcile to 108 `PARENT_OF` edges across 30 parents. Every child carries a
PSGC and a point; every linked unit resolves by exact ref. The Wikipedia UPLB
and UST code seeds are retired; these manifests are the only source of their
`PARENT_OF` edges.

The applied identity decisions are append-only files:
`identity/2026-12-03-uplb.jsonl` (UPLB parent and CAS), `identity/2026-12-03-uplb-units.jsonl`
(seven UPLB unit duplicates), `identity/2026-12-03-ust.jsonl` (UST parent), and
`identity/2026-12-04-batch2.jsonl` (five parent merges and five duplicate building
footprints). Each merge resolves exact refs; none is a name match.

## Release determinism

The release payload is the canonical JSON (sorted keys, compact separators) of
the sorted active records. Its SHA-256 is the release checksum and the label is
`CURATED-<first 12 hex>`. Reapplying identical content reuses the release. The
build manifest also records the raw file SHA-256 separately.

## Evidence and rights

The curated dataset is approved for public redistribution as an internal review
record. Store only evidence URLs and the minimum supporting quote. Do not copy a
full page, restricted content, or personal data. A generic home page is not
enough for a specific value; link the page that states it.

## Review protocol

- Check the official source, not another aggregator.
- Record the exact quote, not a paraphrase.
- A second reviewer is required for ownership or record-status changes, a
  conflict with another source, a campus parent or child, or PDF/image-only
  evidence.
- A reviewer never approves their own correction as the second reviewer.
- Never edit the database directly, even to "test" a value.

## Pilot

`corrections/2026-12-03-pilot.jsonl` changes the OSM Cebu Technological
University point from `ownership=unknown` to `government`, citing CHED's
official HEI directory classification as a chartered state university. It is
deliberately a single low-risk attribute correction, not a campus or identity
change.

`corrections/2026-12-11-popular-facilities.jsonl` (45 records,
`corr-2026-0002`–`corr-2026-0046`) fills unknown classification and location
fields for 11 popular OSM facilities researched in the browser on 2026-12-11
against Wikipedia and official pages: University of the Philippines Diliman,
Ateneo de Manila University, De La Salle University Manila, Far Eastern
University, Silliman University, the three central National Museums
(Fine Arts, Anthropology, Natural History: `OTHER_MUSEUM` → `NATIONAL_MUSEUM`),
the National Library of the Philippines, Philippine General Hospital, and
Philippine Heart Center. Location records fill only the municipality PSGC
(and, for Far Eastern University, the stated Sampaloc address and postal code
1015); existing coordinates are preserved. Two deliberate limits: the Ateneo
OSM point sits in Makati while its Wikipedia main campus is in Quezon City,
so no Ateneo location was changed; and Philippine Heart Center records only
the broad `GOVERNMENT_UNSPECIFIED` class because its official site returned a
Cloudflare challenge that was not bypassed, so GOCC status is unverified.
Ownership records in this batch carry a single `role:data-maintainer`
reviewer (the pilot precedent); a maintainer second review is advised before
treating the batch as fully reviewed.

`corrections/2026-12-11-popular-facilities-batch2.jsonl` (62 records,
`corr-2026-0047`–`corr-2026-0108`) continues the same browser-researched
enrichment for 16 more popular OSM facilities: Polytechnic University of the
Philippines, Adamson University, Central Philippine University, University of
Cebu, Xavier University – Ateneo de Cagayan, Mapúa University Makati (also
`OTHER_SCHOOL` → `HIGHER_EDUCATION_INSTITUTION`), Mindanao State University,
Laguna State Polytechnic University (Santa Cruz), both University of San
Carlos campuses in Cebu City, Jose R. Reyes Memorial Medical Center, National
Kidney and Transplant Institute, Lung Center of the Philippines, Ayala Museum
(also `OTHER_MUSEUM` → `PRIVATE_MUSEUM`), Ninoy Aquino International Airport,
and Mactan–Cebu International Airport. Airport ownership records state only
the government authority owner (`GOVERNMENT_UNSPECIFIED`) with the private
operator recorded separately (`PRIVATE_CORPORATE`); NAIA gets no PSGC because
it spans Pasay and Parañaque. Diliman Doctors Hospital was researched but
skipped: it has no Wikipedia article to cite.

Bulk passes run against the local database on 2026-12-11 after the curated
batches (reports in `var/reports/2026-12-11-*.json`): `fill-location-psgc`
resolved 152,557 missing PSGC codes from source evidence (locations with
coordinates but no PSGC fell from 137,759 to 16,490), and
`refine-health-ownership` applied the NHFR sub-classification to 26,940
health facilities. `fuse-attributes --apply` materialised the derived fusion
layer (single-source/agreed/conflict rows retained) but filled only 16
canonical fields: the remaining unknown ownership values are genuinely
conflicted or unstated in sources and stay unknown by design.
Not run: `fill-locations-from-osm` and the subtype normalisers crash with
`MemoryError` when applying (they load the full facility graph as ORM
objects; dry runs report 867 location fills, 123 school-subtype clears, and
34 health-subtype clears respectively), and `fill-location-psgc-from-map`
needs an OSM boundary import with no preserved PBF in `var/raw/`.

Deterministic bulk curated matches (`2026-12-11-bulk-ched-*.jsonl`,
`2026-12-11-bulk-nhfr-*.jsonl`, `2026-12-11-bulk-mapaaralan-*.jsonl`;
132,147 records in 2,000-record chunks, `corr-2026-0109` onward) fill
still-unknown canonical fields from preserved source directories by exact
normalized name plus municipality PSGC, unique candidate only: CHED HEIDA
types for 852 HEIs, DOH NHFR ownership/subtype/zip for matched health
facilities (adapter mappings reused verbatim), and DepEd MaPaaralan 2019
rows for 35,888 schools (every MaPaaralan operator is a DepEd division, so
matched schools fill government / `NATIONAL_GOVERNMENT`). Conflicting
proposals for the same attribute are dropped, ambiguous matches (931
MaPaaralan, 234 NHFR, 6 CHED) are skipped, and subtype fills only replace
generic `OTHER_*` values because a curated record cannot express a null
observed subtype. Each chunk was applied as its own deterministic curated
release; reapplying any chunk is a noop. The `auto-merge-duplicates` dry
run was interrupted by repeated server/Docker restarts during the bulk
apply and was not completed, so duplicate OSM rows were not consolidated
in this batch.
