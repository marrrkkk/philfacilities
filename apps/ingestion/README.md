# apps/ingestion

Acquisition, parsing, validation, matching, fusion, publication, reports, and app-local native encoders.

## Entry points

- `philfacilities-ingest` (CLI, `philfacilities_ingest.cli:app`)
- `uv run philfacilities-ingest demo load --reset`

## Layout

- `acquisition/` — HTTP, conditional requests, raw storage, manifests, probes, OCR
- `domain/` — identity, matching, fusion, labels, corrections, normalization
- `sources/adapters/` — one adapter per source (`parse → validate → normalize`)
- `sources/connectors/`, `sources/registry.py`, `sources/catalog.py` — acquisition metadata
- `pipeline/` — releases, staging, canonical writes, geography, statistics, replay
- `reporting/` — source reports, inventory, rebuild reports
- `commands/` — Typer command bodies grouped by domain
- `native.py` — optional wrapper over the Rust extension with a pure-Python fallback
- `rust/` — app-local Cargo workspace (`cargo test --manifest-path apps/ingestion/rust/Cargo.toml --workspace`)
- `fixtures/` — deterministic synthetic fixtures and checksum manifest

## Tests

`uv run pytest apps/ingestion/tests -q`

## Rules

- Folder is `apps/ingestion`; the Python import package remains `philfacilities_ingest` (documented exception).
- Never import `philfacilities_api` or insert a source-specific branch into `pipeline/`.
- Preserve source values and raw releases; missing is not zero; label synthetic data as synthetic.
