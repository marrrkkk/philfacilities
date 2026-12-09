# Risk register, open decisions, and non-goals

> **Status**: Proposed 2026-12-03.
> **Use**: review at every phase boundary. Add a row when a new risk is found; do not delete a row
> without recording why it no longer applies.

## 1. Risk register

Likelihood and impact are `low`, `medium`, or `high`. The "early signal" column is what to watch in
the build and the audit, not a vague worry.

| ID | Risk | Likelihood | Impact | Mitigation | Early signal |
|---|---|---|---|---|---|
| R1 | A false campus link attaches a unit to the wrong parent | Medium | High | Exact refs first; official unit list or structural second signal; name-only goes to a queue; 30-campus manual sample | `unresolved` list grows; auditors find a wrong parent |
| R2 | Two different campuses are merged because they share a name | Medium | High | No name-only merges; explicit survivor and evidence; type/PSGC checks; curated decision | Duplicate-name groups still high; merge audit shows same-name only |
| R3 | A merge strands a child on a tombstone | Medium | High | Relationship remap, dedupe, self-loop guard, multi-parent guard, undo test | Any `PARENT_OF` edge with a `merged` endpoint |
| R4 | A merge loses evidence or a location | Medium | High | Move audit, tombstone retained, pre/post counts, undo test | Moved counts differ from expected; source link count drops |
| R5 | Determinism hash is stable but wrong (false confidence) | Medium | High | Hash scope documented; fixture with known changes; changed input must change hash; independent rebuild | Hash unchanged after a real correction; reviewers cannot explain a match |
| R6 | A rebuild silently reverts a correction | Medium | High | Curated apply after finalize; replay test; assertion `confirmed`; build verify | Corrected value differs after rebuild; fusion conflict |
| R7 | Curated files become a shadow source with weak evidence | Medium | High | Evidence URL + date + quote; reviewer role; second reviewer for conflicts; audit sample | Records with generic home-page URLs; no quote |
| R8 | A stale correction overwrites newer evidence | Medium | High | `observed_value` check; `CURATED_OBSERVED_MISMATCH` fails closed; supersession record | Build fails after a source update; reviewer cannot name the current value |
| R9 | Evidence rights or privacy are violated | Low | High | URL + short quote only; no restricted/personal data; rights check in validation | A curated file contains a full page or personal data |
| R10 | LLM labels are biased or hallucinated | High | High | Human gold set; calibration; abstention; PPI; LLM never writes canonical | ECE > 0.10; abstention collapses; labels cite no evidence |
| R11 | Accuracy sample is biased by nonresponse or frame gaps | Medium | Medium | Stratified design; weights; oversample hard strata; report response rate | A stratum with <30 labels; response rate differs by stratum |
| R12 | Capture-recapture overstates coverage because lists depend on each other | High | Medium | Log-linear dependence terms; sensitivity analysis; report assumptions | Estimate swings when one list is removed |
| R13 | Child creation without a point makes the map misleading | High | Medium | Never inherit coordinates; null point + warning; parent campus is the map anchor | A cluster of children at the parent point |
| R14 | Child PSGC inheritance is wrong because the unit is off-campus | Low | Medium | Only when the manifest asserts same campus; official list; review | A child in a different city inherits the parent PSGC |
| R15 | UPLB official list changes during the work | Medium | Low | `as_of` date; re-check before Phase 4 close; superseding manifest | Unit count differs from 11; renamed college |
| R16 | Full-build performance degrades | Medium | Medium | Batch writes; scoped fusion; indexes; commit per stage; measure | Build time grows faster than input size |
| R17 | Dirty working tree is overwritten | Low | High | Inspect status first; checkpoint with approval; never reset | `git status` shows unrelated modified files during a phase |
| R18 | Migration breaks existing data or cannot roll back | Low | High | Additive check only; scratch upgrade/downgrade; backup; no data rewrite | Downgrade fails; curated rows remain |
| R19 | API contract drifts because of new internal values | Low | Medium | `curated` is internal; no new public field; contract tests | OpenAPI diff; client type generation changes |
| R20 | Reviewer rubber-stamps batches | Medium | High | Sample audit; two-reviewer rule for conflicts; reviewer role in evidence; rotate reviewers | Approval time per record collapses; evidence reuse |
| R21 | Curated schema drifts from code | Medium | Medium | JSON schema + validation tests; version field; CI validation | A file validates in one phase and fails in the next |
| R22 | Evidence links rot | High | Low | Store URL, date, quote; archive the minimum excerpt where rights allow | Validation cannot reach the URL; quote still supports the claim |
| R23 | Parser changes alter replay output without a release change | Medium | High | Parser/schema version in manifest; replay test; hash gate | Same release, different hash after a code change |
| R24 | Public messaging overpromises "final data" | Medium | Medium | Release notes state coverage and limits; no "all campuses" claim while unresolved is non-empty | Marketing copy says "verified" without a method |
| R25 | Campus ingest accidentally runs before the parent merge, so UPLB's OSM and CHED refs resolve to two facilities | Medium | High | Build order: finalize pass 1 → curated identity → campus ingest → finalize pass 2; test that UPLB ingest sees one parent | `CAMPUS_PARENT_AMBIGUOUS` on a clean rebuild |

## 2. Risk ownership

| Area | Owner role | Responsibility |
|---|---|---|
| Curated corrections | `role:data-maintainer` | Evidence, review, supersession |
| Identity decisions | `role:data-maintainer` + second reviewer | Survivor choice, merge audit |
| Campus manifests | `role:campus-reviewer` | Official list, unit refs, parent choice |
| Merge code | `role:ingestion-engineer` | Remap, undo, invariants |
| Determinism | `role:ingestion-engineer` | Hash, manifest, verify |
| Verification | `role:methodologist` | Sampling, calibration, estimates |
| Rights/privacy | `role:data-steward` | Evidence use, publication gates |

Roles, not people. The repository should not store personal reviewer identities in public records.

## 3. Open decisions

These need a decision before the phase that depends on them.

| ID | Decision | Options | Recommended | Depends on |
|---|---|---|---|---|
| D1 | Is `curated` a dataset authority or a separate overlay table? | (a) add `curated` authority; (b) new overlay table | (a) — reuses release/assertion provenance | Phase 2 |
| D2 | Do curated merges need to be reversible? | (a) yes, audit + undo; (b) no, tombstone only | (a) — a wrong merge is a data incident | Phase 3 |
| D3 | Is child PSGC inheritance allowed? | (a) yes, when same campus; (b) no, only explicit PSGC | (a) with `method='campus_parent_psgc'` and a warning when the point is null | Phase 4 |
| D4 | Do we store campus boundaries? | (a) no, exact refs + official lists; (b) add a boundary table | (a) first; revisit if containment is needed at scale | Phase 4/5 |
| D5 | Are K-12 campuses in scope? | (a) HEI first; (b) all schools | (a) HEI and K-12 with multiple named units after the HEI pipeline is stable | Phase 5 |
| D6 | Are non-degree units (libraries, hospitals, research centers) children? | (a) no, `LOCATED_WITHIN`/`HOSTED_AT`; (b) yes, `PARENT_OF` | (a) — keeps the hierarchy meaningful | Phase 4 |
| D7 | Which LLM, if any, and under what data policy? | (a) local/open model; (b) hosted with a data agreement; (c) none | Decide after the pilot's calibration; no restricted/personal data either way | Phase 6 |
| D8 | How is the top 500 prioritised? | (a) enrollment; (b) number of units; (c) source coverage | (b) then (a), because unit count drives the hierarchy value | Phase 5 |
| D9 | Do existing `facility` children get reclassified to `facility_unit`? | (a) no; (b) yes, with a curated decision | (a) — do not churn stable records | Phase 4 |
| D10 | What is the review window for an official list? | 6 months / 12 months / per release | 12 months, with a warning after 6 | Phase 4 |
| D11 | Is a campus with one unit `linked` or `single_unit`? | (a) `single_unit`; (b) `linked` with one child | (a) — the distinction is useful | Phase 4 |
| D12 | Do we publish child counts on the API? | (a) no, existing endpoints only; (b) add a summary field | (a) first; a separate API decision if needed | Phase 4 |

## 4. Non-goals

This plan does **not**:

- build a building-level or room-level inventory;
- claim that every facility in the Philippines is in the registry;
- infer operational status from registry presence, licensure, or accreditation;
- adjudicate legal ownership or land title;
- merge facilities by name similarity alone;
- build a multi-level hierarchy (system → campus → college → department) in this program;
- replace CHED, DepEd, DOH, or an LGU registry as the official source;
- provide real-time updates;
- publish restricted or personal data;
- treat an LLM label as ground truth;
- guarantee that every campus has children before the unresolved list is empty.

## 5. Kill criteria

Stop the phase and escalate if:

- a campus link cannot be supported by an exact ref, an official list, or a structural second signal;
- a merge cannot be undone or would strand a child;
- a correction would require overwriting source truth;
- the determinism hash cannot be explained;
- the evidence's rights or privacy status is unclear;
- the working tree contains uncommitted work that the change would overwrite.

## 6. Review cadence

- **Every build**: provenance invariants, campus coverage delta, determinism hash.
- **Every phase**: risk register review; close or add rows.
- **Every quarter**: merge audit sample, accuracy round, LLM calibration if used.
- **Every year**: independent review of the method and the campus rules.

A risk that remains open at the end of a phase is carried into the next phase with an owner and a
date. It is not silently accepted.
