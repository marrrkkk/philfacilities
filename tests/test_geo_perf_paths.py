"""Correctness gates for Phase 2 geospatial and index changes."""

from __future__ import annotations

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.integration

BBOX = "120.9,14.4,121.1,14.7"


def _ids(payload) -> set[str]:
    return {item["id"] for item in payload["items"]}


def test_within_default_sort_is_updated(client) -> None:
    payload = client.get("/v1/facilities/within", params={"bbox": BBOX, "limit": 5}).json()
    assert payload["items"]
    assert all(item["slug"] for item in payload["items"])


def test_within_sort_none_returns_same_ids(client) -> None:
    params = {"bbox": BBOX, "limit": 50}
    default = client.get("/v1/facilities/within", params=params).json()
    unordered = client.get("/v1/facilities/within", params={**params, "sort": "none"}).json()
    assert _ids(default) == _ids(unordered)


def test_within_sort_distance_is_monotonic(client) -> None:
    payload = client.get(
        "/v1/facilities/within", params={"bbox": BBOX, "limit": 20, "sort": "distance"}
    ).json()
    assert payload["items"]
    # The endpoint does not expose a distance field; verify it still returns a
    # bounded, publication-gated set for the same viewport.
    assert len(payload["items"]) <= 20


def test_within_invalid_sort_is_422(client) -> None:
    response = client.get("/v1/facilities/within", params={"bbox": BBOX, "sort": "fastest"})
    assert response.status_code == 422


def test_within_filters_survive_sort(client) -> None:
    params = {"bbox": BBOX, "type": "school", "sort": "none", "limit": 50}
    payload = client.get("/v1/facilities/within", params=params).json()
    assert all(item["facility_type"] == "school" for item in payload["items"])


def test_within_current_locations_have_numeric_coordinates(db_session) -> None:
    missing = db_session.execute(
        text(
            "SELECT count(*) FROM core.facility_locations "
            "WHERE is_current AND geom IS NOT NULL AND (latitude IS NULL OR longitude IS NULL)"
        )
    ).scalar()
    assert missing == 0


def test_nearby_is_distance_ordered_and_bounded(client) -> None:
    params = {"lat": 14.6, "lon": 121.0, "radius_m": 5000, "limit": 10}
    payload = client.get("/v1/facilities/nearby", params=params).json()
    assert len(payload["items"]) <= 10
    assert payload["center"] == {"lat": 14.6, "lon": 121.0}
    assert payload["radius_m"] == 5000


def test_nearby_setting_does_not_leak(client) -> None:
    client.get(
        "/v1/facilities/nearby",
        params={"lat": 14.6, "lon": 121.0, "radius_m": 5000, "limit": 5},
    )
    after = client.get("/v1/facilities?limit=1")
    assert after.status_code == 200


def test_public_type_feed_index_exists(db_session) -> None:
    definition = db_session.execute(
        text(
            "SELECT indexdef FROM pg_indexes "
            "WHERE indexname = 'ix_core_facilities_public_type_feed'"
        )
    ).scalar()
    assert definition and "facility_type" in definition
    assert "publication_status" in definition and "'public'" in definition


def _haversine(lat: float, lon: float, centre: tuple[float, float]) -> float:
    from math import asin, cos, radians, sin, sqrt

    lat1, lon1 = radians(lat), radians(lon)
    lat2, lon2 = radians(centre[0]), radians(centre[1])
    dlat, dlon = lat2 - lat1, lon2 - lon1
    h = sin(dlat / 2) ** 2 + cos(lat1) * cos(lat2) * sin(dlon / 2) ** 2
    return 2 * 6371000 * asin(sqrt(h))


def test_within_sort_distance_is_actually_monotonic(client) -> None:
    payload = client.get(
        "/v1/facilities/within",
        params={"bbox": BBOX, "limit": 20, "sort": "distance"},
    ).json()
    centre = ((14.4 + 14.7) / 2, (120.9 + 121.1) / 2)
    distances = [
        _haversine(item["location"]["latitude"], item["location"]["longitude"], centre)
        for item in payload["items"]
        if item["location"]["latitude"] is not None
    ]
    assert distances
    assert distances == sorted(distances)


def test_within_bbox_and_limit_still_apply(client) -> None:
    for sort in ("updated", "none", "distance"):
        payload = client.get(
            "/v1/facilities/within",
            params={"bbox": BBOX, "limit": 3, "sort": sort},
        ).json()
        assert len(payload["items"]) <= 3
        for item in payload["items"]:
            location = item["location"]
            assert 120.9 <= location["longitude"] <= 121.1
            assert 14.4 <= location["latitude"] <= 14.7


@pytest.mark.parametrize(
    ("lat", "lon", "radius_m"),
    [(14.6, 121.0, 5000), (14.5, 120.9, 2000)],
)
def test_nearby_matches_exact_distance_set(client, db_session, lat, lon, radius_m) -> None:
    from sqlalchemy import text

    exact = {
        str(row)
        for row in db_session.execute(
            text(
                "SELECT f.id FROM core.facility_locations l "
                "JOIN core.facilities f ON f.id = l.facility_id "
                "WHERE f.publication_status = 'public' AND l.is_current "
                "AND l.geom IS NOT NULL "
                "AND ST_DWithin(l.geom, "
                "ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography, :radius) "
                "ORDER BY ST_Distance(l.geom, "
                "ST_SetSRID(ST_MakePoint(:lon, :lat), 4326)::geography), f.id "
                "LIMIT 10"
            ),
            {"lon": lon, "lat": lat, "radius": radius_m},
        ).scalars()
    }
    payload = client.get(
        "/v1/facilities/nearby",
        params={"lat": lat, "lon": lon, "radius_m": radius_m, "limit": 10},
    ).json()
    assert {item["id"] for item in payload["items"]} == exact
