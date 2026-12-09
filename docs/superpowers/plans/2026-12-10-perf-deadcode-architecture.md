# Perf / dead-code / architecture / property-tests Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Measurably faster hot paths, zero verified-dead code, responsibility-sized files, no hardcoded values outside their owner module, every mined bug fix pinned by a property test, every implicit invariant proven or counterexemplified.

**Architecture:** Incremental slices on the dirty `refactor/monorepo-reset` tree. Python 3.12–3.14 workspace (`apps/api`, `apps/ingestion`, `packages/core`, `packages/mcp`), Next.js website, optional Rust native extension with pure-Python fallback.

**Tech Stack:** uv, pytest, ruff, Hypothesis (dev), cProfile, existing `api_benchmark.py` / `ingest_benchmark.py`.

**Spec:** docs/superpowers/specs/2026-12-10-perf-deadcode-architecture-design.md

## Global Constraints

- Preserve source values, raw releases, provenance; missing ≠ zero/false/closed.
- PSGC codes are strings; leading zeros preserved. Coordinate precision travels with the point.
- Never auto-merge ambiguous records; name similarity alone is never identity.
- Publish only after recorded rights decision; `taxonomy.py`/`rights.py` own vocabularies.
- Synthetic data labelled synthetic; generated reports go to `var/reports/`.
- Broken repo `.venv` (Unix `lib64` symlink) is never deleted; use `UV_PROJECT_ENVIRONMENT` pointing at an isolated venv.

## Review Focus

- Windows import of Unix-only stdlib (`resource`) kills collection for 26 modules — pin importability.
- Splits must not break re-exported import paths used by CLI/tests/scripts (grep before moving).
- Perf claims require same-machine before/after on the same workload; API benchmark needs a live DB.
- Property tests must seed-deterministically fail on the pre-fix code where a bug is claimed.
- Dirty-tree files (untracked splits, modified perf work) are user work: never revert or overwrite blindly.

---

### Task 1: Platform-portable peak-RSS helper

**Files:**
- Create: `apps/ingestion/philfacilities_ingest/platform.py`
- Modify: `apps/ingestion/philfacilities_ingest/pipeline/runner.py:11,853`
- Modify: `apps/ingestion/scripts/ingest_benchmark.py:35,60`, `apps/ingestion/scripts/parser_parity.py:18,328`
- Test: `apps/ingestion/tests/test_platform.py`

**Interfaces:**
- Produces: `peak_rss_mb() -> float | None` — MiB peak RSS where the platform exposes it, else `None`.

- [ ] Step 1: Write failing test importing `philfacilities_ingest.pipeline.runner` and calling `peak_rss_mb()`; expect float or None, never ImportError.
- [ ] Step 2: Run it; expect FAIL (ModuleNotFoundError: resource) on Windows.
- [ ] Step 3: Implement guarded helper; route runner + both scripts through it.
- [ ] Step 4: Run test + `pytest --collect-only` for the previously blocked modules; expect green.
- [ ] Step 5: Commit slice only if user asks (tree is dirty with prior work).

### Task 2: Baselines

**Files:**
- Create: `var/reports/perf-baseline-2026-12-10.md` (generated, uncommitted)
- Test: existing suites only.

- [ ] Step 1: `pytest --collect-only -q` counts; `ruff check` statistics.
- [ ] Step 2: cProfile the top pure-Python stages (matching group/resolve, fusion choose, campus discovery, search-term expansion) on synthetic in-memory inputs.
- [ ] Step 3: Record numbers; pick the single hottest algorithmic hotspot for Task 4.

### Task 3: Dead code deletion

**Files:**
- Modify: paths reported by `vulture` + extended `ruff` (F401/F811/F841), grep-verified.
- Test: full unit suite after each deletion batch.

- [ ] Step 1: Run vulture over `apps packages` Python sources; grep every candidate across tests/config/string refs.
- [ ] Step 2: Delete verified-unused definitions only; run suite.
- [ ] Step 3: Record deleted lines in `var/reports/`.

### Task 4: Hotspot speedup (measured)

**Files:**
- Modify: the one profile-proven hotspot from Task 2 (candidate areas: `domain/matching.py`, `pipeline/aggregation.py`, `domain/campus_discovery.py`, `services/search_query.py`).
- Test: existing behavior tests for that module + a benchmark assert in `var/reports/`.

- [ ] Step 1: Write benchmark script under `var/reports/` measuring current code on a fixed synthetic workload.
- [ ] Step 2: Run baseline. Step 3: Apply algorithmic fix (blocking/index/batch query). Step 4: Re-run; record ratio. Step 5: Full relevant tests green.

### Task 5: Split oversized files by responsibility

**Files:**
- Candidates (>1400 lines hand-written): `reporting/rebuild_reports.py` (3582), `pipeline/aggregation.py` (2159), `pipeline/canonical.py` (2142), `domain/matching.py` (1972), `domain/campus.py` (1789).
- Exempt: generated `packages/api-client/src/schema.ts`; data-table `sources/registry_data.py` unless mechanical.

- [ ] Step 1: For the chosen file, list top-level functions by job; grep importers.
- [ ] Step 2: Move cohesive groups to sibling modules; re-export from the original module.
- [ ] Step 3: Run import-boundary + layout checks and the module's tests.
- [ ] Step 4: Repeat per file only when the previous split stayed green.

### Task 6: Hardcoded values to owners

- [ ] Step 1: Scan for magic thresholds/URLs/status strings duplicated across modules.
- [ ] Step 2: Move each to `taxonomy.py` / `rights.py` / `contracts.py` / `config.py`; update callers; no new source of truth.

### Task 7: Property tests from mined bug fixes + invariants register

**Files:**
- Create: `docs/invariants.md`
- Test: `apps/ingestion/tests/test_properties.py`, `apps/api/tests/...` or nearest owner tests; add `hypothesis` to dev group in root `pyproject.toml`.

- [ ] Step 1: Mine `git log --grep=fix` + fix-commit diffs (exports/304 #18, display-name normalization, publication review findings, DISTINCT ON public-set #perf, PSGC leading zeros, missing≠zero).
- [ ] Step 2: For each, write a Hypothesis property; run against current code.
- [ ] Step 3: Record PROVEN / COUNTEREXAMPLE (with input) / OPEN in `docs/invariants.md`; fix counterexamples in the owning module with the property as the failing test.
- [ ] Step 4: Full suite + `just check` equivalents green.
