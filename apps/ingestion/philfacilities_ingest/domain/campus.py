"""Reviewed campus manifests and the ``PARENT_OF`` reconcile pipeline.

A campus manifest is the only reviewed source of a campus hierarchy. It names
the parent and every unit by exact ``(agency_code, source_entity_id)`` refs.
Applying a manifest creates the curated release and source records, fills the
parent and child PSGC through new current location rows, and upserts one
``PARENT_OF`` edge per unit. It never links by name, never invents a point, and
never overwrites an existing PSGC.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import jsonschema  # type: ignore[import-untyped]
from geoalchemy2 import WKTElement
from philfacilities_core.db.models import (
    AdministrativeUnit,
    Agency,
    AttributeAssertion,
    Dataset,
    Facility,
    FacilityChangeEvent,
    FacilityLocation,
    FacilityRelationship,
    FacilitySourceLink,
    Release,
    SourceRecord,
)
from philfacilities_core.domain.taxonomy import derive_inclusion_class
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
from philfacilities_ingest.domain.curated import (
    _canonical_record,
    ensure_curated_release,
    ensure_curated_source_records,
)
from philfacilities_ingest.pipeline.build_manifest import facility_key_map
from philfacilities_ingest.pipeline.common import _slug
from philfacilities_ingest.sources.registry_data import CURATED_AGENCY_CODE

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CAMPUS_ROOT = REPO_ROOT / "data" / "curated" / "campuses"
DEFAULT_SCHEMA_PATH = REPO_ROOT / "data" / "curated" / "schema" / "campus.schema.json"

CAMPUS_DATASET_KEY = "curated-campuses"
CAMPUS_PARSER_VERSION = "curated-campus-v1"
CAMPUS_TRANSFORMATION_VERSION = "curated-campus-v1"
CAMPUS_RELEASE_PREFIX = "CURATED-CAMPUS"
CAMPUS_CHANGE_TYPE = "campus_reconcile"
CAMPUS_CREATE_TYPE = "campus_create"

PARENT_METHOD = "campus_manifest_psgc"
CHILD_METHOD = "campus_parent_psgc"
PARENT_OF = "PARENT_OF"

SCHEMA_INVALID = "CAMPUS_SCHEMA_INVALID"
MANIFEST_MISSING = "CAMPUS_MANIFEST_MISSING"
DUPLICATE_CAMPUS = "CAMPUS_DUPLICATE_CAMPUS"
OFFICIAL_LIST_MISSING = "CAMPUS_OFFICIAL_LIST_MISSING"
UNIT_INVALID = "CAMPUS_UNIT_INVALID"
UNIT_DUPLICATE = "CAMPUS_UNIT_DUPLICATE"
DUPLICATE_REF = "CAMPUS_DUPLICATE_REF"
STATUS_INVALID = "CAMPUS_STATUS_INVALID"
REVIEWER_INVALID = "CAMPUS_REVIEWER_INVALID"
EXTRACTION_INVALID = "CAMPUS_EXTRACTION_INVALID"
UNIT_COUNT_MISMATCH = "CAMPUS_UNIT_COUNT_MISMATCH"
CREATE_EVIDENCE_MISSING = "CAMPUS_CREATE_EVIDENCE_MISSING"
REF_NOT_FOUND = "CAMPUS_REF_NOT_FOUND"
REF_AMBIGUOUS = "CAMPUS_REF_AMBIGUOUS"
REF_TOMBSTONE = "CAMPUS_REF_TOMBSTONE"
PARENT_AMBIGUOUS = "CAMPUS_PARENT_AMBIGUOUS"
CHILD_AMBIGUOUS = "CAMPUS_CHILD_AMBIGUOUS"
PARENT_MISMATCH = "CAMPUS_PARENT_MISMATCH"
MULTI_PARENT = "CAMPUS_MULTI_PARENT"
SELF_PARENT = "CAMPUS_SELF_PARENT"
PSGC_CONFLICT = "CAMPUS_PSGC_CONFLICT"
CHILD_PSGC_DIFFERS = "CAMPUS_CHILD_PSGC_DIFFERS"
LOCATION_UNSUPPORTED = "CAMPUS_LOCATION_UNSUPPORTED"
PSGC_UNRESOLVED = "CAMPUS_PSGC_UNRESOLVED"
CREATE_UNRESOLVED = "CAMPUS_CREATE_UNRESOLVED"
EDGE_MISSING = "CAMPUS_EDGE_MISSING"

_CREATE_FIELDS = (
    "facility_type",
    "facility_subtype",
    "ownership",
    "ownership_type",
    "operator_type",
    "access_conditions",
)
_INHERITABLE = frozenset(_CREATE_FIELDS)


class CampusError(RuntimeError):
    """A campus manifest or reconcile failed closed."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        path: Path | None = None,
        campus_key: str | None = None,
        unit_key: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.path = path
        self.campus_key = campus_key
        self.unit_key = unit_key
        self.details = details or {}

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "code": self.code,
            "message": str(self),
            "path": str(self.path) if self.path else None,
            "campus_key": self.campus_key,
            "unit_key": self.unit_key,
            "details": self.details,
        }


@dataclass(frozen=True)
class CampusManifest:
    data: dict[str, Any]
    path: Path
    sha256: str

    @property
    def campus_key(self) -> str:
        return str(self.data["campus_key"])

    @property
    def status(self) -> str:
        return str(self.data["status"])

    @property
    def parent(self) -> dict[str, Any]:
        return self.data["parent"]

    @property
    def units(self) -> list[dict[str, Any]]:
        return self.data["units"]

    @property
    def official_list(self) -> dict[str, Any]:
        return self.data["official_list"]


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


@dataclass
class _LocationResult:
    location: FacilityLocation | None
    created: bool
    warning: dict[str, Any] | None


def _schema(schema_path: Path | None = None) -> dict[str, Any]:
    path = schema_path or DEFAULT_SCHEMA_PATH
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise CampusError(
            SCHEMA_INVALID,
            f"Campus schema could not be read: {exc}",
            path=path,
        ) from exc


def _ref_key(ref: dict[str, Any]) -> tuple[str, str]:
    return (str(ref["agency_code"]), str(ref["source_entity_id"]))


def _validate_evidence(
    evidence: list[dict[str, Any]],
    *,
    path: Path | None,
    campus_key: str,
    unit_key: str | None,
) -> None:
    if not evidence:
        raise CampusError(
            CREATE_EVIDENCE_MISSING,
            "A create unit needs at least one evidence URL, retrieval date, and quote.",
            path=path,
            campus_key=campus_key,
            unit_key=unit_key,
        )
    for item in evidence:
        if not str(item.get("url", "")).startswith("https://"):
            raise CampusError(
                CREATE_EVIDENCE_MISSING,
                "Campus evidence URLs must use https://.",
                path=path,
                campus_key=campus_key,
                unit_key=unit_key,
            )
        if not str(item.get("quote", "")).strip():
            raise CampusError(
                CREATE_EVIDENCE_MISSING,
                "Campus evidence needs a short factual quote.",
                path=path,
                campus_key=campus_key,
                unit_key=unit_key,
            )


def validate_campus_manifest(
    document: dict[str, Any],
    *,
    path: Path | None = None,
    schema_path: Path | None = None,
) -> None:
    """Validate one manifest structurally and semantically."""

    schema = _schema(schema_path)
    validator = jsonschema.Draft202012Validator(schema, format_checker=jsonschema.FormatChecker())
    errors = sorted(validator.iter_errors(document), key=lambda item: list(item.path))
    if errors:
        raise CampusError(
            SCHEMA_INVALID,
            f"Campus manifest does not match the schema: {errors[0].message}",
            path=path,
            details={
                "errors": [
                    {
                        "path": ".".join(str(part) for part in error.path),
                        "message": error.message,
                    }
                    for error in errors[:20]
                ]
            },
        )

    campus_key = str(document["campus_key"])
    status = str(document["status"])
    units = list(document["units"])
    official = document["official_list"]
    reviewer = str(document["reviewer"])
    if not reviewer.startswith("role:"):
        raise CampusError(
            REVIEWER_INVALID,
            "The reviewer must be a role label such as role:campus-reviewer.",
            path=path,
            campus_key=campus_key,
        )
    extraction = document.get("extraction")
    if extraction and extraction.get("method") == "llm":
        missing = [
            field
            for field in ("model", "prompt_hash", "reviewed_by", "reviewed_at")
            if not extraction.get(field)
        ]
        if missing:
            raise CampusError(
                EXTRACTION_INVALID,
                "An LLM extraction needs the model, prompt hash, reviewer, and review date.",
                path=path,
                campus_key=campus_key,
                details={"missing": missing},
            )
        if not str(extraction["reviewed_by"]).startswith("role:"):
            raise CampusError(
                EXTRACTION_INVALID,
                "The LLM extraction reviewer must be a role label.",
                path=path,
                campus_key=campus_key,
            )
    if not str(official["url"]).startswith("https://"):
        raise CampusError(
            OFFICIAL_LIST_MISSING,
            "A linked campus manifest needs an official https:// unit list.",
            path=path,
            campus_key=campus_key,
        )
    if official["complete"] and status != "unresolved" and official["unit_count"] != len(units):
        raise CampusError(
            UNIT_COUNT_MISMATCH,
            "official_list.unit_count must equal the number of units in the manifest.",
            path=path,
            campus_key=campus_key,
            details={"unit_count": official["unit_count"], "units": len(units)},
        )

    if status == "linked":
        if len(units) < 2 and not document.get("single_unit_reason"):
            raise CampusError(
                STATUS_INVALID,
                "A linked campus needs at least two units or a single-unit reason.",
                path=path,
                campus_key=campus_key,
            )
    elif status == "single_unit":
        if len(units) > 1 or not document.get("single_unit_reason"):
            raise CampusError(
                STATUS_INVALID,
                "A single_unit campus needs at most one unit and a single_unit_reason.",
                path=path,
                campus_key=campus_key,
            )
    elif status == "unresolved":
        if units:
            raise CampusError(
                STATUS_INVALID,
                "An unresolved manifest may list suspected units but must not link units.",
                path=path,
                campus_key=campus_key,
            )
        if not document.get("missing_evidence") and not document.get("suspected_units"):
            raise CampusError(
                STATUS_INVALID,
                "An unresolved manifest must name missing evidence or suspected units.",
                path=path,
                campus_key=campus_key,
            )
    else:  # pragma: no cover - schema constrains the value
        raise CampusError(
            STATUS_INVALID,
            f"Unsupported campus status {status!r}.",
            path=path,
            campus_key=campus_key,
        )

    if (
        not official["complete"]
        and status != "unresolved"
        and not document.get("missing_evidence")
        and not document.get("suspected_units")
    ):
        raise CampusError(
            STATUS_INVALID,
            "An incomplete official list must name missing evidence or suspected units.",
            path=path,
            campus_key=campus_key,
        )

    if (
        not official["complete"]
        and status != "unresolved"
        and any("create" in unit for unit in units)
    ):
        raise CampusError(
            CREATE_EVIDENCE_MISSING,
            "A created unit requires a complete official unit list.",
            path=path,
            campus_key=campus_key,
        )

    unit_keys: set[str] = set()
    refs_seen: set[tuple[str, str]] = set()
    for ref in document["parent"]["refs"]:
        key = _ref_key(ref)
        if key in refs_seen:
            raise CampusError(
                DUPLICATE_REF,
                f"Duplicate exact ref {key[0]}:{key[1]} in the campus manifest.",
                path=path,
                campus_key=campus_key,
            )
        refs_seen.add(key)

    retracted: set[str] = set()
    for item in document.get("retracted_units", []):
        unit_key = str(item["unit_key"])
        if unit_key in retracted:
            raise CampusError(
                UNIT_DUPLICATE,
                f"Retracted unit_key {unit_key!r} appears more than once.",
                path=path,
                campus_key=campus_key,
                unit_key=unit_key,
            )
        retracted.add(unit_key)

    for unit in units:
        unit_key = str(unit["unit_key"])
        if unit_key in unit_keys:
            raise CampusError(
                UNIT_DUPLICATE,
                f"unit_key {unit_key!r} appears more than once.",
                path=path,
                campus_key=campus_key,
                unit_key=unit_key,
            )
        if unit_key in retracted:
            raise CampusError(
                UNIT_DUPLICATE,
                f"Unit {unit_key!r} is both linked and retracted.",
                path=path,
                campus_key=campus_key,
                unit_key=unit_key,
            )
        unit_keys.add(unit_key)
        has_refs = "refs" in unit
        has_create = "create" in unit
        if has_refs == has_create:
            raise CampusError(
                UNIT_INVALID,
                "A unit has either refs or create, never both and never neither.",
                path=path,
                campus_key=campus_key,
                unit_key=unit_key,
            )
        if has_refs:
            refs = list(unit["refs"])
            if not refs:
                raise CampusError(
                    UNIT_INVALID,
                    "A refs unit needs at least one exact ref.",
                    path=path,
                    campus_key=campus_key,
                    unit_key=unit_key,
                )
            local_seen: set[tuple[str, str]] = set()
            for ref in refs:
                key = _ref_key(ref)
                if key in local_seen:
                    raise CampusError(
                        DUPLICATE_REF,
                        f"Unit {unit_key!r} repeats {key[0]}:{key[1]}.",
                        path=path,
                        campus_key=campus_key,
                        unit_key=unit_key,
                    )
                local_seen.add(key)
                if key in refs_seen:
                    raise CampusError(
                        DUPLICATE_REF,
                        f"Exact ref {key[0]}:{key[1]} is used more than once in the manifest.",
                        path=path,
                        campus_key=campus_key,
                        unit_key=unit_key,
                    )
                refs_seen.add(key)
        else:
            create = unit["create"]
            inherit = set(create.get("inherit") or [])
            if not inherit <= _INHERITABLE:
                raise CampusError(
                    UNIT_INVALID,
                    "A create unit may inherit only the supported campus fields.",
                    path=path,
                    campus_key=campus_key,
                    unit_key=unit_key,
                    details={"inherit": sorted(inherit)},
                )
            for field in ("facility_type", "ownership", "ownership_type", "operator_type"):
                if not create.get(field) and field not in inherit:
                    raise CampusError(
                        UNIT_INVALID,
                        f"A create unit needs {field!r} or must inherit it from the parent.",
                        path=path,
                        campus_key=campus_key,
                        unit_key=unit_key,
                    )
            _validate_evidence(
                list(unit.get("evidence") or []),
                path=path,
                campus_key=campus_key,
                unit_key=unit_key,
            )


def load_campus_manifests(
    path: Path = DEFAULT_CAMPUS_ROOT,
    *,
    schema_path: Path | None = None,
) -> list[CampusManifest]:
    """Load and validate every campus manifest in a file or directory."""

    path = Path(path)
    if path.is_file():
        files = [path]
    elif path.is_dir():
        files = sorted(path.glob("*.json"))
    else:
        raise CampusError(MANIFEST_MISSING, f"Campus path does not exist: {path}", path=path)
    if not files:
        raise CampusError(MANIFEST_MISSING, f"No campus manifests found in {path}.", path=path)

    manifests: list[CampusManifest] = []
    seen: dict[str, Path] = {}
    for file_path in files:
        try:
            raw = file_path.read_bytes()
            document = json.loads(raw)
        except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise CampusError(
                SCHEMA_INVALID,
                f"Campus manifest could not be read as JSON: {exc}",
                path=file_path,
            ) from exc
        if not isinstance(document, dict):
            raise CampusError(
                SCHEMA_INVALID,
                "A campus manifest must be one JSON object.",
                path=file_path,
            )
        validate_campus_manifest(document, path=file_path, schema_path=schema_path)
        campus_key = str(document["campus_key"])
        if campus_key in seen:
            raise CampusError(
                DUPLICATE_CAMPUS,
                f"campus_key {campus_key!r} is used by {seen[campus_key]} and {file_path}.",
                path=file_path,
                campus_key=campus_key,
            )
        seen[campus_key] = file_path
        manifests.append(
            CampusManifest(
                data=document,
                path=file_path,
                sha256=hashlib.sha256(raw).hexdigest(),
            )
        )
    return sorted(manifests, key=lambda item: item.campus_key)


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
        review_status="confirmed",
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
        review_status="confirmed",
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
