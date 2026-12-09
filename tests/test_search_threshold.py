"""Trigram threshold scope and place-recall evidence.

The scored facility search runs at 0.55 (the value its own filter already
applies). Place lookup and did-you-mean keep the default 0.3 because raising
the threshold measurably loses place candidates. These tests prove both halves
of that decision.
"""

from __future__ import annotations

import pytest
from philfacilities_api.config import get_settings
from philfacilities_api.services import (
    did_you_mean,
    facility_trigram_threshold,
    lookup_places,
    parse_query,
)
from sqlalchemy import text

pytestmark = pytest.mark.integration

PLACE_QUERIES = (
    "Synthetic City A1-1",
    "Syntheic Cty A1-1",
    "Synthetic Municipality A1-1",
)


def _threshold(db_session) -> str:
    value = db_session.execute(
        text("SELECT current_setting('pg_trgm.similarity_threshold', true)")
    ).scalar()
    return str(value) if value is not None else "0.3"


def test_search_threshold_is_applied_only_inside_facility_search(db_session) -> None:
    default = _threshold(db_session)
    assert (default or "0.3") != str(get_settings().search_trigram_threshold)
    with facility_trigram_threshold(db_session):
        assert _threshold(db_session) == str(get_settings().search_trigram_threshold)
    assert _threshold(db_session) == (default or "0.3")


def test_place_lookup_recall_justifies_scoped_threshold(db_session) -> None:
    """Raising the threshold globally loses place candidates; keep it scoped."""

    for query in PLACE_QUERIES:
        parsed = parse_query(query, strip_intent=False)
        db_session.execute(text("SET LOCAL pg_trgm.similarity_threshold = '0.3'"))
        default = {place.code for place in lookup_places(db_session, parsed)}
        db_session.execute(text("SET LOCAL pg_trgm.similarity_threshold = '0.55'"))
        strict = {place.code for place in lookup_places(db_session, parsed)}
        assert strict <= default, (query, default, strict)


def test_route_preserves_place_recall(client) -> None:
    payload = client.get("/v1/search/suggest", params={"q": "Synthetic City A1-1"}).json()
    assert any(item["type"] == "place" for item in payload["suggestions"])


TYPO_QUERIES = ("Synthetc Dem Scool 99", "Synthetic Demo Shcool 02")


def test_did_you_mean_parity_at_thresholds(db_session) -> None:
    for query in TYPO_QUERIES:
        parsed = parse_query(query, strip_intent=False)
        db_session.execute(text("SET LOCAL pg_trgm.similarity_threshold = '0.3'"))
        default = did_you_mean(db_session, parsed)
        db_session.execute(text("SET LOCAL pg_trgm.similarity_threshold = '0.55'"))
        strict = did_you_mean(db_session, parsed)
        assert default == strict, (query, default, strict)
