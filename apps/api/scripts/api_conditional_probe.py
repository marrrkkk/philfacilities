#!/usr/bin/env python3
"""Probe ETag conditional requests on the local read API.

For each path, send one GET, record its status and ETag, then repeat with
``If-None-Match``. A stable body yields ``200 -> 304`` (``working``); a body
that changes on every request yields ``200 -> 200`` (``unstable``).

This is an evidence tool, not a unit test. ``--require-304`` makes it a gate.

Usage:
    uv run python apps/api/scripts/api_conditional_probe.py --json
    uv run python apps/api/scripts/api_conditional_probe.py --require-304
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen

DEFAULT_BASE_URL = os.environ.get("PHILFACILITIES_API_BASE_URL", "http://127.0.0.1:8010")

PATHS = (
    "/v1/sources",
    "/v1/fields",
    "/v1/statistics",
    "/v1/coverage",
    "/v1/quality/summary",
)


def _get(url: str, timeout: float, etag: str | None = None) -> tuple[int, str | None]:
    headers = {"Accept": "application/json"}
    if etag:
        headers["If-None-Match"] = etag
    request = Request(url, headers=headers)
    try:
        with urlopen(request, timeout=timeout) as response:
            return response.status, response.headers.get("ETag")
    except HTTPError as exc:
        # 304 is an HTTPError in urllib but is a successful conditional result.
        return exc.code, exc.headers.get("ETag")


def probe(base_url: str, timeout: float) -> list[dict[str, object]]:
    results: list[dict[str, object]] = []
    for path in PATHS:
        url = base_url.rstrip("/") + path
        try:
            first_status, etag = _get(url, timeout)
            second_status, second_etag = _get(url, timeout, etag)
            if first_status != 200:
                state = "error"
            elif second_status == 304:
                state = "working"
            else:
                state = "unstable"
            results.append(
                {
                    "path": path,
                    "first_status": first_status,
                    "second_status": second_status,
                    "etag": etag,
                    "second_etag": second_etag,
                    "state": state,
                }
            )
        except URLError as exc:
            results.append(
                {
                    "path": path,
                    "first_status": None,
                    "second_status": None,
                    "etag": None,
                    "second_etag": None,
                    "state": "error",
                    "error": str(exc.reason),
                }
            )
    return results


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--base-url", default=DEFAULT_BASE_URL)
    parser.add_argument("--timeout", type=float, default=30.0)
    parser.add_argument("--json", action="store_true", help="emit machine-readable JSON")
    parser.add_argument(
        "--require-304",
        action="store_true",
        help="exit non-zero when any path is unstable or errors",
    )
    args = parser.parse_args()

    results = probe(args.base_url, args.timeout)
    if args.json:
        print(json.dumps(results, indent=2))
    else:
        print(f"Conditional requests ({args.base_url})")
        for row in results:
            print(
                f"{str(row['state']):<9} {row['first_status']} -> "
                f"{row['second_status']}  {row['path']}"
            )
    if args.require_304 and any(row["state"] != "working" for row in results):
        print("CONDITIONAL PROBE FAILED: expected 200 -> 304 on every path", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
