"""Reviewed identity decisions: exact refs, audited merges, and replay."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from philfacilities_core.db.models import (
    Agency,
    Dataset,
    Facility,
    FacilityLocation,
    FacilityRelationship,
    FacilitySourceLink,
    MatchCandidate,
    Release,
    SourceRecord,
)
from philfacilities_ingest.domain.curated import (
    CONFLICT,
    DUPLICATE_ID,
    EVIDENCE_MISSING,
    REF_AMBIGUOUS,
    REF_NOT_FOUND,
    SCHEMA_INVALID,
    CuratedError,
    apply_curated,
    validate_curated,
)
from philfacilities_ingest.domain.curated_identity import (
    IDENTITY_MERGE_FAILED,
    apply_identity,
    load_identity_decisions,
)
from sqlalchemy import delete, func, select

pytestmark = pytest.mark.integration

EVIDENCE = [
    {
        "url": "https://example.edu.ph/official-campus",
        "retrieved_at": "2026-12-03",
        "quote": "The official campus page names the unit.",
    }
]


_CREATED_IDS: list[uuid.UUID] = []
_CREATED_DATASET_IDS: list[uuid.UUID] = []
_CREATED_AGENCY_IDS: list[uuid.UUID] = []


@pytest.fixture(autouse=True)
def _cleanup_committed_fixtures(db_session):
    """Remove rows committed by an apply so later tests see a clean database."""

    _CREATED_IDS.clear()
    _CREATED_DATASET_IDS.clear()
    _CREATED_AGENCY_IDS.clear()
    yield
    db_session.rollback()
    if _CREATED_IDS:
        db_session.execute(delete(Facility).where(Facility.id.in_(_CREATED_IDS)))
    db_session.execute(
        delete(MatchCandidate).where(MatchCandidate.match_method == "curated_identity")
    )
    dataset_ids = set(_CREATED_DATASET_IDS)
    dataset_ids.update(
        db_session.scalars(select(Dataset.id).where(Dataset.slug == "curated-identity")).all()
    )
    if dataset_ids:
        db_session.execute(delete(Release).where(Release.dataset_id.in_(dataset_ids)))
        db_session.execute(delete(Dataset).where(Dataset.id.in_(dataset_ids)))
    if _CREATED_AGENCY_IDS:
        db_session.execute(
            delete(Agency).where(
                Agency.id.in_(_CREATED_AGENCY_IDS),
                ~select(Dataset.id).where(Dataset.agency_id == Agency.id).exists(),
            )
        )
    db_session.commit()


def _suffix() -> str:
    return uuid.uuid4().hex[:10]


def _facility(session, *, name: str, slug: str | None = None) -> Facility:
    suffix = _suffix()
    facility = Facility(
        slug=slug or f"{name.lower().replace(' ', '-')}-{suffix}",
        display_name=f"{name} {suffix}",
        facility_type="school",
        facility_subtype="HIGHER_EDUCATION_INSTITUTION",
        facility_kind="facility",
        inclusion_class="GOVERNMENT_FACILITY",
        ownership="government",
        ownership_type="GOVERNMENT_UNSPECIFIED",
        operator_type="GOVERNMENT_UNSPECIFIED",
        record_status="active_in_registry",
        publication_status="public",
        is_synthetic=True,
    )
    session.add(facility)
    session.flush()
    _CREATED_IDS.append(facility.id)
    session.add(
        FacilityLocation(
            facility_id=facility.id,
            latitude=14.16,
            longitude=121.24,
            precision="map_geocoded",
            method="test",
            is_current=True,
        )
    )
    session.flush()
    return facility


def _link(
    session,
    facility: Facility,
    *,
    agency_code: str,
    source_entity_id: str,
    unique: bool = True,
) -> tuple[str, str]:
    suffix = _suffix()
    if unique:
        source_entity_id = f"{source_entity_id}-{suffix}"
    agency = session.scalars(select(Agency).where(Agency.short_code == agency_code)).first()
    if agency is None:
        agency = Agency(
            name=f"Identity test agency {agency_code} {suffix}",
            short_code=agency_code,
            publisher_type="government",
        )
        session.add(agency)
        session.flush()
        _CREATED_AGENCY_IDS.append(agency.id)
    dataset = Dataset(
        agency_id=agency.id,
        slug=f"identity-test-{agency_code}-{suffix}",
        name="Identity test dataset",
        publication_status="published",
        redistribution_status="publicly_available_verified",
        authority_level="official",
    )
    session.add(dataset)
    session.flush()
    _CREATED_DATASET_IDS.append(dataset.id)
    release = Release(
        dataset_id=dataset.id,
        source_release_label=f"IDENTITY-TEST-{suffix}",
        retrieved_at=datetime.now(UTC),
        sha256=uuid.uuid4().hex * 2,
        ingestion_status="published",
        publication_status="published",
    )
    session.add(release)
    session.flush()
    record = SourceRecord(
        release_id=release.id,
        source_record_key=f"identity-record-{suffix}",
        raw_payload={"name": facility.display_name},
        raw_record_hash=uuid.uuid4().hex * 2,
    )
    session.add(record)
    session.flush()
    session.add(
        FacilitySourceLink(
            facility_id=facility.id,
            source_record_id=record.id,
            source_entity_id=source_entity_id,
            match_method="exact",
            match_status="accepted",
        )
    )
    session.flush()
    return agency_code, source_entity_id


def _decision(
    survivor: tuple[str, str],
    duplicates: list[tuple[str, str]],
    **overrides: Any,
) -> dict[str, Any]:
    values: dict[str, Any] = {
        "schema_version": 1,
        "decision_id": f"id-{uuid.uuid4().hex[:10]}",
        "action": "merge",
        "survivor": {
            "agency_code": survivor[0],
            "source_entity_id": survivor[1],
        },
        "duplicates": [{"agency_code": ref[0], "source_entity_id": ref[1]} for ref in duplicates],
        "reason": "The official campus record and the duplicate describe one campus.",
        "evidence": EVIDENCE,
        "reviewer": "role:data-maintainer",
        "reviewed_at": "2026-12-03",
    }
    values.update(overrides)
    return values


def _write(tmp_path: Path, *decisions: dict[str, Any]) -> Path:
    directory = tmp_path / "identity"
    directory.mkdir(parents=True, exist_ok=True)
    path = directory / "test.jsonl"
    path.write_text(
        "\n".join(json.dumps(record, sort_keys=True) for record in decisions) + "\n",
        encoding="utf-8",
    )
    return path


def test_schema_rejects_missing_evidence(tmp_path: Path) -> None:
    survivor = ("ched", "CHED-1")
    record = _decision(survivor, [("osm", "osm:way/1")])
    record.pop("evidence")
    path = _write(tmp_path, record)
    with pytest.raises(CuratedError) as exc:
        load_identity_decisions(path)
    assert exc.value.code == EVIDENCE_MISSING


def test_survivor_may_not_be_a_duplicate(tmp_path: Path) -> None:
    ref = ("osm", "osm:way/1")
    path = _write(tmp_path, _decision(ref, [ref]))
    with pytest.raises(CuratedError) as exc:
        load_identity_decisions(path)
    assert exc.value.code == CONFLICT


def test_duplicate_decision_id_fails(tmp_path: Path) -> None:
    record = _decision(("ched", "CHED-1"), [("osm", "osm:way/1")])
    path = _write(tmp_path, record, dict(record))
    with pytest.raises(CuratedError) as exc:
        load_identity_decisions(path)
    assert exc.value.code == DUPLICATE_ID


def test_exact_ref_not_found(db_session, tmp_path: Path) -> None:
    survivor = _facility(db_session, name="Survivor")
    survivor_ref = _link(db_session, survivor, agency_code="ched", source_entity_id="CHED-1")
    missing = _decision(survivor_ref, [("osm", "osm:way/missing")])
    path = _write(tmp_path, missing)
    try:
        with pytest.raises(CuratedError) as exc:
            validate_curated(db_session, path, only=["identity"])
        assert exc.value.code == REF_NOT_FOUND
    finally:
        db_session.rollback()


def test_exact_ref_ambiguous(db_session, tmp_path: Path) -> None:
    first = _facility(db_session, name="First")
    second = _facility(db_session, name="Second")
    survivor_ref = _link(db_session, first, agency_code="ched", source_entity_id="CHED-1")
    ambiguous_ref = _link(
        db_session,
        first,
        agency_code="osm",
        source_entity_id="osm:way/ambiguous",
        unique=False,
    )
    _link(
        db_session,
        second,
        agency_code="osm",
        source_entity_id="osm:way/ambiguous",
        unique=False,
    )
    path = _write(tmp_path, _decision(survivor_ref, [ambiguous_ref]))
    try:
        with pytest.raises(CuratedError) as exc:
            validate_curated(db_session, path, only=["identity"])
        assert exc.value.code == REF_AMBIGUOUS
    finally:
        db_session.rollback()


def test_merged_tombstone_ref_is_rejected(db_session, tmp_path: Path) -> None:
    survivor = _facility(db_session, name="Survivor")
    duplicate = _facility(db_session, name="Duplicate")
    survivor_ref = _link(db_session, survivor, agency_code="ched", source_entity_id="CHED-1")
    duplicate_ref = _link(db_session, duplicate, agency_code="osm", source_entity_id="osm:way/1")
    duplicate.record_status = "merged"
    db_session.flush()
    path = _write(tmp_path, _decision(survivor_ref, [duplicate_ref]))
    try:
        with pytest.raises(CuratedError) as exc:
            validate_curated(db_session, path, only=["identity"])
        assert exc.value.code == REF_NOT_FOUND
        assert "tombstone" in str(exc.value)
    finally:
        db_session.rollback()


def test_dry_run_writes_nothing(db_session, tmp_path: Path) -> None:
    survivor = _facility(db_session, name="Survivor")
    duplicate = _facility(db_session, name="Duplicate")
    survivor_ref = _link(db_session, survivor, agency_code="ched", source_entity_id="CHED-1")
    duplicate_ref = _link(db_session, duplicate, agency_code="osm", source_entity_id="osm:way/1")
    path = _write(tmp_path, _decision(survivor_ref, [duplicate_ref]))
    try:
        result = apply_curated(db_session, path, only=["identity"], apply=False)
        assert result["dry_run"] is True
        assert result["would_apply"] == 1
        assert duplicate.record_status == "active_in_registry"
        assert db_session.scalar(select(func.count()).select_from(MatchCandidate)) == 0
    finally:
        db_session.rollback()


def test_apply_merges_every_duplicate_and_is_idempotent(db_session, tmp_path: Path) -> None:
    survivor = _facility(db_session, name="Campus")
    first = _facility(db_session, name="First duplicate")
    second = _facility(db_session, name="Second duplicate")
    child = _facility(db_session, name="Child")
    survivor_ref = _link(
        db_session, survivor, agency_code="wikipedia", source_entity_id="wikipedia:en:1"
    )
    first_ref = _link(db_session, first, agency_code="osm", source_entity_id="osm:way/1")
    second_ref = _link(db_session, second, agency_code="osm", source_entity_id="osm:way/2")
    edge = FacilityRelationship(
        subject_facility_id=survivor.id,
        object_facility_id=child.id,
        relationship_type="PARENT_OF",
    )
    duplicate_edge = FacilityRelationship(
        subject_facility_id=first.id,
        object_facility_id=child.id,
        relationship_type="PARENT_OF",
    )
    db_session.add_all([edge, duplicate_edge])
    db_session.flush()
    path = _write(tmp_path, _decision(survivor_ref, [first_ref, second_ref]))
    try:
        result = apply_identity(db_session, path, apply=True)
        assert result["applied"] == 1
        assert result["noops"] == 0
        assert len(result["decisions"][0]["candidate_ids"]) == 2
        candidate_ids = result["decisions"][0]["candidate_ids"]
        second_candidates = list(
            db_session.scalars(
                select(MatchCandidate).where(
                    MatchCandidate.id.in_([uuid.UUID(item) for item in candidate_ids])
                )
            ).all()
        )
        assert len(second_candidates) == 2
        assert len({item.candidate_key for item in second_candidates}) == 2

        for duplicate in (first, second):
            db_session.refresh(duplicate)
            assert duplicate.record_status == "merged"
            assert duplicate.publication_status == "internal"
        for ref in (first_ref, second_ref):
            facility_id = db_session.scalar(
                select(FacilitySourceLink.facility_id)
                .join(
                    SourceRecord,
                    FacilitySourceLink.source_record_id == SourceRecord.id,
                )
                .join(Release, SourceRecord.release_id == Release.id)
                .join(Dataset, Release.dataset_id == Dataset.id)
                .join(Agency, Dataset.agency_id == Agency.id)
                .where(
                    Agency.short_code == ref[0],
                    FacilitySourceLink.source_entity_id == ref[1],
                )
            )
            assert facility_id == survivor.id

        parent_edges = list(
            db_session.scalars(
                select(FacilityRelationship).where(
                    FacilityRelationship.subject_facility_id == survivor.id,
                    FacilityRelationship.object_facility_id == child.id,
                    FacilityRelationship.relationship_type == "PARENT_OF",
                )
            ).all()
        )
        assert len(parent_edges) == 1
        assert parent_edges[0].evidence["merged_from"]

        replay = apply_identity(db_session, path, apply=True)
        assert replay["applied"] == 0
        assert replay["noops"] == 1
    finally:
        db_session.rollback()


def test_apply_refuses_second_parent_without_writing(db_session, tmp_path: Path) -> None:
    survivor = _facility(db_session, name="Survivor")
    duplicate = _facility(db_session, name="Duplicate")
    first_parent = _facility(db_session, name="First parent")
    second_parent = _facility(db_session, name="Second parent")
    survivor_ref = _link(db_session, survivor, agency_code="ched", source_entity_id="CHED-1")
    duplicate_ref = _link(db_session, duplicate, agency_code="osm", source_entity_id="osm:way/1")
    db_session.add_all(
        [
            FacilityRelationship(
                subject_facility_id=first_parent.id,
                object_facility_id=duplicate.id,
                relationship_type="PARENT_OF",
            ),
            FacilityRelationship(
                subject_facility_id=second_parent.id,
                object_facility_id=survivor.id,
                relationship_type="PARENT_OF",
            ),
        ]
    )
    db_session.commit()
    duplicate_id = duplicate.id
    path = _write(tmp_path, _decision(survivor_ref, [duplicate_ref]))
    try:
        with pytest.raises(CuratedError) as exc:
            apply_identity(db_session, path, apply=True)
        assert exc.value.code == IDENTITY_MERGE_FAILED
        assert "RELATIONSHIP_MULTI_PARENT" in str(exc.value)
        fresh = db_session.get(Facility, duplicate_id)
        assert fresh is not None
        assert fresh.record_status == "active_in_registry"
        assert fresh.publication_status == "public"
    finally:
        db_session.rollback()


def test_undo_restores_identity_merge(db_session, tmp_path: Path) -> None:
    from philfacilities_ingest.domain.matching import undo_match_merge

    survivor = _facility(db_session, name="Survivor")
    duplicate = _facility(db_session, name="Duplicate")
    child = _facility(db_session, name="Child")
    survivor_ref = _link(db_session, survivor, agency_code="ched", source_entity_id="CHED-1")
    duplicate_ref = _link(db_session, duplicate, agency_code="osm", source_entity_id="osm:way/1")
    edge = FacilityRelationship(
        subject_facility_id=duplicate.id,
        object_facility_id=child.id,
        relationship_type="PARENT_OF",
        evidence={"source": "identity-test"},
    )
    db_session.add(edge)
    db_session.flush()
    edge_id = edge.id
    path = _write(tmp_path, _decision(survivor_ref, [duplicate_ref]))
    try:
        result = apply_identity(db_session, path, apply=True)
        candidate_id = uuid.UUID(result["decisions"][0]["candidate_ids"][0])
        undo_match_merge(db_session, candidate_id, reviewer="role:data-maintainer")
        db_session.flush()

        db_session.refresh(duplicate)
        assert duplicate.record_status == "active_in_registry"
        assert duplicate.publication_status == "public"
        restored = db_session.get(FacilityRelationship, edge_id)
        assert restored is not None
        assert restored.subject_facility_id == duplicate.id
        assert restored.object_facility_id == child.id
        assert restored.evidence == {"source": "identity-test"}
    finally:
        db_session.rollback()


def test_unknown_kind_is_rejected(db_session, tmp_path: Path) -> None:
    with pytest.raises(CuratedError) as exc:
        apply_curated(db_session, tmp_path, only=["unknown"], apply=False)
    assert exc.value.code == SCHEMA_INVALID
