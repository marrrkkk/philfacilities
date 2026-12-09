# Appendix: Command map

> **Purpose**: Every command that changes because of the reset, in one table.
> **Rule**: A command that did not change is not repeated. Public commands keep their behavior.
> **Verification**: Run each new command once during Phase 4 and save the output.

## 1. Setup and install

| Before | After |
|---|---|
| `uv sync --all-packages` | `uv sync --all-packages` (unchanged) |
| `pnpm install --frozen-lockfile` | `pnpm install --frozen-lockfile` (unchanged) |
| `just setup` | `just setup` (unchanged) |
| `just install` | `just install` (unchanged) |

## 2. Run

| Before | After |
|---|---|
| `just api` | `just api` (unchanged; still `uvicorn philfacilities_api.main:app`) |
| `just web` | `just website` |
| `pnpm --filter @philfacilities/web dev` | `pnpm --filter @philfacilities/website dev` |
| `pnpm --filter @philfacilities/web start` | `pnpm --filter @philfacilities/website start` |
| `pnpm --filter @philfacilities/web build` | `pnpm --filter @philfacilities/website build` |
| `pnpm dev` | `pnpm dev` (root script now filters `@philfacilities/website`) |
| `just mcp` | `just mcp` (unchanged; package moved, script name stays) |
| `just mcp-http` | `just mcp-http` (unchanged) |

## 3. Migrations and fixtures

| Before | After |
|---|---|
| `uv run alembic -c apps/api/alembic.ini upgrade head` | Unchanged path; migrations import `philfacilities_core` |
| `just migrate` | Unchanged command |
| `just fixtures` | Unchanged command; fixtures now live at `apps/ingestion/fixtures` |
| `uv run philfacilities-ingest demo load --reset` | Unchanged command |
| `database/fixtures/synthetic` | `apps/ingestion/fixtures/synthetic` (internal path) |

Alembic does **not** move. `apps/api` remains the migration runner.

## 4. Tests

| Before | After |
|---|---|
| `uv run pytest apps/ingest/tests -q` | `uv run pytest apps/ingestion/tests -q` |
| `uv run pytest apps/mcp/tests -q` | `uv run pytest packages/mcp/tests -q` |
| `just mcp-test` | `just mcp-test` (recipe now targets `packages/mcp/tests`) |
| `uv run pytest` | Unchanged command; `testpaths` updated |
| `uv run pytest --require-integration` | Unchanged command |
| `pnpm --filter @philfacilities/web test:e2e` | `pnpm --filter @philfacilities/website test:e2e` |
| `just e2e` | Unchanged recipe; filter updated |
| `pnpm lint` / `pnpm typecheck` / `pnpm build` | Unchanged wrappers; filters updated |

## 5. Native / Rust

| Before | After |
|---|---|
| `cargo test --manifest-path crates/philfacilities-native/Cargo.toml` | `cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace` |
| `just native-test` | Unchanged recipe; new manifest path |
| `uv run --group native maturin develop --release --manifest-path crates/philfacilities-native/Cargo.toml --features python` | `uv run --group native maturin develop --release --manifest-path apps/ingestion/rust/philfacilities-native/Cargo.toml --features python` |
| `just native-build` | Unchanged recipe; new manifest path |
| `cargo build` at root | `cargo build --manifest-path apps/ingestion/rust/Cargo.toml` |
| `cargo test` at root | `cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace` |

New rust-anything commands:

```bash
rust-anything analyze apps/ingestion --lang python --json -o var/reports/.../analyze-ingestion.json
rust-anything profile apps/ingestion -- uv run python apps/ingestion/scripts/ingest_benchmark.py --workload ebeis --json
APP_ROOT="$PWD/apps/ingestion"
rust-anything bridge "$APP_ROOT" <unit> --end-state bindings --out "$APP_ROOT/rust/<unit>-rs"
rust-anything record apps/ingestion/rust/<unit>-rs --from-tests -- uv run pytest apps/ingestion/tests/<test>.py -q
rust-anything build apps/ingestion/rust/<unit>-rs
rust-anything diff  apps/ingestion/rust/<unit>-rs
rust-anything bench apps/ingestion/rust/<unit>-rs --json
rust-anything gate  apps/ingestion/rust/<unit>-rs
rust-anything enable  apps/ingestion/rust/<unit>-rs
rust-anything disable apps/ingestion/rust/<unit>-rs
rust-anything report  apps/ingestion/rust/<unit>-rs
```

## 6. Benchmarks and audits

| Before | After |
|---|---|
| `uv run python scripts/api_benchmark.py` | `uv run python apps/api/scripts/api_benchmark.py` |
| `just benchmark-api` | Unchanged recipe; new script path |
| `uv run python scripts/api_dx_audit.py` | `uv run python apps/api/scripts/api_dx_audit.py` |
| `uv run python scripts/api_probe.py` | `uv run python apps/api/scripts/api_probe.py` |
| `uv run python scripts/capture_api_examples.py` | `uv run python apps/api/scripts/capture_api_examples.py` |
| `uv run python scripts/ingest_benchmark.py` | `uv run python apps/ingestion/scripts/ingest_benchmark.py` |
| `just benchmark-ingest` | New recipe for the ingestion benchmark |
| `uv run python scripts/parser_parity.py` | `uv run python apps/ingestion/scripts/parser_parity.py` |
| `uv run python scripts/generate_data_reports.py` | `uv run python apps/ingestion/scripts/generate_data_reports.py` |
| `scripts/refresh_approved_sources.sh` | `apps/ingestion/scripts/refresh_approved_sources.sh` |
| `uv run python scripts/check_markdown_links.py` | Unchanged path |
| none | `uv run python scripts/check_import_boundaries.py` |
| none | `uv run python scripts/check_repo_layout.py` |

## 7. OpenAPI and generated types

| Before | After |
|---|---|
| `just openapi-export` | Unchanged command; output path unchanged |
| `just typegen` | Unchanged command |
| `pnpm typegen` | Unchanged command |
| `pnpm --filter @philfacilities/api-client generate` | Unchanged |

The API import package did not move, so the OpenAPI generation command is unchanged.

## 8. Lint, typecheck, build, check

| Before | After |
|---|---|
| `uv run ruff check .` | Unchanged (exclude updated to `apps/website`) |
| `uv run ruff format --check .` | Unchanged |
| `uv run mypy` | Unchanged command; file list updated |
| `just lint` | Unchanged recipe |
| `just typecheck` | Unchanged recipe |
| `just build` | Unchanged recipe |
| `just check` | Unchanged recipe; now also runs layout and boundary checks |
| `pnpm lint` | Unchanged wrapper |
| `pnpm typecheck` | Unchanged wrapper |
| `pnpm build` | Unchanged wrapper |

## 9. Deployment and operations

| Before | After |
|---|---|
| `alembic -c apps/api/alembic.ini upgrade head` | Unchanged path |
| `scripts/build_public_projection.py` | Unchanged path; Alembic path unchanged |
| `scripts/verify_public_projection.py` | Unchanged path |
| `scripts/publish_deploy.sh` | Unchanged path |
| `scripts/smoke_check.sh` | Unchanged path |
| `scripts/db_*.sh` | Unchanged path |
| Vercel project root `/` | Unchanged: root stays `/`, build filters `@philfacilities/website` |
| Heroku `Procfile` process | Unchanged |

## 10. CI

| Before | After |
|---|---|
| Workflow paths `apps/web`, `apps/ingest`, `apps/mcp` | `apps/website`, `apps/ingestion`, `packages/mcp` |
| `path: apps/web/playwright-report` | `path: apps/website/playwright-report` |
| `cargo test --manifest-path crates/...` | `cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace` |
| No native job | `native` job required by `ci-ok` |
| No layout/boundary checks | `quality` job runs both |

## 11. Documentation commands

Every command block in these files must be updated and tested:

```text
README.md
AGENTS.md
CONTRIBUTING.md
docs/README.md
docs/getting-started.md
docs/testing.md
docs/architecture.md
docs/ingestion.md
docs/adding-a-source.md
docs/api.md
docs/web.md
docs/operations/hosting-heroku-vercel.md
docs/operations/evidence/README.md (only if it lists current commands)
```

Historical ADRs and dated evidence keep their commands. Do not rewrite a measurement.

## 12. Command verification checklist

For each new command:

- [ ] It runs from the repository root.
- [ ] It uses a path that exists after the reset.
- [ ] It does not require an app package that is not a declared dependency.
- [ ] It works without the native extension (unless it is explicitly the native command).
- [ ] It is documented in the app README and the relevant guide.
- [ ] It is used by `just`, CI, or both.
