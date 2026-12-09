"""Invariant: text file IO always names UTF-8 explicitly.

Bare ``read_text()``/``write_text()`` use the locale encoding (cp1252 on
Windows), which crashed ``scripts/check_import_boundaries.py`` with a
UnicodeDecodeError on a UTF-8 source file. Pin the rule with an AST scan.
"""

from __future__ import annotations

import ast
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SKIP_DIRS = {".venv", "__pycache__", "node_modules", ".next"}


def _bare_text_io(path: Path) -> list[int]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [
        node.lineno
        for node in ast.walk(tree)
        if isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"read_text", "write_text"}
        and not any(keyword.arg == "encoding" for keyword in node.keywords)
    ]


def test_no_bare_text_io_without_encoding() -> None:
    violations: list[str] = []
    for base in ("apps", "packages", "scripts", "tests"):
        for path in sorted((ROOT / base).rglob("*.py")):
            if SKIP_DIRS & set(path.parts):
                continue
            violations.extend(
                f"{path.relative_to(ROOT).as_posix()}:{lineno}" for lineno in _bare_text_io(path)
            )
    assert violations == [], "text IO without encoding=utf-8:\n" + "\n".join(violations)
