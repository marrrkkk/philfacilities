"""Deterministic build manifest and logical hash behaviour."""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime, timedelta

import pytest
from philfacilities_core.db.models import (
    Agency,
    Dataset,
    Facility,
    FacilityRelationship,
    FacilitySourceLink,
    Release,
    SourceRecord,
)
from philfacilities_ingest.pipeline.build_manifest import (
    BUILD_UNLINKED_FACILITY,
    DETERMINISM_HASH_MISMATCH,
    INPUT_CHECKSUM_MISMATCH,
    RELATIONSHIP_ENDPOINT_NOT_PUBLIC,
    BuildManifestError,
    build_manifest,
    facility_key_map,
    verify_manifest,
)
from sqlalchemy import select

pytestmark = pytest.mark.integration


def _published_facility(session) -> Facility:
    return session.scalars(
        select(Facility)
        .where(Facility.publication_status == "public", Facility.record_status != "merged")
        .order_by(Facility.slug)
        .limit(1)
    ).one()


def _source_fixture(session, *, copies: int = 1) -> tuple[Facility, str]:
    suffix = uuid.uuid4().hex[:10]
    agency = Agency(name=f"Manifest agency {suffix}", short_code=f"MF-{suffix}")
    session.add(agency)
    session.flush()
    dataset = Dataset(
        agency_id=agency.id,
        slug=f"manifest-{suffix}",
        name="Manifest test dataset",
        publication_status="published",
        redistribution_status="publicly_available_verified",
        authority_level="official",
    )
    session.add(dataset)
    session.flush()
    release = Release(
        dataset_id=dataset.id,
        source_release_label=f"MANIFEST-{suffix}",
        retrieved_at=datetime.now(UTC),
        sha256=uuid.uuid4().hex * 2,
        ingestion_status="published",
        publication_status="published",
    )
    session.add(release)
    session.flush()
    facility = Facility(
        slug=f"manifest-facility-{suffix}",
        display_name=f"Manifest Test Facility {suffix}",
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
    entity_id = f"entity-{suffix}"
    for index in range(copies):
        record = SourceRecord(
            release_id=release.id,
            source_record_key=f"record-{suffix}-{index}",
            raw_payload={"name": facility.display_name},
            raw_record_hash=uuid.uuid4().hex * 2,
        )
        session.add(record)
        session.flush()
        session.add(
            FacilitySourceLink(
                facility_id=facility.id,
                source_record_id=record.id,
                source_entity_id=entity_id,
                match_method="exact",
                match_status="accepted",
            )
        )
    session.flush()
    return facility, f"{agency.short_code}:{entity_id}"


def test_duplicate_source_links_do_not_change_key(db_session) -> None:
    try:
        facility, expected_key = _source_fixture(db_session, copies=2)
        keys = facility_key_map(db_session)
        assert keys[facility.id] == expected_key
    finally:
        db_session.rollback()


def test_same_inputs_same_hash(db_session) -> None:
    first = build_manifest(
        db_session,
        code_state={"commit": "test", "dirty": False},
    )
    second = build_manifest(
        db_session,
        code_state={"commit": "test", "dirty": False},
    )
    assert first["logical_hash"] == second["logical_hash"]


def test_changed_value_changes_hash(db_session) -> None:
    facility = _published_facility(db_session)
    original = facility.display_name
    try:
        before = build_manifest(db_session, code_state={"commit": "test", "dirty": False})
        facility.display_name = f"{original} (changed)"
        db_session.flush()
        after = build_manifest(db_session, code_state={"commit": "test", "dirty": False})
        assert before["logical_hash"] != after["logical_hash"]
    finally:
        facility.display_name = original
        db_session.flush()
        db_session.rollback()


def test_uuid_and_timestamp_ignored(db_session) -> None:
    facility = _published_facility(db_session)
    original_updated = facility.updated_at
    try:
        before = build_manifest(db_session, code_state={"commit": "test", "dirty": False})
        facility.updated_at = datetime.now(UTC) + timedelta(days=1)
        db_session.flush()
        after = build_manifest(db_session, code_state={"commit": "test", "dirty": False})
        assert before["logical_hash"] == after["logical_hash"]
    finally:
        facility.updated_at = original_updated
        db_session.flush()
        db_session.rollback()


def test_published_unlinked_facility_fails(db_session) -> None:
    suffix = uuid.uuid4().hex[:10]
    facility = Facility(
        slug=f"unlinked-{suffix}",
        display_name=f"Unlinked Published Facility {suffix}",
        facility_type="school",
        facility_kind="facility",
        inclusion_class="GOVERNMENT_FACILITY",
        record_status="active_in_registry",
        publication_status="public",
        is_synthetic=True,
    )
    db_session.add(facility)
    db_session.flush()
    try:
        with pytest.raises(BuildManifestError) as excinfo:
            build_manifest(db_session, code_state={"commit": "test", "dirty": False})
        assert excinfo.value.code == BUILD_UNLINKED_FACILITY
        assert excinfo.value.details["count"] == 1
    finally:
        db_session.rollback()


def test_manifest_lists_inputs(db_session, tmp_path) -> None:
    output = tmp_path / "manifest.json"
    document = build_manifest(
        db_session,
        output,
        curated_root=tmp_path / "curated",
        code_state={"commit": "test", "dirty": False},
    )
    on_disk = json.loads(output.read_text(encoding="utf-8"))
    assert on_disk["logical_hash"] == document["logical_hash"]
    assert on_disk["inputs"]["releases"]
    assert all(row["sha256"] for row in on_disk["inputs"]["releases"])
    assert on_disk["inputs"]["curated"] == []


def test_schema_file_is_not_a_curated_input(db_session, tmp_path) -> None:
    curated_root = tmp_path / "curated"
    (curated_root / "schema").mkdir(parents=True)
    (curated_root / "schema" / "correction.schema.json").write_text(
        '{"type": "object"}\n', encoding="utf-8"
    )
    (curated_root / "corrections").mkdir()
    (curated_root / "corrections" / "pilot.jsonl").write_text(
        '{"correction_id": "corr-1"}\n', encoding="utf-8"
    )
    document = build_manifest(
        db_session,
        code_state={"commit": "test", "dirty": False},
        curated_root=curated_root,
    )
    paths = [row["path"] for row in document["inputs"]["curated"]]
    assert len(paths) == 1
    assert paths[0].endswith("corrections/pilot.jsonl")
    assert all("schema/" not in path for path in paths)


def test_verify_detects_changed_input(db_session, tmp_path) -> None:
    output = tmp_path / "manifest.json"
    build_manifest(db_session, output, code_state={"commit": "test", "dirty": False})
    release = db_session.scalars(
        select(Release)
        .where(Release.publication_status == "published")
        .order_by(Release.id)
        .limit(1)
    ).one()
    original = release.sha256
    try:
        release.sha256 = uuid.uuid4().hex * 2
        db_session.flush()
        result = verify_manifest(db_session, output)
        assert not result["ok"]
        assert any(error["code"] == INPUT_CHECKSUM_MISMATCH for error in result["errors"])
    finally:
        release.sha256 = original
        db_session.flush()
        db_session.rollback()


def test_verify_detects_changed_curated_file(db_session, tmp_path) -> None:
    curated_root = tmp_path / "curated"
    curated_root.mkdir()
    input_path = curated_root / "corrections.jsonl"
    input_path.write_text('{"correction_id": "corr-1"}\n', encoding="utf-8")
    output = tmp_path / "manifest.json"
    build_manifest(
        db_session,
        output,
        curated_root=curated_root,
        code_state={"commit": "test", "dirty": False},
    )
    input_path.write_text('{"correction_id": "corr-2"}\n', encoding="utf-8")
    result = verify_manifest(db_session, output, curated_root=curated_root)
    assert not result["ok"]
    assert any(error["code"] == INPUT_CHECKSUM_MISMATCH for error in result["errors"])


def test_verify_detects_hash_mismatch(db_session, tmp_path) -> None:
    output = tmp_path / "manifest.json"
    build_manifest(db_session, output, code_state={"commit": "test", "dirty": False})
    document = json.loads(output.read_text(encoding="utf-8"))
    document["logical_hash"] = "sha256:" + "0" * 64
    output.write_text(json.dumps(document), encoding="utf-8")
    result = verify_manifest(db_session, output)
    assert not result["ok"]
    assert any(error["code"] == DETERMINISM_HASH_MISMATCH for error in result["errors"])


def test_relationship_endpoint_must_be_public(db_session, tmp_path) -> None:
    output = tmp_path / "manifest.json"
    build_manifest(db_session, output, code_state={"commit": "test", "dirty": False})
    suffix = uuid.uuid4().hex[:10]
    internal = Facility(
        slug=f"internal-{suffix}",
        display_name=f"Internal Facility {suffix}",
        facility_type="school",
        facility_kind="facility",
        inclusion_class="GOVERNMENT_FACILITY",
        record_status="active_in_registry",
        publication_status="internal",
        is_synthetic=True,
    )
    db_session.add(internal)
    db_session.flush()
    subject = _published_facility(db_session)
    relationship = FacilityRelationship(
        subject_facility_id=subject.id,
        object_facility_id=internal.id,
        relationship_type="SHARED_SITE",
    )
    db_session.add(relationship)
    db_session.flush()
    try:
        result = verify_manifest(db_session, output)
        assert not result["ok"]
        assert any(error["code"] == RELATIONSHIP_ENDPOINT_NOT_PUBLIC for error in result["errors"])
    finally:
        db_session.rollback()
