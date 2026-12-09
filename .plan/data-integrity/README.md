# Data integrity, corrections, and campus hierarchy

> **Status**: Proposed 2026-12-03. Phases 0–5 implementation complete; the Phase 5 manual
> 30-campus sample is met by 30 reviewed manifests and 108 `PARENT_OF` edges. The 4,351 unresolved
> candidates remain a measured Phase 6 backlog, not a hidden completion. Phase 6 tooling, the
> provenance census (P1–P10 clean), and the 100-record pilot draw landed 2026-12-09; the pilot was
> labeled 2026-12-10 under a user-authorized agent-labeling override (no human reviewers):
> agent-label accuracy is 1.000 on five fields and 0.962 on facility_type, agreement missed
> α ≥ 0.80 on facility_type/ownership (instrument revised), and calibration decided
> **triage_only** everywhere — pilot estimates, not production accuracy claims. Phase 7's `build run`
> orchestrator and ADR 0016 landed the same day; the clean-rebuild proof is still pending (the
> full finalize dry run is memory-blocked in the identity passes on the current 6 GB host), so
> this plan is **not closed** — Phase 7 remains the only phase allowed to close it.
> **Scope**: how PhilFacilities measures accuracy, corrects wrong canonical data, and models
> school campuses with their facilities as children — without hand-editing the database.
> **Baseline snapshot**: local `philfacilities` database, 2026-12-03, 248,436 facilities.
> **Related research**: [`var/reports/data-quality-verification-2026-12-03.md`](../../var/reports/data-quality-verification-2026-12-03.md)
> (generated, gitignored; the durable summary is [03-verification-program.md](03-verification-program.md)).

## Objective

Make the published registry **measurably trustworthy and reproducible**:

1. **Measure** external accuracy, duplication, and coverage with a defensible audit program.
2. **Correct** wrong data through versioned pipeline inputs, never through manual SQL or one-off
   database edits. Rebuilds must reapply the same corrections.
3. **Model campuses** explicitly: a campus is a parent facility and its colleges, schools,
   institutes, graduate school, and equivalent degree-granting units are child facilities linked
   with `PARENT_OF`. Children stay ordinary published facilities with their own slug, location, and
   sources.
4. **Prove determinism**: the same source releases plus the same curated inputs and code produce
   the same canonical content. A rebuild must not silently undo a reviewed correction, and a
   replay must not create a duplicate campus or child.

The plan does not promise that every one of the 248,436 records is correct. It promises that
accuracy is measured, defects are corrected at their cause, and the final state is reproducible.

## What is wrong today

The registry has good provenance and a working `PARENT_OF` mechanism, but the mechanisms are
not yet a system:

| Problem | Current evidence (2026-12-03) | Consequence |
|---|---:|---|
| Campus hierarchy coverage is tiny | 108 `PARENT_OF` edges across 30 parents after Phase 5 (UST 14, UPLB 11, 28 more reviewed campuses); the 2026-12-04 census has 11,178 candidates and 4,351 unresolved | The 30-campus sample is met; the long tail is a measured review backlog, not hidden |
| Units are mostly unlinked | 1,861 `facility_unit` records; only 9 have a parent | The hierarchy exists but is unused |
| Campus seeds live in code | `CAMPUS_SEEDS` in `wikipedia_campus.py` contains 2 campuses | Adding a campus is a code change, not reviewed data |
| UPLB has two parent records | OSM `...los-ba-os` and CHED `...los-ba-os-2`; children hang off CHED only | **Fixed in Phase 3**: the OSM parent merged into the CHED/Wikipedia parent; one parent now carries all 9 children. |
| UPLB has two unlinked units | CPAf `osm:relation/10758935` and Graduate School `osm:way/37331969` exist with points and PSGC, but have no `PARENT_OF` edge | **Fixed in Phase 4**: the reviewed manifest links both by exact ref, so UPLB has one parent and 11 children. |
| A UPLB child is duplicated | Three College of Arts and Sciences records: OSM `osm:relation/3018368`, OSM `osm:way/227117664`, and Wikipedia `wikipedia:en:17747734` (the only linked one) | **Fixed in Phase 3**: both OSM refs merged into the Wikipedia child; the survivor now carries all three refs. |
| Children have no geography code | 19 of 19 children had `psgc_code IS NULL` before Phase 4 | **Fixed for UPLB**: the manifest fills all 11 child PSGCs; CPAf keeps its existing `0403411004` and records `CAMPUS_CHILD_PSGC_DIFFERS`. |
| Merge does not move relationships | `_MERGE_MODELS` in `domain/matching.py` excludes `FacilityRelationship` | **Fixed in Phase 3**: `merge_match_candidate` remaps both endpoints, deduplicates edges, collapses self-loops, refuses a second parent, and `undo_match_merge` restores the recorded edges. |
| No batch correction path | `quality.correction_suggestions` allowlists 5 classification fields; no versioned bulk overlay | Fixing 100 wrong records means 100 manual reviews or ad-hoc SQL |
| Fusion is empty in the snapshot | 6,684,746 assertions, 0 `facility_attribute_fusions` rows | Conflicts and corrections are not visible in the derived layer |

The full evidence, queries, and code locations are in [01-baseline.md](01-baseline.md).

## Target in one screen

```text
preserved raw releases ──► source adapters ──► source claims (immutable)
                                                   │
data/curated/corrections ──► curated adapter ──────┤
data/curated/identity ─────► identity decisions ───┤
data/curated/campuses ─────► campus adapter ───────┤
                                                   ▼
                                      deterministic build orchestrator
                                                   │
                     consolidate ─► fuse ─► apply named overrides
                                                   │
                                      parent/child relationships
                                                   │
                                      publication gate ─► API
                                                   │
                                      build manifest + content hash
```

Every arrow is a pipeline stage. Nothing in `core.facilities`, `core.facility_locations`, or
`core.facility_relationships` is edited by hand.

## Non-negotiable rules

1. **Source truth is immutable.** A correction adds a reviewed claim; it never rewrites a raw
   release, source record, or the source's own value.
2. **No manual canonical edits.** Production fixes go through `data/curated/` plus the ingestion
   CLI. A reviewed correction is reproducible; a SQL `UPDATE` is not.
3. **Missing is not wrong.** A null ownership, PSGC, or location stays null unless evidence
   establishes a value. Do not infer ownership from a regulator or operation from registry presence.
4. **No name-only campus links.** A parent resolves by exact `(agency_code, source_entity_id)`
   crosswalk. Spatial containment or an official unit list may support a new link; name similarity
   alone may only create a review candidate.
5. **Children are not nested copies.** A child is a canonical facility with its own slug, location,
   source links, and publication state. `PARENT_OF` is a directed edge, parent as subject.
6. **Ambiguity is queued, not merged.** Automatic merges stay conservative. Curated merge
   decisions require evidence, a named survivor, and a replayable manifest.
7. **One level of campus hierarchy first.** A parent may have many children; a child has at most
   one `PARENT_OF` parent in this program. Deeper nesting is out of scope until the one-level model
   is stable.
8. **Rights and privacy still apply.** Official campus pages may be quoted as evidence but not
   republished wholesale. Do not send restricted or personal data to an external model.

## Decisions taken in this plan

| Decision | Choice | Why |
|---|---|---|
| Correction input | Reviewed files under `data/curated/`, ingested as a `curated` source | Versioned, diffable, checksummed, replayable; uses existing release/assertion/change-event machinery |
| Curated authority | Add `curated` to `source.datasets.authority_level`, weight above `official` | A reviewed correction must survive a rebuild and be visible as a competing claim |
| Attribute corrections | Assertion + named override for the 5-field allowlist; explicit named override for name/location; fusion records the claim | Reuses provenance and fusion transparency; keeps names and coordinates out of automatic ranking |
| Identity corrections | `data/curated/identity/*.jsonl` with merge decisions | Explicit survivor and evidence; no automatic name merges |
| Campus data | `data/curated/campuses/<campus-key>.json` | Human-reviewable, one campus per file, exact refs and evidence |
| Campus parent detection | Exact refs first; official unit lists second; OSM structural containment third; name/address only as a queue | Evidence hierarchy that avoids false merges |
| Determinism | Logical content hash over stable keys, not UUIDs or timestamps | Full rebuilds regenerate UUIDs; content must still match |
| Build order | finalize pass 1 → curated identity → campus ingest → finalize pass 2 → corrections → scoped fuse → campus reconcile → scan → publish | Each stage sees the output of the previous one; the parent resolves before campus ingest, and corrections are reapplied every build |
| Merge behavior | Remap every relationship type when either endpoint is merged | Otherwise a parent merge strands children on a tombstone |

## Phases

| Phase | Goal | Main output | Exit gate |
|---|---|---|---|
| 0 | Baseline and guardrails | Counts, UPLB case file, current-code map | Baseline saved; no code changes |
| 1 | Determinism harness | Build manifest + logical content hash | Two fixture builds produce the same hash |
| 2 | Curated corrections | `data/curated/corrections/` + adapter + CLI | Correction survives replay and rebuild |
| 3 | Identity decisions | `data/curated/identity/` + relationship-safe merge | UPLB duplicate parent merged without losing children |
| 4 | Campus registry | `data/curated/campuses/` + adapter | UPLB has one parent and all official units |
| 5 | Campus discovery | Coverage report + 30 reviewed manifests + discovery tests | Every campus candidate is linked, standalone, or queued; the 30-linked-campus sample is met |
| 6 | Verification loop | Sample/audit tooling and calibrated LLM protocol | Pilot report with weighted estimates and CIs |
| 7 | Rollout | Docs, ADR, CI gates, full-rebuild proof | `just check`, integration suite, determinism gate pass |

**Current status**: Phases 0–5 implementation is complete. Phase 4 links UPLB through the reviewed
manifest: one parent, 11 children, one CAS, and a PSGC on every child. Phase 5 brings the reviewed
set to 30 manifest campuses (108 children), including the UST manifest with 7 official units still
unresolved, a conservative discovery census, the `linked`/`single_unit`/`unresolved`/`not_a_campus`
classes, the top-500 linked share, and finalize integration for corrections, identity, campus
reconcile, and coverage. The 30-linked-campus sample passes: all 30 parents and 108 children resolve by exact refs,
every child has a PSGC and a point, the second reconcile creates nothing, and `build verify` returns
`ok: true`. The 4,351 unresolved candidates are the named Phase 6 backlog; they stay in the census
with a class, reason, missing evidence, and owner rather than being relabeled. The verification
program's ≥80% top-500 linked-share target is not claimed: the measured share is 0.06.

Phase 6/7 update (2026-12-09): the audit domain/commands (`audit provenance|sample|accuracy|
agreement|llm-calibration`), sampling with weights, agreement and calibration estimators, the
`build run` orchestrator, and ADR 0016 are implemented and tested. The provenance census found
and the pipeline fixed one real defect (a curated assertion with no source link, P8=1 → 0 after
idempotent replay; logical hash unchanged). The 100-record pilot was labeled 2026-12-10 under a
user-authorized agent-labeling override (two blind agent passes + browser-evidence adjudication;
**not human gold**): weighted agent-label accuracy is 1.000 on five fields and 0.962 on
facility_type, agreement missed α ≥ 0.80 on facility_type (0.589) and ownership (−0.053) with
the instrument revised, and calibration decided **triage_only** on every field. Human gold
labels remain required before any production accuracy claim. The full `finalize-data --dry-run` was run in pass groups:
geography, cleanup, and curated/campus groups completed (coverage 11,178 candidates; reconcile
creates nothing); the identity group is blocked by host memory (5.4 GB RSS + swap on a 6 GB VM),
so the Phase 7 clean-rebuild proof and plan closure remain pending a larger host.

Phases 2–5 can overlap only where they touch disjoint files. Phase 7 is the only phase allowed to
close the plan.

## Definition of done

- `data/curated/` is the only hand-edited input for corrections, identity decisions, and campus
  hierarchy; no production fix requires a manual `core.*` write.
- A curated correction wins over the source value in a rebuild, is recorded as an assertion and a
  change event, and is idempotent on replay.
- Merging either endpoint of a `PARENT_OF` edge remaps the edge to the survivor; no child is left
  attached to a tombstone, and no self-loop or duplicate edge is created.
- UPLB has one canonical parent record; its 11 official units are children (9 already linked plus
  the existing but unlinked CPAf and Graduate School records); the College of Arts and Sciences is
  not duplicated; children carry evidence and, where available, a location.
- UST has one canonical parent record; 14 existing units are children by exact ref, all 14 carry
  the parent PSGC and a point, and the 7 official units without exact refs remain named in the
  manifest's `missing_evidence` backlog.
- `philfacilities-ingest build manifest` and `build verify` exist; two builds from the same inputs
  produce the same logical content hash.
- Campus coverage is measured, not asserted: every candidate parent is classified as
  `linked`, `single_unit`, `unresolved`, or `not_a_campus`, and the counts are published in a
  generated report.
- No confirmed multi-facility campus is left with zero children. A campus that still lacks an
  official unit list or exact refs stays in `unresolved` with a named blocker and owner; it is a
  work item, not a completed state. `single_unit` is allowed only when the official list has one
  unit or the evidence shows no separate units.
- The verification program has a 100-record pilot with human labels, inter-rater agreement, and a
  measured LLM calibration result before any LLM is used at scale.
- `docs/ingestion.md`, `docs/data-model.md`, `docs/data-dictionary.md`, `docs/methodology.md`,
  `docs/testing.md`, and an ADR describe the final behavior.
- `just check` and `uv run pytest --require-integration` pass; the campus and determinism tests are
  part of the required suite.

## Documents

| Document | What it answers |
|---|---|
| [MASTER_PROMPT.md](MASTER_PROMPT.md) | Copy-paste driving prompt for a fresh agent |
| [CONTINUATION-PROMPT.md](CONTINUATION-PROMPT.md) | Current-state handoff prompt: what is done, what remains, and the exact verification commands |
| [01-baseline.md](01-baseline.md) | What exists, what is missing, and the measured evidence |
| [02-target-architecture.md](02-target-architecture.md) | The pipeline, data contracts, merge rules, and determinism model |
| [03-verification-program.md](03-verification-program.md) | How accuracy, duplication, and coverage are measured |
| [04-implementation-plan.md](04-implementation-plan.md) | Phase sequence, files, migrations, commands, and gates |
| [05-acceptance-and-evidence.md](05-acceptance-and-evidence.md) | Tests, acceptance criteria, and evidence capture |
| [06-risk-register.md](06-risk-register.md) | Risks, mitigations, open decisions, non-goals |
| [plans/](plans/) | One executable plan per phase |
| [plans/phase-5-campus-completion.md](plans/phase-5-campus-completion.md) | The completed 30-campus linked-manifest batch and the pipeline rules that close Phase 5 |
| [appendices/correction-manifest.md](appendices/correction-manifest.md) | Correction file schema and examples |
| [appendices/campus-rules.md](appendices/campus-rules.md) | Campus detection, evidence, and manifest rules |

## How to use this plan

1. Read [MASTER_PROMPT.md](MASTER_PROMPT.md) first. It is self-contained and links every phase.
2. Execute Phase 0 before touching code. The working tree may be dirty; checkpoint it with the
   user's approval and do not discard uncommitted work.
3. One phase is one reviewable change set. Do not mix a migration, a correction batch, and a campus
   pilot in one commit.
4. Save generated evidence under `var/reports/data-integrity/`; durable decisions go in ADRs and
   the focused docs, not in this plan.
5. Stop and report if a correction cannot be expressed without weakening provenance, if a campus
   link would require a name-only match, or if a determinism check fails.
