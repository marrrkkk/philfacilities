# Monorepo reset — durable evidence (2026-12-02)

This directory records the durable outcomes of the monorepo reset. Generated command output
lives in `var/reports/monorepo-reset/`; these are the curated results and links.

## Result

- Apps: `apps/website`, `apps/ingestion`, `apps/api` (exactly three).
- Shared code: `packages/core`, `packages/mcp`, `packages/api-client`.
- Rust: `apps/ingestion/rust/` only; no root `crates/`, `Cargo.toml`, `Cargo.lock`, `target/` or `rust/`.
- API contract, database schema, rights decisions and null semantics unchanged.

## Gates

| Gate | Result | Detail |
|---|---|---|
| Baseline checkpoint | pass | `e5c3b835` on `refactor/monorepo-reset` (from `f1e16c8`) |
| Integration suite | pass | 665 passed, 0 skipped (`pytest --require-integration`) |
| Migrations (fresh DB) | pass | head `0037_search_terms_fold`, second upgrade a no-op |
| OpenAPI drift | pass | no diff |
| Import boundaries | pass | `check_import_boundaries.py` |
| Repository layout | pass | `check_repo_layout.py` |
| Markdown links | pass | all local links resolve |
| Cargo test / fmt / clippy | pass | app-local workspace |
| Web lint / typecheck / build | pass | `@philfacilities/website` |
| Heroku-style dry run | pass | alembic heads + API `/healthz` ok |
| Vercel-style dry run | pass | `/` → `/facilities` (307), `/facilities` 200 |
| E2E | formally accepted | 112 passed / 7 failed / 29 skipped on a fresh 22-facility demo with full CI env; same failures at baseline — see [e2e-acceptance.md](e2e-acceptance.md) |
| `just check` | pass | `just 1.59.0` installed; full command facade green |
| G7 fresh worktree | pass with documented deviation | `var/reports/monorepo-reset/phase-7/G7-CLEAN-CHECKOUT.md`: 665 passed / 0 skipped, cargo fmt/clippy/test, pnpm build, links, boundaries, layout all green; fresh `uv sync` blocked by registry timeouts and mypy differs under the reused venv |

## Rust decision

No Rust port shipped. The EBEIS profile found a real hot path (`normalize`, 54% of stage).
A focused `candidate_batch_from_candidates` port was bridged, recorded and reached **226/226 diff**,
but `bench` measured **0.255x** (~4× slower) and `gate` failed clippy; both are kill criteria, so the
generated crate was removed. The existing native crate keeps its Python fallback and all native
gates pass. See `phase-6-rust/BRIEF.md`, `phase-6-rust/profile.json`, and
`../../var/reports/monorepo-reset/phase-6/FINAL-RUST.md`.

## Deviations

- Lockfiles were updated by path-only edits after repeated PyPI timeouts, then validated with
  `uv sync --locked` and `pnpm install --frozen-lockfile`.
- Vercel Root Directory is a dashboard setting and was not changed; the root build filters
  `@philfacilities/website`, which the dry run verified.
- No production deployment was performed.
