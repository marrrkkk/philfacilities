"""Campus discovery is a census with reasons, never a name-only link."""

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
    Release,
    SourceRecord,
)
from philfacilities_ingest.domain.campus import (
    DEFAULT_CAMPUS_ROOT,
    CampusError,
    campus_coverage_report,
    load_campus_manifests,
    reconcile_campuses,
    validate_campus_manifest,
)
from philfacilities_ingest.domain.campus_discovery import (
    build_candidate_census,
    coverage_aggregates,
)
from sqlalchemy import func, select

pytestmark = pytest.mark.integration

PSGC = "0403411012"
OTHER_PSGC = "0403411004"


@pytest.fixture(autouse=True)
def _rollback(db_session):
    yield
    db_session.rollback()


def _suffix() -> str:
    return uuid.uuid4().hex[:10]


def _facility(
    session,
    *,
    name: str,
    kind: str = "facility",
    subtype: str | None = "HIGHER_EDUCATION_INSTITUTION",
    publication_status: str = "public",
    record_status: str = "active_in_registry",
) -> Facility:
    suffix = _suffix()
    facility = Facility(
        slug=f"{name.lower().replace(' ', '-')}-{suffix}",
        display_name=f"{name} {suffix}",
        facility_type="school",
        facility_subtype=subtype,
        facility_kind=kind,
        inclusion_class="GOVERNMENT_FACILITY",
        ownership="government",
        ownership_type="PUBLIC_EDUCATIONAL_INSTITUTION",
        operator_type="PUBLIC_EDUCATIONAL_INSTITUTION",
        record_status=record_status,
        publication_status=publication_status,
        is_synthetic=True,
    )
    session.add(facility)
    session.flush()
    return facility


def _link(
    session,
    facility: Facility,
    *,
    agency_code: str,
    source_entity_id: str,
    raw_payload: dict[str, Any] | None = None,
) -> dict[str, str]:
    suffix = _suffix()
    agency = session.scalars(select(Agency).where(Agency.short_code == agency_code)).first()
    if agency is None:
        agency = Agency(
            name=f"Campus discovery agency {agency_code} {suffix}",
            short_code=agency_code,
            publisher_type="government",
        )
        session.add(agency)
        session.flush()
    dataset = Dataset(
        agency_id=agency.id,
        slug=f"campus-discovery-{agency_code}-{suffix}",
        name="Campus discovery test dataset",
        publication_status="published",
        redistribution_status="publicly_available_verified",
        authority_level="official",
    )
    session.add(dataset)
    session.flush()
    release = Release(
        dataset_id=dataset.id,
        source_release_label=f"CAMPUS-DISCOVERY-{suffix}",
        retrieved_at=datetime.now(UTC),
        sha256=uuid.uuid4().hex * 2,
        ingestion_status="published",
        publication_status="published",
    )
    session.add(release)
    session.flush()
    record = SourceRecord(
        release_id=release.id,
        source_record_key=f"campus-discovery-record-{suffix}",
        raw_payload=raw_payload or {"name": facility.display_name},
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
    return {"agency_code": agency_code, "source_entity_id": source_entity_id}


def _location(
    session,
    facility: Facility,
    *,
    latitude: float | None = 14.16,
    longitude: float | None = 121.24,
    psgc_code: str | None = PSGC,
) -> FacilityLocation:
    location = FacilityLocation(
        facility_id=facility.id,
        latitude=latitude,
        longitude=longitude,
        precision="map_geocoded" if latitude is not None else "unknown",
        method="test",
        psgc_code=psgc_code,
        review_status="source_supplied",
        is_current=True,
    )
    session.add(location)
    session.flush()
    return location


def _edge(session, parent: Facility, child: Facility) -> FacilityRelationship:
    edge = FacilityRelationship(
        subject_facility_id=parent.id,
        object_facility_id=child.id,
        relationship_type="PARENT_OF",
        valid_from=datetime.now(UTC).date(),
        evidence={"source": "synthetic-legacy-edge"},
    )
    session.add(edge)
    session.flush()
    return edge


def _census(session):
    return build_candidate_census(session)


def _by_facility(candidates, facility: Facility):
    return next(item for item in candidates if item.facility_id == facility.id)


def _manifest_document(
    *,
    campus_key: str,
    parent_refs: list[dict[str, str]],
    units: list[dict[str, Any]],
    psgc_code: str | None = PSGC,
) -> dict[str, Any]:
    parent: dict[str, Any] = {
        "display_name": "Synthetic University",
        "refs": parent_refs,
    }
    if psgc_code is not None:
        parent["psgc_code"] = psgc_code
    document: dict[str, Any] = {
        "schema_version": 1,
        "campus_key": campus_key,
        "parent": parent,
        "units": units,
        "official_list": {
            "url": "https://example.edu.ph/units",
            "as_of": "2026-12-03",
            "complete": True,
            "unit_count": len(units),
        },
        "status": "linked",
        "reviewer": "role:campus-reviewer",
        "reviewed_at": "2026-12-03",
    }
    if len(units) < 2:
        document["single_unit_reason"] = "Only one unit is in scope for this fixture."
    return document


def _write_manifest(tmp_path: Path, document: dict[str, Any]) -> Path:
    path = tmp_path / f"{document['campus_key']}.json"
    path.write_text(json.dumps(document, indent=2), encoding="utf-8")
    return path


def _unit(unit_key: str, refs: list[dict[str, str]]) -> dict[str, Any]:
    return {
        "unit_key": unit_key,
        "display_name": f"Synthetic {unit_key}",
        "refs": refs,
    }


def test_candidate_key_is_stable(db_session) -> None:
    facility = _facility(db_session, name="Stable University")
    ref = _link(db_session, facility, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")

    first = _census(db_session)
    second = _census(db_session)
    first_key = _by_facility(first, facility).candidate_key
    second_key = _by_facility(second, facility).candidate_key

    assert first_key == second_key == f"facility:ched:{ref['source_entity_id']}"


def test_multi_source_facility_is_one_candidate(db_session) -> None:
    facility = _facility(db_session, name="Multi Source University")
    first = _link(db_session, facility, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    second = _link(
        db_session,
        facility,
        agency_code="wikipedia",
        source_entity_id=f"wikipedia:en:{_suffix()}",
    )

    matches = [item for item in _census(db_session) if item.facility_id == facility.id]
    assert len(matches) == 1
    expected = "|".join(
        sorted(
            [
                f"ched:{first['source_entity_id']}",
                f"wikipedia:{second['source_entity_id']}",
            ]
        )
    )
    assert matches[0].candidate_key == f"facility:{expected}"
    assert matches[0].evidence["signals"]["source_count"] == 2


def test_no_duplicate_candidates(db_session) -> None:
    parent = _facility(db_session, name="Unique University")
    _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    for index in range(2):
        child = _facility(db_session, name=f"{parent.display_name} College of Unit {index}")
        _link(
            db_session,
            child,
            agency_code="wikipedia",
            source_entity_id=f"wikipedia:en:{_suffix()}",
        )
        _location(db_session, child)

    candidates = _census(db_session)
    keys = [item.candidate_key for item in candidates]
    assert len(keys) == len(set(keys))
    assert len({item.facility_id for item in candidates}) == len(candidates)


def test_frame_excludes_tombstones(db_session) -> None:
    merged = _facility(
        db_session,
        name="Merged University",
        record_status="merged",
    )
    _link(db_session, merged, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    internal = _facility(
        db_session,
        name="Internal University",
        publication_status="internal",
    )
    _link(db_session, internal, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")

    ids = {item.facility_id for item in _census(db_session)}
    assert merged.id not in ids
    assert internal.id not in ids


def test_name_signal_does_not_link(db_session) -> None:
    parent = _facility(db_session, name="Prefix University")
    _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    _location(db_session, parent)
    children = []
    for label in ("Arts", "Science"):
        child = _facility(
            db_session,
            name=f"{parent.display_name} College of {label}",
        )
        _link(
            db_session,
            child,
            agency_code="wikipedia",
            source_entity_id=f"wikipedia:en:{_suffix()}",
        )
        _location(db_session, child)
        children.append(child)

    candidate = _by_facility(_census(db_session), parent)
    assert candidate.classification == "unresolved"
    assert candidate.existing_child_count == 0
    assert len(candidate.suspected_units) == 2
    assert {unit.signal for unit in candidate.suspected_units} == {"name_prefix"}
    assert candidate.missing_evidence
    edge_count = db_session.scalar(
        select(func.count(FacilityRelationship.id)).where(
            FacilityRelationship.subject_facility_id == parent.id
        )
    )
    assert edge_count == 0


def test_suspected_unit_is_not_a_second_candidate(db_session) -> None:
    parent = _facility(db_session, name="Single Prefix University")
    _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    _location(db_session, parent)
    child = _facility(db_session, name=f"{parent.display_name} College of Arts")
    _link(db_session, child, agency_code="wikipedia", source_entity_id=f"wikipedia:en:{_suffix()}")
    _location(db_session, child)

    candidates = _census(db_session)
    assert _by_facility(candidates, parent).suspected_units[0].facility_id == child.id
    assert child.id not in {item.facility_id for item in candidates}


def test_osm_campus_signal_is_a_draft_not_an_edge(db_session) -> None:
    parent = _facility(db_session, name="Synthetic OSM University")
    _link(
        db_session,
        parent,
        agency_code="osm",
        source_entity_id=f"osm:relation/{_suffix()}",
        raw_payload={"amenity": "university", "name": parent.display_name},
    )
    _location(db_session, parent)

    candidate = _by_facility(_census(db_session), parent)
    assert candidate.classification == "unresolved"
    assert candidate.evidence["signals"]["osm_campus"] is True
    assert [warning["code"] for warning in candidate.warnings] == ["CAMPUS_OSM_ONLY"]
    assert (
        db_session.scalar(
            select(func.count(FacilityRelationship.id)).where(
                FacilityRelationship.subject_facility_id == parent.id
            )
        )
        == 0
    )


def test_same_area_signal_requires_shared_psgc(db_session) -> None:
    parent = _facility(db_session, name="Synthetic Proximity Campus")
    _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    _location(db_session, parent, latitude=14.1600, longitude=121.2400, psgc_code=PSGC)

    nearby = _facility(db_session, name="Institute of Nearby Studies")
    _link(db_session, nearby, agency_code="wikipedia", source_entity_id=f"wikipedia:en:{_suffix()}")
    _location(db_session, nearby, latitude=14.1601, longitude=121.2401, psgc_code=PSGC)

    elsewhere = _facility(db_session, name="Institute of Elsewhere Studies")
    _link(
        db_session,
        elsewhere,
        agency_code="wikipedia",
        source_entity_id=f"wikipedia:en:{_suffix()}",
    )
    _location(
        db_session,
        elsewhere,
        latitude=14.1601,
        longitude=121.2401,
        psgc_code=OTHER_PSGC,
    )

    candidate = _by_facility(_census(db_session), parent)
    suspected_ids = {unit.facility_id for unit in candidate.suspected_units}
    assert nearby.id in suspected_ids
    assert elsewhere.id not in suspected_ids
    assert {unit.signal for unit in candidate.suspected_units} == {"same_area"}


def test_acronym_prefix_requires_an_academic_suffix(db_session) -> None:
    parent = _facility(db_session, name="Inawayan NHS Tibolo Extension")
    parent.display_name = "Inawayan NHS Tibolo Extension"
    _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    _location(db_session, parent)

    unrelated = _facility(db_session, name="Integrated School of Science", kind="facility_unit")
    unrelated.display_name = "Integrated School of Science"
    _link(
        db_session,
        unrelated,
        agency_code="wikipedia",
        source_entity_id=f"wikipedia:en:{_suffix()}",
    )
    _location(
        db_session,
        unrelated,
        latitude=14.5000,
        longitude=121.5000,
        psgc_code=OTHER_PSGC,
    )

    unit = _facility(db_session, name="INTE College of Arts", kind="facility_unit")
    unit.display_name = "INTE College of Arts"
    _link(db_session, unit, agency_code="wikipedia", source_entity_id=f"wikipedia:en:{_suffix()}")
    _location(db_session, unit)

    candidate = _by_facility(_census(db_session), parent)
    suspected_ids = {item.facility_id for item in candidate.suspected_units}
    assert unit.id in suspected_ids
    assert unrelated.id not in suspected_ids
    assert {item.signal for item in candidate.suspected_units} == {"acronym_prefix"}


def test_institution_name_is_not_an_academic_unit(db_session) -> None:
    branch = _facility(db_session, name="Aurora State College of Technology - Bazal Campus")
    branch.display_name = "Aurora State College of Technology - Bazal Campus"
    _link(db_session, branch, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    _location(db_session, branch)

    candidate = _by_facility(_census(db_session), branch)
    assert candidate.evidence["signals"]["academic_unit"] is False
    assert candidate.reason == "Campus/annex/extension name without a reviewed unit list."


def test_standalone_hei_is_not_an_academic_unit(db_session) -> None:
    saint = _facility(db_session, name="College of Saint Catherine", subtype="OTHER_SCHOOL")
    saint.display_name = "College of Saint Catherine"
    _link(
        db_session,
        saint,
        agency_code="osm",
        source_entity_id=f"osm:way/{_suffix()}",
    )
    _location(db_session, saint)

    ched = _facility(db_session, name="College of Divine Wisdom")
    ched.display_name = "College of Divine Wisdom"
    _link(
        db_session,
        ched,
        agency_code="ched",
        source_entity_id=f"CHED-HEI:13:13390:COLLEGE-OF-DIVINE-WISDOM:{_suffix()}",
    )
    _location(db_session, ched)

    candidates = _census(db_session)
    saint_candidate = _by_facility(candidates, saint)
    ched_candidate = _by_facility(candidates, ched)

    assert saint_candidate.evidence["signals"]["academic_unit"] is False
    assert ched_candidate.evidence["signals"]["academic_unit"] is False
    assert saint_candidate.classification == "not_a_campus"
    assert ched_candidate.classification == "not_a_campus"
    assert "Academic unit" not in saint_candidate.reason
    assert "Academic unit" not in ched_candidate.reason


def test_building_and_short_labels_are_not_campus_parents(db_session) -> None:
    farmi = _facility(db_session, name="Farmi")
    farmi.display_name = "Farmi"
    _link(
        db_session,
        farmi,
        agency_code="osm",
        source_entity_id=f"osm:relation/{_suffix()}",
        raw_payload={"amenity": "college", "name": "Farmi"},
    )
    _location(db_session, farmi)

    unit = _facility(db_session, name="College of Engineering & Technology")
    unit.display_name = "College of Engineering & Technology"
    _link(
        db_session,
        unit,
        agency_code="osm",
        source_entity_id=f"osm:way/{_suffix()}",
    )
    _location(db_session, unit, latitude=14.1601, longitude=121.2401)

    classroom = _facility(db_session, name="SB Classroom")
    classroom.display_name = "SB Classroom"
    _link(
        db_session,
        classroom,
        agency_code="osm",
        source_entity_id=f"osm:way/{_suffix()}",
        raw_payload={"amenity": "college", "name": "SB Classroom"},
    )
    _location(db_session, classroom)

    candidates = _census(db_session)
    farmi_candidate = _by_facility(candidates, farmi)
    classroom_candidate = _by_facility(candidates, classroom)

    assert farmi_candidate.classification == "not_a_campus"
    assert farmi_candidate.suspected_units == []
    assert classroom_candidate.classification == "not_a_campus"
    assert "Building or landmark" in farmi_candidate.reason
    assert "Building or landmark" in classroom_candidate.reason

    orphan = _by_facility(candidates, unit)
    assert orphan.reason == "Academic unit has no parent campus."


def test_osm_building_tag_is_not_a_campus_parent(db_session) -> None:
    university = _facility(db_session, name="Tag University")
    _link(
        db_session,
        university,
        agency_code="osm",
        source_entity_id=f"osm:relation/{_suffix()}",
        raw_payload={"amenity": "university", "name": "Tag University"},
    )
    _location(db_session, university)

    annex = _facility(db_session, name="Forestry Annex")
    annex.display_name = "Forestry Annex"
    _link(
        db_session,
        annex,
        agency_code="osm",
        source_entity_id=f"osm:way/{_suffix()}",
        raw_payload={"building": "school", "name": "Forestry Annex"},
    )
    _location(db_session, annex, latitude=14.1601, longitude=121.2401)

    college = _facility(db_session, name="College of Forestry")
    college.display_name = "College of Forestry"
    _link(
        db_session,
        college,
        agency_code="osm",
        source_entity_id=f"osm:way/{_suffix()}",
    )
    _location(db_session, college, latitude=14.1602, longitude=121.2402)

    candidates = _census(db_session)
    university_candidate = _by_facility(candidates, university)
    annex_candidate = _by_facility(candidates, annex)

    assert annex_candidate.classification == "not_a_campus"
    assert annex_candidate.suspected_units == []
    assert [unit.display_name for unit in university_candidate.suspected_units] == [
        "College of Forestry"
    ]


def test_unit_after_a_named_parent_is_an_academic_unit(db_session) -> None:
    unit = _facility(db_session, name="University of the Philippines Manila College of Medicine")
    unit.display_name = "University of the Philippines Manila College of Medicine"
    _link(db_session, unit, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    _location(db_session, unit)

    candidate = _by_facility(_census(db_session), unit)
    assert candidate.evidence["signals"]["academic_unit"] is True
    assert candidate.reason == "Academic unit has no parent campus."


def test_existing_edge_is_unresolved_until_manifest(db_session) -> None:
    parent = _facility(db_session, name="Legacy University")
    _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    _location(db_session, parent)
    child = _facility(db_session, name="Legacy University College of Arts")
    _link(db_session, child, agency_code="wikipedia", source_entity_id=f"wikipedia:en:{_suffix()}")
    _location(db_session, child)
    _edge(db_session, parent, child)

    candidate = _by_facility(_census(db_session), parent)
    assert candidate.classification == "unresolved"
    assert candidate.existing_child_count == 1
    assert "manifest" in candidate.reason


def test_every_candidate_has_class_and_reason(db_session) -> None:
    parent = _facility(db_session, name="Classified University")
    _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    _location(db_session, parent)

    report = campus_coverage_report(db_session, DEFAULT_CAMPUS_ROOT)
    assert report["candidates"]
    for candidate in report["candidates"]:
        assert candidate["class"] in {"linked", "single_unit", "unresolved", "not_a_campus"}
        assert candidate["reason"]
        assert candidate["evidence"]
        assert candidate["owner"]


def _aggregate_row(key: str, classification: str, priority: int) -> dict[str, Any]:
    return {
        "candidate_key": key,
        "display_name": key,
        "class": classification,
        "reason": "fixture",
        "priority": priority,
        "missing_evidence": [] if classification == "linked" else ["official unit list"],
        "owner": "role:campus-reviewer",
        "suspected_unit_count": 0,
        "region_code": "04",
        "region_name": "Region IV-A",
        "facility_type": "school",
        "facility_subtype": "HIGHER_EDUCATION_INSTITUTION",
    }


def test_top_500_progress_is_computed() -> None:
    rows = [
        _aggregate_row("linked-a", "linked", 20),
        _aggregate_row("linked-b", "linked", 10),
        _aggregate_row("unresolved-a", "unresolved", 5),
        _aggregate_row("unresolved-b", "unresolved", 1),
    ]
    aggregates = coverage_aggregates(rows)
    assert aggregates["top_500_size"] == 4
    assert aggregates["top_500_linked"] == 2
    assert aggregates["linked_share_top_500"] == 0.5
    assert aggregates["classes"] == {
        "linked": 2,
        "single_unit": 0,
        "unresolved": 2,
        "not_a_campus": 0,
    }


def test_manifest_key_replaces_facility_key(db_session, tmp_path: Path) -> None:
    parent = _facility(db_session, name="Manifest University")
    parent_ref = _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    _location(db_session, parent)
    units = []
    for index in range(2):
        child = _facility(db_session, name=f"Manifest University Unit {index}")
        child_ref = _link(
            db_session,
            child,
            agency_code="wikipedia",
            source_entity_id=f"wikipedia:en:{_suffix()}",
        )
        _location(db_session, child)
        units.append(_unit(f"unit-{index}", [child_ref]))

    before = _by_facility(_census(db_session), parent)
    assert before.candidate_key.startswith("facility:")

    document = _manifest_document(
        campus_key="synthetic-manifest",
        parent_refs=[parent_ref],
        units=units,
    )
    path = _write_manifest(tmp_path, document)
    reconcile_campuses(db_session, path, apply=True)
    report = campus_coverage_report(db_session, path)

    manifest = next(
        item
        for item in report["candidates"]
        if item["candidate_key"] == "manifest:synthetic-manifest"
    )
    assert manifest["class"] == "linked"
    assert manifest["parent"]["facility_id"] == str(parent.id)
    assert all(item["candidate_key"] != before.candidate_key for item in report["candidates"])


def test_llm_extraction_requires_review(tmp_path: Path) -> None:
    document = _manifest_document(
        campus_key="synthetic-llm",
        parent_refs=[{"agency_code": "ched", "source_entity_id": "CHED-1"}],
        units=[
            _unit("unit-a", [{"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:1"}]),
            _unit("unit-b", [{"agency_code": "wikipedia", "source_entity_id": "wikipedia:en:2"}]),
        ],
    )
    document["extraction"] = {"method": "llm"}
    with pytest.raises(CampusError) as exc:
        validate_campus_manifest(document, path=tmp_path / "synthetic-llm.json")
    assert exc.value.code == "CAMPUS_EXTRACTION_INVALID"

    document["extraction"] = {
        "method": "llm",
        "model": "test-model",
        "prompt_hash": "a" * 64,
        "reviewed_by": "role:campus-reviewer",
        "reviewed_at": "2026-12-03",
    }
    validate_campus_manifest(document, path=tmp_path / "synthetic-llm.json")


def test_ust_manifest_has_fourteen_units() -> None:
    manifests = load_campus_manifests(DEFAULT_CAMPUS_ROOT)
    ust = next(manifest for manifest in manifests if manifest.campus_key == "ust")
    assert len(ust.units) == 14
    assert ust.official_list["complete"] is False
    assert ust.official_list["unit_count"] == 21
    assert ust.data.get("missing_evidence")
