"""Round-2 integration invariants: exports (e41b711), provenance (row 2),
and seeded precision+method (row 5, demo scope).

Counts are always compared against the live list total, never hard-coded, so
these tests are order-independent on the shared seeded database.
"""

from __future__ import annotations

import csv
import io

import pytest
from sqlalchemy import func, select, text

pytestmark = pytest.mark.integration


def _list_ids_and_total(client) -> tuple[list[str], int]:
    ids: list[str] = []
    cursor = None
    total = None
    for _ in range(1000):  # hard bound: a non-terminating cursor must fail, not hang
        params: dict = {"limit": 5}
        if cursor:
            params["cursor"] = cursor
        payload = client.get("/v1/facilities", params=params).json()
        total = payload["total"]
        ids.extend(item["id"] for item in payload["items"])
        cursor = payload.get("next_cursor")
        if not cursor:
            break
    else:  # pragma: no cover - only on a cursor bug
        raise AssertionError("list cursor pagination did not terminate")
    return ids, total


def test_export_keyset_pagination_terminates_exactly_at_total(client, db_session) -> None:
    """e41b711: bounded keyset pages cover the public set once, then stop."""
    from philfacilities_api.api.downloads_routes import _iter_pages

    ids, total = _list_ids_and_total(client)
    assert len(ids) == total
    assert len(set(ids)) == total

    pages = list(_iter_pages(db_session, page_size=7))
    assert pages
    assert all(len(page) <= 7 for page in pages)
    exported = [str(facility.id) for page in pages for facility in page]
    assert len(exported) == total
    assert len(set(exported)) == total
    assert set(exported) == set(ids)


def test_csv_export_matches_list_total_ids_and_order(client) -> None:
    """e41b711: the streamed CSV is complete, duplicate-free and stably ordered."""
    ids, total = _list_ids_and_total(client)
    response = client.get("/v1/downloads/facilities.csv")
    assert response.status_code == 200, response.text
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert len(rows) == total
    assert {row["id"] for row in rows} == set(ids)
    keys = [(row["display_name"], row["id"]) for row in rows]
    assert keys == sorted(keys)


def test_304_then_bulk_export_on_same_client_stays_complete(client) -> None:
    """e41b711 (#18): an empty framed 304 must not corrupt the next download."""
    first = client.get("/v1/taxonomy")
    assert first.status_code == 200
    etag = first.headers["ETag"]
    second = client.get("/v1/taxonomy", headers={"If-None-Match": etag})
    assert second.status_code == 304
    assert second.content == b""
    assert second.headers["Content-Length"] == "0"
    assert second.headers["ETag"] == etag

    _, total = _list_ids_and_total(client)
    response = client.get("/v1/downloads/facilities.csv")
    assert response.status_code == 200
    rows = list(csv.DictReader(io.StringIO(response.text)))
    assert len(rows) == total


def test_seeded_record_chains_carry_required_provenance_fields(db_session) -> None:
    """Row 2 (scoped): schema-required provenance is non-null on every chain,
    and at least one exemplar chain carries every enumerated field."""
    row = db_session.execute(
        text(
            """
            SELECT
              (SELECT count(*) FROM source.records) AS records,
              (SELECT count(*) FROM source.records sr
                 JOIN source.releases r ON r.id = sr.release_id
                 JOIN source.datasets d ON d.id = r.dataset_id
                 JOIN source.agencies a ON a.id = d.agency_id
                WHERE a.short_code IS NULL OR a.name IS NULL
                   OR d.slug IS NULL OR d.name IS NULL
                   OR r.source_release_label IS NULL OR r.retrieved_at IS NULL
                   OR r.sha256 IS NULL OR r.sha256 = ''
                   OR sr.source_record_key IS NULL OR sr.raw_record_hash IS NULL
              ) AS missing_required,
              (SELECT count(*) FROM source.records sr
                 JOIN source.releases r ON r.id = sr.release_id
                 JOIN source.datasets d ON d.id = r.dataset_id
                 JOIN source.agencies a ON a.id = d.agency_id
                WHERE a.short_code <> '' AND d.slug <> ''
                  AND r.source_release_label <> ''
                  AND r.reference_period_start IS NOT NULL
                  AND r.reference_period_end IS NOT NULL
                  AND r.source_published_at IS NOT NULL
                  AND r.retrieved_at IS NOT NULL
                  AND r.sha256 <> '' AND r.parser_version IS NOT NULL
                  AND r.schema_version IS NOT NULL
              ) AS complete_chains
            """
        )
    ).one()
    assert row.records > 0
    assert row.missing_required == 0
    assert row.complete_chains >= 1


def test_every_seeded_point_carries_precision_and_method(db_session) -> None:
    """Row 5 (demo scope): every seeded coordinate row has precision+method.

    The universal claim stays a COUNTEREXAMPLE at the canonical contract
    level; see test_properties_round2.py::test_location_contract_*.
    """
    from philfacilities_core.db.models import FacilityLocation

    with_point = func.count().filter(
        FacilityLocation.latitude.is_not(None), FacilityLocation.longitude.is_not(None)
    )
    total, without_method, without_precision = db_session.execute(
        select(
            with_point,
            func.count().filter(
                FacilityLocation.latitude.is_not(None),
                FacilityLocation.longitude.is_not(None),
                FacilityLocation.method.is_(None),
            ),
            func.count().filter(
                FacilityLocation.latitude.is_not(None),
                FacilityLocation.longitude.is_not(None),
                FacilityLocation.precision.is_(None),
            ),
        )
    ).one()
    assert total > 0
    assert without_method == 0
    assert without_precision == 0


def test_api_points_carry_precision_and_method(client) -> None:
    """Row 5 (demo scope, API surface): located summaries expose both fields."""
    payload = client.get("/v1/facilities", params={"has_coordinates": "true", "limit": 100}).json()
    assert payload["items"]
    for item in payload["items"]:
        location = item["location"]
        assert location["latitude"] is not None
        assert location["longitude"] is not None
        assert location["precision"]
        assert location["method"]
