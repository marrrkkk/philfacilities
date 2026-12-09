# 0013 — Rust only for measured hot paths

- **Status:** Accepted
- **Date:** 2026-12-02

### Context

The repository already has a successful optional native extension (`philfacilities-native`) for
canonical JSON/hash, PostgreSQL COPY frames, EWKB, UUIDv7, GeoParquet, XLSX, HTML tables, and PDF
helpers. It has a pure-Python fallback and parity tests.

Ingestion still takes minutes for large sources (573 s for an 83,218-row EBEIS load, 914.8 s for a
100,772-row OSM load). API search p95 is 1,271 ms, but that is likely dominated by PostgreSQL, not
Python. A broad Rust rewrite would add risk to the data-integrity, rights, and publication rules that
are the product.

The request is explicit: use rust-anything to migrate only code that is slow.

### Decision

Rust is used only for a unit that passes all of these:

1. CPU-bound, not I/O- or database-bound.
2. Deterministic, or with a pinned clock/randomness.
3. Called in a hot loop or over a large batch.
4. At least 20% of a measured stage or p95 (10% of total ingestion wall time), or at least 2x faster
   in isolation for a batch unit.
5. A simple value contract or a small generated wrapper.
6. Tests or recorded cases covering edge cases.
7. A practical Python fallback.

The workflow is:

```text
profile -> brief -> bridge -> record -> port src/port.rs -> build -> diff -> bench -> gate
        -> integrate behind native flag -> parity -> end-to-end benchmark -> evidence
```

Rules:

- `rust-anything analyze` runs per app, never `--whole-app`.
- `bridge` always uses `--out apps/<app>/rust/<crate>`. The default root `rust/` is forbidden.
- `diff` must be N/N. `gate` must pass.
- The port must not be slower on the recorded cases or the end-to-end workload.
- The Python implementation stays for at least one release. `enable`/`disable` or the existing
  try/except native wrapper must restore it.
- No `unsafe` without isolation, a `// SAFETY:` comment, and explicit review.
- Do not port FastAPI, SQLAlchemy, PostgreSQL, migrations, HTTP acquisition, the rights/publication
  gate, identity/merge decisions, Pydantic contract models, the website, or the MCP server.
- A rejected port with evidence is a success.

### Consequences

Positive:

- Performance work is justified by measurements, not enthusiasm.
- The data-integrity and rights paths stay in the language and tests where they are understood.
- The existing native fallback pattern is reused, so a build failure is not an outage.
- Rust output stays inside the app, keeping the root clean.

Negative and costs:

- Profiling, recording, and parity work take longer than a speculative rewrite.
- The Python and Rust paths must both be maintained until retirement.
- A port that only wins in a microbenchmark is rejected, which can feel slow.
- rust-anything must be installed in the developer/CI environment for the port workflow; the
  generated crate and recording are committed.

### Alternatives considered

- **Rewrite the ingestion pipeline in Rust.** Rejected: most time may be I/O, parsing libraries, or
  database writes; the decision rules would be rewritten for no measured reason.
- **Port the API request path.** Rejected: search latency is likely PostgreSQL planning/execution.
  Profile first; do not port a Python scoring function to fix a database query.
- **Use Rust for the website.** Rejected: Next.js is the product surface and has no measured
  CPU-bound bottleneck that justifies it.
- **Keep everything in Python.** Rejected for the measured bulk paths where the existing native crate
  already proves a parity-tested win is possible.

### References

- [05-rust-migration.md](../../.plan/monorepo-reset/05-rust-migration.md)
- [06-quality-gates.md](../../.plan/monorepo-reset/06-quality-gates.md)
- [Phase 6](../../.plan/monorepo-reset/plans/phase-6-rust.md)
- [Ingestion performance evidence](../operations/evidence/2026-11-16-ingest-performance/README.md)
- [Search improvement evidence](../operations/evidence/2026-11-24-search-improvement/README.md)
