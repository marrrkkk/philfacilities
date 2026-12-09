"""A facility with an OSM point uses it as its current location."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from philfacilities_core.db.models import (
    Agency,
    AttributeAssertion,
    Dataset,
    Facility,
    FacilityChangeEvent,
    FacilityLocation,
    Release,
    SourceRecord,
)
from philfacilities_ingest.domain.location_preference import (
    CHANGE_TYPE,
    PREFERENCE_VERSION,
    prefer_osm_locations,
)
from sqlalchemy import func, select

pytestmark = pytest.mark.integration


def _record(db_session, slug: str, agency: Agency) -> tuple[SourceRecord, Release, Dataset]:
    dataset = Dataset(
        agency_id=agency.id,
        slug=slug,
        name=f"{slug} test dataset",
        publication_status="published",
        redistribution_status="not_applicable",
        authority_level="community" if slug.startswith("osm-") else "official",
        is_synthetic=True,
    )
    db_session.add(dataset)
    db_session.flush()
    release = Release(
        dataset_id=dataset.id,
        source_release_label=f"{slug}-release",
        retrieved_at=datetime.now(UTC),
        sha256=slug.encode().hex()[:64].ljust(64, "0"),
        ingestion_status="published",
        publication_status="published",
        parser_version="test",
    )
    db_session.add(release)
    db_session.flush()
    record = SourceRecord(
        release_id=release.id,
        source_record_key=f"{slug}-record",
        raw_payload={"name": "Test"},
        raw_record_hash=slug.encode().hex()[:64].ljust(64, "0"),
        validation_status="valid",
    )
    db_session.add(record)
    db_session.flush()
    return record, release, dataset


def test_prefer_osm_locations_promotes_and_is_idempotent(db_session) -> None:
    agency = Agency(
        name="Preference test agency", short_code="pref-test", publisher_type="government"
    )
    db_session.add(agency)
    db_session.flush()
    other, other_release, other_dataset = _record(db_session, "official-pref-test", agency)
    osm, osm_release, osm_dataset = _record(db_session, "osm-pref-test", agency)
    created_releases = [other_release, osm_release]
    created_datasets = [other_dataset, osm_dataset]
    facility = Facility(
        slug="preference-test-facility",
        display_name="Preference Test Facility",
        facility_type="health_facility",
        inclusion_class="GOVERNMENT_FACILITY",
        ownership="unknown",
        record_status="unknown",
        publication_status="public",
        is_synthetic=True,
    )
    db_session.add(facility)
    db_session.flush()
    current = FacilityLocation(
        facility_id=facility.id,
        source_record_id=other.id,
        latitude=14.1,
        longitude=120.1,
        precision="unknown",
        review_status="source_supplied",
        is_current=True,
    )
    osm_location = FacilityLocation(
        facility_id=facility.id,
        source_record_id=osm.id,
        latitude=14.6,
        longitude=121.0,
        precision="map_geocoded",
        method="openstreetmap_pbf_node",
        review_status="community_fallback",
        is_current=False,
    )
    db_session.add_all([current, osm_location])
    db_session.commit()

    try:
        dry = prefer_osm_locations(db_session, dry_run=True)
        assert dry["promoted"] == 1
        db_session.refresh(current)
        db_session.refresh(osm_location)
        assert current.is_current is True and osm_location.is_current is False

        applied = prefer_osm_locations(db_session, dry_run=False)
        assert applied["promoted"] == 1
        db_session.refresh(current)
        db_session.refresh(osm_location)
        assert current.is_current is False and current.valid_to is not None
        assert osm_location.is_current is True and osm_location.valid_to is None

        events = db_session.scalars(
            select(FacilityChangeEvent).where(
                FacilityChangeEvent.facility_id == facility.id,
                FacilityChangeEvent.change_type == CHANGE_TYPE,
            )
        ).all()
        assert len(events) == 1
        claims = db_session.scalars(
            select(AttributeAssertion).where(
                AttributeAssertion.facility_id == facility.id,
                AttributeAssertion.transformation_version == PREFERENCE_VERSION,
            )
        ).all()
        assert {claim.attribute_name for claim in claims} == {
            "location.latitude",
            "location.longitude",
            "location.precision",
            "location.method",
        }

        again = prefer_osm_locations(db_session, dry_run=False)
        assert again["promoted"] == 0
        assert again["already_current"] >= 1
        assert (
            db_session.scalar(
                select(func.count())
                .select_from(FacilityChangeEvent)
                .where(
                    FacilityChangeEvent.facility_id == facility.id,
                    FacilityChangeEvent.change_type == CHANGE_TYPE,
                )
            )
            == 1
        )
    finally:
        db_session.delete(facility)
        for release in created_releases:
            db_session.delete(release)
        db_session.flush()
        for dataset in created_datasets:
            db_session.delete(dataset)
        db_session.flush()
        db_session.delete(agency)
        db_session.commit()
