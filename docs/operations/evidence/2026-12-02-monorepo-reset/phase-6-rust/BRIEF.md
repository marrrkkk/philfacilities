# Port brief: EBEIS row normalization (2026-12-02)

## Evidence

- Post-reset profile: `var/reports/monorepo-reset/phase-6/rust/profile-ebeis.json`
- Workload: `rust-anything profile apps/ingestion -- .venv/bin/python scripts/ingest_benchmark.py --workload ebeis --json`
- 19 preserved EBEIS files, 83,218 rows.
- `normalize` = 54% of the profiled stage; `candidate_batch_from_candidates` 33%;
  `clean_text` 6% over ~478k calls; `school_levels` 4% over 83k calls.
- Baseline (post-reset, unprofiled): stage 8.42 s, normalize 5.86 s, wall 15.05 s.

## Contract

- Input: EBEIS HTML table rows (strings, codes, names, levels).
- Output: normalized facility candidate mappings with preserved source values.
- Constraints: leading-zero codes stay strings; source values are never rewritten;
  synthetic/rights/null semantics are unchanged.

## Decision

**Do not port in this phase (rejected with evidence).**

Reasons, each a kill criterion in `05-rust-migration.md` / `phase-6-rust.md`:

1. rust-anything's smallest unit covering `normalize` is
   `philfacilities_ingest/sources/adapters/` — 40 adapters, 14,815 LOC, readiness `caution`.
   Porting that unit violates "one measured unit at a time" and produces an unreviewable diff.
2. The hot leaves identified by the profile (`clean_text`, `school_levels`, `normalise_code`)
   are called through `normalize`; a correct port must batch the whole loop, which the
   coarse unit cannot express without restructuring adapters (out of scope for a Rust phase).
3. No end-to-end win has been demonstrated. The existing native crate already covers the
   measured bulk encoders (canonical JSON/hash, COPY frames, EWKB, HTML tables, PDF, XLSX)
   with parity tests and a Python fallback; extending it requires its own measured case.
4. The profile is cProfile-based and inflates call-heavy Python; the raw numbers are a
   screening signal, not a before/after benchmark.

## Fallback / rollback

Not applicable — no port shipped. The Python path and the existing optional native wrapper
remain unchanged. All native gates pass (`cargo test`, `cargo fmt --check`, `cargo clippy -D warnings`).

## Follow-up

If a later profile isolates a single exported function with a batchable contract and an
end-to-end benchmark shows a real win, bridge it with
`--out "$APP_ROOT/rust/<unit>-rs"` and run the full gate.
