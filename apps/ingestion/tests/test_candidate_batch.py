"""Native candidate batches stay list-compatible for the adapter contract."""

from __future__ import annotations

from philfacilities_ingest.contracts import (
    AccreditationData,
    CandidateBatch,
    FacilityCandidate,
    LocationData,
    ParsedRelease,
    SchoolData,
    candidate_batch_from_candidates,
)
from philfacilities_ingest.pipeline.runner import _normalize_candidates


def _compact_rows() -> list[dict]:
    return [
        {
            "source_record_key": "row-1",
            "row_reference": "row:1",
            "display_name": "Batch School One",
            "facility_type": "school",
            "facility_subtype": "PUBLIC_ELEMENTARY_SCHOOL",
            "ownership": "government",
            "record_status": "unknown",
            "location": {
                "latitude": 14.5,
                "longitude": 121.0,
                "precision": "source_gps",
                "method": "source_gps",
            },
            "school": {"deped_school_id": "001", "sector": "public"},
            "accreditations": [
                {
                    "authority": "DOH",
                    "provider_category": "Hospital",
                    "sector_code": "G",
                }
            ],
        },
        {
            "source_record_key": "row-2",
            "row_reference": "row:2",
            "display_name": "Batch School Two",
            "facility_type": "school",
            "facility_subtype": None,
            "ownership": "private",
            "record_status": "unknown",
            "location": {"address_text": "1 Rizal Street", "psgc_code": "0100000000"},
        },
    ]


def test_batch_is_a_lazy_sequence_of_candidates() -> None:
    rows = _compact_rows()
    batch = CandidateBatch(rows, parser_version="test-1", native=True)

    assert len(batch) == 2
    assert batch.columns == tuple(rows[0])
    assert batch.native is True
    assert batch.native_rows is rows
    assert not batch._cache

    first = batch[0]
    assert isinstance(first, FacilityCandidate)
    assert isinstance(first.location, LocationData)
    assert isinstance(first.school, SchoolData)
    assert isinstance(first.accreditations[0], AccreditationData)
    assert first.accreditations[0].sector_code == "G"
    assert batch._cache == {0: first}

    assert [candidate.source_record_key for candidate in batch] == ["row-1", "row-2"]
    assert [candidate.source_record_key for candidate in batch[:1]] == ["row-1"]
    assert batch[1].location.psgc_code == "0100000000"

    batch.release_cache()
    assert not batch._cache


def test_batch_round_trips_built_candidates_without_field_loss() -> None:
    originals = list(CandidateBatch(_compact_rows()))
    batch = candidate_batch_from_candidates(originals, native=True)

    assert [candidate.source_record_key for candidate in batch] == [
        candidate.source_record_key for candidate in originals
    ]
    for rebuilt, original in zip(batch, originals, strict=True):
        assert rebuilt == original


def test_runner_detects_and_registers_a_native_batch() -> None:
    batch = CandidateBatch(_compact_rows(), native=True)

    class _Adapter:
        def normalize(self, parsed):
            return batch

    class _Session:
        def __init__(self) -> None:
            self.info: dict = {}

    session = _Session()
    stats: dict = {}
    candidates = _normalize_candidates(_Adapter(), object(), session, stats)

    assert candidates is batch
    assert session.info["native_candidate_batch"] is batch
    assert stats["native_candidate_batch"] is True


def test_parsed_release_carries_native_batch() -> None:
    batch = CandidateBatch(_compact_rows(), native=True)
    parsed = ParsedRelease(
        rows=[],
        parser_version="test-1",
        schema_version="test-v1",
        native_batch=batch,
    )
    assert parsed.native_batch is batch
