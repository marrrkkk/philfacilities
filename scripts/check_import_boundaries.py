"""Enforce the repository's app/package dependency direction.

Uses the Python AST, not grep, so strings and comments cannot create false positives.
Run from the repository root: ``uv run python scripts/check_import_boundaries.py``.
"""

from __future__ import annotations

import ast
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

APP_PACKAGES = {"philfacilities_api", "philfacilities_ingest", "philfacilities_mcp"}
FORBIDDEN: list[tuple[str, set[str], str]] = [
    (
        "apps/website",
        {"sqlalchemy", "psycopg", *APP_PACKAGES},
        "website must not use Python packages or a database driver",
    ),
    (
        "apps/ingestion",
        {"philfacilities_api", "philfacilities_mcp", "fastapi"},
        "ingestion may only depend on core",
    ),
    (
        "apps/api",
        {"philfacilities_ingest", "philfacilities_mcp"},
        "api must not depend on ingestion",
    ),
    (
        "packages/core/philfacilities_core/domain",
        {"sqlalchemy", "fastapi", "typer", "httpx", *APP_PACKAGES},
        "core.domain must stay ORM-free and app-free",
    ),
    (
        "packages/core",
        {"fastapi", "typer", "alembic", *APP_PACKAGES},
        "core must stay HTTP/CLI/app-free",
    ),
    (
        "packages/mcp",
        {
            "sqlalchemy",
            "psycopg",
            "philfacilities_core",
            "philfacilities_api",
            "philfacilities_ingest",
        },
        "mcp calls the HTTP API only",
    ),
]

# The API co-hosts the MCP HTTP transport. These are the only documented host edges.
ALLOWED_EXCEPTIONS: list[tuple[str, str, str]] = [
    (
        "apps/api/philfacilities_api/main.py",
        "philfacilities_mcp",
        "ADR 0009: API hosts the MCP HTTP transport at /mcp",
    ),
    (
        "apps/api/philfacilities_api/mcp_mount.py",
        "philfacilities_mcp",
        "ADR 0009: thin host for packages/mcp",
    ),
]


def _is_allowed(path: str, module: str) -> bool:
    return any(p == path and m == module for p, m, _ in ALLOWED_EXCEPTIONS)


def _imported_roots(tree: ast.Module) -> list[tuple[int, str]]:
    found: list[tuple[int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                found.append((node.lineno, alias.name.split(".")[0]))
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.append((node.lineno, node.module.split(".")[0]))
    return found


def main() -> int:
    violations: list[str] = []
    for prefix, forbidden, reason in FORBIDDEN:
        base = ROOT / prefix
        if not base.exists():
            continue
        for path in sorted(base.rglob("*.py")):
            if any(part in {".venv", "__pycache__", "node_modules"} for part in path.parts):
                continue
            rel = path.relative_to(ROOT).as_posix()
            tree = ast.parse(path.read_text(encoding="utf-8"), filename=rel)
            for lineno, root in _imported_roots(tree):
                if root in forbidden and not _is_allowed(rel, root):
                    violations.append(f"{rel}:{lineno} imports {root} (forbidden: {reason})")
    if violations:
        for line in violations:
            print(line)
        print(f"import boundaries: {len(violations)} violation(s)")
        return 1
    print("import boundaries: ok")
    return 0


if __name__ == "__main__":
    sys.exit(main())
