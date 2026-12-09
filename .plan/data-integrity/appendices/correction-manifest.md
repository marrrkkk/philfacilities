# Appendix: correction manifest

> **Status**: Proposed 2026-12-03.
> **Used by**: Phase 2 (`curated validate`, `curated apply --only corrections`).
> **Rule**: a correction is evidence-backed, versioned, and replayable. It never rewrites source
> truth.

## 1. Files and naming

```text
data/curated/corrections/<date>-<topic>.jsonl
```

- One JSON object per line.
- UTF-8, LF line endings.
- A file is append-only after it has been applied. A changed decision is a new record with
  `supersedes`, not an edit.
- The filename date is the review date, not the source date.
- Keep related corrections together; do not create one file per row.

## 2. Common envelope

Every record has:

| Field | Required | Meaning |
|---|---|---|
| `schema_version` | yes | `1` |
| `correction_id` | yes | Unique forever, e.g. `corr-2026-0001` |
| `target` | yes | Exact `{agency_code, source_entity_id}` ref |
| `attribute` | yes | One of the supported attributes |
| `observed_value` | yes | The value the reviewer saw |
| `proposed_value` | yes | The reviewed value |
| `reason` | yes | Why the change is correct |
| `evidence` | yes | At least one URL + retrieval date + quote |
| `reviewer` | yes | `role:...`, not a person |
| `reviewed_at` | yes | ISO date |
| `supersedes` | no | `correction_id` of the record this replaces |
| `notes` | no | Free text, no personal data |

Target resolution uses `source.facility_source_links`. The comparison is verbatim: the stored
`source_entity_id` is matched exactly as ingested. It often includes an agency prefix
(`osm:way/517120243`, `wikipedia:en:719152`, `CHED-HEI:...`), but some agencies use bare IDs; the
pipeline never strips, adds, or normalizes one. A target that resolves to more than one facility is
`CURATED_REF_AMBIGUOUS`; a target that resolves to none is `CURATED_REF_NOT_FOUND`.

## 3. Evidence

```json
"evidence": [
  {
    "url": "https://example.gov.ph/official-page",
    "retrieved_at": "2026-12-03",
    "quote": "Short factual excerpt that supports the value"
  }
]
```

Rules:

- `url` must be `https://`.
- `retrieved_at` is the date the reviewer accessed it.
- `quote` is the minimum text that supports the claim, not the whole page.
- Do not store personal data, restricted content, or a full copied page.
- A generic home page is not enough for a specific value; link the page that states it.
- If the evidence is a PDF, store the page number in `notes`.

## 4. Attribute corrections

Supported attributes:

```text
facility_subtype
ownership
ownership_type
operator_type
record_status
```

The examples in this appendix are illustrative: they show the shape and the checks, not a
pre-approved correction batch. A real record must use the target's actual current value and a page
that states the proposed value.

Example:

```json
{
  "schema_version": 1,
  "correction_id": "corr-2026-0001",
  "target": {
    "agency_code": "<agency>",
    "source_entity_id": "<stored source_entity_id, including any prefix it carries>"
  },
  "attribute": "ownership",
  "observed_value": "private",
  "proposed_value": "government",
  "reason": "The official record identifies the institution as a public state university.",
  "evidence": [
    {
      "url": "https://example.gov.ph/official-page",
      "retrieved_at": "2026-12-03",
      "quote": "Short factual excerpt that supports the proposed value"
    }
  ],
  "reviewer": "role:data-maintainer",
  "reviewed_at": "2026-12-03"
}
```

Behaviour:

- If the current canonical value equals `proposed_value`, the record is a no-op.
- If it equals `observed_value`, apply.
- Otherwise fail `CURATED_OBSERVED_MISMATCH`.
- The write is one assertion (`review_status='confirmed'`) plus one canonical update plus one
  change event.

## 5. Name corrections

```json
{
  "schema_version": 1,
  "correction_id": "corr-2026-0002",
  "target": {"agency_code": "osm", "source_entity_id": "osm:way/517120243"},
  "attribute": "display_name",
  "observed_value": "University of the Philippines-Los Baños",
  "proposed_value": "University of the Philippines Los Baños",
  "reason": "Use the official spacing and diacritics; the slug stays unchanged.",
  "evidence": [
    {"url": "https://uplb.edu.ph/", "retrieved_at": "2026-12-03", "quote": "University of the Philippines Los Baños"}
  ],
  "reviewer": "role:data-maintainer",
  "reviewed_at": "2026-12-03"
}
```

Rules:

- This UPLB name example is illustrative; it is not required for the campus slice. If it is applied,
  use the exact-ref acceptance query rather than a display-name lookup.
- The slug does not change.
- The old slug is added to `core.facility_slug_aliases` if absent.
- A name correction is not an identity merge. If two records are the same facility, use an identity
  decision.
- A name correction must not add a parent prefix that the official name does not have.

## 6. Location and PSGC corrections

```json
{
  "schema_version": 1,
  "correction_id": "corr-2026-0003",
  "target": {"agency_code": "ched", "source_entity_id": "CHED-HEI:..."},
  "attribute": "location",
  "observed_value": {"psgc_code": null},
  "proposed_value": {
    "psgc_code": "0403411012",
    "latitude": 14.165050,
    "longitude": 121.241542,
    "precision": "map_geocoded",
    "method": "curated_psgc"
  },
  "reason": "The campus is in Los Baños, Laguna; the PSGC is confirmed by the official address.",
  "evidence": [
    {"url": "https://uplb.edu.ph/", "retrieved_at": "2026-12-03", "quote": "Los Baños, Laguna"}
  ],
  "reviewer": "role:data-maintainer",
  "reviewed_at": "2026-12-03"
}
```

Rules:

- A new current `FacilityLocation` is created; the old row is demoted, not deleted.
- The new row uses the curated source record and `review_status='confirmed'`.
- Coordinates require `precision` and `method`.
- Do not supply coordinates from a generic map or a geocoder unless the evidence says so.
- A PSGC-only correction may keep the existing coordinates.
- If the target has no location, a PSGC-only correction creates an administrative-only location
  with no coordinates, `precision='unknown'`, and `method='curated_psgc'`; the method identifies it
  as administrative, not a point.
- The change event records the old and new location IDs.

## 7. Conflicts and supersession

- Two active records for the same target and attribute → `CURATED_CONFLICT`, before any write.
- A record with `supersedes` must name an existing `correction_id`.
- The superseded record becomes inactive; the new record is active.
- A cycle in `supersedes` fails.
- A record cannot supersede itself.
- An applied record is never deleted from the file or the database. Its assertion and change event
  remain history.

## 8. Validation rules

`curated validate` checks:

1. JSON parses and matches the schema.
2. `schema_version` is supported.
3. IDs are unique and non-empty.
4. `target` has both fields.
5. `attribute` is in the supported set.
6. `observed_value` and `proposed_value` are present and differ (except a no-op).
7. `evidence` is non-empty, URLs are `https://`, dates are ISO.
8. `reviewer` starts with `role:`.
9. Vocabulary values are valid for the attribute.
10. No duplicate active target/attribute.
11. Supersession chains are acyclic.
12. The target resolves to exactly one facility.
13. The current value is consistent with `observed_value` or `proposed_value`.

The command exits nonzero on any error and prints the offending line number and `correction_id`.

## 9. Application order

Deterministic:

1. sort by `reviewed_at`, then `correction_id`;
2. resolve supersession to the active set;
3. validate the whole active set before writing;
4. apply attribute corrections, then name, then location;
5. commit per record;
6. rebuild fusion for the touched facilities.

A failure rolls back the record, not the whole batch, unless the failure is a validation error, in
which case nothing is written.

## 10. Replay

On a clean rebuild:

1. the curated release is recreated from the canonical JSON of the active records;
2. the release checksum matches the manifest;
3. the corrections apply to the rebuilt facilities by exact ref;
4. the resulting canonical values and change events match the reference build;
5. the logical hash matches.

If a target ref no longer exists because a source release changed, the build fails
`CURATED_REF_NOT_FOUND`. Do not guess a replacement. Add a new correction for the new ref and
supersede the old one.

## 11. Review protocol

- The reviewer checks the official source, not another aggregator.
- The reviewer records the exact quote, not a paraphrase.
- A second reviewer is required when:
  - the correction changes ownership or record status;
  - the correction conflicts with another source;
  - the target is a campus parent or child;
  - the evidence is a PDF or an image-only page.
- The reviewer does not approve their own correction as the second reviewer.
- The reviewer does not edit the database directly, even to "test" the value.

## 12. Failure codes

| Code | Meaning |
|---|---|
| `CURATED_SCHEMA_INVALID` | Shape or type error |
| `CURATED_DUPLICATE_ID` | Duplicate `correction_id` |
| `CURATED_CONFLICT` | Two active records for one target/attribute |
| `CURATED_REF_NOT_FOUND` | Target ref does not resolve |
| `CURATED_REF_AMBIGUOUS` | Target ref resolves to more than one facility |
| `CURATED_OBSERVED_MISMATCH` | Current value is neither reviewed old nor proposed |
| `CURATED_EVIDENCE_MISSING` | No URL/date/quote |
| `CURATED_RIGHTS_BLOCKED` | Evidence cannot be used or published |
| `CURATED_SUPERSESSION_CYCLE` | Supersession chain loops |
| `CURATED_VOCABULARY_INVALID` | Value outside the canonical vocabulary |

## 13. Minimal pilot

The first Phase 2 pilot should contain one low-risk attribute correction on a facility with an
official page, for example a `record_status` or `ownership` correction. Do not start with a campus
parent or a name change. The pilot proves the mechanism before it touches identity.
