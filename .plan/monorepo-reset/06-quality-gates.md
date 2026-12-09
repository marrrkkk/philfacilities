# 06: Quality gates

> **Purpose**: Define the evidence required to call a phase complete.
> **Rule**: A phase is not complete because tests "mostly" pass. Integration tests must run, not
> skip. A Rust port is not complete until `rust-anything gate` passes.

## 1. Gate matrix

| Gate | After phase | Must show |
|---|---|---|
| G0 Baseline | 0 | Clean checkpoint, baseline commands recorded, toolchain verified |
| G1 Structure | 1 | Three apps, no root crates, path-only diff, all tests pass |
| G2 Core | 2 | Zero ingestion->API imports, migrations run, API contract unchanged |
| G3 Boundaries | 3 | Import-boundary check passes, tests live with owners |
| G4 Conventions | 4 | Naming/placement audit, docs links resolve, commands work |
| G5 Delivery | 5 | CI green, native build, deployment dry runs |
| G6 Rust | 6 (per unit) | Gate N/N, benchmark, parity, fallback, evidence |
| G7 Final | 7 | Full clean-checkout verification and no leftovers |

## 2. Baseline commands (G0)

Run and save output under `var/reports/monorepo-reset/phase-0/`:

```bash
git rev-parse HEAD
git status --short
git diff --stat

uv sync --all-packages
pnpm install --frozen-lockfile

uv run ruff check .
uv run ruff format --check .
uv run mypy
uv run pytest
uv run pytest --require-integration

pnpm lint
pnpm typecheck
pnpm build
pnpm --filter @philfacilities/web test:e2e

cargo test --manifest-path crates/philfacilities-native/Cargo.toml

uv run python scripts/check_markdown_links.py
rust-anything --version
rust-anything doctor
```

If the database is available, also save:

```bash
uv run python scripts/ingest_benchmark.py --workload ebeis --json
uv run python scripts/api_benchmark.py --samples 20 --warmup 2 --json
```

The current tree may already have failures from the in-progress refactor. Record them; do not hide
them. The baseline is the comparison point, not a claim that everything is green before the reset.

## 3. Structural invariants (G1 and G7)

These are the checks that prove the requested layout. They can be a shell block in CI or a
`tests/repo/test_repository_layout.py` test.

```bash
# Exactly three apps.
test -d apps/website
test -d apps/ingestion
test -d apps/api
test "$(find apps -mindepth 1 -maxdepth 1 -type d | wc -l)" -eq 3

# No root crates.
test ! -e crates
test ! -e Cargo.toml
test ! -e Cargo.lock
test ! -e target

# Rust is app-local.
test -f apps/ingestion/rust/Cargo.toml
test -d apps/ingestion/rust/philfacilities-native

# The old names are gone from live code.
test ! -d apps/web
test ! -d apps/ingest
test ! -d apps/mcp

# Packages exist.
test -d packages/core
test -d packages/mcp
test -d packages/api-client

# No app imports another app (the boundary script is authoritative).
uv run python scripts/check_import_boundaries.py
```

Expected outputs:

```text
apps: api, ingestion, website
root rust: none
crates: none
import boundaries: ok
```

## 4. Import-boundary gate (G2/G3)

`scripts/check_import_boundaries.py` must check at least:

- `apps/ingestion/**` contains no `from philfacilities_api` or `import philfacilities_api`;
- `apps/api/**` contains no `from philfacilities_ingest` or `import philfacilities_ingest`;
- `apps/website/**` contains no Python import or `sqlalchemy` / `psycopg`;
- `packages/core/philfacilities_core/domain/**` contains no `sqlalchemy`, `fastapi`, `typer`,
  `httpx`, or app imports;
- `packages/core/**` contains no app imports;
- `packages/mcp/**` contains no app imports, `sqlalchemy`, or `psycopg`;
- no new `apps/<app>` -> `apps/<other>` import path appears.

The script should print every violation with `file:line` and exit non-zero. A test in
`tests/repo/test_import_boundaries.py` runs it so a contributor cannot forget.

## 5. API contract gate

The public contract must not change during structural phases.

```bash
just openapi-export
git diff --exit-code -- packages/api-client/openapi.json packages/api-client/src/schema.ts

uv run pytest apps/api/tests/contract/test_api_contract.py -q
uv run pytest --require-integration -q
```

Expected: no OpenAPI/schema diff, contract tests pass. If a path move changes a route, stop; the
public URLs are not part of the move.

For Phase 2, additionally compare a response fixture before and after:

```bash
curl -s http://127.0.0.1:8010/v1/facilities?limit=1 > var/reports/monorepo-reset/phase-2/before.json
# move modules, restart, then
curl -s http://127.0.0.1:8010/v1/facilities?limit=1 > var/reports/monorepo-reset/phase-2/after.json
diff -u var/reports/monorepo-reset/phase-2/before.json \
        var/reports/monorepo-reset/phase-2/after.json
```

Exclude volatile request IDs/timestamps or normalize them before diffing.

## 6. Database and migration gate (G2)

Run against a fresh test/bench database, never the working database:

```bash
DATABASE_URL=postgresql+psycopg://philfacilities:philfacilities@localhost:54330/philfacilities_test \
  uv run alembic -c apps/api/alembic.ini upgrade head

uv run pytest --require-integration -q
```

Also verify:

- `alembic current` reports the expected head;
- a second `upgrade head` is a no-op;
- the golden replay test (`apps/ingestion/tests/test_golden_replay.py`) produces the same counts and
  hash as before;
- the publication gate tests still pass.

Do not run `downgrade` against a database that contains real data. Use a throwaway database.

## 7. Ingestion behavioral gate

```bash
uv run pytest apps/ingestion/tests -q
uv run pytest --require-integration -q

# When native is built:
cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace
uv run --group native maturin develop --release \
  --manifest-path apps/ingestion/rust/philfacilities-native/Cargo.toml --features python

uv run python apps/ingestion/scripts/parser_parity.py --parser all --limit 2
uv run pytest apps/ingestion/tests/test_native_bridge.py apps/ingestion/tests/test_native_parsers.py -q
```

The parity script must exit zero. A parity mismatch blocks the port; do not wire the native reader
into an adapter.

## 8. Website gate

```bash
pnpm --filter @philfacilities/website lint
pnpm --filter @philfacilities/website typecheck
pnpm --filter @philfacilities/website build
pnpm --filter @philfacilities/website test:e2e

# If the app name changes, the root scripts must still work:
pnpm lint
pnpm typecheck
pnpm build
```

The public URL remains `/facilities`; verify the root redirect and the same-origin API proxy after
the folder/package rename.

## 9. Documentation gate

```bash
uv run python scripts/check_markdown_links.py
```

Expected:

```text
checked N local links
all local markdown links resolve
```

Also run a stale-path audit for live files:

```bash
grep -RIn --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.venv \
  --exclude-dir=target --exclude-dir=var \
  -E 'apps/(web|ingest|mcp)/|crates/philfacilities-native' \
  README.md AGENTS.md docs justfile pyproject.toml package.json pnpm-workspace.yaml .github
```

Historical ADRs and dated evidence may contain old paths. Mark them as historical rather than
rewriting measurements. Live guides, commands, CI, and code must be clean.

## 10. CI gate (G5)

Required jobs after the reset:

| Job | Checks |
|---|---|
| `quality` | Ruff lint/format, mypy, Markdown links, import boundaries |
| `python-tests` | Full suite with `--require-integration` on Python 3.12 and 3.14; coverage floor on 3.12 |
| `native` | `cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace`; maturin build |
| `web` | Generated client drift, ESLint, TypeScript, production build |
| `e2e` | Migrations from `apps/api/alembic.ini`, synthetic demo, Playwright |
| `ci-ok` | Aggregate required check |

Caching:

- uv cache via `astral-sh/setup-uv`;
- pnpm cache via `actions/setup-node`;
- Cargo cache keyed on `apps/ingestion/rust/Cargo.lock` and the crate manifests.

Path filters must use the new directories. A workflow that still references `apps/web`,
`apps/ingest`, `apps/mcp`, or `crates/` is a failure.

## 11. Deployment gate (G5)

Heroku:

- `Procfile` still starts `uvicorn philfacilities_api.main:app`.
- `bin/post_compile` builds the website/API as before, with updated paths.
- Migration command uses `apps/api/alembic.ini` and imports `philfacilities_core` models.
- Publish workflow uses updated projection script paths.
- `scripts/build_public_projection.py` and `apps/ingestion/scripts/ingest_benchmark.py` use the new
  Alembic path.

Vercel:

- Vercel project root stays `/`; the root build filters `@philfacilities/website`.
- Build command and output directory still work.
- The `/facilities` mount and API proxy are unchanged.

Dry-run evidence:

```bash
# From a clean worktree:
uv sync --all-packages
pnpm install --frozen-lockfile
uv run alembic -c apps/api/alembic.ini upgrade head
uv run philfacilities-ingest demo load --reset
pnpm build
scripts/smoke_check.sh
```

Do not deploy to production as part of the reset without explicit approval.

## 12. Rust gate (G6)

Per unit:

```bash
rust-anything build apps/<app>/rust/<crate>
rust-anything diff  apps/<app>/rust/<crate>   # N/N
rust-anything bench apps/<app>/rust/<crate>   # not slower
rust-anything gate  apps/<app>/rust/<crate>   # pass
```

Plus:

```bash
uv run pytest --require-integration -q                    # native enabled
# Fallback: run with the extension absent so HAS_NATIVE=False.
uv run pytest -q
uv run python apps/ingestion/scripts/parser_parity.py --parser all --limit 2
```

Record the output in the evidence folder. A `gate` pass without an end-to-end benchmark is not
enough to ship.

## 13. Final clean-checkout gate (G7)

From a fresh clone/worktree:

```bash
git status --short                     # must be clean
uv sync --all-packages
pnpm install --frozen-lockfile
just check
uv run pytest --require-integration
cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace
pnpm --filter @philfacilities/website test:e2e
uv run python scripts/check_markdown_links.py
uv run python scripts/check_import_boundaries.py
```

Then run the structural invariants in section 3. Save the output as the final evidence.

## 14. Definition of done

A phase is done when:

- its exit gate commands pass;
- the output is saved;
- the relevant docs are updated in the same change;
- no new TODO or temporary path remains;
- the diff is reviewable against the phase's stated change type.

The whole reset is done when the definition in [README.md](README.md) is true and the final
clean-checkout gate passes.
