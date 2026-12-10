"""Campus ref resolution, planning checks, and candidate coverage.

Extracted from ``campus``: exact-ref resolution, ``plan_campuses`` and its
conflict/PSGC checks, the curated campus records, and the manifest candidate
classification plus coverage report. ``campus`` re-exports every name here
(redundant-alias style) so existing imports from that module keep working
unchanged, with object identity preserved.
"""

from __future__ import annotations

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from philfacilities_core.db.models import (
    AdministrativeUnit,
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
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.campus_discovery import (
    CLASS_LINKED,
    CLASS_SINGLE_UNIT,
    CLASS_UNRESOLVED,
    OWNER_CAMPUS_REVIEWER,
    build_candidate_census,
    coverage_aggregates,
)
from philfacilities_ingest.domain.campus_manifest import (
    CHILD_AMBIGUOUS,
    CHILD_PSGC_DIFFERS,
    CREATE_UNRESOLVED,
    DEFAULT_CAMPUS_ROOT,
    EDGE_MISSING,
    LOCATION_UNSUPPORTED,
    MULTI_PARENT,
    PARENT_AMBIGUOUS,
    PARENT_OF,
    PSGC_CONFLICT,
    PSGC_UNRESOLVED,
    REF_AMBIGUOUS,
    REF_NOT_FOUND,
    REF_TOMBSTONE,
    SELF_PARENT,
    UNIT_DUPLICATE,
    UNIT_INVALID,
    CampusError,
    CampusManifest,
    load_campus_manifests,
)
from philfacilities_ingest.pipeline.build_manifest import facility_key_map
from philfacilities_ingest.sources.registry_data import CURATED_AGENCY_CODE


@dataclass
class CampusUnitPlan:
    unit: dict[str, Any]
    unit_key: str
    display_name: str
    facility: Facility | None
    needs_create: bool

    @property
    def refs(self) -> list[dict[str, Any]]:
        return list(self.unit.get("refs") or [])


@dataclass
class CampusPlan:
    manifest: CampusManifest
    parent: Facility
    units: list[CampusUnitPlan]
    retracted_unit_keys: list[str]


def _resolve_ref(
    session: Session,
    ref: dict[str, Any],
    *,
    manifest: CampusManifest,
    unit_key: str | None = None,
) -> Facility:
    agency_code = str(ref["agency_code"])
    source_entity_id = str(ref["source_entity_id"])
    rows = session.execute(
        select(Facility.id, Facility.record_status, Facility.publication_status)
        .join(FacilitySourceLink, FacilitySourceLink.facility_id == Facility.id)
        .join(SourceRecord, SourceRecord.id == FacilitySourceLink.source_record_id)
        .join(Release, Release.id == SourceRecord.release_id)
        .join(Dataset, Dataset.id == Release.dataset_id)
        .join(Agency, Agency.id == Dataset.agency_id)
        .where(
            Agency.short_code == agency_code,
            FacilitySourceLink.source_entity_id == source_entity_id,
        )
        .distinct()
    ).all()
    label = f"{agency_code}:{source_entity_id}"
    if not rows:
        raise CampusError(
            REF_NOT_FOUND,
            f"No facility is linked to {label}.",
            path=manifest.path,
            campus_key=manifest.campus_key,
            unit_key=unit_key,
            details={"agency_code": agency_code, "source_entity_id": source_entity_id},
        )
    if len(rows) > 1:
        raise CampusError(
            REF_AMBIGUOUS,
            f"{label} resolves to {len(rows)} facilities; an identity decision is required.",
            path=manifest.path,
            campus_key=manifest.campus_key,
            unit_key=unit_key,
            details={"facility_ids": [str(row[0]) for row in rows]},
        )
    facility_id, record_status, publication_status = rows[0]
    if record_status == "merged" or publication_status == "internal":
        raise CampusError(
            REF_TOMBSTONE,
            f"{label} resolves to a tombstone or internal record ({facility_id}).",
            path=manifest.path,
            campus_key=manifest.campus_key,
            unit_key=unit_key,
            details={"facility_id": str(facility_id)},
        )
    facility = session.get(Facility, facility_id)
    if facility is None:  # pragma: no cover - the row was just read
        raise CampusError(
            REF_NOT_FOUND,
            f"Facility {facility_id} disappeared during resolution.",
            path=manifest.path,
            campus_key=manifest.campus_key,
            unit_key=unit_key,
        )
    return facility


def _resolve_refs_to_one(
    session: Session,
    refs: list[dict[str, Any]],
    *,
    manifest: CampusManifest,
    unit_key: str | None = None,
) -> Facility:
    facilities = [_resolve_ref(session, ref, manifest=manifest, unit_key=unit_key) for ref in refs]
    if not facilities:
        raise CampusError(
            UNIT_INVALID,
            "A campus ref list cannot be empty.",
            path=manifest.path,
            campus_key=manifest.campus_key,
            unit_key=unit_key,
        )
    first = facilities[0]
    if any(facility.id != first.id for facility in facilities):
        code = CHILD_AMBIGUOUS if unit_key else PARENT_AMBIGUOUS
        raise CampusError(
            code,
            "The exact refs resolve to different facilities; an identity decision is required.",
            path=manifest.path,
            campus_key=manifest.campus_key,
            unit_key=unit_key,
            details={"facility_ids": sorted({str(facility.id) for facility in facilities})},
        )
    return first


def _create_record_key(campus_key: str, unit_key: str) -> str:
    return f"campus:{campus_key}:unit:{unit_key}"


def _facility_for_create_key(
    session: Session, record_key: str, *, manifest: CampusManifest, unit_key: str
) -> Facility | None:
    rows = session.scalars(
        select(Facility)
        .join(FacilitySourceLink, FacilitySourceLink.facility_id == Facility.id)
        .join(SourceRecord, SourceRecord.id == FacilitySourceLink.source_record_id)
        .join(Release, Release.id == SourceRecord.release_id)
        .join(Dataset, Dataset.id == Release.dataset_id)
        .join(Agency, Agency.id == Dataset.agency_id)
        .where(
            Agency.short_code == CURATED_AGENCY_CODE,
            SourceRecord.source_record_key == record_key,
        )
        .distinct()
    ).all()
    if len(rows) > 1:
        raise CampusError(
            CREATE_UNRESOLVED,
            f"Created unit {record_key!r} resolves to more than one facility.",
            path=manifest.path,
            campus_key=manifest.campus_key,
            unit_key=unit_key,
            details={"facility_ids": [str(facility.id) for facility in rows]},
        )
    return rows[0] if rows else None


def _current_location(session: Session, facility_id: uuid.UUID) -> FacilityLocation | None:
    return session.scalars(
        select(FacilityLocation).where(
            FacilityLocation.facility_id == facility_id,
            FacilityLocation.is_current.is_(True),
        )
    ).first()


def plan_campuses(
    session: Session,
    manifests: list[CampusManifest],
    *,
    check_conflicts: bool = True,
) -> list[CampusPlan]:
    """Resolve every ref and check conflicts before any write."""

    plans: list[CampusPlan] = []
    for manifest in manifests:
        parent = _resolve_refs_to_one(session, list(manifest.parent["refs"]), manifest=manifest)
        units: list[CampusUnitPlan] = []
        seen_facilities: dict[uuid.UUID, str] = {}
        retracted = [str(item["unit_key"]) for item in manifest.data.get("retracted_units", [])]
        for unit in manifest.units:
            unit_key = str(unit["unit_key"])
            facility: Facility | None
            if "refs" in unit:
                facility = _resolve_refs_to_one(
                    session, list(unit["refs"]), manifest=manifest, unit_key=unit_key
                )
                needs_create = False
            else:
                record_key = _create_record_key(manifest.campus_key, unit_key)
                facility = _facility_for_create_key(
                    session, record_key, manifest=manifest, unit_key=unit_key
                )
                needs_create = facility is None
            if facility is not None:
                if facility.id == parent.id:
                    raise CampusError(
                        SELF_PARENT,
                        f"Unit {unit_key!r} resolves to the parent facility.",
                        path=manifest.path,
                        campus_key=manifest.campus_key,
                        unit_key=unit_key,
                        details={"facility_id": str(facility.id)},
                    )
                if facility.id in seen_facilities:
                    raise CampusError(
                        UNIT_DUPLICATE,
                        f"Units {seen_facilities[facility.id]!r} and {unit_key!r} resolve to "
                        "the same facility.",
                        path=manifest.path,
                        campus_key=manifest.campus_key,
                        unit_key=unit_key,
                        details={"facility_id": str(facility.id)},
                    )
                seen_facilities[facility.id] = unit_key
            units.append(
                CampusUnitPlan(
                    unit=unit,
                    unit_key=unit_key,
                    display_name=str(unit["display_name"]),
                    facility=facility,
                    needs_create=needs_create,
                )
            )
        plans.append(
            CampusPlan(
                manifest=manifest,
                parent=parent,
                units=units,
                retracted_unit_keys=retracted,
            )
        )

    if check_conflicts:
        _check_cross_plan_conflicts(session, plans)
        _check_existing_parents(session, plans)
        _check_parent_psgc(session, plans)
    return plans


def _check_cross_plan_conflicts(session: Session, plans: list[CampusPlan]) -> None:
    scheduled: dict[uuid.UUID, tuple[uuid.UUID, str, str]] = {}
    child_to_parent: dict[uuid.UUID, uuid.UUID] = {}
    for plan in plans:
        for unit in plan.units:
            if unit.facility is None:
                continue
            current = scheduled.get(unit.facility.id)
            if current and current[0] != plan.parent.id:
                raise CampusError(
                    MULTI_PARENT,
                    f"Facility {unit.facility.id} is scheduled under two different parents.",
                    path=plan.manifest.path,
                    campus_key=plan.manifest.campus_key,
                    unit_key=unit.unit_key,
                    details={
                        "first": {"campus_key": current[1], "unit_key": current[2]},
                        "second": {"campus_key": plan.manifest.campus_key},
                    },
                )
            scheduled[unit.facility.id] = (
                plan.parent.id,
                plan.manifest.campus_key,
                unit.unit_key,
            )
            child_to_parent[unit.facility.id] = plan.parent.id
    for plan in plans:
        if plan.parent.id in child_to_parent and child_to_parent[plan.parent.id] != plan.parent.id:
            raise CampusError(
                MULTI_PARENT,
                f"Parent {plan.parent.id} is also a child in another campus manifest; "
                "the hierarchy must stay one level.",
                path=plan.manifest.path,
                campus_key=plan.manifest.campus_key,
            )


def _check_existing_parents(session: Session, plans: list[CampusPlan]) -> None:
    child_ids = [unit.facility.id for plan in plans for unit in plan.units if unit.facility]
    if not child_ids:
        return
    planned = {
        unit.facility.id: plan.parent.id
        for plan in plans
        for unit in plan.units
        if unit.facility is not None
    }
    rows = session.scalars(
        select(FacilityRelationship).where(
            FacilityRelationship.relationship_type == PARENT_OF,
            FacilityRelationship.object_facility_id.in_(child_ids),
        )
    ).all()
    for row in rows:
        expected = planned.get(row.object_facility_id)
        if expected is not None and row.subject_facility_id != expected:
            raise CampusError(
                MULTI_PARENT,
                f"Facility {row.object_facility_id} already has a different PARENT_OF parent "
                f"{row.subject_facility_id}.",
                details={
                    "facility_id": str(row.object_facility_id),
                    "existing_parent_id": str(row.subject_facility_id),
                    "planned_parent_id": str(expected),
                },
            )


def _check_parent_psgc(session: Session, plans: list[CampusPlan]) -> None:
    for plan in plans:
        declared = plan.manifest.parent.get("psgc_code")
        if not declared:
            continue
        current = _current_location(session, plan.parent.id)
        if current and current.psgc_code and current.psgc_code != declared:
            raise CampusError(
                PSGC_CONFLICT,
                f"Parent {plan.parent.id} already has PSGC {current.psgc_code}, not {declared}.",
                path=plan.manifest.path,
                campus_key=plan.manifest.campus_key,
                details={
                    "facility_id": str(plan.parent.id),
                    "current": current.psgc_code,
                    "manifest": declared,
                },
            )


def _campus_records(plans: list[CampusPlan]) -> list[tuple[str, int, dict[str, Any]]]:
    records: list[tuple[str, int, dict[str, Any]]] = []
    line = 0
    for plan in sorted(plans, key=lambda item: item.manifest.campus_key):
        manifest = plan.manifest
        line += 1
        records.append(
            (
                f"campus:{manifest.campus_key}:parent",
                line,
                {
                    "campus_key": manifest.campus_key,
                    "role": "parent",
                    "display_name": manifest.parent["display_name"],
                    "refs": manifest.parent["refs"],
                    "psgc_code": manifest.parent.get("psgc_code"),
                    "official_list": manifest.official_list,
                    "reviewer": manifest.data["reviewer"],
                    "reviewed_at": manifest.data["reviewed_at"],
                    "manifest_sha256": manifest.sha256,
                },
            )
        )
        for unit in sorted(plan.units, key=lambda item: item.unit_key):
            line += 1
            payload: dict[str, Any] = {
                "campus_key": manifest.campus_key,
                "role": "unit",
                "unit_key": unit.unit_key,
                "display_name": unit.display_name,
                "evidence": unit.unit.get("evidence") or [],
                "manifest_sha256": manifest.sha256,
            }
            if "refs" in unit.unit:
                payload["refs"] = unit.unit["refs"]
            if "create" in unit.unit:
                payload["create"] = unit.unit["create"]
            records.append((_create_record_key(manifest.campus_key, unit.unit_key), line, payload))
    return records


def _unit_warnings(
    session: Session,
    *,
    parent_psgc: str | None,
    facility: Facility,
) -> list[dict[str, Any]]:
    warnings: list[dict[str, Any]] = []
    current = _current_location(session, facility.id)
    if current is None:
        warnings.append(
            {
                "code": LOCATION_UNSUPPORTED,
                "message": "The unit has no current location.",
                "facility_id": str(facility.id),
            }
        )
    else:
        if current.latitude is None or current.longitude is None:
            warnings.append(
                {
                    "code": LOCATION_UNSUPPORTED,
                    "message": "The unit has no point; it is administrative-only.",
                    "facility_id": str(facility.id),
                }
            )
        if current.psgc_code is None:
            warnings.append(
                {
                    "code": PSGC_UNRESOLVED,
                    "message": "The unit has no PSGC.",
                    "facility_id": str(facility.id),
                }
            )
        elif parent_psgc and current.psgc_code != parent_psgc:
            warnings.append(
                {
                    "code": CHILD_PSGC_DIFFERS,
                    "message": f"Child keeps its existing PSGC {current.psgc_code}; "
                    f"the parent is {parent_psgc}.",
                    "facility_id": str(facility.id),
                    "psgc_code": current.psgc_code,
                    "parent_psgc_code": parent_psgc,
                }
            )
    return warnings


def _region_lookup(session: Session) -> dict[str, str]:
    rows = session.execute(
        select(AdministrativeUnit.psgc_code, AdministrativeUnit.name).where(
            AdministrativeUnit.geographic_level == "region"
        )
    ).all()
    return {str(code)[:2]: str(name) for code, name in rows}


def _manifest_candidate_fields(
    *,
    parent: Facility,
    psgc_code: str | None,
    regions: dict[str, str],
    expected: int,
    linked_children: int,
    classification: str,
) -> dict[str, Any]:
    region_code = str(psgc_code)[:2] if psgc_code else None
    if classification == CLASS_LINKED:
        priority = 1000 + expected
    elif classification == CLASS_SINGLE_UNIT:
        priority = 600
    else:
        priority = 150 + expected
    return {
        "priority": priority,
        "priority_components": {
            "manifest": 1000 if classification == CLASS_LINKED else 150,
            "units": expected,
        },
        "owner": OWNER_CAMPUS_REVIEWER,
        "region_code": region_code,
        "region_name": regions.get(region_code) if region_code else None,
        "facility_type": parent.facility_type,
        "facility_subtype": parent.facility_subtype,
        "suspected_unit_count": expected,
        "suspected_units": [],
        "existing_child_count": linked_children,
    }


def classify_campus_candidates(
    session: Session, manifests: list[CampusManifest]
) -> list[dict[str, Any]]:
    """Classify every reviewed manifest and its current children."""

    keys = facility_key_map(session)
    regions = _region_lookup(session)
    candidates: list[dict[str, Any]] = []
    manifest_parent_ids: set[uuid.UUID] = set()
    for manifest in manifests:
        try:
            plan = plan_campuses(session, [manifest], check_conflicts=False)[0]
        except CampusError as exc:
            candidates.append(
                {
                    "candidate_key": f"manifest:{manifest.campus_key}",
                    "display_name": manifest.parent["display_name"],
                    "class": CLASS_UNRESOLVED,
                    "reason": str(exc),
                    "priority": 150,
                    "priority_components": {"manifest": 150},
                    "evidence": {
                        "manifest": str(manifest.path),
                        "manifest_sha256": manifest.sha256,
                        "error_code": exc.code,
                    },
                    "missing_evidence": ["a resolvable reviewed manifest"],
                    "owner": OWNER_CAMPUS_REVIEWER,
                    "manifest_key": manifest.campus_key,
                    "parent_count": 0,
                    "child_count": 0,
                    "expected_child_count": len(manifest.units),
                    "suspected_unit_count": len(manifest.units),
                    "suspected_units": [],
                    "existing_child_count": 0,
                    "warnings": [exc.as_dict()],
                }
            )
            continue
        manifest_parent_ids.add(plan.parent.id)
        parent_psgc = plan.manifest.parent.get("psgc_code")
        current = _current_location(session, plan.parent.id)
        if current is not None and current.psgc_code:
            parent_psgc = current.psgc_code
        warnings: list[dict[str, Any]] = []
        if current is None:
            warnings.append(
                {
                    "code": PSGC_UNRESOLVED,
                    "message": "The parent has no current location.",
                    "facility_id": str(plan.parent.id),
                }
            )
        elif current.psgc_code is None:
            warnings.append(
                {
                    "code": PSGC_UNRESOLVED,
                    "message": "The parent has no PSGC.",
                    "facility_id": str(plan.parent.id),
                }
            )
        edges = session.scalars(
            select(FacilityRelationship).where(
                FacilityRelationship.subject_facility_id == plan.parent.id,
                FacilityRelationship.relationship_type == PARENT_OF,
            )
        ).all()
        edge_by_child = {row.object_facility_id: row for row in edges}
        children: list[dict[str, Any]] = []
        linked_children = 0
        for unit in plan.units:
            if unit.facility is None:
                children.append(
                    {
                        "unit_key": unit.unit_key,
                        "display_name": unit.display_name,
                        "class": CLASS_UNRESOLVED,
                        "reason": "The unit has no facility yet.",
                    }
                )
                warnings.append(
                    {
                        "code": EDGE_MISSING,
                        "message": f"Unit {unit.unit_key} has no facility or edge.",
                        "unit_key": unit.unit_key,
                    }
                )
                continue
            edge = edge_by_child.get(unit.facility.id)
            child_location = _current_location(session, unit.facility.id)
            if edge is None:
                warnings.append(
                    {
                        "code": EDGE_MISSING,
                        "message": f"Unit {unit.unit_key} has no PARENT_OF edge.",
                        "facility_id": str(unit.facility.id),
                        "unit_key": unit.unit_key,
                    }
                )
            else:
                linked_children += 1
            unit_warnings = _unit_warnings(session, parent_psgc=parent_psgc, facility=unit.facility)
            warnings.extend(unit_warnings)
            children.append(
                {
                    "unit_key": unit.unit_key,
                    "display_name": unit.display_name,
                    "facility_id": str(unit.facility.id),
                    "facility_key": keys.get(unit.facility.id),
                    "class": CLASS_LINKED if edge is not None else CLASS_UNRESOLVED,
                    "psgc_code": child_location.psgc_code if child_location is not None else None,
                    "warnings": unit_warnings,
                }
            )
        expected = len(plan.units)
        if plan.manifest.status == "unresolved":
            classification = CLASS_UNRESOLVED
            reason = "The manifest is explicitly unresolved."
        elif plan.manifest.status == "single_unit":
            classification = CLASS_SINGLE_UNIT
            reason = "The official list describes one unit."
        elif linked_children == expected and expected > 0:
            classification = CLASS_LINKED
            reason = "Every manifest unit has a PARENT_OF edge."
        else:
            classification = CLASS_UNRESOLVED
            reason = "At least one manifest unit is missing a PARENT_OF edge."
        if not plan.manifest.official_list["complete"]:
            warnings.append(
                {
                    "code": "CAMPUS_OFFICIAL_LIST_INCOMPLETE",
                    "message": (
                        "The official unit list is incomplete; "
                        f"{linked_children} of {plan.manifest.official_list['unit_count']} "
                        "official units are linked by this manifest."
                    ),
                }
            )
        candidate = {
            "candidate_key": f"manifest:{plan.manifest.campus_key}",
            "display_name": plan.parent.display_name,
            "class": classification,
            "reason": reason,
            "evidence": {
                "manifest": str(plan.manifest.path),
                "manifest_sha256": plan.manifest.sha256,
                "official_list_url": plan.manifest.official_list["url"],
                "official_list_as_of": plan.manifest.official_list["as_of"],
                "official_list_complete": plan.manifest.official_list["complete"],
                "unit_count": plan.manifest.official_list["unit_count"],
            },
            "manifest_key": plan.manifest.campus_key,
            # A linked manifest can still have an incomplete official list;
            # surface the named gap instead of hiding it behind the class.
            "missing_evidence": list(plan.manifest.data.get("missing_evidence") or []),
            "parent_count": 1,
            "child_count": linked_children,
            "expected_child_count": expected,
            "warnings": warnings,
            "parent": {
                "facility_id": str(plan.parent.id),
                "facility_key": keys.get(plan.parent.id),
                "slug": plan.parent.slug,
                "display_name": plan.parent.display_name,
            },
            "children": children,
        }
        candidate.update(
            _manifest_candidate_fields(
                parent=plan.parent,
                psgc_code=parent_psgc,
                regions=regions,
                expected=expected,
                linked_children=linked_children,
                classification=classification,
            )
        )
        candidates.append(candidate)

    # Existing hierarchies without a manifest are queued, never reported as
    # complete. They are handled by discovery so they get the same priority and
    # missing-evidence fields as every other candidate.
    return candidates


def campus_coverage_report(
    session: Session,
    path: Path = DEFAULT_CAMPUS_ROOT,
    *,
    schema_path: Path | None = None,
) -> dict[str, Any]:
    """Classify every manifest and every discovered campus candidate.

    The report is a census, not a progress slogan. Manifest candidates are
    classified from their reviewed units; every other published candidate is
    classified by ``campus_discovery``. A candidate appears once.
    """

    manifests = load_campus_manifests(path, schema_path=schema_path)
    manifest_candidates = classify_campus_candidates(session, manifests)

    manifest_facility_ids: set[uuid.UUID] = set()
    for candidate in manifest_candidates:
        parent = candidate.get("parent") or {}
        if parent.get("facility_id"):
            manifest_facility_ids.add(uuid.UUID(str(parent["facility_id"])))
        for child in candidate.get("children") or []:
            if child.get("facility_id"):
                manifest_facility_ids.add(uuid.UUID(str(child["facility_id"])))

    discovered = [
        candidate.as_dict()
        for candidate in build_candidate_census(
            session,
            exclude_facility_ids=manifest_facility_ids,
        )
    ]
    candidates = manifest_candidates + discovered
    candidates.sort(key=lambda item: (-int(item.get("priority", 0)), item["candidate_key"]))

    aggregates = coverage_aggregates(candidates)
    return {
        "generated_at": datetime.now(UTC).isoformat(),
        "manifests": {
            manifest.campus_key: {
                "path": str(manifest.path),
                "sha256": manifest.sha256,
            }
            for manifest in manifests
        },
        "summary": aggregates["classes"],
        "classes": aggregates["classes"],
        "linked_share_top_500": aggregates["linked_share_top_500"],
        "top_500_size": aggregates["top_500_size"],
        "top_500_linked": aggregates["top_500_linked"],
        "top_500_unresolved": aggregates["top_500_unresolved"],
        "by_region": aggregates["by_region"],
        "by_type": aggregates["by_type"],
        "unresolved": aggregates["unresolved"],
        "candidates": candidates,
    }
