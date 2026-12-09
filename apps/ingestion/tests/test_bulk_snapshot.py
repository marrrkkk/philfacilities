"""Created-facility rollback snapshots are captured set-wise in bulk apply."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from geoalchemy2.elements import WKTElement
from philfacilities_core.db.models import (
    Agency,
    Dataset,
    Facility,
    FacilityLocation,
    Release,
    ReleaseFacilitySnapshot,
)
from philfacilities_ingest.pipeline.canonical import capture_facility_snapshot
from philfacilities_ingest.pipeline.release_rollback import (
    capture_updated_snapshots_set,
    flush_bulk_created_snapshots,
    start_bulk_snapshots,
)
from sqlalchemy import func, select

pytestmark = pytest.mark.integration


def test_created_snapshots_are_queued_then_inserted_in_one_statement(db_session) -> None:
    agency = Agency(name="Snapshot agency", short_code="snapshot-test", publisher_type="gov")
    db_session.add(agency)
    db_session.flush()
    dataset = Dataset(
        agency_id=agency.id,
        slug="snapshot-test-dataset",
        name="Snapshot test",
        publication_status="blocked",
        redistribution_status="not_applicable",
        authority_level="synthetic",
        is_synthetic=True,
    )
    db_session.add(dataset)
    db_session.flush()
    release = Release(
        dataset_id=dataset.id,
        source_release_label="snapshot-release",
        retrieved_at=datetime.now(UTC),
        sha256="c" * 64,
        ingestion_status="processing",
        publication_status="internal",
        parser_version="test",
    )
    db_session.add(release)
    db_session.flush()
    try:
        facilities = [
            Facility(
                slug=f"bulk-snapshot-{index}",
                display_name=f"Bulk snapshot {index}",
                facility_type="library",
                inclusion_class="GOVERNMENT_FACILITY",
                ownership="government",
                record_status="unknown",
                publication_status="internal",
                is_synthetic=True,
            )
            for index in range(3)
        ]
        db_session.add_all(facilities)
        db_session.flush()

        start_bulk_snapshots(db_session)
        for facility in facilities:
            capture_facility_snapshot(
                db_session, release=release, facility=facility, was_created=True
            )
        # Nothing is pending in the identity map before the batch flush.
        assert not db_session.new

        assert flush_bulk_created_snapshots(db_session, release) == 3
        rows = db_session.scalars(
            select(ReleaseFacilitySnapshot).where(ReleaseFacilitySnapshot.release_id == release.id)
        ).all()
        assert len(rows) == 3
        assert all(row.was_created and row.state is None for row in rows)
        assert {row.facility_id for row in rows} == {facility.id for facility in facilities}

        # Replaying the same batch must not duplicate or overwrite snapshots.
        assert flush_bulk_created_snapshots(db_session, release) == 0
        assert (
            db_session.scalar(
                select(func.count())
                .select_from(ReleaseFacilitySnapshot)
                .where(ReleaseFacilitySnapshot.release_id == release.id)
            )
            == 3
        )
    finally:
        # Everything above is uncommitted, including the COPY into the temp
        # table; a single rollback removes the whole fixture.
        db_session.rollback()


def test_updated_snapshots_are_captured_set_wise_with_children(db_session) -> None:
    agency = Agency(name="Updated snapshot agency", short_code="updated-snap", publisher_type="gov")
    db_session.add(agency)
    db_session.flush()
    dataset = Dataset(
        agency_id=agency.id,
        slug="updated-snapshot-dataset",
        name="Updated snapshot",
        publication_status="blocked",
        redistribution_status="not_applicable",
        authority_level="synthetic",
        is_synthetic=True,
    )
    db_session.add(dataset)
    db_session.flush()
    release = Release(
        dataset_id=dataset.id,
        source_release_label="updated-snapshot-release",
        retrieved_at=datetime.now(UTC),
        sha256="b" * 64,
        ingestion_status="processing",
        publication_status="internal",
        parser_version="test",
    )
    db_session.add(release)
    db_session.flush()
    facility = Facility(
        slug="updated-snapshot-facility",
        display_name="Updated snapshot facility",
        facility_type="library",
        inclusion_class="GOVERNMENT_FACILITY",
        ownership="government",
        record_status="unknown",
        publication_status="internal",
        is_synthetic=True,
    )
    db_session.add(facility)
    db_session.flush()
    db_session.add(
        FacilityLocation(
            facility_id=facility.id,
            geom=WKTElement("POINT(121 14.5)", srid=4326),
            latitude=14.5,
            longitude=121,
            precision="source_gps",
            is_current=True,
        )
    )
    db_session.flush()
    try:
        assert (
            capture_updated_snapshots_set(db_session, release=release, facility_ids=[facility.id])
            == 1
        )
        snapshot = db_session.scalars(
            select(ReleaseFacilitySnapshot).where(ReleaseFacilitySnapshot.release_id == release.id)
        ).one()
        assert snapshot.was_created is False
        assert snapshot.state["facility"]["display_name"] == "Updated snapshot facility"
        assert snapshot.state["children"]["facility_locations"][0]["geom_wkt"] == (
            "POINT (121 14.5)"
        )
        # A second capture is a no-op: the earliest snapshot wins.
        assert (
            capture_updated_snapshots_set(db_session, release=release, facility_ids=[facility.id])
            == 0
        )
    finally:
        db_session.rollback()
