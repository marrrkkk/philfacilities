"""Small platform helpers shared by the pipeline and benchmark scripts.

``resource.getrusage`` exists only on Unix; importing it at module top level
made the whole ingest package unimportable on Windows. This module is the
single place that touches it.
"""

from __future__ import annotations

try:  # Unix only; absent on Windows.
    import resource
except ImportError:  # pragma: no cover - exercised on Windows
    resource = None  # type: ignore[assignment]


def peak_rss_mb() -> float | None:
    """Peak resident set size of this process in MiB, or None if unavailable.

    Unix ``ru_maxrss`` is in KiB (macOS reports bytes, but the supported
    targets are Linux containers and Windows dev machines).
    """
    if resource is None:
        return None
    return round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024.0, 2)
