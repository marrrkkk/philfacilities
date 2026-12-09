"""Binary-COPY staging keeps every physical row, hash, and existing ID."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from philfacilities_core.db.models import Agency, Dataset, Release, SourceRecord
from philfacilities_ingest.contracts import (
    ParsedRelease,
    ParsedRow,
    ValidationIssue,
    ValidationResult,
)
from philfacilities_ingest.native import canonical_hash
from philfacilities_ingest.pipeline.staging import stage_source_records
from sqlalchemy import select

pytestmark = pytest.mark.integration


def _rows() -> list[ParsedRow]:
    return [
        ParsedRow("shared", "r1", {"b": 2, "a": 1}, {"b": 2, "a": 1}),
        ParsedRow("shared", "r2", {"ratio": 1e-07}, {"ratio": 1e-07}),
        ParsedRow("rejected", "r3", {"name": "Bad"}, {"name": "Bad"}),
    ]


def _validation() -> ValidationResult:
    return ValidationResult(
        issues=[ValidationIssue("bad_row", "error", "Rejected.", row_reference="r3")],
        accepted_rows=2,
        rejected_rows=1,
        rejected_row_references={"r3"},
    )


@pytest.fixture
def release(db_session):
    agency = Agency(name="COPY test agency", short_code="copy-test", publisher_type="government")
    db_session.add(agency)
    db_session.flush()
    dataset = Dataset(
        agency_id=agency.id,
        slug="copy-test-dataset",
        name="COPY test dataset",
        publication_status="blocked",
        redistribution_status="not_applicable",
        authority_level="synthetic",
        is_synthetic=True,
    )
    db_session.add(dataset)
    db_session.flush()
    record = Release(
        dataset_id=dataset.id,
        source_release_label="copy-test-release",
        retrieved_at=datetime.now(UTC),
        sha256="a" * 64,
        ingestion_status="processing",
        publication_status="internal",
        parser_version="test",
    )
    db_session.add(record)
    db_session.commit()
    yield record
    from philfacilities_core.db.models import QualityIssue

    # The session has autoflush disabled; flush pending issues before the
    # cleanup query so they cannot be inserted after the release is deleted.
    db_session.flush()
    # ON DELETE SET NULL can orphan an issue if the release is removed first;
    # remove this test's issues by code as well as by release id.
    for issue in db_session.scalars(
        select(QualityIssue).where(
            (QualityIssue.release_id == record.id) | (QualityIssue.issue_code == "bad_row")
        )
    ).all():
        db_session.delete(issue)
    for staged in db_session.scalars(
        select(SourceRecord).where(SourceRecord.release_id == record.id)
    ).all():
        db_session.delete(staged)
    db_session.flush()
    db_session.delete(record)
    db_session.flush()
    db_session.delete(dataset)
    db_session.flush()
    db_session.delete(agency)
    db_session.commit()


def test_copy_staging_upserts_set_based_and_flags_changes(db_session, release) -> None:
    by_key, by_row, pre_existing, unchanged = stage_source_records(
        db_session,
        release=release,
        parsed=ParsedRelease(rows=_rows(), parser_version="test", schema_version="test"),
        validation=_validation(),
        reprocess=False,
    )
    assert len(by_key) == 3
    assert set(pre_existing) == set()
    assert set(unchanged.values()) == {False}
    assert set(by_row) == {"r1", "r2", "r3"}

    stored = list(
        db_session.scalars(select(SourceRecord).where(SourceRecord.release_id == release.id)).all()
    )
    assert len(stored) == 3
    statuses = {record.row_number_or_page: record.validation_status for record in stored}
    assert statuses == {"r1": "valid", "r2": "valid", "r3": "rejected"}
    hashes = {record.row_number_or_page: record.raw_record_hash for record in stored}
    expected = {row.row_reference: canonical_hash(row.raw_payload) for row in _rows()}
    # The duplicate-key row keeps its deterministic suffix but the same hash.
    assert hashes["r1"] == expected["r1"]
    assert hashes["r3"] == expected["r3"]

    ids_before = {record.source_record_key: record.id for record in stored}
    db_session.commit()

    # A reprocess with unchanged payloads must preserve IDs and mark them
    # unchanged so the canonical loop skips re-asserting them.
    by_key2, _, pre_existing2, unchanged2 = stage_source_records(
        db_session,
        release=release,
        parsed=ParsedRelease(rows=_rows(), parser_version="test", schema_version="test"),
        validation=_validation(),
        reprocess=True,
    )
    assert set(pre_existing2) == set(by_key2)
    assert all(unchanged2.values())
    assert {key: by_key2[key].id for key in by_key2} == ids_before
    db_session.commit()

    changed = _rows()
    changed[0].raw_payload = {"b": 3, "a": 1}
    changed[0].normalized_payload = changed[0].raw_payload
    _, _, _, unchanged3 = stage_source_records(
        db_session,
        release=release,
        parsed=ParsedRelease(rows=changed, parser_version="test", schema_version="test"),
        validation=_validation(),
        reprocess=True,
    )
    assert unchanged3["shared"] is False
    assert all(value for key, value in unchanged3.items() if key != "shared")
