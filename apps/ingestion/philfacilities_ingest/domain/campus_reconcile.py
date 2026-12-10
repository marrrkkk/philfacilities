"""Campus reconcile apply/write helpers.

Extracted from ``campus``: source-link, assertion, PSGC-location, edge, and
unit-creation writes, and ``reconcile_campuses`` itself. ``campus`` re-exports
every name here (redundant-alias style) so existing imports from that module
keep working unchanged, with object identity preserved.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

from geoalchemy2 import WKTElement
from philfacilities_core.db.models import (
    AttributeAssertion,
    Facility,
    FacilityChangeEvent,
    FacilityLocation,
    FacilityRelationship,
    FacilitySourceLink,
    SourceRecord,
)
from philfacilities_core.domain.taxonomy import REVIEW_STATUS_CONFIRMED, derive_inclusion_class
from sqlalchemy import select
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.campus_manifest import (
    _CREATE_FIELDS,
    CAMPUS_CHANGE_TYPE,
    CAMPUS_CREATE_TYPE,
    CAMPUS_DATASET_KEY,
    CAMPUS_PARSER_VERSION,
    CAMPUS_RELEASE_PREFIX,
    CAMPUS_TRANSFORMATION_VERSION,
    CHILD_METHOD,
    CHILD_PSGC_DIFFERS,
    DEFAULT_CAMPUS_ROOT,
    LOCATION_UNSUPPORTED,
    PARENT_METHOD,
    PARENT_OF,
    PSGC_CONFLICT,
    PSGC_UNRESOLVED,
    CampusError,
    CampusManifest,
    load_campus_manifests,
)
from philfacilities_ingest.domain.campus_planning import (
    CampusPlan,
    CampusUnitPlan,
    _campus_records,
    _create_record_key,
    _current_location,
    plan_campuses,
)
from philfacilities_ingest.domain.curated import (
    _canonical_record,
    ensure_curated_release,
    ensure_curated_source_records,
)
from philfacilities_ingest.pipeline.common import _slug


@dataclass
class _LocationResult:
    location: FacilityLocation | None
    created: bool
    warning: dict[str, Any] | None


def _ensure_link(
    session: Session,
    *,
    facility: Facility,
    source_record: SourceRecord,
    source_entity_id: str,
    manifest: CampusManifest,
) -> tuple[FacilitySourceLink, bool]:
    existing = session.scalars(
        select(FacilitySourceLink).where(
            FacilitySourceLink.facility_id == facility.id,
            FacilitySourceLink.source_record_id == source_record.id,
        )
    ).first()
    if existing is not None:
        if existing.source_entity_id != source_entity_id:
            existing.source_entity_id = source_entity_id
        return existing, False
    link = FacilitySourceLink(
        facility_id=facility.id,
        source_record_id=source_record.id,
        source_entity_id=source_entity_id,
        match_method="exact",
        match_confidence=Decimal("1.000"),
        match_status="accepted",
        evidence={
            "campus_key": manifest.campus_key,
            "manifest_sha256": manifest.sha256,
        },
        reviewed_by=str(manifest.data["reviewer"]),
        reviewed_at=datetime.now(UTC),
    )
    session.add(link)
    session.flush()
    return link, True


def _unique_slug(session: Session, display_name: str) -> str:
    base = _slug(display_name) or "campus-unit"
    candidate = base
    suffix = 1
    while session.scalars(select(Facility.id).where(Facility.slug == candidate)).first():
        suffix += 1
        candidate = f"{base}-{suffix}"
    return candidate


def _ensure_assertion(
    session: Session,
    *,
    facility: Facility,
    source_record: SourceRecord,
    attribute: str,
    source_field: str,
    raw_value: str,
    normalized_value: str | None,
) -> AttributeAssertion:
    existing = session.scalars(
        select(AttributeAssertion).where(
            AttributeAssertion.facility_id == facility.id,
            AttributeAssertion.source_record_id == source_record.id,
            AttributeAssertion.attribute_name == attribute,
            AttributeAssertion.source_field == source_field,
        )
    ).first()
    if existing is not None:
        existing.raw_value = raw_value
        existing.normalized_value = normalized_value
        return existing
    assertion = AttributeAssertion(
        facility_id=facility.id,
        attribute_name=attribute,
        source_record_id=source_record.id,
        source_field=source_field,
        raw_value=raw_value,
        normalized_value=normalized_value,
        transformation_version=CAMPUS_TRANSFORMATION_VERSION,
        review_status=REVIEW_STATUS_CONFIRMED,
    )
    session.add(assertion)
    session.flush()
    return assertion


def _write_location_event(
    session: Session,
    *,
    facility: Facility,
    source_record: SourceRecord,
    campus_key: str,
    old_location: FacilityLocation | None,
    new_location: FacilityLocation,
) -> None:
    session.add(
        FacilityChangeEvent(
            facility_id=facility.id,
            change_type=CAMPUS_CHANGE_TYPE,
            attribute_name="location",
            old_value={
                "location_id": str(old_location.id) if old_location else None,
                "latitude": str(old_location.latitude) if old_location else None,
                "longitude": str(old_location.longitude) if old_location else None,
                "psgc_code": old_location.psgc_code if old_location else None,
            },
            new_value={
                "location_id": str(new_location.id),
                "latitude": str(new_location.latitude)
                if new_location.latitude is not None
                else None,
                "longitude": str(new_location.longitude)
                if new_location.longitude is not None
                else None,
                "psgc_code": new_location.psgc_code,
                "precision": new_location.precision,
                "method": new_location.method,
            },
            source_record_id=source_record.id,
            changed_by=f"campus:{campus_key}",
        )
    )


def _ensure_psgc_location(
    session: Session,
    *,
    facility: Facility,
    psgc_code: str | None,
    method: str,
    source_record: SourceRecord,
    manifest: CampusManifest,
    role: str,
    unit_key: str | None = None,
) -> _LocationResult:
    current = _current_location(session, facility.id)
    if current is not None and current.psgc_code:
        if psgc_code and current.psgc_code != psgc_code:
            if role == "parent":
                raise CampusError(
                    PSGC_CONFLICT,
                    f"Parent {facility.id} already has PSGC {current.psgc_code}, not {psgc_code}.",
                    path=manifest.path,
                    campus_key=manifest.campus_key,
                    unit_key=unit_key,
                    details={
                        "facility_id": str(facility.id),
                        "current": current.psgc_code,
                        "manifest": psgc_code,
                    },
                )
            return _LocationResult(
                location=current,
                created=False,
                warning={
                    "code": CHILD_PSGC_DIFFERS,
                    "message": f"Child keeps its existing PSGC {current.psgc_code}; "
                    f"the manifest parent is {psgc_code}.",
                    "facility_id": str(facility.id),
                    "psgc_code": current.psgc_code,
                    "parent_psgc_code": psgc_code,
                },
            )
        return _LocationResult(location=current, created=False, warning=None)
    if not psgc_code:
        return _LocationResult(
            location=current,
            created=False,
            warning={
                "code": PSGC_UNRESOLVED,
                "message": "No PSGC is available from the child or the parent manifest.",
                "facility_id": str(facility.id),
            },
        )

    old = current
    today = datetime.now(UTC).date()
    if old is not None:
        old.is_current = False
        old.valid_to = today
        session.flush()
    latitude = old.latitude if old is not None else None
    longitude = old.longitude if old is not None else None
    precision = old.precision if old is not None and latitude is not None else "unknown"
    if precision == "unknown":
        latitude = None
        longitude = None
    geom = (
        WKTElement(f"POINT({longitude} {latitude})", srid=4326)
        if latitude is not None and longitude is not None
        else None
    )
    new_location = FacilityLocation(
        facility_id=facility.id,
        source_record_id=source_record.id,
        geom=geom,
        latitude=latitude,
        longitude=longitude,
        precision=precision,
        method=method,
        address_text=old.address_text if old is not None else None,
        postal_code=old.postal_code if old is not None else None,
        psgc_code=psgc_code,
        valid_from=today,
        review_status=REVIEW_STATUS_CONFIRMED,
        is_current=True,
    )
    session.add(new_location)
    session.flush()
    _ensure_assertion(
        session,
        facility=facility,
        source_record=source_record,
        attribute="location",
        source_field="campus:psgc",
        raw_value=_canonical_record(
            {
                "campus_key": manifest.campus_key,
                "role": role,
                "unit_key": unit_key,
                "psgc_code": psgc_code,
                "method": method,
            }
        ),
        normalized_value=psgc_code,
    )
    _write_location_event(
        session,
        facility=facility,
        source_record=source_record,
        campus_key=manifest.campus_key,
        old_location=old,
        new_location=new_location,
    )
    warning = None
    if latitude is None or longitude is None:
        warning = {
            "code": LOCATION_UNSUPPORTED,
            "message": "The unit has no official point; the PSGC row is administrative only.",
            "facility_id": str(facility.id),
        }
    return _LocationResult(location=new_location, created=True, warning=warning)


def _ensure_edge(
    session: Session,
    *,
    plan: CampusPlan,
    unit: CampusUnitPlan,
    child: Facility,
    source_record: SourceRecord,
) -> tuple[FacilityRelationship, bool]:
    existing = session.scalars(
        select(FacilityRelationship).where(
            FacilityRelationship.subject_facility_id == plan.parent.id,
            FacilityRelationship.object_facility_id == child.id,
            FacilityRelationship.relationship_type == PARENT_OF,
        )
    ).first()
    evidence = {
        "relationship_type": PARENT_OF,
        "campus_key": plan.manifest.campus_key,
        "unit_key": unit.unit_key,
        "official_list_url": plan.manifest.official_list["url"],
        "official_list_as_of": plan.manifest.official_list["as_of"],
        "manifest_sha256": plan.manifest.sha256,
        "parent_refs": plan.manifest.parent["refs"],
        "unit_refs": unit.unit.get("refs") or [],
        "parent_facility_id": str(plan.parent.id),
        "child_facility_id": str(child.id),
    }
    if existing is not None:
        merged = dict(existing.evidence or {})
        merged.update(evidence)
        existing.evidence = merged
        existing.source_record_id = source_record.id
        if existing.valid_from is None:
            existing.valid_from = datetime.now(UTC).date()
        return existing, False
    edge = FacilityRelationship(
        subject_facility_id=plan.parent.id,
        object_facility_id=child.id,
        relationship_type=PARENT_OF,
        source_record_id=source_record.id,
        valid_from=datetime.now(UTC).date(),
        evidence=evidence,
    )
    session.add(edge)
    session.flush()
    return edge, True


def _create_unit(
    session: Session,
    *,
    plan: CampusPlan,
    unit: CampusUnitPlan,
    source_record: SourceRecord,
) -> Facility:
    create = unit.unit["create"]
    inherit = set(create.get("inherit") or [])
    values: dict[str, Any] = {}
    inherited: set[str] = set()
    for field in _CREATE_FIELDS:
        if create.get(field) is not None:
            values[field] = create[field]
        elif field in inherit:
            values[field] = getattr(plan.parent, field)
            inherited.add(field)
    facility = Facility(
        slug=_unique_slug(session, unit.display_name),
        display_name=unit.display_name,
        official_name=unit.display_name,
        facility_type=values["facility_type"],
        facility_subtype=values.get("facility_subtype"),
        facility_kind=str(create.get("facility_kind") or "facility_unit"),
        inclusion_class=derive_inclusion_class(values.get("ownership")),
        ownership=values.get("ownership") or "unknown",
        ownership_type=values.get("ownership_type") or "UNKNOWN",
        operator_type=values.get("operator_type") or "UNKNOWN",
        access_conditions=values.get("access_conditions"),
        record_status=str(create.get("record_status") or "unknown"),
        publication_status="public",
        is_synthetic=False,
    )
    session.add(facility)
    session.flush()
    _ensure_assertion(
        session,
        facility=facility,
        source_record=source_record,
        attribute="display_name",
        source_field="campus:create:display_name",
        raw_value=unit.display_name,
        normalized_value=unit.display_name,
    )
    for field in _CREATE_FIELDS:
        if field not in values:
            continue
        raw = (
            f"inherited_from_parent:{plan.parent.id}"
            if field in inherited
            else _canonical_record({field: values[field]})
        )
        _ensure_assertion(
            session,
            facility=facility,
            source_record=source_record,
            attribute=field,
            source_field=f"campus:create:{field}",
            raw_value=raw,
            normalized_value=str(values[field]) if values[field] is not None else None,
        )
    session.add(
        FacilityChangeEvent(
            facility_id=facility.id,
            change_type=CAMPUS_CREATE_TYPE,
            attribute_name=None,
            old_value=None,
            new_value={
                "campus_key": plan.manifest.campus_key,
                "unit_key": unit.unit_key,
                "display_name": facility.display_name,
                "slug": facility.slug,
                "manifest_sha256": plan.manifest.sha256,
            },
            source_record_id=source_record.id,
            changed_by=f"campus:{plan.manifest.campus_key}",
        )
    )
    session.flush()
    return facility


def _retract_edges(session: Session, *, plan: CampusPlan, unit_keys: set[str] | None) -> int:
    rows = session.scalars(
        select(FacilityRelationship).where(FacilityRelationship.relationship_type == PARENT_OF)
    ).all()
    removed = 0
    for row in rows:
        evidence = row.evidence or {}
        if evidence.get("campus_key") != plan.manifest.campus_key:
            continue
        if unit_keys is not None and evidence.get("unit_key") not in unit_keys:
            continue
        session.delete(row)
        removed += 1
    return removed


def reconcile_campuses(
    session: Session,
    path: Path = DEFAULT_CAMPUS_ROOT,
    *,
    apply: bool = False,
    ingest_only: bool = False,
    schema_path: Path | None = None,
) -> dict[str, Any]:
    """Create the curated release, PSGC rows, and ``PARENT_OF`` edges.

    ``ingest_only`` stops after the curated release, source records, and source
    links. It exists so ``campus ingest`` and ``campus reconcile`` share one
    validation and creation path.
    """

    manifests = load_campus_manifests(path, schema_path=schema_path)
    plans = plan_campuses(session, manifests)
    result: dict[str, Any] = {
        "ok": True,
        "apply": apply,
        "manifests": len(manifests),
        "campuses": [],
        "totals": {
            "campuses": len(plans),
            "units": sum(len(plan.units) for plan in plans),
            "created_facilities": 0,
            "created_links": 0,
            "created_locations": 0,
            "created_edges": 0,
            "retracted_edges": 0,
            "warnings": 0,
        },
    }

    records = _campus_records(plans)
    if apply:
        release, _dataset, label = ensure_curated_release(
            session,
            dataset_key=CAMPUS_DATASET_KEY,
            records=records,
            parser_version=CAMPUS_PARSER_VERSION,
            release_prefix=CAMPUS_RELEASE_PREFIX,
        )
        source_records = ensure_curated_source_records(session, release, records)
        result["release"] = {
            "id": str(release.id),
            "label": label,
            "sha256": release.sha256,
        }
    else:
        source_records = {}
        result["release"] = {"dry_run": True}

    for plan in plans:
        campus_result: dict[str, Any] = {
            "campus_key": plan.manifest.campus_key,
            "manifest": str(plan.manifest.path),
            "manifest_sha256": plan.manifest.sha256,
            "parent": {
                "facility_id": str(plan.parent.id),
                "slug": plan.parent.slug,
                "display_name": plan.parent.display_name,
            },
            "units": [],
            "warnings": [],
        }
        if apply:
            parent_record = source_records[f"campus:{plan.manifest.campus_key}:parent"]
            _link, link_created = _ensure_link(
                session,
                facility=plan.parent,
                source_record=parent_record,
                source_entity_id=f"campus:{plan.manifest.campus_key}:parent",
                manifest=plan.manifest,
            )
            result["totals"]["created_links"] += int(link_created)
            if not ingest_only:
                parent_location = _ensure_psgc_location(
                    session,
                    facility=plan.parent,
                    psgc_code=plan.manifest.parent.get("psgc_code"),
                    method=PARENT_METHOD,
                    source_record=parent_record,
                    manifest=plan.manifest,
                    role="parent",
                )
                result["totals"]["created_locations"] += int(parent_location.created)
                if parent_location.warning:
                    campus_result["warnings"].append(parent_location.warning)

        for unit in plan.units:
            unit_result: dict[str, Any] = {
                "unit_key": unit.unit_key,
                "display_name": unit.display_name,
                "refs": unit.refs,
                "facility_id": str(unit.facility.id) if unit.facility else None,
                "created": False,
            }
            child = unit.facility
            if apply:
                record_key = _create_record_key(plan.manifest.campus_key, unit.unit_key)
                unit_record = source_records[record_key]
                if child is None:
                    child = _create_unit(session, plan=plan, unit=unit, source_record=unit_record)
                    unit_result["created"] = True
                    unit_result["facility_id"] = str(child.id)
                    result["totals"]["created_facilities"] += 1
                _link, link_created = _ensure_link(
                    session,
                    facility=child,
                    source_record=unit_record,
                    source_entity_id=record_key,
                    manifest=plan.manifest,
                )
                result["totals"]["created_links"] += int(link_created)
                if not ingest_only:
                    location = _ensure_psgc_location(
                        session,
                        facility=child,
                        psgc_code=plan.manifest.parent.get("psgc_code"),
                        method=CHILD_METHOD,
                        source_record=unit_record,
                        manifest=plan.manifest,
                        role="child",
                        unit_key=unit.unit_key,
                    )
                    result["totals"]["created_locations"] += int(location.created)
                    if location.warning:
                        campus_result["warnings"].append(location.warning)
                    _edge, edge_created = _ensure_edge(
                        session,
                        plan=plan,
                        unit=unit,
                        child=child,
                        source_record=unit_record,
                    )
                    result["totals"]["created_edges"] += int(edge_created)
                    unit_result["edge"] = "created" if edge_created else "existing"
            child_location = _current_location(session, child.id) if child is not None else None
            unit_result["psgc_code"] = child_location.psgc_code if child_location else None
            campus_result["units"].append(unit_result)

        if ingest_only:
            campus_result["retracted_edges"] = 0
        elif apply:
            retracted = _retract_edges(
                session,
                plan=plan,
                unit_keys=None
                if plan.manifest.status == "unresolved"
                else set(plan.retracted_unit_keys),
            )
            result["totals"]["retracted_edges"] += retracted
            campus_result["retracted_edges"] = retracted
        else:
            campus_result["retracted_edges"] = 0
            for unit in plan.units:
                if unit.facility is not None:
                    existing = session.scalars(
                        select(FacilityRelationship).where(
                            FacilityRelationship.subject_facility_id == plan.parent.id,
                            FacilityRelationship.object_facility_id == unit.facility.id,
                            FacilityRelationship.relationship_type == PARENT_OF,
                        )
                    ).first()
                    if existing is None:
                        result["totals"]["created_edges"] += 1

        result["totals"]["warnings"] += len(campus_result["warnings"])
        result["campuses"].append(campus_result)

    if apply:
        session.flush()
    return result
