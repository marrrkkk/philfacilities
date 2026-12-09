"""Map-cell projection reconciliation and fallback behavior."""

from __future__ import annotations

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.integration

VIEWS = ("api_map_cells",)

NATIONAL = "116.9,4.5,126.7,21.2"
CITY = "120.9,14.4,121.1,14.7"


def test_map_cells_view_is_populated_and_unique(db_session) -> None:
    row = db_session.execute(
        text(
            "SELECT ispopulated FROM pg_matviews "
            "WHERE schemaname = 'stats' AND matviewname = 'api_map_cells'"
        )
    ).first()
    assert row and row[0] is True
    index = db_session.execute(
        text("SELECT indexdef FROM pg_indexes WHERE indexname = 'ux_api_map_cells_key'")
    ).scalar()
    assert index and "UNIQUE" in index


@pytest.mark.parametrize(
    ("bbox", "zoom"),
    [(NATIONAL, 5), (CITY, 12), ("120.9,14.4,121.0,14.6", 14)],
)
def test_cluster_total_reconciles_with_live_count(
    client, refreshed_projections, db_session, monkeypatch, bbox: str, zoom: int
) -> None:
    import philfacilities_api.api.facilities as route

    monkeypatch.setattr(route.settings, "max_map_points", 1)
    min_lon, min_lat, max_lon, max_lat = (float(part) for part in bbox.split(","))
    live = db_session.execute(
        text(
            "SELECT count(*) FROM core.facility_locations l "
            "JOIN core.facilities f ON f.id = l.facility_id "
            "WHERE f.publication_status = 'public' AND l.is_current "
            "AND l.latitude BETWEEN :min_lat AND :max_lat "
            "AND l.longitude BETWEEN :min_lon AND :max_lon"
        ),
        {"min_lat": min_lat, "max_lat": max_lat, "min_lon": min_lon, "max_lon": max_lon},
    ).scalar()
    payload = client.get("/v1/facilities/map", params={"bbox": bbox, "zoom": zoom}).json()
    assert payload["mode"] in ("points", "clusters")
    assert payload["total"] == live, (bbox, zoom, payload["total"], live)


def test_filtered_map_uses_live_query(client, monkeypatch) -> None:
    import philfacilities_api.api.facilities as route

    monkeypatch.setattr(route.settings, "max_map_points", 1)
    payload = client.get(
        "/v1/facilities/map", params={"bbox": CITY, "zoom": 12, "type": "school"}
    ).json()
    assert payload["mode"] == "clusters"
    assert payload["total"] > 0


def test_missing_view_falls_back(client, monkeypatch) -> None:
    import philfacilities_api.api.facilities as route

    monkeypatch.setattr(route.settings, "max_map_points", 1)

    monkeypatch.setattr(route, "map_cells_available", lambda _session: False)
    payload = client.get("/v1/facilities/map", params={"bbox": NATIONAL, "zoom": 5}).json()
    assert payload["mode"] == "clusters"
    assert payload["total"] > 0


@pytest.fixture
def refreshed_projections(db_session):
    for view in VIEWS:
        db_session.execute(text(f"REFRESH MATERIALIZED VIEW stats.{view}"))
    db_session.commit()


def test_cluster_centroids_within_half_cell(
    client, refreshed_projections, db_session, monkeypatch
) -> None:
    import math

    import philfacilities_api.api.facilities as route

    monkeypatch.setattr(route.settings, "max_map_points", 1)
    min_lon, min_lat, max_lon, max_lat = (float(part) for part in CITY.split(","))
    payload = client.get("/v1/facilities/map", params={"bbox": CITY, "zoom": 12}).json()
    assert payload["mode"] == "clusters"
    cell = payload["cell_deg"]
    live = db_session.execute(
        text(
            "SELECT latitude::float8, longitude::float8 FROM core.facility_locations l "
            "JOIN core.facilities f ON f.id = l.facility_id "
            "WHERE f.publication_status = 'public' AND l.is_current "
            "AND l.latitude IS NOT NULL AND l.longitude IS NOT NULL "
            "AND l.latitude BETWEEN :min_lat AND :max_lat "
            "AND l.longitude BETWEEN :min_lon AND :max_lon"
        ),
        {"min_lat": min_lat, "max_lat": max_lat, "min_lon": min_lon, "max_lon": max_lon},
    ).all()
    for cluster in payload["clusters"]:
        target = (
            math.floor((cluster["longitude"] - min_lon) / cell),
            math.floor((cluster["latitude"] - min_lat) / cell),
        )
        members = [
            (lat, lon)
            for lat, lon in live
            if (
                math.floor((lon - min_lon) / cell),
                math.floor((lat - min_lat) / cell),
            )
            == target
        ]
        assert members, (cluster, target)
        assert cluster["count"] == len(members)
        assert abs(cluster["latitude"] - sum(lat for lat, _ in members) / len(members)) <= cell / 2
        assert abs(cluster["longitude"] - sum(lon for _, lon in members) / len(members)) <= cell / 2
