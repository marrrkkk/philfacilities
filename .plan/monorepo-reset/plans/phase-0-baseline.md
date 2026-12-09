# Phase 0 — Baseline and checkpoint

> **Goal** — Make the current tree reproducible, measurable, and safe to change.
> **Change type** — None. This phase writes reports and a checkpoint, not source moves.
> **Depends on** — Nothing.
> **Exit gate** — A clean checkpoint, baseline evidence, and a recorded toolchain.

## 1. Preconditions

- Read [../README.md](../README.md), [../01-audit.md](../01-audit.md), and
  [../04-migration-plan.md](../04-migration-plan.md).
- Confirm the current working tree is the one the user wants to keep. It contains a large in-progress
  refactor; do not discard it.
- Confirm Docker, `uv`, `pnpm`, Python 3.12–3.14, Node 22+, and a Rust toolchain are available.

## 2. Checkpoint the working tree

```bash
git status --porcelain=v1 | wc -l
git rev-parse HEAD
git switch -c refactor/monorepo-reset
```

If the tree is dirty (it currently is), choose one option with the user's explicit approval:

**Option A — checkpoint commit (recommended):**

```bash
git add -A
git commit -m "chore: checkpoint workspace before monorepo reset"
```

**Option B — stash:**

```bash
git stash push -u -m "pre-monorepo-reset checkpoint"
```

Do not use `git clean`, `git reset --hard`, or `git checkout -- .` before the checkpoint exists.
Record the checkpoint hash:

```bash
git rev-parse HEAD > var/reports/monorepo-reset/phase-0/checkpoint-commit.txt
```

If the user does not approve either option, stop. A dirty tree cannot be safely restructured.

## 3. Verify the toolchain

```bash
mkdir -p var/reports/monorepo-reset/phase-0

rust-anything --version | tee var/reports/monorepo-reset/phase-0/rust-anything-version.txt
rust-anything doctor | tee var/reports/monorepo-reset/phase-0/rust-anything-doctor.txt

python3 --version
node --version
pnpm --version
cargo --version
uv --version
```

Expected: `rust-anything 5.1.0`, OpenCode MCP and skill `ok`, Cargo/Node/Python/cc available. Other
language runtimes may be missing; they are not required.

## 4. Install the workspaces

```bash
uv sync --all-packages 2>&1 | tee var/reports/monorepo-reset/phase-0/uv-sync.txt
pnpm install --frozen-lockfile 2>&1 | tee var/reports/monorepo-reset/phase-0/pnpm-install.txt
```

If `pnpm install --frozen-lockfile` fails because the current working tree already changed
dependencies, record the failure and use `pnpm install` only after confirming the lockfile change is
intended. Do not silently regenerate a lockfile during a baseline.

## 5. Baseline checks

Run each command and save output. Do not stop at the first failure; the point is to know the starting
state.

```bash
uv run ruff check . 2>&1 | tee var/reports/monorepo-reset/phase-0/ruff-check.txt
uv run ruff format --check . 2>&1 | tee var/reports/monorepo-reset/phase-0/ruff-format.txt
uv run mypy 2>&1 | tee var/reports/monorepo-reset/phase-0/mypy.txt
uv run pytest 2>&1 | tee var/reports/monorepo-reset/phase-0/pytest.txt
uv run pytest --require-integration 2>&1 | tee var/reports/monorepo-reset/phase-0/pytest-integration.txt

pnpm lint 2>&1 | tee var/reports/monorepo-reset/phase-0/pnpm-lint.txt
pnpm typecheck 2>&1 | tee var/reports/monorepo-reset/phase-0/pnpm-typecheck.txt
pnpm build 2>&1 | tee var/reports/monorepo-reset/phase-0/pnpm-build.txt
pnpm --filter @philfacilities/web test:e2e 2>&1 | tee var/reports/monorepo-reset/phase-0/pnpm-e2e.txt

cargo test --manifest-path crates/philfacilities-native/Cargo.toml 2>&1 \
  | tee var/reports/monorepo-reset/phase-0/native-tests.txt

uv run python scripts/check_markdown_links.py 2>&1 \
  | tee var/reports/monorepo-reset/phase-0/markdown-links.txt
```

If the test database is not running:

```bash
docker compose -f infra/compose.yaml --profile test up -d test-db
```

Integration tests must actually run. A green run with `--require-integration` skipped is a failed
baseline.

## 6. Baseline performance

Only run destructive workloads against a `_bench` or `_test` database. Read the safety notes in
`scripts/ingest_benchmark.py` first.

```bash
# Read-only parse benchmark; requires preserved raw artifacts.
uv run python scripts/ingest_benchmark.py --workload ebeis --json \
  2>&1 | tee var/reports/monorepo-reset/phase-0/ingest-ebeis.json

# Optional if OSM/PhilHealth raw artifacts are present.
uv run python scripts/ingest_benchmark.py --workload osm --json \
  2>&1 | tee var/reports/monorepo-reset/phase-0/ingest-osm.json

# API benchmark; requires a running API and the local database.
uv run python scripts/api_benchmark.py --samples 20 --warmup 2 --json \
  2>&1 | tee var/reports/monorepo-reset/phase-0/api-benchmark.json
```

If the data or API is unavailable, write a short note explaining what could not be measured. Do not
invent numbers.

## 7. Analyze the Rust surface

```bash
mkdir -p var/reports/monorepo-reset/phase-0/rust

rust-anything analyze apps/ingest --lang python --json \
  -o var/reports/monorepo-reset/phase-0/rust/analyze-ingestion.json

rust-anything analyze apps/api --lang python --json \
  -o var/reports/monorepo-reset/phase-0/rust/analyze-api.json
```

Save the human-readable summary too, if useful:

```bash
rust-anything analyze apps/ingest --lang python \
  -o var/reports/monorepo-reset/phase-0/rust/analyze-ingestion.md
```

Record the top units, the `blocked` reasons, and the tests-importing-package counts. Do not select a
port in this phase; Phase 6 does that after a real profile.

## 8. Inventory the tree and imports

```bash
git status --short > var/reports/monorepo-reset/phase-0/git-status.txt
git diff --stat > var/reports/monorepo-reset/phase-0/git-diff-stat.txt

find apps -maxdepth 2 -type d | sort > var/reports/monorepo-reset/phase-0/app-dirs.txt
find crates -maxdepth 3 -type d | sort > var/reports/monorepo-reset/phase-0/crate-dirs.txt

grep -RIn --include='*.py' -E 'philfacilities_api' apps/ingest \
  > var/reports/monorepo-reset/phase-0/ingest-to-api-imports.txt
grep -RIn --include='*.py' -E 'philfacilities_ingest' apps/api \
  > var/reports/monorepo-reset/phase-0/api-to-ingest-imports.txt

grep -RIn --exclude-dir=.git --exclude-dir=node_modules --exclude-dir=.venv \
  --exclude-dir=target -E 'apps/(web|ingest|mcp)/|crates/philfacilities-native' \
  README.md AGENTS.md docs justfile pyproject.toml package.json pnpm-workspace.yaml .github \
  > var/reports/monorepo-reset/phase-0/stale-path-references.txt
```

Expected: ingestion->API has 93 import sites; API->ingestion has zero. If the counts differ
substantially, update the audit before continuing.

## 9. Draft the ADRs

Copy the drafts from [../appendices/adr-drafts.md](../appendices/adr-drafts.md) into working notes.
Do not add them to `docs/decisions/` until Phase 1/2, when the paths exist.

## 10. Acceptance gate

```bash
test -f var/reports/monorepo-reset/phase-0/checkpoint-commit.txt
test -f var/reports/monorepo-reset/phase-0/pytest-integration.txt
test -f var/reports/monorepo-reset/phase-0/rust-anything-version.txt
test -f var/reports/monorepo-reset/phase-0/rust/analyze-ingestion.json
test -f var/reports/monorepo-reset/phase-0/rust/analyze-api.json
```

Record a one-paragraph baseline summary in `var/reports/monorepo-reset/phase-0/README.md`:

- checkpoint hash;
- what passed;
- what failed before the reset;
- what could not be measured;
- the top Rust candidates to profile later.

## 11. Rollback

There is no source change to roll back. If the checkpoint commit was wrong, use `git revert` or
restore the stash only after confirming the user's intent.

## 12. Do not

- Do not move files in this phase.
- Do not regenerate the OpenAPI document or lockfiles.
- Do not run `git clean`.
- Do not run a destructive ingestion workload against the working database.
- Do not start a Rust port.
