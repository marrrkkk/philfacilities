"""Integration coverage for relevance-ranked, typo-tolerant directory search."""

from __future__ import annotations

import json
import uuid
from pathlib import Path

import pytest
from sqlalchemy import text

pytestmark = pytest.mark.integration

GOLDEN = Path(__file__).parent / "fixtures" / "search_golden_queries.json"


def _search(client, q: str, **params):
    response = client.get("/v1/facilities", params={"q": q, "sort": "relevance", **params})
    assert response.status_code == 200, response.text
    return response.json()


def test_typo_and_abbreviation_queries_find_the_intended_facility(client) -> None:
    for query, slug in (
        ("Syntheic Demo School 01", "synthetic-demo-school-01"),
        ("Synthetic Demo Shcool 02", "synthetic-demo-school-02"),
        ("syn dem sch 01", "synthetic-demo-school-01"),
    ):
        result = _search(client, query, limit=3)
        assert slug in [item["slug"] for item in result["items"]], (query, result["items"])
        assert result["sort"] == "relevance"
        assert result["scores"][0] is not None


def test_exact_match_ranks_above_partial_matches(client) -> None:
    result = _search(client, "Synthetic Demo School 01", limit=20)
    assert result["items"][0]["slug"] == "synthetic-demo-school-01"


def test_intent_becomes_a_visible_filter(client) -> None:
    result = _search(client, "hospital in Synthetic City A1-1", limit=10)
    fields = {(item["field"], item["value"]) for item in result["applied_intent"]}
    assert ("type", "health_facility") in fields
    assert any(field == "municipality_code" for field, _ in fields)
    assert result["items"]
    assert {item["facility_type"] for item in result["items"]} == {"health_facility"}


def test_typo_in_place_still_applies_the_place_filter(client) -> None:
    result = _search(client, "hospital in Syntheic Cty A1-1", limit=10)
    assert any(item["field"] == "municipality_code" for item in result["applied_intent"])
    assert result["items"]


def test_did_you_mean_offers_correction_without_changing_results(client) -> None:
    result = _search(client, "Synthetc Dem Scool 99", limit=5)
    assert result["total"] == 0
    assert result["did_you_mean"]
    assert "synthetic" in result["did_you_mean"]
    assert result["items"] == []


def test_suggest_returns_public_facilities_and_places(client) -> None:
    response = client.get("/v1/search/suggest", params={"q": "syn dem", "limit": 5})
    assert response.status_code == 200, response.text
    payload = response.json()
    assert payload["query"] == "syn dem"
    assert payload["suggestions"]
    assert {item["type"] for item in payload["suggestions"]} <= {"facility", "place"}
    for item in payload["suggestions"]:
        assert item["label"]

    place_response = client.get("/v1/search/suggest", params={"q": "Synthetic City A1-1"})
    assert any(item["type"] == "place" for item in place_response.json()["suggestions"])


def test_relevance_cursor_is_versioned_and_not_accepted_by_browse(client) -> None:
    first = _search(client, "Synthetic Demo School", limit=1)
    assert first["has_more"]
    cursor = first["next_cursor"]
    decoded = json.loads(__import__("base64").urlsafe_b64decode(cursor).decode())
    assert decoded["v"] == 2
    second = _search(client, "Synthetic Demo School", limit=1, cursor=cursor)
    assert second["items"][0]["id"] != first["items"][0]["id"]

    browse = client.get("/v1/facilities", params={"q": "Synthetic Demo School", "cursor": cursor})
    assert browse.status_code == 400
    assert browse.json()["code"] == "invalid_cursor"


def test_snapshot_pattern_fixture_has_no_official_expectations() -> None:
    data = json.loads(GOLDEN.read_text(encoding="utf-8"))
    assert len(data["queries"]) >= 40
    assert len(data["snapshot_patterns"]) >= 20
    # Snapshot patterns are query strings only: no official slug is asserted on
    # the synthetic integration database.
    assert all(not case.get("expected_slugs") for case in data["snapshot_patterns"])


def test_golden_probe_set(client) -> None:
    cases = json.loads(GOLDEN.read_text(encoding="utf-8"))["queries"]
    for case in cases:
        expected = case["expected_slugs"]
        if not expected:
            continue
        result = _search(client, case["q"], limit=5)
        slugs = {item["slug"] for item in result["items"]}
        assert slugs.intersection(expected), (case["q"], case["kind"], sorted(slugs))


def test_search_vectors_and_indexes_exist(db_session) -> None:
    rows = (
        db_session.execute(
            text(
                "SELECT indexname FROM pg_indexes WHERE indexname IN ("
                "'ix_core_facilities_search_vector', 'ix_source_records_search_vector', "
                "'ix_core_facility_locations_search_vector', 'ix_geo_admin_units_search_vector', "
                "'ix_search_terms_token_trgm')"
            )
        )
        .scalars()
        .all()
    )
    assert len(rows) == 5
    assert (
        db_session.execute(
            text("SELECT cfgname FROM pg_ts_config WHERE cfgname = 'philfacilities'")
        ).scalar()
        == "philfacilities"
    )


def test_search_terms_view_applies_the_publication_gate(db_session) -> None:
    definition = db_session.execute(
        text("SELECT pg_get_viewdef('stats.search_terms'::regclass, true)")
    ).scalar()
    assert definition
    assert "redistribution_status" in definition
    assert "publication_status" in definition
    assert "is_synthetic" in definition


def test_fts_predicate_can_use_the_gin_index(db_session) -> None:
    # The fixture database is tiny, so PostgreSQL would choose a sequential
    # scan. Disabling it proves the indexed access path is available.
    rows = db_session.execute(text("SET LOCAL enable_seqscan = off"))
    rows.close()
    plan = (
        db_session.execute(
            text(
                "EXPLAIN SELECT id FROM core.facilities "
                "WHERE search_vector @@ to_tsquery('philfacilities', 'synthetic:*')"
            )
        )
        .scalars()
        .all()
    )
    assert any("Index Scan" in line or "Bitmap" in line for line in plan), plan


def test_accent_insensitive_match_uses_portable_translation(client, db_session) -> None:
    from philfacilities_core.db.models import Facility

    facility_id = uuid.uuid4()
    name = f"Synthetic Peñafrancia Clinic {facility_id.hex[:6]}"
    accented = Facility(
        id=facility_id,
        slug=f"synthetic-penafrancia-{facility_id.hex[:6]}",
        display_name=name,
        facility_type="health_facility",
        facility_kind="facility",
        inclusion_class="GOVERNMENT_FACILITY",
        ownership="government",
        record_status="unknown",
        publication_status="public",
        is_synthetic=True,
    )
    db_session.add(accented)
    db_session.commit()
    try:
        result = _search(client, "penafrancia", limit=10)
        assert any(item["display_name"] == name for item in result["items"])
    finally:
        db_session.delete(accented)
        db_session.commit()


def test_internal_facility_never_appears_in_suggestions(client, db_session) -> None:
    hidden_id = uuid.uuid4()
    hidden_name = f"Synthetic Hidden Clinic {hidden_id.hex[:8]}"
    from philfacilities_core.db.models import Facility

    hidden = Facility(
        id=hidden_id,
        slug=f"synthetic-hidden-{hidden_id.hex[:8]}",
        display_name=hidden_name,
        facility_type="health_facility",
        facility_kind="facility",
        inclusion_class="GOVERNMENT_FACILITY",
        ownership="government",
        record_status="unknown",
        publication_status="internal",
        is_synthetic=True,
    )
    db_session.add(hidden)
    db_session.commit()
    try:
        suggest = client.get("/v1/search/suggest", params={"q": hidden_name})
        assert all(item["label"] != hidden_name for item in suggest.json()["suggestions"])
        listing = _search(client, hidden_name, limit=10)
        assert all(item["display_name"] != hidden_name for item in listing["items"])
    finally:
        db_session.delete(hidden)
        db_session.commit()
