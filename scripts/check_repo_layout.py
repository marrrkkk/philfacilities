"""Assert the repository's structural invariants.

Run from the repository root: ``uv run python scripts/check_repo_layout.py``.
"""

from __future__ import annotations

import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

EXPECTED_APPS = {"api", "ingestion", "website"}
EXPECTED_PACKAGES = {"api-client", "core", "mcp"}


def main() -> int:
    violations: list[str] = []

    apps = (
        {p.name for p in (ROOT / "apps").iterdir() if p.is_dir()}
        if (ROOT / "apps").exists()
        else set()
    )
    if apps != EXPECTED_APPS:
        violations.append(f"apps: expected {sorted(EXPECTED_APPS)}, found {sorted(apps)}")

    packages = (
        {p.name for p in (ROOT / "packages").iterdir() if p.is_dir()}
        if (ROOT / "packages").exists()
        else set()
    )
    if not packages >= EXPECTED_PACKAGES:
        violations.append(f"packages: missing {sorted(EXPECTED_PACKAGES - packages)}")

    for forbidden in ("crates", "Cargo.toml", "Cargo.lock", "target", "rust", "database"):
        if (ROOT / forbidden).exists():
            violations.append(f"root {forbidden} must not exist")

    for required in (
        "apps/ingestion/rust/Cargo.toml",
        "apps/ingestion/rust/Cargo.lock",
        "apps/ingestion/rust/philfacilities-native/Cargo.toml",
        "apps/ingestion/fixtures/synthetic/manifest.json",
    ):
        if not (ROOT / required).exists():
            violations.append(f"missing {required}")

    if violations:
        for line in violations:
            print(line)
        print(f"repository layout: {len(violations)} violation(s)")
        return 1
    print("repository layout: ok (apps: api, ingestion, website; root rust: none)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
