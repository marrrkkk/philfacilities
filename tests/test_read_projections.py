"""Aggregate projections reconcile with the live publication-gated queries."""

from __future__ import annotations

import pytest
from philfacilities_api.services import read_state_timestamp
from sqlalchemy import text

pytestmark = pytest.mark.integration

VIEWS = ("api_statistics", "api_coverage_dimensions", "api_coverage_regions")

STATISTICS_FIELDS = (
    "facilities_total",
    "published_facilities",
    "schools",
    "health_facilities",
    "with_coordinates",
    "synthetic",
    "by_precision",
    "by_region",
    "by_inclusion_class",
    "by_ownership_type",
    "by_category",
    "source_releases",
)
COVERAGE_FIELDS = (
    "registry_records",
    "published_records",
    "by_inclusion_class",
    "by_category",
    "by_subtype",
    "by_ownership_type",
    "by_region",
)


def _get_with_fallback(client, path, module, attribute):
    projected = client.get(path).json()
    monkeypatch_target = getattr(module, attribute)
    original = monkeypatch_target
    setattr(module, attribute, lambda *_args, **_kwargs: False)
    try:
        live = client.get(path).json()
    finally:
        setattr(module, attribute, original)
    return projected, live


def test_statistics_projection_reconciles_with_live(client, refreshed_projections) -> None:
    import philfacilities_api.api.statistics_routes as route

    projected, live = _get_with_fallback(
        client, "/v1/statistics", route, "statistics_projection_available"
    )
    for field in STATISTICS_FIELDS:
        left, right = projected[field], live[field]
        if isinstance(left, list) and all(isinstance(item, dict) for item in left):
            left = sorted(left, key=lambda item: item.get("key", ""))
            right = sorted(right, key=lambda item: item.get("key", ""))
        assert left == right, field


def test_coverage_projection_reconciles_with_live(client, refreshed_projections) -> None:
    import philfacilities_api.api.statistics_routes as route

    projected, live = _get_with_fallback(
        client, "/v1/coverage", route, "coverage_projections_available"
    )
    for field in COVERAGE_FIELDS:
        left, right = projected[field], live[field]
        if isinstance(left, list) and all(isinstance(item, dict) for item in left):
            left = sorted(left, key=lambda item: item.get("key") or item.get("subtype") or "")
            right = sorted(right, key=lambda item: item.get("key") or item.get("subtype") or "")
        assert left == right, field


def test_quality_counts_match_separate_counts(client, db_session) -> None:
    from philfacilities_core.db.models import Facility
    from sqlalchemy import func, select

    payload = client.get("/v1/quality/summary").json()
    total, published, synthetic = db_session.execute(
        select(
            func.count(),
            func.count().filter(Facility.publication_status == "public"),
            func.count().filter(Facility.is_synthetic.is_(True)),
        )
    ).one()
    assert payload["facility_count"] == total
    assert payload["published_facility_count"] == published
    assert payload["synthetic_facility_count"] == synthetic


@pytest.mark.parametrize(
    "path", ["/v1/statistics", "/v1/coverage", "/v1/quality/summary", "/v1/sources"]
)
def test_conditional_requests_return_304(client, path: str) -> None:
    first = client.get(path)
    assert first.status_code == 200
    etag = first.headers["ETag"]
    second = client.get(path, headers={"If-None-Match": etag})
    assert second.status_code == 304
    assert second.content == b""
    assert second.headers["Content-Length"] == "0"
    assert second.headers["ETag"] == etag


def test_as_of_is_stable_until_refresh(client) -> None:
    first = client.get("/v1/statistics").json()["as_of"]
    second = client.get("/v1/statistics").json()["as_of"]
    assert first == second
    assert client.get("/v1/coverage").json()["as_of"] == first
    assert client.get("/v1/quality/summary").json()["as_of"] == first


def test_read_state_row_exists(db_session) -> None:
    from sqlalchemy import text

    value = db_session.execute(
        text("SELECT refreshed_at FROM stats.api_read_state WHERE singleton")
    ).scalar()
    assert value is not None


@pytest.fixture
def refreshed_projections(db_session):
    for view in VIEWS:
        db_session.execute(text(f"REFRESH MATERIALIZED VIEW stats.{view}"))
    db_session.commit()


def test_refresh_hook_updates_read_state(db_session) -> None:
    from philfacilities_ingest.pipeline.coverage_refresh import refresh_all_mvs

    db_session.execute(
        text("UPDATE stats.api_read_state SET refreshed_at = now() - interval '1 day'")
    )
    db_session.commit()
    before = read_state_timestamp(db_session)
    refresh_all_mvs(db_session)
    assert read_state_timestamp(db_session) > before


def test_refresh_hook_failure_is_nonfatal_and_keeps_read_state(db_session, monkeypatch) -> None:
    import philfacilities_ingest.pipeline.coverage_refresh as hook

    db_session.execute(
        text("UPDATE stats.api_read_state SET refreshed_at = now() - interval '2 days'")
    )
    db_session.commit()
    before = read_state_timestamp(db_session)

    def failing_refresh(_session, view_name, **_kwargs):
        if view_name == "stats.api_statistics":
            raise RuntimeError("simulated refresh failure")

    monkeypatch.setattr(hook, "refresh_materialized_view", failing_refresh)
    hook.refresh_all_mvs(db_session)  # must not raise: publication stays best-effort
    assert read_state_timestamp(db_session) == before


def test_quality_falls_back_when_read_state_is_absent(client, monkeypatch) -> None:
    import philfacilities_api.api.quality_routes as quality

    monkeypatch.setattr(quality, "read_state_timestamp", lambda _session: None)
    response = client.get("/v1/quality/summary")
    assert response.status_code == 200
    assert response.json()["as_of"]


def test_statistics_and_coverage_fall_back_when_read_state_is_absent(client, monkeypatch) -> None:
    import philfacilities_api.api.statistics_routes as route

    monkeypatch.setattr(route, "read_state_timestamp", lambda _session: None)
    for path in ("/v1/statistics", "/v1/coverage"):
        response = client.get(path)
        assert response.status_code == 200
        assert response.json()["as_of"]


def test_etag_changes_after_refresh(client, db_session) -> None:
    from philfacilities_ingest.pipeline.coverage_refresh import refresh_all_mvs

    before = client.get("/v1/statistics").headers["ETag"]
    refresh_all_mvs(db_session)
    after = client.get("/v1/statistics").headers["ETag"]
    assert after != before
