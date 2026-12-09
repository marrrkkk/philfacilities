# Phase 5: campus discovery at scale

> **Status**: Discovery implementation complete 2026-12-04. The candidate census, 30 reviewed
> manifests, pipeline integration, and tests pass. The 30-linked-campus sample is met; the 4,351
> unresolved candidates remain the named Phase 6 backlog, not a hidden completion.
> **Parent plan**: [../04-implementation-plan.md](../04-implementation-plan.md) §8.
> **Depends on**: Phase 4.

## Goal

Find every multi-facility campus candidate, classify it, and link the high-priority campuses through
reviewed manifests. The target is not a slogan; it is a complete candidate census with a reason for
every row.

## Preconditions

- The UPLB manifest works end to end.
- The campus coverage report schema is stable.
- The official-list review workflow is agreed.

## Candidate generation

`domain/campus_discovery.py` produces one row per candidate with a deterministic key. The frame is
canonical, non-merged, public facilities; merged tombstones and internal records are excluded.

### Sources

| Source | How it produces a candidate | Strength |
|---|---|---|
| Curated manifest | `campus_key` | Authoritative for that campus |
| HEI-like facility | `facility_type='school'` and (`HIGHER_EDUCATION_INSTITUTION` subtype or university/college/institute name) | Parent candidate |
| `facility_unit` | An academic unit name (`college of`, `school of`, `institute of`, `faculty of`, `graduate school`) | Child candidate / cluster signal |
| OSM campus feature | `amenity` in `university`, `college` with a name | Parent candidate; `amenity=school` is excluded because the extract tags every school that way |
| Campus/annex name | `display_name` contains `campus`, `annex`, or `extension` | Parent candidate |
| Existing parent/child | A `PARENT_OF` edge without a manifest | Legacy hierarchy to migrate |

### Candidate key

```text
manifest:<campus_key>
facility:<facility_key>
unlinked:<slug>
```

`facility_key` is the composite key from
[02-target-architecture.md](../02-target-architecture.md) §7.1: sorted
`agency_code:source_entity_id` pairs joined by `|`. It is one key per canonical facility even when
the facility has several source links, so a multi-source campus is one candidate, not one per
source. A facility with no source link uses `unlinked:<slug>`, which should not appear for a
published facility.

The key is stable across rebuilds. A candidate that later gets a manifest changes key from
`facility:` or `unlinked:` to `manifest:`; the manifest row carries the same evidence and the
change is predictable, so a later delta can be explained without a name-only fallback.

### Clustering signals

A candidate is "multi-facility suspected" when at least one of these holds:

1. an official unit list names at least two units;
2. a curated manifest lists at least two units;
3. two or more `facility_unit` records share the parent's normalized name prefix and PSGC;
4. two or more facilities share the parent's campus point/bbox and include an academic unit name;
5. an OSM relation/site structurally contains the units.

Signals 3 and 4 are **queue signals**, not links. They can raise priority and create a draft, but
they cannot write a `PARENT_OF` edge.

## Baseline scale

The 2026-12-03 snapshot gives a starting point, not a target:

- 9,922 broad HEI-like facilities;
- 1,861 `facility_unit` records, 9 linked;
- 17 HEI-like parents with at least one name-prefixed unit;
- 204 name-prefix candidate pairs;
- 149 units with a matching parent name;
- 913 names containing `campus`, 1,651 school names containing `annex`/`extension`.

The name-prefix pairs are a queue, not a coverage estimate. Many units do not repeat the parent's
name, and many `campus` names are not multi-unit campuses. Phase 5 must measure the real universe
before it reports a linked share.

## Prioritisation

Rank candidates by:

1. number of known or suspected units (descending);
2. official unit list available (yes before no);
3. student population or CHED program count, when available;
4. source count (more sources means more evidence to reconcile);
5. geographic diversity (do not spend the whole batch in NCR).

The first batch is the top 500 by unit count and official-list availability. The long tail follows
after the workflow is stable.

## Review workflow

For each priority campus:

1. **Collect** the official unit list. Prefer the institution's own "Colleges and Schools" page.
   Record URL, retrieval date, and the list's as-of date.
2. **Extract** the unit names. A human may do this directly. An LLM may draft it, but every unit is
   checked against the page.
3. **Resolve** each unit to an existing facility by exact ref:
   - a Wikipedia article ref;
   - an OSM ref;
   - a CHED ref;
   - a curated source record.
4. **Decide**:
   - existing facility → `refs`;
   - no existing facility but the official list is current → `create` with evidence;
   - ambiguous → `unresolved`; do not guess.
5. **Draft** the manifest under `data/curated/campuses/<campus-key>.json`.
6. **Review** the draft: parent, units, refs, evidence, status.
7. **Ingest and reconcile** the batch.
8. **Re-run coverage** and update the unresolved list.

A reviewer must be able to answer "why is this unit under this parent?" from the manifest alone.

## LLM extraction protocol

Allowed:

- read an official page and propose a list of unit names;
- propose a match between a unit name and an existing article title;
- flag a page that does not look like an official unit list.

Not allowed:

- create a manifest without human review;
- invent a ref, coordinate, or PSGC;
- decide that a unit belongs to a campus without an official list or a structural signal;
- process restricted or personal data.

Record in the manifest:

```json
"extraction": {
  "method": "llm",
  "model": "<model-id>",
  "prompt_hash": "<sha256>",
  "reviewed_by": "role:campus-reviewer",
  "reviewed_at": "2026-12-03"
}
```

If the method is `manual`, omit the model and prompt hash.

## Migrating UST

UST started with 10 children from the Wikipedia code seed, not a reviewed manifest. The reviewed
manifest links every existing exact-ref unit, not just the code-seeded ten, and records the gap:

1. `data/curated/campuses/ust.json` names 14 existing units by exact ref and the official UST unit
   list. The official page names 21 higher-education units; the other seven are listed in
   `missing_evidence` and are not created.
2. The manifest parent uses the merged CHED/Wikipedia/OSM survivor and PSGC `1380606076`
   (Barangay 470, Sampaloc, Manila). The OSM parent duplicate is merged by
   `identity/2026-12-03-ust.jsonl`; children inherit the parent PSGC.
3. `campus reconcile` adds the four units the old seed did not link, keeps the ten existing
   children, and creates no facility.
4. The UST parent/child writes in `CAMPUS_SEEDS` are disabled (`writes_parent_edges=False`). The
   manifest is the only source of the relationship.
5. Regression tests assert 14 children, one parent, a PSGC on every child, and idempotent replay.

Phase 4 already retired the UPLB seed. All 30 reviewed manifests reconcile together: 108 edges across
30 parents.

## Coverage report

`campus coverage` writes:

```json
{
  "candidates": 0,
  "classes": {"linked": 0, "single_unit": 0, "unresolved": 0, "not_a_campus": 0},
  "linked_share_top_500": 0.0,
  "top_500_size": 0,
  "top_500_linked": 0,
  "top_500_unresolved": 0,
  "by_region": [...],
  "by_type": [...],
  "unresolved": [
    {
      "candidate_key": "...",
      "display_name": "...",
      "reason": "...",
      "missing_evidence": ["..."],
      "owner": "role:campus-reviewer"
    }
  ]
}
```

Every candidate appears exactly once. A candidate with no class is a build failure. A suspected
unit with no children of its own is evidence under its parent, not a second candidate row. OSM
`amenity=school` is not a campus signal because the extract tags every school that way; only
`university` and `college` features queue a candidate. The `campus`/`annex`/`extension` name signal
is restricted to school records and school units so a city-hall annex or health-center extension
does not enter the campus queue.

## Tests

| Test | Assertion |
|---|---|
| `test_candidate_key_is_stable` | Same input gives the same key |
| `test_manifest_key_replaces_facility_key` | A reviewed manifest replaces the facility key predictably |
| `test_multi_source_facility_is_one_candidate` | A facility with several source links has one `facility:<facility_key>` candidate |
| `test_no_duplicate_candidates` | A facility is one candidate, not one per source |
| `test_frame_excludes_tombstones` | Merged and internal records never appear in the census |
| `test_name_signal_does_not_link` | A name-only cluster is `unresolved`, no edge |
| `test_suspected_unit_is_not_a_second_candidate` | A child with no children is evidence under its parent |
| `test_osm_campus_signal_is_a_draft_not_an_edge` | An OSM campus feature queues, never links |
| `test_same_area_signal_requires_shared_psgc` | Proximity without a shared PSGC is not a queue signal |
| `test_existing_edge_is_unresolved_until_manifest` | A legacy edge is queued for manifest migration |
| `test_every_candidate_has_class_and_reason` | Coverage report has no null class or reason |
| `test_top_500_progress_is_computed` | Linked share is computed, not hard-coded |
| `test_ust_has_fourteen_children` | UST parity after the manifest replaces the seed |
| `test_ust_reconcile_is_idempotent` | Replaying the UST manifest creates nothing |
| `test_llm_extraction_requires_review` | A draft without reviewer fails validation |

## Gate

- every candidate has a class and a reason;
- no name-only link;
- no child with a fabricated coordinate;
- the top-500 linked share is reported with the unresolved list;
- a 30-campus sample matches the official lists;
- UST and UPLB manifests are the source of their relationships;
- the coverage delta from Phase 4 is explained;
- no confirmed multi-facility campus remains `unresolved` without a named blocker and owner;
- no candidate is `single_unit` unless the official list has one unit or the evidence shows no
  separate units.

The last two conditions are what make "all campuses with multiple facilities have children" a
verifiable target instead of a slogan. A campus can stay unresolved, but it cannot disappear from
the backlog or be mislabeled as single-unit to make the count look better.

Gate status on 2026-12-04:

| Gate | Status |
|---|---|
| Every candidate has a class and reason | Pass: 11,178 candidates, 0 null classes |
| No name-only link | Pass: discovery never writes an edge; the manifest is the only writer |
| No fabricated child coordinate | Pass: administrative-only PSGC rows keep null coordinates |
| Top-500 linked share reported | Pass: 30 of 500 linked (0.06) |
| 30 linked campuses checked against official lists | Pass: 30 reviewed manifests, 108 units; every linked unit resolves by exact ref and every list URL, reviewer, and reviewed date is recorded |
| UST and UPLB manifests are the relationship source | Pass: both code seeds are retired |
| Phase 4 delta explained | Pass: Phase 4 coverage saw only 2 manifest candidates; Phase 5 adds the full HEI/unit/OSM/name census |
| No confirmed multi-facility campus without a named blocker and owner | **Partial**: 30 campuses are linked; every unresolved row has an owner and a missing-evidence category, but the 4,351-row long tail still needs per-campus official-list review |
| No silent `single_unit` | Pass: no candidate is `single_unit`; UST is `linked` with an explicitly incomplete list |

## Completion evidence

Local database, 2026-12-04:

| Check | Result |
|---|---|
| `campus validate` | 30 manifests, 108 units; every manifest carries an official-list URL, reviewer, and reviewed date |
| `campus ingest --apply` | Batch 2: 30 campuses, 108 units, 138 created links, 0 created edges; UST/UPLB and Batch 1 replay as no-ops |
| `campus reconcile --apply` | Batch 2 created 17 edges; 0 created facilities or locations |
| Repeat reconcile | 0 created facilities, links, locations, or edges |
| Acceptance query | 108 `PARENT_OF` edges across 30 parents; 108 children / 108 PSGC / 108 points; 0 merged children; 0 children with two parents |
| `campus coverage` | 11,178 candidates: 30 `linked`, 0 `single_unit`, 4,351 `unresolved`, 6,797 `not_a_campus`; top 500 has 30 linked (0.06) |
| Discovery runtime | ~48 s on the local 248k-facility database |
| `finalize-data` campus path | 30 manifests, 108 units, 0 created edges; coverage writes the same 11,178 candidates |
| Targeted tests | 99 passed (`test_campus_discovery.py`, `test_campus_manifest.py`, `test_campus_uplb.py`, `test_finalize.py`, `test_wikipedia_campus.py`, `test_curated_corrections.py`, `test_curated_identity.py`, `test_psgc_fill.py`) |
| Build manifest | `sha256:d3e6a1fdaf03605d8e68c54850be24926e5e34b129589abb5ad01ea75d442d7b`; 248,411 facilities, 108 `PARENT_OF` edges, 30 parents, 35 curated inputs; verify `ok: true` |
| `just check` | 820 passed; ruff, format, mypy, eslint, typecheck, frontend build, 616 markdown links, import boundaries, and repository layout green (`var/reports/data-integrity/phase-5/just-check.txt`) |

The unresolved census is not a failure count. It is the measured backlog of academic-unit orphans,
campus/annex/extension school names, OSM university or college features, and name-prefix clusters.
Every row names its owner and the evidence it still needs. The 30 linked campuses are the reviewed
slice, not a claim that the whole long tail is complete.

## Stop conditions

- A candidate can only be linked by name similarity.
- The official list is stale or ambiguous.
- The LLM extraction cannot be verified against the page.
- A batch would create more than a handful of children without official evidence.
- The coverage report has a candidate with no class.

## Rollback

Remove the batch's manifests and re-run reconcile. Existing edges are retracted only by a
superseding manifest; do not delete a child that has source links. Re-run coverage and record the
delta.

## Handoff

Phase 6 gets:

- the candidate census;
- the linked/unresolved counts;
- the top-500 progress;
- the manifest review protocol;
- the UST/UPLB parity tests.
