"""Set-based source-link writes preserve the original match provenance."""

from __future__ import annotations

from datetime import UTC, datetime

import pytest
from philfacilities_core.db.models import (
    Agency,
    Dataset,
    Facility,
    FacilitySourceLink,
    Release,
    SourceRecord,
)
from philfacilities_ingest.pipeline.canonical import (
    PENDING_LINKS_KEY,
    flush_facility_source_links,
)
from sqlalchemy import select

pytestmark = pytest.mark.integration


def test_link_upsert_keeps_original_match_method_on_replay(db_session) -> None:
    agency = Agency(name="Link agency", short_code="link-test", publisher_type="gov")
    db_session.add(agency)
    db_session.flush()
    dataset = Dataset(
        agency_id=agency.id,
        slug="link-test-dataset",
        name="Link test",
        publication_status="blocked",
        redistribution_status="not_applicable",
        authority_level="synthetic",
        is_synthetic=True,
    )
    db_session.add(dataset)
    db_session.flush()
    release = Release(
        dataset_id=dataset.id,
        source_release_label="link-release",
        retrieved_at=datetime.now(UTC),
        sha256="d" * 64,
        ingestion_status="processing",
        publication_status="internal",
        parser_version="test",
    )
    db_session.add(release)
    db_session.flush()
    facility = Facility(
        slug="bulk-link-facility",
        display_name="Bulk link facility",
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
        source_record_key="link-record",
        row_number_or_page="row:1",
        raw_payload={"name": "Bulk link facility"},
        raw_record_hash="e" * 64,
        validation_status="valid",
    )
    db_session.add(record)
    db_session.flush()
    try:

        def queue(method: str, entity: str, version: str) -> None:
            db_session.info.setdefault(PENDING_LINKS_KEY, []).append(
                {
                    "facility_id": facility.id,
                    "source_record_id": record.id,
                    "source_entity_id": entity,
                    "match_method": method,
                    "match_status": "automatic_high_confidence",
                    "evidence": {
                        "source_entity_id": entity,
                        "source_record_key": "link-record",
                        "parser_version": version,
                    },
                }
            )

        queue("explicit_crosswalk", "entity-1", "v1")
        flush_facility_source_links(db_session)
        links = db_session.scalars(
            select(FacilitySourceLink).where(FacilitySourceLink.facility_id == facility.id)
        ).all()
        assert len(links) == 1
        assert links[0].match_method == "explicit_crosswalk"
        assert str(links[0].match_confidence) == "1.000"
        assert links[0].evidence["parser_version"] == "v1"

        # A replay must refresh evidence but never downgrade the match method.
        queue("new_canonical_record", "entity-2", "v2")
        flush_facility_source_links(db_session)
        db_session.expire_all()
        links = db_session.scalars(
            select(FacilitySourceLink).where(FacilitySourceLink.facility_id == facility.id)
        ).all()
        assert len(links) == 1
        assert links[0].match_method == "explicit_crosswalk"
        assert links[0].source_entity_id == "entity-2"
        assert links[0].evidence["parser_version"] == "v2"
    finally:
        db_session.rollback()
