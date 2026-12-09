"""Reviewed campus manifests and the reconcile mechanics."""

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
    FacilitySourceLink,
    Release,
    SourceRecord,
)
from philfacilities_ingest.domain.campus import (
    CHILD_AMBIGUOUS,
    CHILD_PSGC_DIFFERS,
    DUPLICATE_REF,
    LOCATION_UNSUPPORTED,
    PARENT_AMBIGUOUS,
    PSGC_CONFLICT,
    REF_TOMBSTONE,
    STATUS_INVALID,
    CampusError,
    load_campus_manifests,
    plan_campuses,
    reconcile_campuses,
    validate_campus_manifest,
)
from sqlalchemy import func, select

pytestmark = pytest.mark.integration

PSGC = "0403411012"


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
    facility_kind: str = "facility",
) -> Facility:
    suffix = _suffix()
    facility = Facility(
        slug=f"{name.lower().replace(' ', '-')}-{suffix}",
        display_name=f"{name} {suffix}",
        facility_type="school",
        facility_subtype="HIGHER_EDUCATION_INSTITUTION",
        facility_kind=facility_kind,
        inclusion_class="GOVERNMENT_FACILITY",
        ownership="government",
        ownership_type="PUBLIC_EDUCATIONAL_INSTITUTION",
        operator_type="PUBLIC_EDUCATIONAL_INSTITUTION",
        record_status="active_in_registry",
        publication_status="public",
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
) -> dict[str, str]:
    suffix = _suffix()
    agency = session.scalars(select(Agency).where(Agency.short_code == agency_code)).first()
    if agency is None:
        agency = Agency(
            name=f"Campus test agency {agency_code} {suffix}",
            short_code=agency_code,
            publisher_type="government",
        )
        session.add(agency)
        session.flush()
    dataset = Dataset(
        agency_id=agency.id,
        slug=f"campus-test-{agency_code}-{suffix}",
        name="Campus test dataset",
        publication_status="published",
        redistribution_status="publicly_available_verified",
        authority_level="official",
    )
    session.add(dataset)
    session.flush()
    release = Release(
        dataset_id=dataset.id,
        source_release_label=f"CAMPUS-TEST-{suffix}",
        retrieved_at=datetime.now(UTC),
        sha256=uuid.uuid4().hex * 2,
        ingestion_status="published",
        publication_status="published",
    )
    session.add(release)
    session.flush()
    record = SourceRecord(
        release_id=release.id,
        source_record_key=f"campus-record-{suffix}",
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
    return {"agency_code": agency_code, "source_entity_id": source_entity_id}


def _ref(agency_code: str, source_entity_id: str) -> dict[str, str]:
    return {"agency_code": agency_code, "source_entity_id": source_entity_id}


def _manifest(
    *,
    campus_key: str,
    parent_refs: list[dict[str, str]],
    units: list[dict[str, Any]],
    psgc_code: str | None = PSGC,
    complete: bool = True,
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
            "complete": complete,
            "unit_count": len(units),
        },
        "status": "linked",
        "reviewer": "role:campus-reviewer",
        "reviewed_at": "2026-12-03",
    }
    if len(units) < 2:
        document["single_unit_reason"] = "Only one unit is in scope for this fixture."
    return document


def _write(tmp_path: Path, document: dict[str, Any]) -> Path:
    path = tmp_path / f"{document['campus_key']}.json"
    path.write_text(json.dumps(document, indent=2), encoding="utf-8")
    return path


def _unit(
    unit_key: str,
    refs: list[dict[str, str]] | None = None,
    *,
    create: dict[str, Any] | None = None,
    evidence: list[dict[str, str]] | None = None,
) -> dict[str, Any]:
    unit: dict[str, Any] = {
        "unit_key": unit_key,
        "display_name": f"Synthetic {unit_key}",
    }
    if refs is not None:
        unit["refs"] = refs
    if create is not None:
        unit["create"] = create
        unit["evidence"] = evidence or [
            {
                "url": "https://example.edu.ph/units",
                "retrieved_at": "2026-12-03",
                "quote": "The official list names this unit.",
            }
        ]
    return unit


def _create_block() -> dict[str, Any]:
    return {
        "facility_kind": "facility_unit",
        "facility_type": "school",
        "facility_subtype": "HIGHER_EDUCATION_INSTITUTION",
        "ownership": "government",
        "ownership_type": "PUBLIC_EDUCATIONAL_INSTITUTION",
        "operator_type": "PUBLIC_EDUCATIONAL_INSTITUTION",
    }


def _location(
    session,
    facility: Facility,
    *,
    latitude: float | None = 14.16,
    longitude: float | None = 121.24,
    psgc_code: str | None = None,
    precision: str = "map_geocoded",
) -> FacilityLocation:
    location = FacilityLocation(
        facility_id=facility.id,
        latitude=latitude,
        longitude=longitude,
        precision=precision,
        method="test",
        psgc_code=psgc_code,
        review_status="source_supplied",
        is_current=True,
    )
    session.add(location)
    session.flush()
    return location


def _current(session, facility: Facility) -> FacilityLocation | None:
    return session.scalars(
        select(FacilityLocation).where(
            FacilityLocation.facility_id == facility.id,
            FacilityLocation.is_current.is_(True),
        )
    ).first()


def test_manifest_requires_official_list(tmp_path: Path) -> None:
    document = _manifest(
        campus_key="synthetic",
        parent_refs=[_ref("ched", "CHED-1")],
        units=[_unit("unit-a", [_ref("wikipedia", "wikipedia:en:1")])],
    )
    del document["official_list"]["url"]
    with pytest.raises(CampusError):
        validate_campus_manifest(document, path=tmp_path / "synthetic.json")


def test_manifest_rejects_unit_without_ref_or_create(tmp_path: Path) -> None:
    document = _manifest(
        campus_key="synthetic",
        parent_refs=[_ref("ched", "CHED-1")],
        units=[{"unit_key": "missing", "display_name": "Missing"}],
    )
    with pytest.raises(CampusError):
        validate_campus_manifest(document, path=tmp_path / "synthetic.json")


def test_incomplete_official_list_names_missing_evidence(tmp_path: Path) -> None:
    document = _manifest(
        campus_key="synthetic",
        parent_refs=[_ref("ched", "CHED-1")],
        units=[
            _unit("unit-a", [_ref("wikipedia", "wikipedia:en:1")]),
            _unit("unit-b", [_ref("wikipedia", "wikipedia:en:2")]),
        ],
        complete=False,
    )
    with pytest.raises(CampusError) as exc:
        validate_campus_manifest(document, path=tmp_path / "synthetic.json")
    assert exc.value.code == STATUS_INVALID

    document["missing_evidence"] = ["exact ref for the third official unit"]
    validate_campus_manifest(document, path=tmp_path / "synthetic.json")


def test_manifest_rejects_duplicate_ref(tmp_path: Path) -> None:
    ref = _ref("ched", "CHED-1")
    document = _manifest(
        campus_key="synthetic",
        parent_refs=[ref],
        units=[_unit("unit-a", [ref])],
    )
    with pytest.raises(CampusError) as exc:
        validate_campus_manifest(document, path=tmp_path / "synthetic.json")
    assert exc.value.code == DUPLICATE_REF


def test_parent_refs_must_resolve_to_one_facility(db_session, tmp_path: Path) -> None:
    first = _facility(db_session, name="Parent One")
    second = _facility(db_session, name="Parent Two")
    first_ref = _link(db_session, first, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    second_ref = _link(
        db_session, second, agency_code="wikipedia", source_entity_id=f"wikipedia:en:{_suffix()}"
    )
    document = _manifest(
        campus_key="synthetic",
        parent_refs=[first_ref, second_ref],
        units=[_unit("unit-a", [_ref("osm", f"osm:way/{_suffix()}")])],
    )
    path = _write(tmp_path, document)
    manifests = load_campus_manifests(path)
    with pytest.raises(CampusError) as exc:
        plan_campuses(db_session, manifests)
    assert exc.value.code == PARENT_AMBIGUOUS


def test_child_refs_must_resolve_to_one_facility(db_session, tmp_path: Path) -> None:
    parent = _facility(db_session, name="Parent")
    parent_ref = _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    first = _facility(db_session, name="Child One")
    second = _facility(db_session, name="Child Two")
    first_ref = _link(
        db_session, first, agency_code="wikipedia", source_entity_id=f"wikipedia:en:{_suffix()}"
    )
    second_ref = _link(
        db_session, second, agency_code="osm", source_entity_id=f"osm:way/{_suffix()}"
    )
    document = _manifest(
        campus_key="synthetic",
        parent_refs=[parent_ref],
        units=[_unit("unit-a", [first_ref, second_ref])],
    )
    path = _write(tmp_path, document)
    manifests = load_campus_manifests(path)
    with pytest.raises(CampusError) as exc:
        plan_campuses(db_session, manifests)
    assert exc.value.code == CHILD_AMBIGUOUS


def test_ref_to_tombstone_fails(db_session, tmp_path: Path) -> None:
    parent = _facility(db_session, name="Parent")
    parent_ref = _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    tombstone = _facility(db_session, name="Merged Child")
    tombstone.record_status = "merged"
    db_session.flush()
    child_ref = _link(
        db_session, tombstone, agency_code="wikipedia", source_entity_id=f"wikipedia:en:{_suffix()}"
    )
    document = _manifest(
        campus_key="synthetic",
        parent_refs=[parent_ref],
        units=[_unit("unit-a", [child_ref])],
    )
    path = _write(tmp_path, document)
    manifests = load_campus_manifests(path)
    with pytest.raises(CampusError) as exc:
        plan_campuses(db_session, manifests)
    assert exc.value.code == REF_TOMBSTONE


def test_created_child_has_release_and_source_record(db_session, tmp_path: Path) -> None:
    parent = _facility(db_session, name="Parent")
    parent_ref = _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    document = _manifest(
        campus_key="synthetic",
        parent_refs=[parent_ref],
        units=[_unit("library", create=_create_block())],
    )
    path = _write(tmp_path, document)
    result = reconcile_campuses(db_session, path, apply=True)
    assert result["totals"]["created_facilities"] == 1

    record_key = "campus:synthetic:unit:library"
    link = db_session.execute(
        select(FacilitySourceLink, SourceRecord, Release, Dataset)
        .join(SourceRecord, SourceRecord.id == FacilitySourceLink.source_record_id)
        .join(Release, Release.id == SourceRecord.release_id)
        .join(Dataset, Dataset.id == Release.dataset_id)
        .where(SourceRecord.source_record_key == record_key)
    ).one()
    _link_row, source_record, release, dataset = link
    assert dataset.slug == "curated-campuses"
    assert release.source_release_label.startswith("CURATED-CAMPUS-")
    assert source_record.raw_payload["display_name"] == "Synthetic library"
    assert release.row_count_reported == 2  # the parent record and the unit record

    created = db_session.get(Facility, _link_row.facility_id)
    assert created is not None
    assert created.publication_status == "public"
    assert created.facility_kind == "facility_unit"
    assert created.slug is not None


def test_created_child_is_idempotent(db_session, tmp_path: Path) -> None:
    parent = _facility(db_session, name="Parent")
    parent_ref = _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    document = _manifest(
        campus_key="synthetic",
        parent_refs=[parent_ref],
        units=[_unit("library", create=_create_block())],
    )
    path = _write(tmp_path, document)
    first = reconcile_campuses(db_session, path, apply=True)
    second = reconcile_campuses(db_session, path, apply=True)
    assert first["totals"]["created_facilities"] == 1
    assert second["totals"]["created_facilities"] == 0
    assert second["totals"]["created_links"] == 0
    assert second["totals"]["created_locations"] == 0
    assert second["totals"]["created_edges"] == 0

    count = db_session.scalar(
        select(func.count(FacilitySourceLink.id))
        .join(SourceRecord, SourceRecord.id == FacilitySourceLink.source_record_id)
        .where(SourceRecord.source_record_key == "campus:synthetic:unit:library")
    )
    assert count == 1


def test_child_psgc_inherits_from_parent(db_session, tmp_path: Path) -> None:
    parent = _facility(db_session, name="Parent")
    parent_ref = _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    _location(db_session, parent, psgc_code=None)
    child = _facility(db_session, name="Child")
    child_ref = _link(
        db_session, child, agency_code="wikipedia", source_entity_id=f"wikipedia:en:{_suffix()}"
    )
    _location(db_session, child, psgc_code=None)
    document = _manifest(
        campus_key="synthetic",
        parent_refs=[parent_ref],
        units=[_unit("unit-a", [child_ref])],
    )
    path = _write(tmp_path, document)
    result = reconcile_campuses(db_session, path, apply=True)
    assert result["totals"]["created_locations"] == 2

    parent_current = _current(db_session, parent)
    child_current = _current(db_session, child)
    assert parent_current is not None and child_current is not None
    assert parent_current.psgc_code == PSGC
    assert parent_current.method == "campus_manifest_psgc"
    assert float(parent_current.latitude) == 14.16
    assert float(parent_current.longitude) == 121.24
    assert child_current.psgc_code == PSGC
    assert child_current.method == "campus_parent_psgc"
    assert float(child_current.latitude) == 14.16
    assert float(child_current.longitude) == 121.24
    assert child_current.review_status == "confirmed"


def test_parent_psgc_conflict_fails(db_session, tmp_path: Path) -> None:
    parent = _facility(db_session, name="Parent")
    parent_ref = _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    location = _location(db_session, parent, psgc_code="1111111111")
    child = _facility(db_session, name="Child")
    child_ref = _link(
        db_session, child, agency_code="wikipedia", source_entity_id=f"wikipedia:en:{_suffix()}"
    )
    document = _manifest(
        campus_key="synthetic",
        parent_refs=[parent_ref],
        units=[_unit("unit-a", [child_ref])],
    )
    path = _write(tmp_path, document)
    manifests = load_campus_manifests(path)
    with pytest.raises(CampusError) as exc:
        plan_campuses(db_session, manifests)
    assert exc.value.code == PSGC_CONFLICT
    assert location.is_current is True
    assert _current(db_session, parent) is location


def test_existing_child_psgc_wins(db_session, tmp_path: Path) -> None:
    parent = _facility(db_session, name="Parent")
    parent_ref = _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    _location(db_session, parent, psgc_code=None)
    child = _facility(db_session, name="Child")
    child_ref = _link(
        db_session, child, agency_code="wikipedia", source_entity_id=f"wikipedia:en:{_suffix()}"
    )
    child_location = _location(db_session, child, psgc_code="0403411004")
    document = _manifest(
        campus_key="synthetic",
        parent_refs=[parent_ref],
        units=[_unit("unit-a", [child_ref])],
    )
    path = _write(tmp_path, document)
    result = reconcile_campuses(db_session, path, apply=True)
    assert _current(db_session, child) is child_location
    campus = result["campuses"][0]
    codes = [warning["code"] for warning in campus["warnings"]]
    assert CHILD_PSGC_DIFFERS in codes


def test_child_without_point_has_no_fabricated_coordinate(db_session, tmp_path: Path) -> None:
    parent = _facility(db_session, name="Parent")
    parent_ref = _link(db_session, parent, agency_code="ched", source_entity_id=f"CHED-{_suffix()}")
    _location(db_session, parent, psgc_code=None)
    child = _facility(db_session, name="Child")
    child_ref = _link(
        db_session, child, agency_code="wikipedia", source_entity_id=f"wikipedia:en:{_suffix()}"
    )
    _location(
        db_session,
        child,
        latitude=None,
        longitude=None,
        psgc_code=None,
        precision="unknown",
    )
    document = _manifest(
        campus_key="synthetic",
        parent_refs=[parent_ref],
        units=[_unit("unit-a", [child_ref])],
    )
    path = _write(tmp_path, document)
    result = reconcile_campuses(db_session, path, apply=True)
    child_current = _current(db_session, child)
    assert child_current is not None
    assert child_current.psgc_code == PSGC
    assert child_current.latitude is None
    assert child_current.longitude is None
    assert child_current.precision == "unknown"
    codes = [warning["code"] for warning in result["campuses"][0]["warnings"]]
    assert LOCATION_UNSUPPORTED in codes
