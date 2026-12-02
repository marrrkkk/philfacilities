"""Run the repository layout check as part of the test suite."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path


def test_repository_layout() -> None:
    root = Path(__file__).resolve().parents[2]
    result = subprocess.run(
        [sys.executable, str(root / "scripts" / "check_repo_layout.py")],
        cwd=root,
        capture_output=True,
        text=True,
    )
    assert result.returncode == 0, result.stdout + result.stderr
    assert "repository layout: ok" in result.stdout
