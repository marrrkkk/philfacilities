"""Serialization and detail-loader performance correctness gates."""

from __future__ import annotations

import hashlib
import json
import re

import pytest
from philfacilities_api.db import engine
from philfacilities_api.middleware import conditional_json
from sqlalchemy import event
from starlette.requests import Request

pytestmark = pytest.mark.integration


def _request(etag: str | None = None) -> Request:
    headers = [(b"host", b"testserver")]
    if etag:
        headers.append((b"if-none-match", etag.encode()))
    return Request(
        {
            "type": "http",
            "method": "GET",
            "path": "/",
            "query_string": b"",
            "headers": headers,
        }
    )


def test_conditional_json_body_is_byte_identical_and_utf8() -> None:
    payload = {"name": "Peñafrancia", "count": 0, "missing": None}
    response = conditional_json(_request(), payload)
    expected = json.dumps(
        payload, default=str, separators=(",", ":"), sort_keys=True, ensure_ascii=False
    ).encode("utf-8")
    assert response.body == expected
    assert "Peñafrancia".encode() in response.body
    assert json.loads(response.body) == payload


def test_conditional_json_etag_hashes_the_response_body() -> None:
    response = conditional_json(_request(), {"facilities": 12, "name": "Silliman"})
    assert response.headers["ETag"] == '"' + hashlib.sha256(response.body).hexdigest()[:32] + '"'
    assert response.headers["content-type"].startswith("application/json")


def test_conditional_json_304_framing() -> None:
    first = conditional_json(_request(), {"facilities": 12})
    response = conditional_json(_request(first.headers["ETag"]), {"facilities": 12})
    assert response.status_code == 304
    assert response.body == b""
    assert response.headers["Content-Length"] == "0"
    assert response.headers["ETag"] == first.headers["ETag"]


def test_detail_does_not_repeat_normalized_selects(client) -> None:
    listing = client.get("/v1/facilities?limit=1").json()
    slug = listing["items"][0]["slug"]
    captured: list[str] = []

    def capture(_conn, _cursor, statement, _params, _context, _executemany):
        captured.append(statement)

    event.listen(engine, "before_cursor_execute", capture)
    try:
        response = client.get(f"/v1/facilities/{slug}")
        assert response.status_code == 200, response.text
    finally:
        event.remove(engine, "before_cursor_execute", capture)

    normalized = [
        re.sub(r"\s+", " ", statement).strip()
        for statement in captured
        if statement.lstrip().upper().startswith("SELECT") and "session.get" not in statement
    ]
    duplicates = {statement for statement in normalized if normalized.count(statement) > 1}
    assert not duplicates, duplicates


def test_detail_full_and_compact_shapes(client) -> None:
    listing = client.get("/v1/facilities?limit=1").json()
    slug = listing["items"][0]["slug"]
    full = client.get(f"/v1/facilities/{slug}").json()
    compact = client.get(f"/v1/facilities/{slug}?view=compact").json()
    assert full["id"] == compact["id"]
    assert "functions" in full or "function_details" in full
