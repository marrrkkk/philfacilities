"""Relationship-safe merges: move, dedupe, collapse, refuse, and undo."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

import pytest
from philfacilities_core.db.models import (
    Agency,
    Dataset,
    Facility,
    FacilityLocation,
    FacilityRelationship,
    FacilitySourceLink,
    Release,
    SourceRecord,
)
from sqlalchemy import select

pytestmark = pytest.mark.integration


def _fixture(session) -> dict[str, object]:
    from philfacilities_ingest.domain.matching import enqueue_match_candidate

    suffix = uuid.uuid4().hex[:10]
    agency = Agency(name=f"Merge test agency {suffix}", short_code=f"MT-{suffix}")
    session.add(agency)
    session.flush()
    dataset = Dataset(
        agency_id=agency.id,
        slug=f"merge-test-{suffix}",
        name="Merge test dataset",
        publication_status="public",
        redistribution_status="publicly_available_verified",
        coverage_scope="SELECTED_LGUS",
    )
    session.add(dataset)
    session.flush()
    release = Release(
        dataset_id=dataset.id,
        source_release_label=f"MERGE-TEST-{suffix}",
        retrieved_at=datetime.now(UTC),
        sha256=uuid.uuid4().hex * 2,
        ingestion_status="published",
        publication_status="public",
    )
    session.add(release)
    session.flush()
    source_record = SourceRecord(
        release_id=release.id,
        source_record_key=f"source-{suffix}",
        raw_payload={"name": "Test Health Centre"},
        raw_record_hash=uuid.uuid4().hex * 2,
    )
    session.add(source_record)
    session.flush()
    source = Facility(
        slug=f"test-health-centre-source-{suffix}",
        display_name=f"Test Health Centre {suffix}",
        facility_type="health_facility",
        facility_subtype="OTHER_HEALTH_FACILITY",
        inclusion_class="GOVERNMENT_FACILITY",
        ownership_type="GOVERNMENT_UNSPECIFIED",
        operator_type="GOVERNMENT_UNSPECIFIED",
        record_status="active_in_registry",
        publication_status="public",
        is_synthetic=True,
    )
    target = Facility(
        slug=f"test-health-centre-target-{suffix}",
        display_name=f"Test Health Centre {suffix}",
        facility_type="health_facility",
        facility_subtype="OTHER_HEALTH_FACILITY",
        inclusion_class="GOVERNMENT_FACILITY",
        ownership_type="GOVERNMENT_UNSPECIFIED",
        operator_type="GOVERNMENT_UNSPECIFIED",
        record_status="active_in_registry",
        publication_status="public",
        is_synthetic=True,
    )
    session.add_all([source, target])
    session.flush()
    session.add(
        FacilitySourceLink(
            facility_id=source.id,
            source_record_id=source_record.id,
            match_method="exact",
            match_status="accepted",
        )
    )
    source_location = FacilityLocation(
        facility_id=source.id,
        latitude=14.5995,
        longitude=120.9842,
        precision="map_geocoded",
        address_text="Source address",
        is_current=True,
    )
    target_location = FacilityLocation(
        facility_id=target.id,
        latitude=14.6000,
        longitude=120.9850,
        precision="map_geocoded",
        address_text="Target address",
        is_current=True,
    )
    session.add_all([source_location, target_location])
    session.flush()
    candidate, created = enqueue_match_candidate(
        session,
        source_record=source_record,
        source_facility=source,
        candidate_facility=target,
        source_agency_code=agency.short_code,
        candidate_agency_code="OTHER",
        source_location=source_location,
        candidate_location=target_location,
    )
    assert created and candidate is not None
    return {
        "source": source,
        "target": target,
        "candidate": candidate,
        "source_location": source_location,
        "target_location": target_location,
    }


def _related_facility(session, *, name: str) -> Facility:
    suffix = uuid.uuid4().hex[:10]
    facility = Facility(
        slug=f"{name}-{suffix}",
        display_name=f"{name} {suffix}",
        facility_type="health_facility",
        facility_subtype="OTHER_HEALTH_FACILITY",
        inclusion_class="GOVERNMENT_FACILITY",
        ownership_type="GOVERNMENT_UNSPECIFIED",
        operator_type="GOVERNMENT_UNSPECIFIED",
        record_status="active_in_registry",
        publication_status="public",
        is_synthetic=True,
    )
    session.add(facility)
    session.flush()
    return facility


def test_merge_moves_parent_of_edge(db_session) -> None:
    from philfacilities_ingest.domain.matching import (
        accept_match_candidate,
        merge_match_candidate,
    )

    try:
        data = _fixture(db_session)
        source = data["source"]
        target = data["target"]
        candidate = data["candidate"]
        child = _related_facility(db_session, name="moved-child")
        relationship = FacilityRelationship(
            subject_facility_id=source.id,
            object_facility_id=child.id,
            relationship_type="PARENT_OF",
            evidence={"source": "test"},
        )
        db_session.add(relationship)
        db_session.flush()

        accept_match_candidate(db_session, candidate.id, reviewer="reviewer-1")
        merge_match_candidate(db_session, candidate.id, reviewer="reviewer-1")
        db_session.flush()
        db_session.refresh(relationship)

        assert relationship.subject_facility_id == target.id
        assert relationship.object_facility_id == child.id
        assert relationship.evidence["merged_from"]
        assert relationship.evidence["merged_from"][0]["deleted_edge"]["id"] == str(relationship.id)
    finally:
        db_session.rollback()


def test_merge_deduplicates_edge(db_session) -> None:
    from philfacilities_ingest.domain.matching import (
        accept_match_candidate,
        merge_match_candidate,
    )

    try:
        data = _fixture(db_session)
        source = data["source"]
        target = data["target"]
        candidate = data["candidate"]
        child = _related_facility(db_session, name="deduplicated-child")
        source_edge = FacilityRelationship(
            subject_facility_id=source.id,
            object_facility_id=child.id,
            relationship_type="PARENT_OF",
            evidence={"from": "source"},
        )
        target_edge = FacilityRelationship(
            subject_facility_id=target.id,
            object_facility_id=child.id,
            relationship_type="PARENT_OF",
            evidence={"from": "target"},
        )
        db_session.add_all([source_edge, target_edge])
        db_session.flush()

        accept_match_candidate(db_session, candidate.id, reviewer="reviewer-1")
        merge_match_candidate(db_session, candidate.id, reviewer="reviewer-1")
        db_session.flush()

        rows = list(
            db_session.scalars(
                select(FacilityRelationship).where(
                    FacilityRelationship.subject_facility_id == target.id,
                    FacilityRelationship.object_facility_id == child.id,
                    FacilityRelationship.relationship_type == "PARENT_OF",
                )
            ).all()
        )
        assert len(rows) == 1
        assert rows[0].id == target_edge.id
        assert rows[0].evidence["from"] == "target"
        assert rows[0].evidence["merged_from"][0]["deleted_edge"]["id"] == str(source_edge.id)
        assert (
            db_session.scalar(
                select(FacilityRelationship.id).where(FacilityRelationship.id == source_edge.id)
            )
            is None
        )
    finally:
        db_session.rollback()


def test_merge_collapses_self_loop(db_session) -> None:
    from philfacilities_ingest.domain.matching import (
        accept_match_candidate,
        merge_match_candidate,
    )

    try:
        data = _fixture(db_session)
        source = data["source"]
        target = data["target"]
        candidate = data["candidate"]
        relationship = FacilityRelationship(
            subject_facility_id=source.id,
            object_facility_id=target.id,
            relationship_type="PARENT_OF",
        )
        db_session.add(relationship)
        db_session.flush()
        relationship_id = relationship.id

        accept_match_candidate(db_session, candidate.id, reviewer="reviewer-1")
        merge_match_candidate(db_session, candidate.id, reviewer="reviewer-1")
        db_session.flush()

        assert (
            db_session.scalar(
                select(FacilityRelationship.id).where(FacilityRelationship.id == relationship_id)
            )
            is None
        )
        assert (
            db_session.scalar(
                select(FacilityRelationship.id).where(
                    FacilityRelationship.subject_facility_id == target.id,
                    FacilityRelationship.object_facility_id == target.id,
                )
            )
            is None
        )
    finally:
        db_session.rollback()


def test_merge_refuses_second_parent(db_session) -> None:
    from philfacilities_ingest.domain.matching import (
        MatchingError,
        accept_match_candidate,
        merge_match_candidate,
    )

    try:
        data = _fixture(db_session)
        source = data["source"]
        target = data["target"]
        candidate = data["candidate"]
        first_parent = _related_facility(db_session, name="first-parent")
        second_parent = _related_facility(db_session, name="second-parent")
        db_session.add_all(
            [
                FacilityRelationship(
                    subject_facility_id=first_parent.id,
                    object_facility_id=source.id,
                    relationship_type="PARENT_OF",
                ),
                FacilityRelationship(
                    subject_facility_id=second_parent.id,
                    object_facility_id=target.id,
                    relationship_type="PARENT_OF",
                ),
            ]
        )
        db_session.flush()

        accept_match_candidate(db_session, candidate.id, reviewer="reviewer-1")
        with pytest.raises(MatchingError, match="RELATIONSHIP_MULTI_PARENT"):
            merge_match_candidate(db_session, candidate.id, reviewer="reviewer-1")
        db_session.flush()
        db_session.refresh(source)
        assert source.record_status == "active_in_registry"
        assert source.publication_status == "public"
        assert candidate.match_status == "accepted"
    finally:
        db_session.rollback()


def test_undo_restores_relationships(db_session) -> None:
    from philfacilities_ingest.domain.matching import (
        accept_match_candidate,
        merge_match_candidate,
        undo_match_merge,
    )

    try:
        data = _fixture(db_session)
        source = data["source"]
        candidate = data["candidate"]
        child = _related_facility(db_session, name="undo-child")
        relationship = FacilityRelationship(
            subject_facility_id=source.id,
            object_facility_id=child.id,
            relationship_type="PARENT_OF",
            evidence={"source": "test"},
        )
        db_session.add(relationship)
        db_session.flush()
        relationship_id = relationship.id

        accept_match_candidate(db_session, candidate.id, reviewer="reviewer-1")
        merge_match_candidate(db_session, candidate.id, reviewer="reviewer-1")
        db_session.flush()
        undo_match_merge(db_session, candidate.id, reviewer="reviewer-2")
        db_session.flush()

        restored = db_session.get(FacilityRelationship, relationship_id)
        assert restored is not None
        assert restored.subject_facility_id == source.id
        assert restored.object_facility_id == child.id
        assert restored.evidence == {"source": "test"}
        assert candidate.resolution["restored_counts"]["facility_relationships"] == 1
    finally:
        db_session.rollback()
