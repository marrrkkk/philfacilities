"""Set-based location inserts preserve EWKB points and current precedence."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from philfacilities_core.db.models import (
    Agency,
    Dataset,
    Facility,
    FacilityLocation,
    Release,
    SourceRecord,
)
from philfacilities_ingest import native
from philfacilities_ingest.pipeline.canonical import (
    PENDING_LOCATIONS_KEY,
    flush_facility_locations,
)
from sqlalchemy import select, text

pytestmark = pytest.mark.integration


def test_location_flush_writes_ewkb_and_current_flag(db_session) -> None:
    agency = Agency(name="Location agency", short_code="location-test", publisher_type="gov")
    db_session.add(agency)
    db_session.flush()
    dataset = Dataset(
        agency_id=agency.id,
        slug="location-test-dataset",
        name="Location test",
        publication_status="blocked",
        redistribution_status="not_applicable",
        authority_level="synthetic",
        is_synthetic=True,
    )
    db_session.add(dataset)
    db_session.flush()
    release = Release(
        dataset_id=dataset.id,
        source_release_label="location-release",
        retrieved_at=datetime.now(UTC),
        sha256="f" * 64,
        ingestion_status="processing",
        publication_status="internal",
        parser_version="test",
    )
    db_session.add(release)
    db_session.flush()
    facility = Facility(
        slug="bulk-location-facility",
        display_name="Bulk location facility",
        facility_type="library",
        inclusion_class="GOVERNMENT_FACILITY",
        ownership="government",
        record_status="unknown",
        publication_status="internal",
        is_synthetic=True,
    )
    db_session.add(facility)
    db_session.flush()
    record = SourceRecord(
        release_id=release.id,
        source_record_key="location-record",
        row_number_or_page="row:1",
        raw_payload={"name": "Bulk location facility"},
        raw_record_hash="a" * 64,
        validation_status="valid",
    )
    db_session.add(record)
    db_session.flush()
    try:
        rows = db_session.info.setdefault(PENDING_LOCATIONS_KEY, [])
        rows.append(
            {
                "id": uuid.uuid4(),
                "facility_id": facility.id,
                "source_record_id": record.id,
                "geom": native.ewkb_point(121.0, 14.5),
                "latitude": Decimal("14.500000"),
                "longitude": Decimal("121.000000"),
                "precision": "source_gps",
                "method": "openstreetmap_pbf_node",
                "address_text": None,
                "postal_code": None,
                "psgc_code": "0100000000",
                "review_status": "source_supplied",
                "is_current": True,
            }
        )
        rows.append(
            {
                "id": uuid.uuid4(),
                "facility_id": facility.id,
                "source_record_id": record.id,
                "geom": None,
                "latitude": None,
                "longitude": None,
                "precision": "unknown",
                "method": None,
                "address_text": "1 Rizal Street",
                "postal_code": "1000",
                "psgc_code": None,
                "review_status": "source_supplied",
                "is_current": False,
            }
        )
        flush_facility_locations(db_session)

        locations = db_session.scalars(
            select(FacilityLocation).where(FacilityLocation.facility_id == facility.id)
        ).all()
        assert len(locations) == 2
        current = next(location for location in locations if location.is_current)
        history = next(location for location in locations if not location.is_current)
        assert str(current.latitude) == "14.500000"
        assert str(current.longitude) == "121.000000"
        assert current.psgc_code == "0100000000"
        assert current.geom is not None
        wkt = db_session.execute(
            text("SELECT ST_AsText(geom::geometry) FROM core.facility_locations WHERE id = :id"),
            {"id": current.id},
        ).scalar()
        assert wkt == "POINT(121 14.5)"
        assert history.geom is None
        assert history.address_text == "1 Rizal Street"
    finally:
        db_session.rollback()
