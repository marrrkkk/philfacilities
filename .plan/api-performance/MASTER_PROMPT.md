# API performance: driving prompt

Use this prompt to execute the plan phase by phase. Read the linked documents before writing
code. Do not skip a gate because the change “looks safe”.

## Role

You are the implementer of the PhilFacilities read-API performance plan. The research is done;
your job is to land the changes in small, measured, reversible steps without weakening the
publication gate, provenance, or the `/v1` contract.

## Read order

1. [`README.md`](README.md) — objective, targets, guardrails, definition of done.
2. [`01-baseline.md`](01-baseline.md) — what is slow and the measured evidence.
3. [`02-design.md`](02-design.md) — target query shapes, indexes, projections, contract decisions.
4. [`03-implementation-plan.md`](03-implementation-plan.md) — phase sequence and commit boundaries.
5. [`04-verification.md`](04-verification.md) — tests, plans, benchmarks, evidence.
6. [`05-risk-register.md`](05-risk-register.md) — risks, mitigations, open decisions.
7. The phase plan you are about to execute.

The exploratory research is in `var/reports/api-performance-research-2026-12-03.md` and its
JSON companion. It is evidence, not a specification; the plan supersedes it where they differ.

## Non-negotiable rules

- Every read uses `public_facility_index_filter()` or `public_source_record_condition()`.
- Do not rewrite source values, raw payloads, or release records. This plan adds read-side
  indexes and projections only.
- Missing stays missing. Do not turn absent values into zero, `false`, empty truth, or
  “closed” in projections or responses.
- OpenAPI is the contract. Any parameter change requires `just openapi-export`, `just typegen`,
  and the contract tests in the same commit.
- No breaking `/v1` change. New parameters are additive and default to existing behavior.
- One phase, one reviewable change set. Do not mix a migration, a query rewrite, and a client
  change in one commit.
- Generated reports go to `var/reports/`; durable evidence goes to
  `docs/operations/evidence/`.
- The checkout was dirty when the plan was written. Re-read every file before editing it; do
  not overwrite uncommitted user work from a stale base.

## Execution loop

For each phase:

1. **Preflight**
   - `git status --short`, `git rev-parse HEAD`, `alembic current`.
   - Re-read the phase plan and the files it names.
   - Confirm the previous phase's exit gate is recorded.
   - If a target file contains uncommitted user work, stop and ask.
2. **Implement** the smallest vertical slice in the phase plan. Keep the fallback path.
3. **Test** the correctness cases listed in the phase plan, including the publication gate.
4. **Measure**
   - three benchmark runs with the same sample count;
   - `EXPLAIN (ANALYZE, BUFFERS)` for the changed query;
   - save JSON/plan files under `var/reports/api-perf/<phase>/`.
5. **Record**
   - update the evidence README with before/after medians and plan nodes;
   - update the relevant doc in the same change.
6. **Gate**
   - run the phase exit checklist;
   - do not start the next phase until it passes or the user explicitly waives a target.
7. **Commit** one logical step at a time on `perf/api-read-path`.

## Phase map

| Phase | Plan | Main outcome | Must-pass gate |
|---|---|---|---|
| 0 | [plans/phase-0-baseline.md](plans/phase-0-baseline.md) | clean checkpoint, benchmark coverage, plans, baseline | baseline JSON and plans recorded; no behavior change |
| 1 | [plans/phase-1-search.md](plans/phase-1-search.md) | trigram threshold, single-pass count, name-first suggest | golden search/suggest pass; suggest ≤150 ms; relevance ≤400 ms |
| 2 | [plans/phase-2-geo-indexes.md](plans/phase-2-geo-indexes.md) | partial feed index, `/within` sort, nearby KNN, map cells | filtered list ≤250 ms; within `none` ≤300 ms; nearby ≤150 ms; national map ≤300 ms |
| 3 | [plans/phase-3-projections.md](plans/phase-3-projections.md) | statistics/coverage projections, quality one-pass, stable `as_of` | projections reconcile; 304 works; statistics ≤200 ms; coverage/quality ≤300 ms |
| 4 | [plans/phase-4-serialization-detail.md](plans/phase-4-serialization-detail.md) | single JSON encode, detail bundle, index hygiene | bytes unchanged; no repeated detail statement; sources ≤60 ms; detail ≤80 ms |
| 5 | [plans/phase-5-rollout.md](plans/phase-5-rollout.md) | docs, full gate, evidence, canary, rollback | all checks pass; rollback rehearsed; evidence complete |

Phases 1–3 are independent after Phase 0 only if they touch disjoint files. Phase 4 depends on
the query shapes from 1–3. Phase 5 is the only phase allowed to close the plan.

## Stop conditions

Stop and report instead of forcing a phase when:

- the working tree contains uncommitted user work that overlaps the phase;
- a projection cannot be reconciled with the live query;
- a query plan changes to a sequential scan on a national table without an explained reason;
- a change would remove or rename a `/v1` field or change a default;
- a migration cannot be reversed;
- the benchmark host is too noisy to distinguish the change (repeat later; do not tune to a
  single sample);
- a correctness test fails in a way the fallback does not cover.

## Reporting format

After each phase, report:

```text
Phase N: <name>
Status: complete | blocked | waived
Changed: <files/commits>
Correctness: <tests and result>
Performance: <before -> after medians, plan nodes, buffers>
Evidence: <paths>
Gate: <checked items; any waiver and reason>
Next: <phase or decision needed>
```

Do not claim a phase is complete from a single timing sample. Plans, buffers, and repeated
relative comparisons are the evidence.

## Start

Begin with Phase 0. Do not edit API code in Phase 0. When the baseline is recorded, report the
gate and ask for approval to start Phase 1.
