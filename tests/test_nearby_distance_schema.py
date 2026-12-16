"""NearbyResponse carries a per-item straight-line distance (Task 6)."""

from __future__ import annotations

import pytest
from philfacilities_api.schemas.facilities import SUMMARY_EXAMPLE, NearbyItem, NearbyResponse

# SUMMARY_EXAMPLE predates the record_status literal rename; normalise it.
EXAMPLE = {**SUMMARY_EXAMPLE, "record_status": "active_in_registry"}


def test_nearby_item_requires_distance_m() -> None:
    item = NearbyItem.model_validate({**EXAMPLE, "distance_m": 1234.5})
    assert item.distance_m == 1234.5
    with pytest.raises(ValueError):
        NearbyItem.model_validate(EXAMPLE)


def test_nearby_response_items_are_nearby_items() -> None:
    response = NearbyResponse.model_validate(
        {
            "items": [{**EXAMPLE, "distance_m": 42.0}],
            "center": {"lat": 14.6, "lon": 121.0},
            "radius_m": 5000,
            "limit": 50,
        }
    )
    assert response.items[0].distance_m == 42.0
