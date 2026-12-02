"""Anonymous correction intake: only a review queue is writable, never public data."""

from __future__ import annotations

import uuid
from types import SimpleNamespace

import pytest
from philfacilities_api.services import public_facility_index_filter
from philfacilities_core.db.models import CorrectionSuggestion, Facility
from sqlalchemy import select

pytestmark = pytest.mark.integration


@pytest.fixture
def intake_client(client, monkeypatch):
    """An enabled intake surface with private settings for each test."""

    from philfacilities_api.api import intake

    settings = SimpleNamespace(
        correction_intake_enabled=True,
        correction_rate_limit_per_minute=100,
        correction_turnstile_secret="",
    )
    monkeypatch.setattr(intake, "get_settings", lambda: settings)
    intake._limiter._windows.clear()
    return client, settings, intake


@pytest.fixture(autouse=True)
def clear_suggestions(db_session):
    db_session.query(CorrectionSuggestion).delete()
    db_session.commit()
    yield
    db_session.query(CorrectionSuggestion).delete()
    db_session.commit()


def _public_facility(db_session) -> Facility:
    return db_session.scalar(select(Facility).where(*public_facility_index_filter()).limit(1))


def _payload(facility: Facility, **overrides) -> dict:
    payload = {
        "facility_id": str(facility.id),
        "attribute_name": "ownership_type",
        "proposed_value": "LOCAL_GOVERNMENT",
        "reason": "The published ownership type is out of date.",
        "evidence_url": "https://example.gov.ph/directory/release",
    }
    payload.update(overrides)
    return payload


def test_intake_is_disabled_by_default(client):
    response = client.post(
        "/intake/corrections",
        json={
            "facility_id": str(uuid.uuid4()),
            "attribute_name": "ownership",
            "proposed_value": "government",
            "reason": "test",
        },
    )
    assert response.status_code == 404
    assert response.json()["code"] == "intake_disabled"


def test_submission_is_stored_as_pending_without_changing_public_data(intake_client, db_session):
    client, _settings, _intake = intake_client
    facility = _public_facility(db_session)
    before = client.get(f"/v1/facilities/{facility.id}").json()

    response = client.post("/intake/corrections", json=_payload(facility))

    assert response.status_code == 201, response.text
    body = response.json()
    assert body["status"] == "pending"
    assert body["facility_id"] == str(facility.id)
    assert body["attribute_name"] == "ownership_type"
    assert "review" in body["message"].lower()
    assert set(body) == {
        "id",
        "status",
        "facility_id",
        "attribute_name",
        "observed_value",
        "created_at",
        "message",
    }
    row = db_session.get(CorrectionSuggestion, uuid.UUID(body["id"]))
    assert row is not None
    assert row.observed_value == before["ownership_type"]
    assert row.evidence_url == "https://example.gov.ph/directory/release"
    assert row.reviewer is None  # no reporter or reviewer identity at intake

    after = client.get(f"/v1/facilities/{facility.id}").json()
    assert after == before


def test_duplicate_submission_is_idempotent(intake_client, db_session):
    client, _settings, _intake = intake_client
    facility = _public_facility(db_session)
    first = client.post("/intake/corrections", json=_payload(facility))
    second = client.post("/intake/corrections", json=_payload(facility))
    assert first.status_code == second.status_code == 201
    assert first.json()["id"] == second.json()["id"]
    assert db_session.query(CorrectionSuggestion).count() == 1


def test_invalid_attribute_and_url_are_rejected(intake_client, db_session):
    client, _settings, _intake = intake_client
    facility = _public_facility(db_session)

    bad_field = client.post(
        "/intake/corrections", json=_payload(facility, attribute_name="display_name")
    )
    assert bad_field.status_code == 400
    assert bad_field.json()["code"] == "invalid_attribute"
    assert "display_name" not in str(bad_field.json()["details"]["allowed"])

    bad_url = client.post(
        "/intake/corrections",
        json=_payload(facility, evidence_url="javascript:alert(1)"),
    )
    assert bad_url.status_code == 422
    assert bad_url.json()["code"] == "validation_error"


def test_non_public_facility_returns_the_standard_404(intake_client):
    client, _settings, _intake = intake_client
    response = client.post(
        "/intake/corrections",
        json={
            "facility_id": str(uuid.uuid4()),
            "attribute_name": "ownership",
            "proposed_value": "government",
            "reason": "test",
        },
    )
    assert response.status_code == 404
    assert response.json()["code"] == "facility_not_found"


def test_turnstile_fails_closed_when_configured(intake_client, db_session):
    client, settings, _intake = intake_client
    settings.correction_turnstile_secret = "test-secret"
    facility = _public_facility(db_session)

    response = client.post("/intake/corrections", json=_payload(facility))
    assert response.status_code == 400
    assert response.json()["code"] == "turnstile_failed"
    assert db_session.query(CorrectionSuggestion).count() == 0


def test_intake_has_a_tighter_rate_limit(intake_client, db_session):
    client, settings, intake = intake_client
    settings.correction_rate_limit_per_minute = 1
    intake._limiter._windows.clear()
    facility = _public_facility(db_session)

    first = client.post("/intake/corrections", json=_payload(facility))
    assert first.status_code == 201
    second = client.post(
        "/intake/corrections",
        json=_payload(facility, proposed_value="RESTRICTED"),
    )
    assert second.status_code == 429
    assert second.json()["code"] == "rate_limit_exceeded"
    assert second.headers["Retry-After"] == "60"
    assert second.headers["X-RateLimit-Limit"] == "1"


def test_suggestions_are_not_exposed_by_any_public_endpoint(intake_client, db_session):
    client, _settings, _intake = intake_client
    facility = _public_facility(db_session)
    response = client.post("/intake/corrections", json=_payload(facility))
    assert response.status_code == 201

    for path in (
        "/v1/quality/issues",
        "/v1/quality/summary",
        "/v1/changes",
    ):
        assert str(uuid.UUID(response.json()["id"])) not in client.get(path).text
    assert client.get("/intake/corrections").status_code in {404, 405}
