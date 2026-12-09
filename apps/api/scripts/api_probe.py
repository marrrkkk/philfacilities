#!/usr/bin/env python3
"""Shared read-only HTTP probe for the local API scripts.

Both scripts keep their own error policy and report formatting; this module
only owns the Request/timing/read primitive so their measurements cannot drift.
"""

from __future__ import annotations

import time
from urllib.request import Request, urlopen


def probe_bytes(
    url: str, timeout: float, *, accept: str = "application/json"
) -> tuple[bytes, float, int]:
    """Return (body, elapsed_ms, byte_count) for one GET."""

    request = Request(url, headers={"Accept": accept})
    started = time.perf_counter()
    with urlopen(request, timeout=timeout) as response:
        body = response.read()
    return body, (time.perf_counter() - started) * 1000, len(body)
