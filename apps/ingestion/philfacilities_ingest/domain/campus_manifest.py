"""Campus manifest constants, errors, schema, and validation.

Extracted from ``campus``: the error codes and dataset constants, ``CampusError``,
``CampusManifest``, and the schema/loading/validation of reviewed manifests.
``campus`` re-exports every name here (redundant-alias style) so existing imports
from that module keep working unchanged, with object identity preserved.
"""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import jsonschema  # type: ignore[import-untyped]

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
