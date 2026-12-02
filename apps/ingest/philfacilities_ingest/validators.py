"""Shared coordinate validation primitives.

These helpers only answer a factual question about a source value: does a
coordinate lie inside the Philippines plausibility box? They never fill,
coerce, or infer a missing value, and a retained implausible point is reported
with its original precision rather than silently corrected. Keeping the box in
one module stops each adapter from inventing a slightly different one.
"""

from __future__ import annotations

from typing import Any

PHILIPPINES_BBOX = {
    "min_lat": 4.2,
    "max_lat": 21.5,
    "min_lon": 116.0,
    "max_lon": 127.0,
}


def coordinate_in_philippines(latitude: float, longitude: float) -> bool:
    """Return whether a coordinate lies inside the Philippines plausibility box."""

    return (
        PHILIPPINES_BBOX["min_lat"] <= latitude <= PHILIPPINES_BBOX["max_lat"]
        and PHILIPPINES_BBOX["min_lon"] <= longitude <= PHILIPPINES_BBOX["max_lon"]
    )


def coordinate_issue(latitude: float | None, longitude: float | None) -> dict[str, Any] | None:
    """Describe an implausible coordinate, or return ``None`` when it is usable."""

    if latitude is None or longitude is None:
        return None
    if coordinate_in_philippines(latitude, longitude):
        return None
    return {
        "message": (
            "Coordinate lies outside the Philippines plausibility box; retained with warning."
        ),
        "details": {"latitude": latitude, "longitude": longitude},
    }
