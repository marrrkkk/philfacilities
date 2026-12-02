"""The OSM location preference pass must issue a fixed number of statements."""

from __future__ import annotations

import uuid

import philfacilities_ingest.domain.location_preference as location_preference


class _Result:
    def __init__(self, rows: list[dict]) -> None:
        self._rows = rows

    def mappings(self):
        return self

    def all(self):
        return self._rows


class _Session:
    def __init__(self, rows: list[dict]) -> None:
        self.rows = rows
        self.calls: list[str] = []
        self.commits = 0

    def execute(self, statement, params=None):
        text = str(statement)
        self.calls.append(text)
        if "with osm" in text:
            return _Result(self.rows)
        return _Result([])

    def commit(self) -> None:
        self.commits += 1


def _row(index: int, *, current: uuid.UUID | None) -> dict:
    return {
        "facility_id": uuid.uuid4(),
        "location_id": uuid.uuid4(),
        "source_record_id": uuid.uuid4(),
        "latitude": 14.5,
        "longitude": 121.0,
        "precision": "map_geocoded",
        "method": "openstreetmap_pbf_node",
        "dataset": "osm-facilities",
        "current_id": current,
        "current_latitude": 14.1,
        "current_longitude": 120.1,
        "current_precision": "unknown",
    }


def test_dry_run_uses_one_query() -> None:
    rows = [_row(i, current=uuid.uuid4()) for i in range(250)]
    session = _Session(rows)

    stats = location_preference.prefer_osm_locations(session, dry_run=True)

    assert len(session.calls) == 1
    assert session.commits == 0
    assert stats["promoted"] == 250
    assert stats["no_current"] == 0


def test_apply_uses_four_writes_regardless_of_batch_size() -> None:
    rows = [_row(i, current=uuid.uuid4() if i % 2 else None) for i in range(250)]
    session = _Session(rows)

    stats = location_preference.prefer_osm_locations(session, dry_run=False)

    # One ranking query plus retire/promote/events/assertions; no per-row SELECT.
    assert len(session.calls) == 5
    assert session.commits == 1
    assert stats["promoted"] == 250
    assert stats["no_current"] == 125
