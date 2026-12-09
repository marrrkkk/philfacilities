"""Deterministic build manifest and logical content hash.

The manifest is evidence, not a new source of truth. It records the inputs that
produced the canonical snapshot, a stable logical hash of the published content,
and enough counts to compare two builds. It deliberately ignores UUIDs,
timestamps, and other values that change on a clean rebuild.
"""

from __future__ import annotations

import hashlib
import itertools
import json
import subprocess
from collections.abc import Iterable, Iterator
from datetime import UTC, date, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any
from uuid import UUID

from philfacilities_core.db.models import (
    Agency,
    Dataset,
    Facility,
    FacilityAttributeFusion,
    FacilityLocation,
    FacilityRelationship,
    FacilitySourceLink,
    Release,
    SourceRecord,
)
from sqlalchemy import func, select, text
from sqlalchemy.exc import SQLAlchemyError
from sqlalchemy.orm import Session, aliased

MANIFEST_SCHEMA_VERSION = 1
ALGORITHM_VERSIONS = {
    "canonical": "ingest-v1",
    "fusion": "fusion-v2",
    "campus": "curated-campus-v1",
}

PUBLISHED = "public"
MERGED = "merged"

# Fail closed on these conditions. The codes match the failure table in
# ``.plan/data-integrity/02-target-architecture.md`` where one exists.
BUILD_UNLINKED_FACILITY = "BUILD_UNLINKED_FACILITY"
BUILD_DUPLICATE_FACILITY_KEY = "BUILD_DUPLICATE_FACILITY_KEY"
DETERMINISM_HASH_MISMATCH = "DETERMINISM_HASH_MISMATCH"
INPUT_CHECKSUM_MISMATCH = "INPUT_CHECKSUM_MISMATCH"
MANIFEST_MISSING = "MANIFEST_MISSING"
MANIFEST_SCHEMA_INVALID = "MANIFEST_SCHEMA_INVALID"
RELATIONSHIP_ENDPOINT_NOT_PUBLIC = "RELATIONSHIP_ENDPOINT_NOT_PUBLIC"

REPO_ROOT = Path(__file__).resolve().parents[4]
DEFAULT_CURATED_ROOT = REPO_ROOT / "data" / "curated"
CURATED_SUFFIXES = {".json", ".jsonl", ".yaml", ".yml"}


class BuildManifestError(RuntimeError):
    """A build input or invariant failed closed."""

    def __init__(self, code: str, message: str, details: dict[str, Any] | None = None) -> None:
        super().__init__(message)
        self.code = code
        self.details = details or {}


def _json_default(value: Any) -> Any:
    if isinstance(value, (datetime, date)):
        return value.isoformat()
    if isinstance(value, Decimal):
        return format(value, "f")
    if isinstance(value, UUID):
        return str(value)
    raise TypeError(f"cannot serialise {type(value)!r}")


def canonical_json_line(row: dict[str, Any]) -> str:
    """Return one canonical JSON line with sorted keys and no whitespace."""

    return json.dumps(
        row,
        sort_keys=True,
        separators=(",", ":"),
        ensure_ascii=False,
        default=_json_default,
    )


def clear_hash() -> Any:
    return hashlib.sha256()


def _six(value: Decimal | float | None) -> str | None:
    if value is None:
        return None
    return f"{Decimal(str(value)):.6f}"


def _date(value: date | None) -> str | None:
    return value.isoformat() if value is not None else None


def _git_state(root: Path = REPO_ROOT) -> dict[str, Any]:
    """Return the current commit and dirty flag without changing the tree."""

    try:
        commit = subprocess.run(
            ["git", "-C", str(root), "rev-parse", "HEAD"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
        status = subprocess.run(
            ["git", "-C", str(root), "status", "--porcelain=v1"],
            check=False,
            capture_output=True,
            text=True,
            timeout=10,
        )
    except (OSError, subprocess.SubprocessError):
        return {"commit": None, "dirty": None}
    return {
        "commit": commit.stdout.strip() or None,
        "dirty": bool(status.stdout.strip()) if status.returncode == 0 else None,
    }


def _migration_head(session: Session) -> str | None:
    try:
        values = session.scalars(text("select version_num from alembic_version")).all()
    except SQLAlchemyError:
        return None
    if not values:
        return None
    return ",".join(sorted(str(value) for value in values))


def facility_key_map(session: Session) -> dict[UUID, str]:
    """Map each facility to a stable key built from distinct source refs.

    A facility can have many link rows for the same ref across releases. Use the
    set of distinct ``(agency_code, source_entity_id)`` refs so a replay that
    adds another release does not change the key.
    """

    rows = session.execute(
        select(
            FacilitySourceLink.facility_id,
            Agency.short_code,
            FacilitySourceLink.source_entity_id,
        )
        .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .join(Release, SourceRecord.release_id == Release.id)
        .join(Dataset, Release.dataset_id == Dataset.id)
        .join(Agency, Dataset.agency_id == Agency.id)
        .where(FacilitySourceLink.source_entity_id.is_not(None))
        .distinct()
    ).all()

    refs: dict[UUID, set[str]] = {}
    for facility_id, agency_code, source_entity_id in rows:
        if source_entity_id is None:
            continue
        refs.setdefault(facility_id, set()).add(f"{agency_code}:{source_entity_id}")
    return {facility_id: "|".join(sorted(values)) for facility_id, values in refs.items()}


def _facility_key(facility_id: UUID, slug: str | None, keys: dict[UUID, str]) -> str:
    return keys.get(facility_id) or f"unlinked:{slug or facility_id}"


def _unlinked_facilities(session: Session) -> list[dict[str, Any]]:
    linked = select(FacilitySourceLink.id).where(FacilitySourceLink.facility_id == Facility.id)
    rows = session.execute(
        select(Facility.id, Facility.slug, Facility.display_name)
        .where(
            Facility.publication_status == PUBLISHED,
            Facility.record_status != MERGED,
            ~linked.exists(),
        )
        .order_by(Facility.slug, Facility.id)
    ).all()
    return [
        {"facility_id": str(facility_id), "slug": slug, "display_name": name}
        for facility_id, slug, name in rows
    ]


def _facility_rows(
    session: Session, keys: dict[UUID, str]
) -> tuple[list[dict[str, Any]], dict[UUID, str]]:
    rows = session.execute(
        select(
            Facility.id,
            Facility.slug,
            Facility.display_name,
            Facility.facility_type,
            Facility.facility_subtype,
            Facility.facility_kind,
            Facility.inclusion_class,
            Facility.ownership,
            Facility.ownership_type,
            Facility.operator_type,
            Facility.record_status,
            Facility.publication_status,
            Facility.is_synthetic,
        ).where(
            Facility.publication_status == PUBLISHED,
            Facility.record_status != MERGED,
        )
    ).all()

    key_by_id: dict[UUID, str] = {}
    output: list[dict[str, Any]] = []
    for row in rows:
        (
            facility_id,
            slug,
            display_name,
            facility_type,
            facility_subtype,
            facility_kind,
            inclusion_class,
            ownership,
            ownership_type,
            operator_type,
            record_status,
            publication_status,
            is_synthetic,
        ) = row
        key = _facility_key(facility_id, slug, keys)
        key_by_id[facility_id] = key
        output.append(
            {
                "row_type": "facility",
                "facility_key": key,
                "display_name": display_name,
                "facility_type": facility_type,
                "facility_subtype": facility_subtype,
                "facility_kind": facility_kind,
                "inclusion_class": inclusion_class,
                "ownership": ownership,
                "ownership_type": ownership_type,
                "operator_type": operator_type,
                "record_status": record_status,
                "publication_status": publication_status,
                "is_synthetic": bool(is_synthetic),
            }
        )

    output.sort(key=lambda row: row["facility_key"])
    for previous, current in itertools.pairwise(output):
        if previous["facility_key"] == current["facility_key"]:
            raise BuildManifestError(
                BUILD_DUPLICATE_FACILITY_KEY,
                "Two published facilities share one stable source key.",
                {"facility_key": current["facility_key"]},
            )
    return output, key_by_id


def _location_rows(session: Session, key_by_id: dict[UUID, str]) -> list[dict[str, Any]]:
    if not key_by_id:
        return []
    rows = session.execute(
        select(
            FacilityLocation.facility_id,
            FacilityLocation.latitude,
            FacilityLocation.longitude,
            FacilityLocation.precision,
            FacilityLocation.method,
            FacilityLocation.psgc_code,
            FacilityLocation.address_text,
            FacilityLocation.review_status,
        ).where(FacilityLocation.is_current.is_(True))
    ).all()
    output = [
        {
            "row_type": "location",
            "facility_key": key_by_id[facility_id],
            "latitude": _six(latitude),
            "longitude": _six(longitude),
            "precision": precision,
            "method": method,
            "psgc_code": psgc_code,
            "address_text": address_text,
            "review_status": review_status,
        }
        for (
            facility_id,
            latitude,
            longitude,
            precision,
            method,
            psgc_code,
            address_text,
            review_status,
        ) in rows
        if facility_id in key_by_id
    ]
    output.sort(key=lambda row: row["facility_key"])
    return output


def _relationship_rows(session: Session, key_by_id: dict[UUID, str]) -> list[dict[str, Any]]:
    rows = session.execute(
        select(
            FacilityRelationship.relationship_type,
            FacilityRelationship.subject_facility_id,
            FacilityRelationship.object_facility_id,
            FacilityRelationship.valid_from,
            FacilityRelationship.valid_to,
        )
    ).all()
    output = [
        {
            "row_type": "relationship",
            "relationship_type": relationship_type,
            "subject_facility_key": key_by_id[subject_id],
            "object_facility_key": key_by_id[object_id],
            "valid_from": _date(valid_from),
            "valid_to": _date(valid_to),
        }
        for relationship_type, subject_id, object_id, valid_from, valid_to in rows
        if subject_id in key_by_id and object_id in key_by_id
    ]
    output.sort(
        key=lambda row: (
            row["relationship_type"],
            row["subject_facility_key"],
            row["object_facility_key"],
            row["valid_from"] or "",
            row["valid_to"] or "",
        )
    )
    return output


def _fusion_rows(session: Session, key_by_id: dict[UUID, str]) -> list[dict[str, Any]]:
    if not key_by_id:
        return []
    rows = session.execute(
        select(
            FacilityAttributeFusion.facility_id,
            FacilityAttributeFusion.attribute_name,
            FacilityAttributeFusion.selected_value,
            FacilityAttributeFusion.selected_normalized_value,
            FacilityAttributeFusion.confidence,
            FacilityAttributeFusion.status,
        )
    ).all()
    output = [
        {
            "row_type": "fusion",
            "facility_key": key_by_id[facility_id],
            "attribute_name": attribute_name,
            "selected_value": selected_value,
            "selected_normalized_value": selected_normalized_value,
            "confidence": _six(confidence),
            "status": status,
        }
        for (
            facility_id,
            attribute_name,
            selected_value,
            selected_normalized_value,
            confidence,
            status,
        ) in rows
        if facility_id in key_by_id
    ]
    output.sort(key=lambda row: (row["facility_key"], row["attribute_name"]))
    return output


def iter_logical_rows(
    session: Session,
    *,
    keys: dict[UUID, str] | None = None,
) -> Iterator[dict[str, Any]]:
    """Yield every canonical row in deterministic order.

    The order is facility, current location, relationship, fusion; within each
    type rows are sorted by stable key. The row type is part of the row so a
    facility cannot collide with a location or relationship stream.
    """

    keys = facility_key_map(session) if keys is None else keys
    facilities, key_by_id = _facility_rows(session, keys)
    yield from facilities
    yield from _location_rows(session, key_by_id)
    yield from _relationship_rows(session, key_by_id)
    yield from _fusion_rows(session, key_by_id)


def logical_content_hash(session: Session) -> str:
    digest = clear_hash()
    for row in iter_logical_rows(session):
        digest.update(canonical_json_line(row).encode("utf-8"))
        digest.update(b"\n")
    return f"sha256:{digest.hexdigest()}"


def _release_inputs(session: Session) -> list[dict[str, Any]]:
    rows = session.execute(
        select(
            Agency.short_code,
            Dataset.slug,
            Release.source_release_label,
            Release.sha256,
            func.count(SourceRecord.id),
        )
        .join(Dataset, Release.dataset_id == Dataset.id)
        .join(Agency, Dataset.agency_id == Agency.id)
        .outerjoin(SourceRecord, SourceRecord.release_id == Release.id)
        .where(Release.publication_status == "published")
        .group_by(
            Agency.short_code,
            Dataset.slug,
            Release.source_release_label,
            Release.sha256,
        )
        .order_by(
            Agency.short_code,
            Dataset.slug,
            Release.source_release_label,
            Release.sha256,
        )
    ).all()
    return [
        {
            "agency": agency,
            "dataset": dataset,
            "release": release,
            "sha256": sha256,
            "records": int(records or 0),
        }
        for agency, dataset, release, sha256, records in rows
    ]


def _curated_record_count(path: Path) -> int:
    if path.suffix == ".jsonl":
        with path.open("r", encoding="utf-8") as handle:
            return sum(1 for line in handle if line.strip())
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError):
        return 1
    return len(payload) if isinstance(payload, list) else 1


def _curated_inputs(root: Path = DEFAULT_CURATED_ROOT) -> list[dict[str, Any]]:
    if not root.exists():
        return []
    schema_root = root / "schema"
    output: list[dict[str, Any]] = []
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.suffix.lower() not in CURATED_SUFFIXES:
            continue
        if path == schema_root or schema_root in path.parents:
            # The committed JSON Schema documents the input format; it is not an
            # input record and must not change the build hash.
            continue
        try:
            relative = path.relative_to(REPO_ROOT)
        except ValueError:
            relative = path
        output.append(
            {
                "path": relative.as_posix(),
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "records": _curated_record_count(path),
            }
        )
    return output


def _counts(
    facilities: list[dict[str, Any]],
    locations: list[dict[str, Any]],
    relationships: list[dict[str, Any]],
    fusions: list[dict[str, Any]],
    unlinked: list[dict[str, Any]],
    curated: list[dict[str, Any]],
) -> dict[str, int]:
    parent_edges = [row for row in relationships if row["relationship_type"] == "PARENT_OF"]
    return {
        "facilities": len(facilities),
        "published_facilities": len(facilities),
        "unlinked_facilities": len(unlinked),
        "locations": len(locations),
        "relationships": len(relationships),
        "parent_of_edges": len(parent_edges),
        "parents": len({row["subject_facility_key"] for row in parent_edges}),
        "children": len({row["object_facility_key"] for row in parent_edges}),
        "fusions": len(fusions),
        "curated_inputs": len(curated),
    }


def collect_manifest(
    session: Session,
    *,
    generated_at: datetime | None = None,
    curated_root: Path = DEFAULT_CURATED_ROOT,
    code_state: dict[str, Any] | None = None,
) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """Return the manifest document and a list of build errors."""

    keys = facility_key_map(session)
    facilities, key_by_id = _facility_rows(session, keys)
    locations = _location_rows(session, key_by_id)
    relationships = _relationship_rows(session, key_by_id)
    fusions = _fusion_rows(session, key_by_id)
    unlinked = _unlinked_facilities(session)
    curated = _curated_inputs(curated_root)
    counts = _counts(facilities, locations, relationships, fusions, unlinked, curated)

    digest = clear_hash()
    for row in [*facilities, *locations, *relationships, *fusions]:
        digest.update(canonical_json_line(row).encode("utf-8"))
        digest.update(b"\n")
    logical_hash = f"sha256:{digest.hexdigest()}"

    document = {
        "manifest_schema_version": MANIFEST_SCHEMA_VERSION,
        "generated_at": (generated_at or datetime.now(UTC)).isoformat(),
        "code": code_state if code_state is not None else _git_state(),
        "migrations": {"head": _migration_head(session)},
        "algorithm_versions": dict(ALGORITHM_VERSIONS),
        "inputs": {
            "releases": _release_inputs(session),
            "curated": curated,
        },
        "counts": counts,
        "logical_hash": logical_hash,
    }

    errors: list[dict[str, Any]] = []
    if unlinked:
        errors.append(
            {
                "code": BUILD_UNLINKED_FACILITY,
                "message": "Published facilities without a source link are not allowed.",
                "details": {"facilities": unlinked[:100], "count": len(unlinked)},
            }
        )
    return document, errors


def build_manifest(
    session: Session,
    output_path: Path | str | None = None,
    *,
    replay_manifest: Path | str | None = None,
    generated_at: datetime | None = None,
    curated_root: Path = DEFAULT_CURATED_ROOT,
    code_state: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """Build the manifest, write it when a path is given, and fail closed."""

    document, errors = collect_manifest(
        session,
        generated_at=generated_at,
        curated_root=curated_root,
        code_state=code_state,
    )
    if replay_manifest is not None:
        replay_path = Path(replay_manifest)
        document["replay_manifest"] = {
            "path": str(replay_path),
            "sha256": hashlib.sha256(replay_path.read_bytes()).hexdigest()
            if replay_path.exists()
            else None,
        }
    if errors:
        error = errors[0]
        raise BuildManifestError(error["code"], error["message"], error["details"])

    if output_path is not None:
        target = Path(output_path)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(document, indent=2, sort_keys=True, default=_json_default) + "\n",
            encoding="utf-8",
        )
    return document


def _relationship_endpoint_errors(session: Session) -> list[dict[str, Any]]:
    subject = aliased(Facility)
    obj = aliased(Facility)
    rows = session.execute(
        select(
            FacilityRelationship.id,
            FacilityRelationship.relationship_type,
            subject.slug,
            subject.publication_status,
            subject.record_status,
            obj.slug,
            obj.publication_status,
            obj.record_status,
        )
        .join(subject, FacilityRelationship.subject_facility_id == subject.id)
        .join(obj, FacilityRelationship.object_facility_id == obj.id)
        .where(
            (subject.publication_status != PUBLISHED)
            | (obj.publication_status != PUBLISHED)
            | (subject.record_status == MERGED)
            | (obj.record_status == MERGED)
        )
    ).all()
    errors = []
    for row in rows:
        errors.append(
            {
                "code": RELATIONSHIP_ENDPOINT_NOT_PUBLIC,
                "message": "A relationship endpoint is not published or is a tombstone.",
                "details": {
                    "relationship_id": str(row[0]),
                    "relationship_type": row[1],
                    "subject_slug": row[2],
                    "subject_publication_status": row[3],
                    "subject_record_status": row[4],
                    "object_slug": row[5],
                    "object_publication_status": row[6],
                    "object_record_status": row[7],
                },
            }
        )
    return errors


def _compare_inputs(
    expected: dict[str, Any], actual: dict[str, Any], key: str
) -> list[dict[str, Any]]:
    expected_rows = expected.get(key) or []
    actual_rows = actual.get(key) or []
    if expected_rows == actual_rows:
        return []
    return [
        {
            "code": INPUT_CHECKSUM_MISMATCH,
            "message": f"Manifest input '{key}' no longer matches the database.",
            "details": {"expected": expected_rows, "actual": actual_rows},
        }
    ]


def verify_manifest(
    session: Session,
    manifest_path: Path | str,
    *,
    curated_root: Path = DEFAULT_CURATED_ROOT,
) -> dict[str, Any]:
    """Recompute the manifest and verify every input and invariant.

    Returns a structured result. The CLI exits nonzero when ``ok`` is false.
    """

    path = Path(manifest_path)
    if not path.exists():
        return {
            "ok": False,
            "errors": [
                {
                    "code": MANIFEST_MISSING,
                    "message": f"Manifest not found: {path}",
                    "details": {},
                }
            ],
            "manifest": str(path),
        }

    try:
        expected = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeDecodeError, json.JSONDecodeError) as exc:
        return {
            "ok": False,
            "errors": [
                {
                    "code": MANIFEST_SCHEMA_INVALID,
                    "message": f"Cannot read manifest: {exc}",
                    "details": {},
                }
            ],
            "manifest": str(path),
        }

    if expected.get("manifest_schema_version") != MANIFEST_SCHEMA_VERSION:
        return {
            "ok": False,
            "errors": [
                {
                    "code": MANIFEST_SCHEMA_INVALID,
                    "message": "Unsupported manifest schema version.",
                    "details": {
                        "expected": MANIFEST_SCHEMA_VERSION,
                        "actual": expected.get("manifest_schema_version"),
                    },
                }
            ],
            "manifest": str(path),
        }

    actual, errors = collect_manifest(session, curated_root=curated_root)
    errors.extend(_compare_inputs(expected.get("inputs", {}), actual["inputs"], "releases"))
    errors.extend(_compare_inputs(expected.get("inputs", {}), actual["inputs"], "curated"))
    if expected.get("logical_hash") != actual["logical_hash"]:
        errors.append(
            {
                "code": DETERMINISM_HASH_MISMATCH,
                "message": "The logical content hash does not match the manifest.",
                "details": {
                    "expected": expected.get("logical_hash"),
                    "actual": actual["logical_hash"],
                },
            }
        )
    if expected.get("migrations", {}).get("head") != actual["migrations"]["head"]:
        errors.append(
            {
                "code": INPUT_CHECKSUM_MISMATCH,
                "message": "The schema head does not match the manifest.",
                "details": {
                    "expected": expected.get("migrations", {}).get("head"),
                    "actual": actual["migrations"]["head"],
                },
            }
        )
    errors.extend(_relationship_endpoint_errors(session))

    return {
        "ok": not errors,
        "manifest": str(path),
        "logical_hash": actual["logical_hash"],
        "expected_logical_hash": expected.get("logical_hash"),
        "counts": actual["counts"],
        "errors": errors,
    }


def iter_manifest_errors(errors: Iterable[dict[str, Any]]) -> Iterator[str]:
    for error in errors:
        yield f"{error['code']}: {error['message']}"
