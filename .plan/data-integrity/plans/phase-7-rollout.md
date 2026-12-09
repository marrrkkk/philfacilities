# Phase 7: rollout and hardening

> **Status**: Orchestrator, CLI, tests, and ADR implemented 2026-12-09 (`pipeline/build.py`,
> `build run`, ADR 0016; docs updated in `docs/testing.md`, `docs/methodology.md`,
> `docs/operations.md`). The clean-rebuild proof (Part C, scratch-DB replay twice) is **not**
> done: the full finalize dry run on this host is memory-blocked in the identity passes
> (whole-table loads; see `var/reports/data-integrity/phase-5/`), so the plan is not closed.
> Determinism evidence currently rests on the fixture gate (`test_build_manifest`) plus
> `build verify` against the Phase 5 manifest.
> **Parent plan**: [../04-implementation-plan.md](../04-implementation-plan.md) §10.
> **Depends on**: Phases 1-6.

## Goal

Make the pipeline one command, prove a clean rebuild, put the gates in CI, and close the plan with
docs and an ADR.

## Part A: build orchestrator

`pipeline/build.py::run_build` is an orchestrator, not a second implementation:

```text
1. source replay (pinned releases)
2. finalize pass 1 (identity, consolidation, normalization, fusion)
3. curated identity merges (survivor + remapped edges)
4. campus ingest (parent must resolve; creates missing units and initial edges)
5. finalize pass 2 (idempotent; includes the newly created units)
6. curated corrections/overrides
7. scoped fusion rebuild for corrected facilities
8. campus reconcile (post-merge edges, parent/child PSGC, coverage)
9. publication/scan
10. build manifest + logical hash
```

Rules:

- every stage is idempotent;
- a stage failure stops the build and leaves the previous state recoverable;
- the build writes a stage log with counts and durations;
- `--dry-run` reports without writing;
- `--apply` commits per stage;
- no network access in `build run`; acquisition is a separate command.

Command:

```bash
philfacilities-ingest build run \
  --replay-manifest var/reports/data-integrity/replay-manifest.json \
  --curated data/curated \
  --apply
```

## Part B: CI gates

Add to the repository CI:

1. `just check`.
2. `uv run pytest --require-integration`.
3. Determinism fixture: build twice, compare hash.
4. Merge invariant: no `PARENT_OF` edge on a tombstone.
5. Campus invariant: UPLB 1 parent with PSGC `0403411012` / 11 children / 1 CAS; UST 1 parent with PSGC `1380606076` / 14 children.
6. Curated validation: `curated validate --path data/curated`.
7. Migration upgrade/downgrade on a scratch database.
8. Provenance invariants P1-P10.

A full source replay may be too slow for every PR. Run it on a schedule and before a release, and
record it as a release checklist item.

## Part C: clean rebuild proof

On a scratch database:

```bash
# 1. Replay the pinned releases.
philfacilities-ingest source replay var/reports/data-integrity/replay-manifest.json

# 2. Run the full build.
philfacilities-ingest build run \
  --replay-manifest var/reports/data-integrity/replay-manifest.json \
  --curated data/curated \
  --apply

# 3. Write the manifest and verify.
philfacilities-ingest build manifest --output var/reports/data-integrity/phase-7/rebuild-1.json
philfacilities-ingest build verify --manifest var/reports/data-integrity/phase-7/rebuild-1.json

# 4. Reset the scratch database, repeat 1-3, compare logical_hash.
```

Acceptance:

- the two hashes are equal;
- every input checksum matches;
- the campus invariants hold;
- the provenance census has zero violations;
- the unresolved campus list is non-empty or explicitly empty with evidence.

## Part D: documentation

Update:

- `docs/ingestion.md` — curated inputs, build order, campus stage, idempotency;
- `docs/data-model.md` — `PARENT_OF`, merge remap, curated claims, authority;
- `docs/data-dictionary.md` — campus parent/child semantics, inherited PSGC, null location;
- `docs/methodology.md` — verification, sampling, LLM calibration, coverage;
- `docs/testing.md` — determinism, merge, campus, curated tests;
- `docs/data-policy.md` — evidence URL/quote policy, no restricted data;
- `docs/operations.md` — build run, verify, rollback, incident path;
- `docs/decisions/0016-curated-inputs-and-campus-hierarchy.md` — the ADR.

The ADR records:

- why curated inputs are a dataset authority;
- why source truth is immutable;
- why merges remap relationships;
- why campus links require exact refs;
- why child locations are not fabricated;
- why the logical hash excludes UUIDs and timestamps;
- what is still unresolved.

## Part E: release

- Generate release notes with coverage, unresolved campuses, and limitations.
- State the sample size and confidence intervals for any accuracy claim.
- Do not claim "all campuses" while the unresolved list is non-empty.
- Record the build hash and the curated file hashes.
- Keep the evidence bundle.

## Gate

```bash
just check
uv run pytest --require-integration
philfacilities-ingest build run --replay-manifest <pinned> --curated data/curated --apply
philfacilities-ingest build verify --manifest var/reports/data-integrity/phase-7/rebuild-1.json
```

The plan closes only when:

- the clean rebuild matches;
- the campus invariants hold;
- the docs and ADR are updated;
- the risk register has no unowned high risk;
- the unresolved campus list is published with the release.

## Rollback

- Code: revert the phase; the build is additive.
- Data: a correction is superseded; a merge is undone through the audit; a campus edge is retracted
  by a superseding manifest.
- Never delete a source release or a tombstone to make a rollback pass.

## Handoff

This is the last phase. Report the final build hash, the campus coverage, the verification results,
and the remaining unresolved work.
