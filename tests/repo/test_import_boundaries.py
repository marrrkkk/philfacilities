"""Run the repository import-boundary check as part of the test suite."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def test_import_boundaries() -> None:
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, str(root / "scripts" / "check_import_boundaries.py")],
        cwd=root,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "import boundaries: ok" in result.stdout
