# 0016: Curated inputs and campus hierarchy

- **Status:** Accepted
- **Date:** 2026-12-04

## Context

PhilFacilities preserves every source claim and can replay preserved releases, but a release cannot
settle four things: a reviewed correction to a canonical field, a decision that two records are the
same facility, the parent/child structure of a multi-campus institution, and the order of the
deterministic finishing passes. Running those by hand against a database made the result
unreproducible: a deleted database could not be rebuilt, and a reader could not tell a reviewed value
from an accident.

The registry has roughly 248,000 facilities. A multi-campus university appears as a CHED or Wikipedia
institution, its OSM buildings, and sometimes duplicate records for the same unit. Name similarity is
not identity. Many colleges exist only as an academic unit inside a parent, yet each is a real
facility that belongs on the map and in the directory.

## Decision

### 1. `data/curated/` is the only hand-edited authority

Reviewed corrections (`corrections/`), identity decisions (`identity/`), and campus manifests
(`campuses/`) are versioned files under `data/curated/`. They are the only inputs a maintainer edits
by hand. Every target is an exact `(agency_code, source_entity_id)` ref, compared verbatim including
any prefix the source uses. A ref that resolves to no facility or to more than one facility fails
before any write. An applied file is append-only: a changed decision is a new record with
`supersedes` (corrections) or a new `decision_id` (identity), never an in-place edit. Schema
validation and a dry run precede every apply.

### 2. Source truth is immutable

A correction writes one curated source record, one confirmed attribute assertion, one canonical field
update, and one change event. The original source record and claim are not overwritten. The curated
authority ranks above `official` only for the named attribute on the named facility; it does not
promote the underlying publisher claim.

An identity decision names a survivor and every duplicate by exact ref, records its evidence and
reviewer role, and goes through the same audited merge path as a deterministic match. The merge moves
source links, locations, assertions, profiles, and both endpoints of typed relationships; duplicate
edges are deduplicated with a `merged_from` audit list and a self-loop collapses. The retired facility
stays as an internal tombstone. Undo is the merge audit, not a delete, and it fails closed when a row
has changed since the merge. No name-similarity match can choose a survivor.

### 3. Campus hierarchy is a reviewed manifest

A manifest names the parent and every unit by exact ref, records the official unit list and the
review date, and may create a genuinely missing unit only from an evidence-backed `create` block. It
never links by name, reclassifies an existing child, or invents a coordinate.

`PARENT_OF` stores the parent as subject and the campus unit as object. The child remains its own
published facility with its own slug, location, and source links. Reconcile runs after every merge,
name, and location pass; it enforces one parent per child and one level of hierarchy. A missing parent
PSGC is added from the manifest; a child with no PSGC inherits the parent code; a child with a
different PSGC keeps it and is reported. A parent conflict fails rather than overwriting the point. A
child with no point gets an administrative-only location row with no coordinates and a warning.

`campus coverage` classifies every known candidate as `linked`, `single_unit`, `unresolved`, or
`not_a_campus`, with reason, missing evidence, owner, and the linked share of the top-500 priority
candidates. A name prefix, shared PSGC plus proximity, an OSM campus feature, or an existing edge can
queue a candidate, but only a reviewed manifest writes or retires an edge. The unresolved queue is
published with the release.

### 4. One deterministic finishing path and a content hash

`finalize-data` applies curated corrections and identity decisions first, then geography, identity,
and fusion passes, then the campus reconcile and coverage census. The CLI and
`source run --group approved` use the repository defaults, so replaying the preserved releases plus
`data/curated/` reproduces the finished registry. A dry run reports each pass without writing; an
apply commits per pass so one failure leaves the previous state recoverable.

`build manifest` hashes the published canonical facilities, current locations, relationships, and
fusions, ordered by stable source-ref keys. It excludes UUIDs, row timestamps, the manifest's
`generated_at`, and git state, so a clean rebuild is comparable. The manifest also records source
release checksums, curated file hashes, algorithm versions, and the migration head. `build verify`
fails closed on a logical-hash mismatch, an input checksum mismatch, an unlinked published facility,
or a relationship endpoint that is not public.

### 5. Rights and evidence

The curated dataset is an internal review record approved for public redistribution. Evidence is an
`https://` URL, a retrieval date, and the minimum supporting quote; full pages, restricted content,
and personal data are not copied. A second reviewer is required for ownership or record-status
changes, conflicts with another source, campus parent/child links, and PDF- or image-only evidence.

## Consequences

Positive:

- A deleted or scratch database can be rebuilt from preserved releases plus reviewed inputs.
- Source claims stay intact, while reviewed values and merges remain auditable and reversible.
- Campus units stay visible as facilities instead of disappearing into a parent.
- The coverage census exposes the unresolved backlog rather than claiming completeness.
- A replay regression changes the logical hash and fails verification.

Negative and costs:

- Curation is manual and per campus; each manifest needs an official list and a reviewer.
- An exact ref breaks when a source changes its identifier, requiring a new reviewed decision rather
  than a silent edit.
- The hierarchy is one level deep; deeper nesting needs a future decision.
- Inherited PSGC is a locator fallback and can be coarser than the child's actual site.
- The hash covers canonical published rows and recorded inputs, not every operational or history
  table.
- Coverage is a candidate census, not proof that every campus has been found.

## Unresolved

On 2026-12-04 the census contained 11,178 candidates: 30 `linked`, 0 `single_unit`, 4,351
`unresolved`, and 6,797 `not_a_campus`, with a top-500 linked share of 0.06. The unresolved queue is
the Phase 6 backlog: academic-unit orphans, name-only campus and annex records, OSM campus features,
and name-prefix clusters. UST's official list is incomplete, and seven named higher-education units
remain unresolved. The project does not claim to have linked all Philippine campuses, and a linked
manifest does not hide an incomplete official list.

## References

- [Ingestion](../ingestion.md) §8-9
- [Data model](../data-model.md) §4
- [Data dictionary](../data-dictionary.md)
- [Curated inputs](../../data/curated/README.md)
- [Data policy](../data-policy.md)
- [Phase 5 evidence](../../var/reports/data-integrity/phase-5/README.md)
- [ADR 0002](0002-canonical-facility-identity.md); canonical identity and reviewed source links
- [ADR 0003](0003-temporal-model-and-history.md); append-only releases and change history
- [ADR 0005](0005-coordinate-precision-and-matching.md); preserve precision; never auto-merge
