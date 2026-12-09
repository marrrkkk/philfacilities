# Performance, dead code, architecture, property tests — design

**Status:** approved by the session goal directive ("start now, do not stop to ask").
**Date:** 2026-12-10. **Branch context:** `refactor/monorepo-reset` has a large
uncommitted working tree (prior perf + split work). Nothing here reverts or
commits that work; every slice lands on top and is independently verifiable.

## Intent

Make the registry materially faster where it is measurably slow, delete code
that is provably unused, split files that mix unrelated jobs, remove hardcoded
values that belong to an existing owner module, turn every mined past bug fix
into a property test, and list the codebase's implicit invariants with a
proof (test) or a counterexample for each.

## Approaches considered

1. **Big-bang rewrite** (new framework / Rust everywhere). Rejected: provenance,
   rights-gate, and null-semantics invariants in `docs/README.md` are load-bearing
   and easy to break silently; the dirty tree makes a rewrite unreviewable.
2. **Measured incremental slices (chosen).** Baseline → profile → fix the proven
   hotspot → delete verified dead code → split by responsibility behind existing
   import paths → centralize hardcoded values in their existing owner → pin
   invariants with property tests. Each slice ends with the repo's own gates.
3. **Tooling only** (formatter/linter rules). Rejected: delivers no speed and
   no deletion by itself.

## Sub-projects, in order

1. **Portability + baselines.** Fix Windows-blocking imports so the full suite
   collects everywhere; record benchmark baselines under `var/reports/`.
2. **Dead code.** `ruff` unused checks + `vulture`; delete only grep-verified
   unused definitions. Dynamic/string references count as uses.
3. **Performance.** Profile first (`cProfile` on ingest stages, existing API
   benchmark against a local DB when available). Target algorithmic wins
   (blocking, dict/set indexes, fewer queries), not micro-tuning guesses.
   "100×" is claimed per-workload with before/after numbers, never globally.
4. **File splits.** Files over ~600 lines of hand-written code split by job
   (not by line count); old import paths keep working via re-exports.
   Generated files (`packages/api-client/src/schema.ts`) and pure data tables
   are exempt unless a split is mechanical and safe.
5. **Hardcoded values.** Magic strings/numbers move to the existing owner:
   `taxonomy.py`, `rights.py`, `contracts.py`, or `config.py`. No second
   source of truth (AGENTS.md rule 8).
6. **Property tests + invariants.** Mine `git log` fix commits; each becomes a
   property test (Hypothesis, added to the dev group) plus an entry in
   `docs/invariants.md` marked PROVEN (test), COUNTEREXAMPLE (failing case +
   fix), or OPEN.

## Constraints (non-negotiable, from AGENTS.md)

Preserve source values/raw releases; publish only after rights decision; keep
missing ≠ zero/false/closed; preserve PSGC leading zeros; never auto-merge
ambiguous records; registry presence ≠ operational status; no fabricated
records; OpenAPI/taxonomy/rights are the single sources of truth.

## Definition of done per slice

Failing test watched failing → minimal fix → full relevant suite green →
benchmark delta recorded where perf is claimed → docs updated in same change.
