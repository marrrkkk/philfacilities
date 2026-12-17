"""Versioned, replayable curated corrections.

A curated correction is a reviewed input, not a database edit. This module
loads the append-only JSONL files, validates them against the committed schema
and the live exact-ref crosswalk, and applies each active record as:

* one curated source record in a deterministic release;
* one review-confirmed ``AttributeAssertion``;
* one canonical field update;
* one append-only ``FacilityChangeEvent``.

The original source value is never rewritten. A replay creates or reuses the
same release and reapplies the same reviewed value by exact source reference.
"""

from __future__ import annotations

import hashlib
import json
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any

import jsonschema
from geoalchemy2.elements import WKTElement
from philfacilities_core.db.models import (
    Agency,
    AttributeAssertion,
    Dataset,
    Facility,
    FacilityChangeEvent,
    FacilityLocation,
    FacilitySlugAlias,
    FacilitySourceLink,
    Release,
    SourceRecord,
)
from philfacilities_core.domain.corrections import CORRECTABLE_ATTRIBUTES
from philfacilities_core.domain.rights import dataset_is_publishable, normalize_rights
from philfacilities_core.domain.taxonomy import REVIEW_STATUS_CONFIRMED
from sqlalchemy import select
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.fusion import _canonical_value, build_attribute_fusions
from philfacilities_ingest.pipeline.release import ensure_source
from philfacilities_ingest.sources.registry_data import CURATED_SOURCES, source_spec

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CURATED_ROOT = REPO_ROOT / "data" / "curated"
DEFAULT_SCHEMA_PATH = DEFAULT_CURATED_ROOT / "schema" / "correction.schema.json"

CURATED_DATASET_KEY = "curated-corrections"
CURATED_TRANSFORMATION_VERSION = "curated-v1"
CURATED_CHANGE_TYPE = "curated_correction"
CURATED_RELEASE_PREFIX = "CURATED"
CURATED_PARSER_VERSION = "curated-v1"

NAME_ATTRIBUTE = "display_name"
LOCATION_ATTRIBUTE = "location"
SUPPORTED_ATTRIBUTES = frozenset(CORRECTABLE_ATTRIBUTES) | {
    NAME_ATTRIBUTE,
    LOCATION_ATTRIBUTE,
}
LOCATION_KEYS = frozenset(
    {
        "latitude",
        "longitude",
        "precision",
        "method",
        "psgc_code",
        "address_text",
        "postal_code",
    }
)
LOCATION_COORDINATE_KEYS = frozenset({"latitude", "longitude"})

# Deterministic application order: classification first, then the display name,
# then the location. Within a kind the reviewed date and correction id decide.
_ATTRIBUTE_ORDER = {
    attribute: index
    for index, attribute in enumerate(
        (
            "facility_subtype",
            "ownership",
            "ownership_type",
            "operator_type",
            "record_status",
            NAME_ATTRIBUTE,
            LOCATION_ATTRIBUTE,
        )
    )
}

# Failure codes from the correction manifest appendix.
SCHEMA_INVALID = "CURATED_SCHEMA_INVALID"
DUPLICATE_ID = "CURATED_DUPLICATE_ID"
CONFLICT = "CURATED_CONFLICT"
REF_NOT_FOUND = "CURATED_REF_NOT_FOUND"
REF_AMBIGUOUS = "CURATED_REF_AMBIGUOUS"
OBSERVED_MISMATCH = "CURATED_OBSERVED_MISMATCH"
EVIDENCE_MISSING = "CURATED_EVIDENCE_MISSING"
RIGHTS_BLOCKED = "CURATED_RIGHTS_BLOCKED"
SUPERSESSION_CYCLE = "CURATED_SUPERSESSION_CYCLE"
VOCABULARY_INVALID = "CURATED_VOCABULARY_INVALID"
SLUG_ALIAS_CONFLICT = "CURATED_SLUG_ALIAS_CONFLICT"


class CuratedError(RuntimeError):
    """A curated input or application failed closed."""

    def __init__(
        self,
        code: str,
        message: str,
        *,
        path: Path | None = None,
        line: int | None = None,
        correction_id: str | None = None,
        details: dict[str, Any] | None = None,
    ) -> None:
        super().__init__(message)
        self.code = code
        self.path = path
        self.line = line
        self.correction_id = correction_id
        self.details = details or {}

    def as_dict(self) -> dict[str, Any]:
        return {
            "ok": False,
            "code": self.code,
            "message": str(self),
            "path": str(self.path) if self.path else None,
            "line": self.line,
            "correction_id": self.correction_id,
            "details": self.details,
        }


@dataclass(frozen=True)
class CorrectionRecord:
    data: dict[str, Any]
    path: Path
    line: int

    @property
    def correction_id(self) -> str:
        return str(self.data["correction_id"])

    @property
    def attribute(self) -> str:
        return str(self.data["attribute"])

    @property
    def reviewed_at(self) -> str:
        return str(self.data["reviewed_at"])

    @property
    def target_key(self) -> tuple[str, str]:
        target = self.data["target"]
        return (str(target["agency_code"]), str(target["source_entity_id"]))


@dataclass
class PlannedCorrection:
    record: CorrectionRecord
    facility: Facility
    noop: bool
    observed_canonical: str | None = None
    proposed_canonical: str | None = None
    current_location: FacilityLocation | None = None
    proposed_location: dict[str, Any] | None = None


def _canonical_record(record: dict[str, Any]) -> str:
    return json.dumps(
        record,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=str,
    )


def _correction_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if not path.is_dir():
        raise CuratedError(SCHEMA_INVALID, f"Curated path does not exist: {path}", path=path)
    corrections_dir = path / "corrections" if (path / "corrections").is_dir() else path
    files = sorted(corrections_dir.glob("*.jsonl"))
    if not files:
        raise CuratedError(
            SCHEMA_INVALID,
            f"No .jsonl correction files found under {corrections_dir}",
            path=corrections_dir,
        )
    return files


def _schema(path: Path) -> dict[str, Any]:
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise CuratedError(
            SCHEMA_INVALID, f"Cannot read correction schema {path}: {exc}", path=path
        ) from exc


def _schema_error_code(error: jsonschema.ValidationError) -> str:
    path = {str(part) for part in error.absolute_path}
    if "evidence" in path or "'evidence'" in error.message:
        return EVIDENCE_MISSING
    if "attribute" in path or "'attribute'" in error.message:
        return VOCABULARY_INVALID
    return SCHEMA_INVALID


def load_corrections(
    path: Path,
    *,
    schema_path: Path | None = None,
) -> list[CorrectionRecord]:
    """Load and schema-check every correction file under ``path``.

    Schema validation is structural. Exact-ref resolution, vocabulary and
    observed-value checks happen in :func:`plan_corrections` because they need
    the database.
    """

    schema = _schema(schema_path or DEFAULT_SCHEMA_PATH)
    validator = jsonschema.Draft202012Validator(
        schema,
        format_checker=jsonschema.FormatChecker(),
    )
    records: list[CorrectionRecord] = []
    for file_path in _correction_files(path):
        try:
            lines = file_path.read_text(encoding="utf-8").splitlines()
        except (OSError, UnicodeDecodeError) as exc:
            raise CuratedError(
                SCHEMA_INVALID, f"Cannot read {file_path}: {exc}", path=file_path
            ) from exc
        for line_number, line in enumerate(lines, start=1):
            if not line.strip():
                continue
            try:
                payload = json.loads(line)
            except json.JSONDecodeError as exc:
                raise CuratedError(
                    SCHEMA_INVALID,
                    f"Invalid JSON: {exc.msg}",
                    path=file_path,
                    line=line_number,
                ) from exc
            if not isinstance(payload, dict):
                raise CuratedError(
                    SCHEMA_INVALID,
                    "Each correction line must be a JSON object.",
                    path=file_path,
                    line=line_number,
                )
            correction_id = payload.get("correction_id")
            for error in sorted(
                validator.iter_errors(payload), key=lambda item: list(item.absolute_path)
            ):
                location = "/".join(str(part) for part in error.absolute_path) or "(record)"
                raise CuratedError(
                    _schema_error_code(error),
                    f"{location}: {error.message}",
                    path=file_path,
                    line=line_number,
                    correction_id=str(correction_id) if correction_id else None,
                )
            records.append(CorrectionRecord(data=payload, path=file_path, line=line_number))
    if not records:
        raise CuratedError(SCHEMA_INVALID, f"No correction records found under {path}", path=path)
    return records


def _normalize_location(
    value: Any, *, field: str, require_coordinate_metadata: bool = True
) -> dict[str, Any]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise CuratedError(SCHEMA_INVALID, f"{field} must be an object or null.")
    unknown = set(value) - LOCATION_KEYS
    if unknown:
        raise CuratedError(
            VOCABULARY_INVALID,
            f"{field} has unsupported keys: {', '.join(sorted(unknown))}",
        )
    normalized: dict[str, Any] = {}
    for key, raw in value.items():
        if key in LOCATION_COORDINATE_KEYS:
            if raw is None or raw == "":
                continue
            try:
                coordinate = Decimal(str(raw))
            except (InvalidOperation, ValueError) as exc:
                raise CuratedError(
                    VOCABULARY_INVALID, f"{field}.{key} is not a decimal number."
                ) from exc
            limit = Decimal("90") if key == "latitude" else Decimal("180")
            if coordinate < -limit or coordinate > limit:
                raise CuratedError(VOCABULARY_INVALID, f"{field}.{key} is outside the valid range.")
            normalized[key] = coordinate
            continue
        text = "" if raw is None else str(raw).strip()
        if key == "psgc_code" and text and (not text.isdigit() or len(text) > 12):
            raise CuratedError(
                VOCABULARY_INVALID,
                f"{field}.psgc_code must be 0-12 digits and keep leading zeros.",
            )
        normalized[key] = text or None
    if bool(normalized.get("latitude") is not None) != bool(
        normalized.get("longitude") is not None
    ):
        raise CuratedError(VOCABULARY_INVALID, f"{field} must supply both latitude and longitude.")
    if normalized.get("latitude") is not None:
        if require_coordinate_metadata and not normalized.get("precision"):
            raise CuratedError(
                VOCABULARY_INVALID, f"{field}.precision is required with coordinates."
            )
        if require_coordinate_metadata and not normalized.get("method"):
            raise CuratedError(VOCABULARY_INVALID, f"{field}.method is required with coordinates.")
    elif require_coordinate_metadata and normalized.get("precision") not in (
        None,
        "unknown",
    ):
        raise CuratedError(
            VOCABULARY_INVALID,
            f"{field}.precision must be 'unknown' when no coordinates are supplied.",
        )
    return normalized


def _validate_values(record: CorrectionRecord) -> None:
    attribute = record.attribute
    if attribute in CORRECTABLE_ATTRIBUTES:
        for field in ("observed_value", "proposed_value"):
            # A blank observed value records "currently missing"; the plan
            # phase still requires the canonical field to actually be missing.
            if field == "observed_value" and not str(record.data[field] or "").strip():
                continue
            if _canonical_value(attribute, record.data[field]) is None:
                raise CuratedError(
                    VOCABULARY_INVALID,
                    f"{field} is not a valid {attribute} value.",
                    path=record.path,
                    line=record.line,
                    correction_id=record.correction_id,
                )
        return
    if attribute == NAME_ATTRIBUTE:
        if not str(record.data["proposed_value"]).strip():
            raise CuratedError(
                VOCABULARY_INVALID,
                "display_name proposed_value must not be empty.",
                path=record.path,
                line=record.line,
                correction_id=record.correction_id,
            )
        return
    if attribute == LOCATION_ATTRIBUTE:
        _normalize_location(
            record.data.get("observed_value"),
            field="observed_value",
            require_coordinate_metadata=False,
        )
        proposed = _normalize_location(record.data["proposed_value"], field="proposed_value")
        if not proposed:
            raise CuratedError(
                VOCABULARY_INVALID,
                "location proposed_value must contain at least one field.",
                path=record.path,
                line=record.line,
                correction_id=record.correction_id,
            )
        return
    raise CuratedError(
        VOCABULARY_INVALID,
        f"Unsupported attribute {attribute!r}.",
        path=record.path,
        line=record.line,
        correction_id=record.correction_id,
    )


def _active_records(
    records: list[CorrectionRecord],
) -> tuple[list[CorrectionRecord], dict[str, CorrectionRecord]]:
    by_id: dict[str, CorrectionRecord] = {}
    for record in records:
        if record.correction_id in by_id:
            first = by_id[record.correction_id]
            raise CuratedError(
                DUPLICATE_ID,
                f"Duplicate correction_id {record.correction_id!r}; first seen at "
                f"{first.path}:{first.line}.",
                path=record.path,
                line=record.line,
                correction_id=record.correction_id,
            )
        by_id[record.correction_id] = record

    for record in records:
        supersedes = record.data.get("supersedes")
        if not supersedes:
            continue
        if supersedes == record.correction_id:
            raise CuratedError(
                SUPERSESSION_CYCLE,
                "A correction cannot supersede itself.",
                path=record.path,
                line=record.line,
                correction_id=record.correction_id,
            )
        if supersedes not in by_id:
            raise CuratedError(
                SCHEMA_INVALID,
                f"supersedes names unknown correction_id {supersedes!r}.",
                path=record.path,
                line=record.line,
                correction_id=record.correction_id,
            )

    for record in records:
        seen: set[str] = set()
        current: CorrectionRecord | None = record
        while current is not None and current.data.get("supersedes"):
            if current.correction_id in seen:
                raise CuratedError(
                    SUPERSESSION_CYCLE,
                    "Supersession chain contains a cycle.",
                    path=record.path,
                    line=record.line,
                    correction_id=record.correction_id,
                )
            seen.add(current.correction_id)
            current = by_id.get(str(current.data["supersedes"]))
        if current is not None and current.correction_id in seen:
            raise CuratedError(
                SUPERSESSION_CYCLE,
                "Supersession chain contains a cycle.",
                path=record.path,
                line=record.line,
                correction_id=record.correction_id,
            )

    superseded = {
        str(record.data["supersedes"]) for record in records if record.data.get("supersedes")
    }
    active = [record for record in records if record.correction_id not in superseded]
    active.sort(key=lambda item: (item.reviewed_at, item.correction_id))
    return active, by_id


def _check_active_conflicts(active: Iterable[CorrectionRecord]) -> None:
    seen: dict[tuple[str, str, str], CorrectionRecord] = {}
    for record in active:
        key = (*record.target_key, record.attribute)
        previous = seen.get(key)
        if previous is not None:
            raise CuratedError(
                CONFLICT,
                f"{record.correction_id!r} and {previous.correction_id!r} are both active "
                f"for {record.attribute} on {record.target_key[0]}:"
                f"{record.target_key[1]}.",
                path=record.path,
                line=record.line,
                correction_id=record.correction_id,
                details={
                    "other_correction_id": previous.correction_id,
                    "other_path": str(previous.path),
                    "other_line": previous.line,
                },
            )
        seen[key] = record


def resolve_target(session: Session, target: dict[str, Any]) -> uuid.UUID:
    """Resolve an exact ``(agency_code, source_entity_id)`` reference.

    The stored ``source_entity_id`` is compared verbatim. The pipeline never
    strips or adds an agency prefix.
    """

    agency_code = str(target["agency_code"])
    source_entity_id = str(target["source_entity_id"])
    facility_ids = session.scalars(
        select(FacilitySourceLink.facility_id)
        .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .join(Release, SourceRecord.release_id == Release.id)
        .join(Dataset, Release.dataset_id == Dataset.id)
        .join(Agency, Dataset.agency_id == Agency.id)
        .where(
            Agency.short_code == agency_code,
            FacilitySourceLink.source_entity_id == source_entity_id,
        )
        .distinct()
    ).all()
    if not facility_ids:
        raise CuratedError(
            REF_NOT_FOUND,
            f"No facility is linked to {agency_code}:{source_entity_id}.",
        )
    if len(facility_ids) > 1:
        raise CuratedError(
            REF_AMBIGUOUS,
            f"{agency_code}:{source_entity_id} resolves to {len(facility_ids)} facilities; "
            "an identity decision is required before a field correction.",
            details={"facility_ids": [str(item) for item in facility_ids]},
        )
    return facility_ids[0]


def _current_location(session: Session, facility_id: uuid.UUID) -> FacilityLocation | None:
    return session.scalars(
        select(FacilityLocation)
        .where(
            FacilityLocation.facility_id == facility_id,
            FacilityLocation.is_current.is_(True),
        )
        .order_by(FacilityLocation.created_at.desc())
        .limit(1)
    ).first()


def _location_value(location: FacilityLocation | None, key: str) -> Any:
    if location is None:
        return None
    value = getattr(location, key)
    if value is None:
        return None
    if key in LOCATION_COORDINATE_KEYS:
        return Decimal(value).quantize(Decimal("0.000001"))
    text = str(value).strip()
    return text or None


def _observed_location_matches(location: FacilityLocation | None, observed: dict[str, Any]) -> bool:
    for key, expected in observed.items():
        actual = _location_value(location, key)
        if key in LOCATION_COORDINATE_KEYS:
            if expected is None:
                if actual is not None:
                    return False
                continue
            if actual is None or Decimal(expected).quantize(Decimal("0.000001")) != actual:
                return False
            continue
        if actual != expected:
            return False
    return True


def _proposed_location_matches(location: FacilityLocation | None, proposed: dict[str, Any]) -> bool:
    if location is None:
        return False
    return _observed_location_matches(location, proposed)


def _plan_record(session: Session, record: CorrectionRecord) -> PlannedCorrection:
    facility_id = resolve_target(session, record.data["target"])
    facility = session.get(Facility, facility_id)
    if facility is None:
        raise CuratedError(
            REF_NOT_FOUND,
            f"Facility {facility_id} no longer exists.",
            path=record.path,
            line=record.line,
            correction_id=record.correction_id,
        )
    attribute = record.attribute
    if attribute in CORRECTABLE_ATTRIBUTES:
        current = getattr(facility, attribute)
        observed = _canonical_value(attribute, record.data["observed_value"])
        proposed = _canonical_value(attribute, record.data["proposed_value"])
        if current == proposed:
            return PlannedCorrection(
                record=record,
                facility=facility,
                noop=True,
                observed_canonical=observed,
                proposed_canonical=proposed,
            )
        if current != observed:
            raise CuratedError(
                OBSERVED_MISMATCH,
                f"{attribute} is {current!r}, not the reviewed old value {observed!r} "
                f"or the proposed value {proposed!r}.",
                path=record.path,
                line=record.line,
                correction_id=record.correction_id,
                details={
                    "facility_id": str(facility.id),
                    "current": current,
                    "observed": observed,
                    "proposed": proposed,
                },
            )
        return PlannedCorrection(
            record=record,
            facility=facility,
            noop=False,
            observed_canonical=observed,
            proposed_canonical=proposed,
        )
    if attribute == NAME_ATTRIBUTE:
        current = facility.display_name
        observed = str(record.data["observed_value"]).strip()
        proposed = str(record.data["proposed_value"]).strip()
        if current == proposed:
            return PlannedCorrection(
                record=record,
                facility=facility,
                noop=True,
                observed_canonical=observed,
                proposed_canonical=proposed,
            )
        if current != observed:
            raise CuratedError(
                OBSERVED_MISMATCH,
                f"display_name is {current!r}, not the reviewed old value {observed!r} "
                f"or the proposed value {proposed!r}.",
                path=record.path,
                line=record.line,
                correction_id=record.correction_id,
                details={
                    "facility_id": str(facility.id),
                    "current": current,
                    "observed": observed,
                    "proposed": proposed,
                },
            )
        return PlannedCorrection(
            record=record,
            facility=facility,
            noop=False,
            observed_canonical=observed,
            proposed_canonical=proposed,
        )
    if attribute == LOCATION_ATTRIBUTE:
        observed = _normalize_location(
            record.data.get("observed_value"),
            field="observed_value",
            require_coordinate_metadata=False,
        )
        proposed = _normalize_location(record.data["proposed_value"], field="proposed_value")
        current = _current_location(session, facility.id)
        if record.data.get("observed_value") is None:
            observed_matches = current is None
        else:
            observed_matches = _observed_location_matches(current, observed)
        # A replay (current already equals the proposed value) is a noop, as in
        # the scalar branches above; checking observed first would fail closed
        # on every reapply of a location correction.
        if _proposed_location_matches(current, proposed):
            return PlannedCorrection(
                record=record,
                facility=facility,
                noop=True,
                current_location=current,
                proposed_location=proposed,
            )
        if not observed_matches:
            raise CuratedError(
                OBSERVED_MISMATCH,
                "The current location does not match the reviewed old location.",
                path=record.path,
                line=record.line,
                correction_id=record.correction_id,
                details={"facility_id": str(facility.id)},
            )
        return PlannedCorrection(
            record=record,
            facility=facility,
            noop=False,
            current_location=current,
            proposed_location=proposed,
        )
    raise CuratedError(
        VOCABULARY_INVALID,
        f"Unsupported attribute {attribute!r}.",
        path=record.path,
        line=record.line,
        correction_id=record.correction_id,
    )


def plan_corrections(session: Session, records: list[CorrectionRecord]) -> list[PlannedCorrection]:
    """Validate the whole active set against the live database before writing."""

    for record in records:
        _validate_values(record)
    active, _by_id = _active_records(records)
    _check_active_conflicts(active)
    return [_plan_record(session, record) for record in active]


def ensure_curated_release(
    session: Session,
    *,
    dataset_key: str,
    records: list[tuple[str, int, dict[str, Any]]],
    parser_version: str,
    release_prefix: str = CURATED_RELEASE_PREFIX,
) -> tuple[Release, Dataset, str]:
    """Create or reuse one deterministic curated release.

    ``records`` is ``(record_key, line, payload)`` in application order. The
    checksum is over the canonical JSON of the payloads, not the raw file bytes,
    so formatting changes do not create a release.
    """

    source = CURATED_SOURCES[dataset_key]
    payload = (
        "\n".join(_canonical_record(payload) for _key, _line, payload in records) + "\n"
    ).encode("utf-8")
    digest = hashlib.sha256(payload).hexdigest()
    label = f"{release_prefix}-{digest[:12]}"
    now = datetime.now(UTC)
    spec = source_spec(
        source,
        release_label=label,
        filename=f"{source.dataset_slug}-{label}.jsonl",
        content=payload,
        retrieved_at=now,
        notes=(
            "Deterministic curated review release. The payload is the canonical JSON of "
            "the active review records."
        ),
    )
    _agency, dataset, gate = ensure_source(session, spec)
    if not dataset_is_publishable(
        redistribution_status=dataset.redistribution_status,
        gate_status=gate.status,
        is_synthetic=dataset.is_synthetic,
        publication_status=dataset.publication_status,
    ):
        raise CuratedError(
            RIGHTS_BLOCKED,
            f"The curated dataset {dataset_key!r} is not publishable; refusing to apply.",
            details={"dataset_id": str(dataset.id), "gate_status": gate.status},
        )
    release = session.scalars(
        select(Release).where(Release.dataset_id == dataset.id, Release.sha256 == digest)
    ).first()
    if release is None:
        release = Release(
            dataset_id=dataset.id,
            source_release_label=label,
            retrieved_at=now,
            processed_at=now,
            sha256=digest,
            file_format="jsonl",
            file_size_bytes=len(payload),
            row_count_reported=len(records),
            row_count_parsed=len(records),
            ingestion_status="published",
            terms_review_status=normalize_rights(source.rights),
            publication_status="published",
            parser_version=parser_version,
            schema_version="1",
            notes=(
                "Curated review release; see data/curated/README.md. The release checksum "
                "is the SHA-256 of the canonical active-record payload."
            ),
        )
        session.add(release)
        session.flush()
    return release, dataset, label


def ensure_curated_source_records(
    session: Session,
    release: Release,
    records: list[tuple[str, int, dict[str, Any]]],
) -> dict[str, SourceRecord]:
    existing = {
        record.source_record_key: record
        for record in session.scalars(
            select(SourceRecord).where(SourceRecord.release_id == release.id)
        ).all()
    }
    output: dict[str, SourceRecord] = {}
    for record_key, line, payload in records:
        source_record = existing.get(record_key)
        if source_record is None:
            source_record = SourceRecord(
                release_id=release.id,
                source_record_key=record_key,
                row_number_or_page=str(line),
                raw_payload=payload,
                raw_record_hash=hashlib.sha256(
                    _canonical_record(payload).encode("utf-8")
                ).hexdigest(),
                validation_status="valid",
            )
            session.add(source_record)
            session.flush()
        output[record_key] = source_record
    return output


def _ensure_release(
    session: Session, records: list[CorrectionRecord]
) -> tuple[Release, Dataset, str]:
    return ensure_curated_release(
        session,
        dataset_key=CURATED_DATASET_KEY,
        records=[(record.correction_id, record.line, record.data) for record in records],
        parser_version=CURATED_PARSER_VERSION,
    )


def _ensure_source_records(
    session: Session, release: Release, records: list[CorrectionRecord]
) -> dict[str, SourceRecord]:
    return ensure_curated_source_records(
        session,
        release,
        [(record.correction_id, record.line, record.data) for record in records],
    )


def _write_assertion(
    session: Session,
    *,
    facility: Facility,
    source_record: SourceRecord,
    attribute: str,
    raw_value: str,
    normalized_value: str | None,
) -> AttributeAssertion:
    existing = session.scalars(
        select(AttributeAssertion).where(
            AttributeAssertion.facility_id == facility.id,
            AttributeAssertion.attribute_name == attribute,
            AttributeAssertion.source_record_id == source_record.id,
        )
    ).first()
    if existing is not None:
        return existing
    assertion = AttributeAssertion(
        facility_id=facility.id,
        attribute_name=attribute,
        source_record_id=source_record.id,
        source_field=f"curated:{attribute}",
        raw_value=raw_value,
        normalized_value=normalized_value,
        transformation_version=CURATED_TRANSFORMATION_VERSION,
        review_status=REVIEW_STATUS_CONFIRMED,
    )
    session.add(assertion)
    session.flush()
    return assertion


def _write_event(
    session: Session,
    *,
    facility: Facility,
    record: CorrectionRecord,
    source_record: SourceRecord,
    attribute: str,
    old_value: dict[str, Any],
    new_value: dict[str, Any],
) -> FacilityChangeEvent:
    evidence_urls = [
        str(item["url"]) for item in record.data.get("evidence", []) if item.get("url")
    ]
    event = FacilityChangeEvent(
        facility_id=facility.id,
        change_type=CURATED_CHANGE_TYPE,
        attribute_name=attribute,
        old_value=old_value,
        new_value={
            **new_value,
            "correction_id": record.correction_id,
            "evidence_urls": evidence_urls,
        },
        source_record_id=source_record.id,
        changed_by=f"curated:{record.correction_id}",
    )
    session.add(event)
    session.flush()
    return event


def _apply_attribute(
    session: Session, plan: PlannedCorrection, source_record: SourceRecord
) -> None:
    record = plan.record
    facility = plan.facility
    attribute = record.attribute
    _write_assertion(
        session,
        facility=facility,
        source_record=source_record,
        attribute=attribute,
        raw_value=str(record.data["proposed_value"]),
        normalized_value=plan.proposed_canonical,
    )
    setattr(facility, attribute, plan.proposed_canonical)
    facility.updated_at = datetime.now(UTC)
    _write_event(
        session,
        facility=facility,
        record=record,
        source_record=source_record,
        attribute=attribute,
        old_value={"value": plan.observed_canonical},
        new_value={"value": plan.proposed_canonical},
    )


def _apply_name(session: Session, plan: PlannedCorrection, source_record: SourceRecord) -> None:
    record = plan.record
    facility = plan.facility
    _write_assertion(
        session,
        facility=facility,
        source_record=source_record,
        attribute=NAME_ATTRIBUTE,
        raw_value=str(record.data["proposed_value"]),
        normalized_value=plan.proposed_canonical,
    )
    old_slug = facility.slug
    if old_slug:
        alias = session.scalars(
            select(FacilitySlugAlias).where(FacilitySlugAlias.slug == old_slug)
        ).first()
        if alias is None:
            session.add(FacilitySlugAlias(slug=old_slug, facility_id=facility.id))
            session.flush()
        elif alias.facility_id != facility.id:
            raise CuratedError(
                SLUG_ALIAS_CONFLICT,
                f"Old slug {old_slug!r} already belongs to another facility.",
                path=record.path,
                line=record.line,
                correction_id=record.correction_id,
            )
    facility.display_name = plan.proposed_canonical
    facility.updated_at = datetime.now(UTC)
    _write_event(
        session,
        facility=facility,
        record=record,
        source_record=source_record,
        attribute=NAME_ATTRIBUTE,
        old_value={"value": plan.observed_canonical, "slug": old_slug},
        new_value={"value": plan.proposed_canonical, "slug": facility.slug},
    )


def _apply_location(session: Session, plan: PlannedCorrection, source_record: SourceRecord) -> None:
    record = plan.record
    facility = plan.facility
    # Re-query at apply time: an earlier correction for the same facility in
    # this batch already retired the plan-time current row and inserted its
    # own; composing onto that row keeps one current location per facility.
    old_location = _current_location(session, facility.id) or plan.current_location
    proposed = dict(plan.proposed_location or {})
    today = datetime.now(UTC).date()

    values: dict[str, Any] = {
        "latitude": old_location.latitude if old_location else None,
        "longitude": old_location.longitude if old_location else None,
        "precision": old_location.precision if old_location else "unknown",
        "method": old_location.method if old_location else None,
        "address_text": old_location.address_text if old_location else None,
        "postal_code": old_location.postal_code if old_location else None,
        "psgc_code": old_location.psgc_code if old_location else None,
    }
    values.update(proposed)
    latitude = values.get("latitude")
    longitude = values.get("longitude")
    if latitude is None or longitude is None:
        latitude = None
        longitude = None
        values["precision"] = "unknown"
        if not values.get("method"):
            values["method"] = "curated_psgc"
    else:
        values["precision"] = values.get("precision") or "unknown"
        values["method"] = values.get("method") or "curated_location"

    if old_location is not None:
        old_location.is_current = False
        old_location.valid_to = today
        session.flush()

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
        precision=values["precision"],
        method=values.get("method"),
        address_text=values.get("address_text"),
        postal_code=values.get("postal_code"),
        psgc_code=values.get("psgc_code"),
        valid_from=today,
        review_status=REVIEW_STATUS_CONFIRMED,
        is_current=True,
    )
    session.add(new_location)
    session.flush()

    _write_assertion(
        session,
        facility=facility,
        source_record=source_record,
        attribute=LOCATION_ATTRIBUTE,
        raw_value=_canonical_record(proposed),
        normalized_value=(
            f"{latitude},{longitude}" if latitude is not None else values.get("psgc_code")
        ),
    )
    _write_event(
        session,
        facility=facility,
        record=record,
        source_record=source_record,
        attribute=LOCATION_ATTRIBUTE,
        old_value={
            "location_id": str(old_location.id) if old_location else None,
            "latitude": str(old_location.latitude) if old_location else None,
            "longitude": str(old_location.longitude) if old_location else None,
            "psgc_code": old_location.psgc_code if old_location else None,
        },
        new_value={
            "location_id": str(new_location.id),
            "latitude": str(latitude) if latitude is not None else None,
            "longitude": str(longitude) if longitude is not None else None,
            "psgc_code": values.get("psgc_code"),
            "precision": values["precision"],
            "method": values.get("method"),
        },
    )


def _ensure_curated_link(
    session: Session, plan: PlannedCorrection, source_record: SourceRecord
) -> None:
    """Link the facility to its curated source record (provenance invariant P8).

    The correction writes an assertion against the curated record; without
    this link the assertion's facility has no source link to that record.
    ``source_entity_id`` stays null so the stable facility key (and hence the
    logical content hash) is unchanged by the curated claim.
    """

    existing = session.scalars(
        select(FacilitySourceLink).where(
            FacilitySourceLink.facility_id == plan.facility.id,
            FacilitySourceLink.source_record_id == source_record.id,
        )
    ).first()
    if existing is not None:
        return
    evidence_urls = [
        str(item["url"])
        for item in plan.record.data.get("evidence", [])
        if isinstance(item, dict) and item.get("url")
    ]
    session.add(
        FacilitySourceLink(
            facility_id=plan.facility.id,
            source_record_id=source_record.id,
            source_entity_id=None,
            match_method="curated_correction",
            match_confidence=Decimal("1.000"),
            match_status="accepted",
            evidence={
                "correction_id": plan.record.correction_id,
                "evidence_urls": evidence_urls,
            },
            reviewed_by=str(plan.record.data["reviewer"]),
        )
    )
    session.flush()


def _apply_plan(session: Session, plan: PlannedCorrection, source_record: SourceRecord) -> None:
    _ensure_curated_link(session, plan, source_record)
    if plan.record.attribute in CORRECTABLE_ATTRIBUTES:
        _apply_attribute(session, plan, source_record)
    elif plan.record.attribute == NAME_ATTRIBUTE:
        _apply_name(session, plan, source_record)
    elif plan.record.attribute == LOCATION_ATTRIBUTE:
        _apply_location(session, plan, source_record)
    else:  # pragma: no cover - plan_corrections rejects unknown attributes
        raise CuratedError(
            VOCABULARY_INVALID,
            f"Unsupported attribute {plan.record.attribute!r}.",
        )


def _summary(
    path: Path,
    records: list[CorrectionRecord],
    plans: list[PlannedCorrection],
) -> dict[str, Any]:
    by_attribute: dict[str, int] = {}
    for plan in plans:
        by_attribute[plan.record.attribute] = by_attribute.get(plan.record.attribute, 0) + 1
    return {
        "ok": True,
        "path": str(path),
        "files": sorted({str(record.path) for record in records}),
        "records": len(records),
        "active": len(plans),
        "superseded": len(records) - len(plans),
        "would_apply": sum(1 for plan in plans if not plan.noop),
        "noops": sum(1 for plan in plans if plan.noop),
        "by_attribute": dict(sorted(by_attribute.items())),
        "corrections": [
            {
                "correction_id": plan.record.correction_id,
                "attribute": plan.record.attribute,
                "facility_id": str(plan.facility.id),
                "status": "noop" if plan.noop else "apply",
            }
            for plan in plans
        ],
    }


def validate_curated(
    session: Session,
    path: Path = DEFAULT_CURATED_ROOT,
    *,
    only: Iterable[str] = ("corrections",),
    schema_path: Path | None = None,
) -> dict[str, Any]:
    """Validate curated files, exact refs, vocabulary, and observed values."""

    selected = {item.casefold() for item in only}
    unknown = selected - {"corrections", "identity"}
    if unknown or not selected:
        raise CuratedError(
            SCHEMA_INVALID,
            "Unknown curated input kind.",
            details={"only": sorted(selected), "supported": ["corrections", "identity"]},
        )
    results: dict[str, dict[str, Any]] = {}
    if "corrections" in selected:
        records = load_corrections(path, schema_path=schema_path)
        plans = plan_corrections(session, records)
        results["corrections"] = _summary(path, records, plans)
    if "identity" in selected:
        from philfacilities_ingest.domain.curated_identity import validate_identity

        results["identity"] = validate_identity(session, path)
    session.rollback()
    if len(results) == 1:
        return next(iter(results.values()))
    return {
        "ok": all(result.get("ok") for result in results.values()),
        "path": str(path),
        "inputs": results,
    }


def apply_curated(
    session: Session,
    path: Path = DEFAULT_CURATED_ROOT,
    *,
    only: Iterable[str] = ("corrections",),
    apply: bool = False,
    schema_path: Path | None = None,
) -> dict[str, Any]:
    """Validate and optionally apply curated inputs.

    Validation is completed for the whole active set before any write, so a
    conflict or observed-value mismatch cannot leave a partial batch. When both
    kinds are selected, corrections run first and identity decisions second.
    The caller owns the transaction for corrections; identity decisions commit
    per decision so a later failure names the exact decision.
    """

    selected = {item.casefold() for item in only}
    unknown = selected - {"corrections", "identity"}
    if unknown or not selected:
        raise CuratedError(
            SCHEMA_INVALID,
            "Unknown curated input kind.",
            details={"only": sorted(selected), "supported": ["corrections", "identity"]},
        )
    if selected != {"corrections"}:
        results: dict[str, dict[str, Any]] = {}
        if "corrections" in selected:
            results["corrections"] = apply_curated(
                session,
                path,
                only=["corrections"],
                apply=apply,
                schema_path=schema_path,
            )
        if "identity" in selected:
            from philfacilities_ingest.domain.curated_identity import apply_identity

            results["identity"] = apply_identity(session, path, apply=apply)
        if len(results) == 1:
            return next(iter(results.values()))
        return {
            "ok": all(result.get("ok") for result in results.values()),
            "path": str(path),
            "inputs": results,
        }

    records = load_corrections(path, schema_path=schema_path)
    plans = plan_corrections(session, records)
    result = _summary(path, records, plans)
    result["dry_run"] = not apply
    if not apply:
        session.rollback()
        return result

    active = [plan.record for plan in plans]
    release, dataset, label = _ensure_release(session, active)
    source_records = _ensure_source_records(session, release, active)
    applied = 0
    noops = 0
    touched: set[uuid.UUID] = set()
    for plan in sorted(
        plans,
        key=lambda item: (
            _ATTRIBUTE_ORDER.get(item.record.attribute, 99),
            item.record.reviewed_at,
            item.record.correction_id,
        ),
    ):
        if plan.noop:
            # Already-applied corrections still backfill the provenance link
            # on replay, so a build predating the link fix self-heals.
            _ensure_curated_link(session, plan, source_records[plan.record.correction_id])
            noops += 1
            continue
        _apply_plan(session, plan, source_records[plan.record.correction_id])
        touched.add(plan.facility.id)
        applied += 1
        session.flush()

    if touched:
        build_attribute_fusions(
            session,
            facility_ids=sorted(touched),
            multi_source_only=False,
        )
    session.flush()
    result.update(
        applied=applied,
        noops=noops,
        release={
            "id": str(release.id),
            "label": label,
            "sha256": release.sha256,
            "dataset_id": str(dataset.id),
            "records": len(active),
        },
    )
    return result
