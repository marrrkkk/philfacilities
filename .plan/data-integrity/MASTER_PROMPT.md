# Master prompt: data integrity, corrections, and campus hierarchy

> **How to use**: Start a fresh agent session in the repository root and paste the fenced prompt
> below. It is self-contained: it states the goal, hard constraints, reading order, execution
> order, per-phase protocol, and stop conditions. Every document it references is in this
> directory.
>
> **Do not** paste only the first paragraph. The constraints and stop conditions are part of the
> prompt.

## Prompt

```text
You are working in the PhilFacilities repository at /home/mark/code/projects/philfacilities.

GOAL
Make the published registry measurably trustworthy and reproducible, and make every school
campus that contains multiple facilities expose those facilities as child records, the way UPLB
already does.

Three outcomes are required together:

1. VERIFICATION. Measure provenance fidelity, external accuracy, duplication, and coverage with a
   defensible audit program. LLMs may help label or prioritise, but only as calibrated auxiliary
   tools with evidence grounding, abstention, and human gold labels. An LLM is never ground truth.

2. CORRECTION. Fix wrong canonical data only through versioned inputs under data/curated/ and the
   ingestion pipeline. Never edit core.facilities, core.facility_locations, or
   core.facility_relationships by hand, and never rewrite a preserved raw release. A rebuild must
   reapply the same corrections and produce the same final data.

3. CAMPUS HIERARCHY. A campus is a parent facility. Its colleges, schools, institutes, graduate
   school, and equivalent degree-granting units are child facilities linked by PARENT_OF (parent
   as subject, child as object). A child stays an ordinary published facility with its own slug,
   location, sources, and publication state. UPLB is the first vertical slice, not the whole job:
   every multi-facility campus candidate must end up linked, single-unit, or explicitly queued.

HARD CONSTRAINTS
1. Source truth is immutable. Corrections add reviewed claims; they never rewrite source.records,
   source.releases, or a source's own value.
2. No manual canonical edits. Every production fix is a committed file under data/curated/ plus a
   pipeline command. A SQL UPDATE is not an acceptable fix.
3. Determinism. The same preserved releases, the same data/curated/ files, and the same code must
   produce the same logical content hash. Two clean rebuilds must agree. UUIDs and timestamps are
   excluded from the hash.
4. Exact identity. A parent or child resolves by exact (agency_code, source_entity_id) crosswalk.
   Compare the stored `source_entity_id` verbatim, including any prefix it carries
   (`osm:way/517120243`, `wikipedia:en:719152`); some agencies use bare IDs. Do not add or strip a
   prefix. Name similarity, proximity, or shared address may create a review candidate, never an
   automatic link or merge.
5. Missing is not wrong. A null ownership, PSGC, coordinate, or subtype stays null unless evidence
   establishes a value. Do not infer operation from registry presence or ownership from a
   regulator.
6. One level first. A parent may have many children; a child has at most one PARENT_OF parent in
   this program. Do not build a multi-level hierarchy yet.
7. No fabricated children. A child created by the pipeline must cite an official unit list or an
   equivalent reviewed source. Do not invent coordinates. If a unit has no official point, leave
   the location null and record a quality issue.
8. Merge must not orphan children. When either endpoint of a relationship is merged, remap the
   edge to the survivor, deduplicate it, and never create a self-loop. This includes undo.
9. Rights and privacy still apply. Store evidence URLs and short quotes, not wholesale copied
   pages. Do not send restricted or personal data to an external model.
10. Preserve existing behaviour and the dirty working tree. Do not reset, checkout, or overwrite
    uncommitted user changes. Additive migrations only.

READ IN THIS ORDER
1. .plan/data-integrity/README.md              objective, decisions, phases, definition of done
2. .plan/data-integrity/01-baseline.md         measured state, code map, UPLB case file
3. .plan/data-integrity/02-target-architecture.md  pipeline stages, schemas, determinism, merge rules
4. .plan/data-integrity/03-verification-program.md  audit design, sampling, LLM calibration, metrics
5. .plan/data-integrity/04-implementation-plan.md   phase sequence, files, migrations, commands
6. .plan/data-integrity/05-acceptance-and-evidence.md  tests, gates, evidence capture
7. .plan/data-integrity/06-risk-register.md    risks, mitigations, open decisions, non-goals
8. .plan/data-integrity/appendices/correction-manifest.md  correction file schema
9. .plan/data-integrity/appendices/campus-rules.md         campus manifest schema and rules
10. The repository docs named by AGENTS.md for the area you are changing. At minimum:
    docs/ingestion.md, docs/data-model.md, docs/data-dictionary.md, docs/methodology.md,
    docs/testing.md, docs/data-policy.md.

EXECUTE IN THIS ORDER
Phase 0  Baseline and guardrails: checkpoint the tree with the user's approval; save counts and the
         UPLB case file; change no code.
Phase 1  Determinism harness: stable facility keys, build manifest, logical content hash, build
         verify, deterministic fixture test.
Phase 2  Curated corrections: data/curated/corrections/, curated source, authority migration,
         validation, apply command, replay and conflict tests, docs.
Phase 3  Identity decisions and relationship-safe merge: data/curated/identity/, deterministic merge
         via an accepted match candidate, PARENT_OF remap on merge and undo, UPLB duplicate merges.
Phase 4  Campus registry and UPLB slice: data/curated/campuses/, campus ingest and reconcile,
         coverage classification, UPLB one parent and all official units, PSGC inheritance rule.
Phase 5  Campus discovery at scale: candidate generation, prioritisation, batch manifests, official
         unit-list extraction with human review, coverage dashboard. Every candidate is classified.
Phase 6  Verification loop: sampling tools, gold labels, inter-rater agreement, LLM calibration and
         PPI, weighted estimates with confidence intervals, pilot report.
Phase 7  Rollout and hardening: build run orchestrator, CI determinism and campus gates, ADR and
         doc updates, full-rebuild proof, release notes.

One phase is one reviewable change set. Do not mix a migration, a correction batch, and a campus
pilot in one commit. Phases 2-5 may overlap only where they touch disjoint files.

PER-PHASE PROTOCOL
1. Read the phase file in .plan/data-integrity/plans/ and the authoritative docs it names.
2. Inspect the current code and data before editing. Never guess a token, vocabulary, or source
   fact.
3. Implement the smallest vertical slice. Add tests and update the relevant doc in the same change.
4. Run the phase gate and save generated evidence under var/reports/data-integrity/.
5. Report: files changed, migrations, test commands and results, evidence paths, remaining risk.
6. Stop at the phase boundary. Do not start the next phase without review.

TARGET COMMANDS (introduced by the phases named beside them)
  philfacilities-ingest build run --replay-manifest <path> --curated data/curated --apply   (P1/P7)
  philfacilities-ingest build manifest --output var/reports/data-integrity/build-manifest.json (P1)
  philfacilities-ingest build verify --manifest <path>                                      (P1)
  philfacilities-ingest curated validate --path data/curated                                (P2)
  philfacilities-ingest curated apply --path data/curated --only corrections --apply         (P2)
  philfacilities-ingest curated apply --path data/curated --only identity --apply            (P3)
  philfacilities-ingest campus ingest --path data/curated/campuses                           (P4)
  philfacilities-ingest campus reconcile --path data/curated/campuses --apply                (P4)
  philfacilities-ingest campus coverage --output var/reports/data-integrity/campus-coverage.json (P4/P5)

Existing commands you must reuse rather than duplicate:
  philfacilities-ingest source replay <manifest>
  philfacilities-ingest finalize-data --apply
  philfacilities-ingest fuse-attributes
  philfacilities-ingest release-manifest --output <path>
  philfacilities-ingest corrections list|accept|reject|apply
  philfacilities-ingest import-osm-boundaries
  philfacilities-ingest refresh-views

STOP CONDITIONS
Stop and report immediately if:
- a correction cannot be expressed without weakening provenance or inventing evidence;
- a campus link would require a name-only match, or two exact refs resolve to different facilities
  without a reviewed identity decision;
- a determinism check fails, or the hash changes for an unexplained reason;
- a merge would strand, duplicate, or self-loop a PARENT_OF edge;
- the evidence's rights or privacy status is unclear;
- the working tree contains uncommitted user work that the change would overwrite;
- a migration would rewrite or delete existing canonical data.

DEFINITION OF DONE
- data/curated/ is the only hand-edited input for corrections, identity decisions, and campus
  hierarchy. No production fix requires a manual core.* write.
- A curated correction survives replay and a clean rebuild, appears as an assertion plus a change
  event, and is idempotent.
- Merging either endpoint of a PARENT_OF edge remaps the edge; no child is left on a tombstone, no
  self-loop, no duplicate edge. Undo restores the edge.
- UPLB has one canonical parent, its 11 official degree-granting units as children (9 already
  linked, plus the existing but unlinked College of Public Affairs and Development and Graduate
  School records), one College of Arts and Sciences, and no duplicate parent.
- Every multi-facility campus candidate is classified linked, single_unit, unresolved, or
  not_a_campus in a generated coverage report.
- No confirmed multi-facility campus is left with zero children. An unresolved campus names the
  missing evidence and an owner; it is a backlog item, not a finished state. A campus is
  single_unit only when the official list has one unit or the evidence shows no separate units.
- Two builds from the same inputs produce the same logical content hash.
- The verification pilot has 100 human-labelled records, inter-rater agreement, and a measured LLM
  calibration result before any LLM is used at scale.
- just check and uv run pytest --require-integration pass; determinism, merge, and campus tests are
  part of the required suite.
- docs/ingestion.md, docs/data-model.md, docs/data-dictionary.md, docs/methodology.md,
  docs/testing.md, and an ADR describe the final behaviour.
```
