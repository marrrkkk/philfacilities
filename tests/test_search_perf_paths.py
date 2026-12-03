"""Correctness gates for the single-pass count and name-first suggest paths."""

from __future__ import annotations

import pytest
from philfacilities_api.db import engine
from sqlalchemy import event

pytestmark = pytest.mark.integration

SCORED_MARKER = "UNION ALL"


def _statements_during(client, path: str, params: dict) -> list[str]:
    captured: list[str] = []

    def capture(_conn, _cursor, statement, _params, _context, _executemany):
        captured.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        response = client.get(path, params=params)
        assert response.status_code == 200, response.text
        return response.json(), captured
    finally:
        event.remove(engine, "before_cursor_execute", capture)


def test_relevance_first_page_total_matches_separate_count(client) -> None:
    params = {"q": "Synthetic Demo School", "sort": "relevance", "limit": 2}
    first, _ = _statements_during(client, "/v1/facilities", params)
    assert isinstance(first["total"], int)
    if first["next_cursor"]:
        second = client.get("/v1/facilities", params={**params, "cursor": first["next_cursor"]})
        assert second.status_code == 200
        # The cursor page uses the separate count, which ignores the cursor.
        assert second.json()["total"] == first["total"]


def test_relevance_total_false_skips_count(client) -> None:
    payload, statements = _statements_during(
        client,
        "/v1/facilities",
        {"q": "Synthetic Demo School", "sort": "relevance", "limit": 2, "total": "false"},
    )
    assert payload["total"] is None
    assert not any("count(*) OVER ()" in statement for statement in statements)


def test_relevance_first_page_emits_one_scored_statement(client) -> None:
    _, statements = _statements_during(
        client,
        "/v1/facilities",
        {"q": "Synthetic Demo School", "sort": "relevance", "limit": 2},
    )
    assert sum(SCORED_MARKER in statement for statement in statements) == 1


def test_relevance_cursor_page_still_emits_separate_count(client) -> None:
    first = client.get(
        "/v1/facilities",
        params={"q": "Synthetic Demo School", "sort": "relevance", "limit": 1},
    ).json()
    assert first["next_cursor"]
    _, statements = _statements_during(
        client,
        "/v1/facilities",
        {
            "q": "Synthetic Demo School",
            "sort": "relevance",
            "limit": 1,
            "cursor": first["next_cursor"],
        },
    )
    assert sum(SCORED_MARKER in statement for statement in statements) >= 2


@pytest.mark.parametrize(
    ("query", "expected_label"),
    [
        ("Synthetic Demo School 01", "Synthetic Demo School 01"),
        ("syn dem", "Synthetic Demo School 01"),
        ("Synthetic Demo Sch 01", "Synthetic Demo School 01"),
        ("Syntheic Demo School 01", "Synthetic Demo School 01"),
    ],
)
def test_suggest_golden_cases(client, query: str, expected_label: str) -> None:
    payload = client.get("/v1/search/suggest", params={"q": query, "limit": 6}).json()
    labels = [item["label"] for item in payload["suggestions"]]
    assert expected_label in labels, (query, labels)


def test_suggest_place_only_and_no_result(client) -> None:
    places = client.get("/v1/search/suggest", params={"q": "Synthetic City A1-1"}).json()
    assert any(item["type"] == "place" for item in places["suggestions"])
    empty = client.get("/v1/search/suggest", params={"q": "zzzzqqqqwwww"}).json()
    assert empty["suggestions"] == []


def test_suggest_wildcard_is_escaped(client) -> None:
    payload = client.get("/v1/search/suggest", params={"q": "%", "limit": 6}).json()
    assert payload["suggestions"] == []


def test_suggest_name_hit_skips_the_scored_plan(client) -> None:
    payload, statements = _statements_during(
        client, "/v1/search/suggest", {"q": "syn dem", "limit": 6}
    )
    assert any(item["type"] == "facility" for item in payload["suggestions"])
    assert not any(SCORED_MARKER in statement for statement in statements)


def test_suggest_source_record_falls_back_to_full_plan(client) -> None:
    payload, statements = _statements_during(
        client, "/v1/search/suggest", {"q": "SYN-DEPED-0001", "limit": 6}
    )
    assert payload["suggestions"] is not None
    assert any(SCORED_MARKER in statement for statement in statements)
