"""Reviewed identity decisions that merge exact source references.

An identity decision is not a name match. It names a survivor and one or more
duplicates by exact ``(agency_code, source_entity_id)``, records the evidence and
reviewer, and is applied through the audited merge path. The reviewed file is a
curated release input, so a rebuild replays the same decision.
"""

from __future__ import annotations

import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from decimal import Decimal
from pathlib import Path
from typing import Any

import jsonschema
from philfacilities_core.db.models import Facility, MatchCandidate, SourceRecord
from sqlalchemy import select
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.curated import (
    CONFLICT,
    DUPLICATE_ID,
    REF_NOT_FOUND,
    SCHEMA_INVALID,
    CuratedError,
    _schema,
    _schema_error_code,
    ensure_curated_release,
    ensure_curated_source_records,
    resolve_target,
)
from philfacilities_ingest.domain.matching import (
    ACCEPTED,
    MatchingError,
    candidate_key,
    merge_match_candidate,
)

DEFAULT_IDENTITY_SCHEMA_PATH = (
    Path(__file__).resolve().parents[4] / "data" / "curated" / "schema" / "identity.schema.json"
)

CURATED_IDENTITY_DATASET_KEY = "curated-identity"
CURATED_IDENTITY_PARSER_VERSION = "curated-identity-v1"
CURATED_IDENTITY_METHOD = "curated_identity"
CURATED_IDENTITY_ALGORITHM_VERSION = "1"

IDENTITY_MERGE_FAILED = "CURATED_IDENTITY_MERGE_FAILED"


@dataclass(frozen=True)
class IdentityDecision:
    data: dict[str, Any]
    path: Path
    line: int

    @property
    def decision_id(self) -> str:
        return str(self.data["decision_id"])

    @property
    def reviewer(self) -> str:
        return str(self.data["reviewer"])

    @property
    def survivor_ref(self) -> tuple[str, str]:
        survivor = self.data["survivor"]
        return (str(survivor["agency_code"]), str(survivor["source_entity_id"]))

    @property
    def duplicate_refs(self) -> list[tuple[str, str]]:
        return [
            (str(ref["agency_code"]), str(ref["source_entity_id"]))
            for ref in self.data["duplicates"]
        ]


@dataclass
class PlannedIdentityDecision:
    decision: IdentityDecision
    survivor: Facility
    duplicates: list[Facility]
    duplicate_refs: list[tuple[str, str]]
    noop: bool


def _identity_files(path: Path) -> list[Path]:
    if path.is_file():
        return [path]
    if not path.is_dir():
        raise CuratedError(SCHEMA_INVALID, f"Curated path does not exist: {path}", path=path)
    identity_dir = path / "identity" if (path / "identity").is_dir() else path
    files = sorted(identity_dir.glob("*.jsonl"))
    if not files:
        raise CuratedError(
            SCHEMA_INVALID,
            f"No .jsonl identity files found under {identity_dir}",
            path=identity_dir,
        )
    return files


def load_identity_decisions(
    path: Path,
    *,
    schema_path: Path | None = None,
) -> list[IdentityDecision]:
    """Load and schema-check every identity file under ``path``."""

    schema = _schema(schema_path or DEFAULT_IDENTITY_SCHEMA_PATH)
    validator = jsonschema.Draft202012Validator(
        schema,
        format_checker=jsonschema.FormatChecker(),
    )
    decisions: list[IdentityDecision] = []
    for file_path in _identity_files(path):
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
                    "Each identity line must be a JSON object.",
                    path=file_path,
                    line=line_number,
                )
            decision_id = payload.get("decision_id")
            for error in sorted(
                validator.iter_errors(payload), key=lambda item: list(item.absolute_path)
            ):
                location = "/".join(str(part) for part in error.absolute_path) or "(record)"
                raise CuratedError(
                    _schema_error_code(error),
                    f"{location}: {error.message}",
                    path=file_path,
                    line=line_number,
                    correction_id=str(decision_id) if decision_id else None,
                )
            decisions.append(IdentityDecision(data=payload, path=file_path, line=line_number))
    if not decisions:
        raise CuratedError(SCHEMA_INVALID, f"No identity decisions found under {path}", path=path)

    by_id: dict[str, IdentityDecision] = {}
    for decision in decisions:
        if decision.decision_id in by_id:
            first = by_id[decision.decision_id]
            raise CuratedError(
                DUPLICATE_ID,
                f"Duplicate decision_id {decision.decision_id!r}; first seen at "
                f"{first.path}:{first.line}.",
                path=decision.path,
                line=decision.line,
                correction_id=decision.decision_id,
            )
        by_id[decision.decision_id] = decision
        survivor = decision.survivor_ref
        duplicate_refs = decision.duplicate_refs
        if survivor in duplicate_refs:
            raise CuratedError(
                CONFLICT,
                "The survivor also appears in duplicates.",
                path=decision.path,
                line=decision.line,
                correction_id=decision.decision_id,
            )
        if len(set(duplicate_refs)) != len(duplicate_refs):
            raise CuratedError(
                CONFLICT,
                "A duplicate reference is repeated in the same decision.",
                path=decision.path,
                line=decision.line,
                correction_id=decision.decision_id,
            )
    return decisions


def _facility_for_ref(
    session: Session,
    ref: tuple[str, str],
    *,
    decision: IdentityDecision,
) -> Facility:
    try:
        facility_id = resolve_target(
            session,
            {"agency_code": ref[0], "source_entity_id": ref[1]},
        )
    except CuratedError as exc:
        raise CuratedError(
            exc.code,
            f"{decision.decision_id}: {exc}",
            path=decision.path,
            line=decision.line,
            correction_id=decision.decision_id,
            details=exc.details,
        ) from exc
    facility = session.get(Facility, facility_id)
    if facility is None:
        raise CuratedError(
            REF_NOT_FOUND,
            f"{decision.decision_id}: facility {facility_id} no longer exists.",
            path=decision.path,
            line=decision.line,
            correction_id=decision.decision_id,
        )
    return facility


def plan_identity_decisions(
    session: Session, decisions: list[IdentityDecision]
) -> list[PlannedIdentityDecision]:
    """Resolve every reference before any merge writes."""

    plans: list[PlannedIdentityDecision] = []
    for decision in decisions:
        survivor = _facility_for_ref(session, decision.survivor_ref, decision=decision)
        duplicates: list[Facility] = []
        duplicate_refs: list[tuple[str, str]] = []
        seen: set[uuid.UUID] = set()
        resolved = [
            _facility_for_ref(session, ref, decision=decision) for ref in decision.duplicate_refs
        ]
        for ref, duplicate in zip(decision.duplicate_refs, resolved, strict=True):
            # Several exact refs can point at one multi-source facility. It is
            # one duplicate, so merge it once and keep the first ref for audit.
            if duplicate.id in seen:
                continue
            seen.add(duplicate.id)
            if duplicate.id != survivor.id and duplicate.record_status == "merged":
                raise CuratedError(
                    REF_NOT_FOUND,
                    f"{decision.decision_id}: duplicate {duplicate.id} is a merged "
                    "tombstone; resolve the exact reference to its survivor first.",
                    path=decision.path,
                    line=decision.line,
                    correction_id=decision.decision_id,
                )
            duplicates.append(duplicate)
            duplicate_refs.append(ref)
        plans.append(
            PlannedIdentityDecision(
                decision=decision,
                survivor=survivor,
                duplicates=duplicates,
                duplicate_refs=duplicate_refs,
                noop=all(duplicate.id == survivor.id for duplicate in duplicates),
            )
        )
    return plans


def _candidate_evidence(decision: IdentityDecision) -> dict[str, Any]:
    return {
        "decision_id": decision.decision_id,
        "action": decision.data["action"],
        "reason": decision.data["reason"],
        "evidence": decision.data["evidence"],
        "survivor": decision.data["survivor"],
        "duplicates": decision.data["duplicates"],
        "reviewer": decision.data["reviewer"],
        "reviewed_at": decision.data["reviewed_at"],
        "notes": decision.data.get("notes"),
    }


def _ensure_candidate(
    session: Session,
    *,
    decision: IdentityDecision,
    duplicate: Facility,
    survivor: Facility,
    source_record: SourceRecord,
    duplicate_agency_code: str,
) -> MatchCandidate:
    key = candidate_key(
        source_record.id,
        survivor.id,
        method=CURATED_IDENTITY_METHOD,
        algorithm_version=CURATED_IDENTITY_ALGORITHM_VERSION,
    )
    candidate = session.scalars(
        select(MatchCandidate).where(MatchCandidate.candidate_key == key)
    ).first()
    now = datetime.now(UTC)
    evidence = _candidate_evidence(decision)
    if candidate is None:
        candidate = MatchCandidate(
            candidate_key=key,
            source_record_id=source_record.id,
            source_facility_id=duplicate.id,
            candidate_facility_id=survivor.id,
            source_agency_code=duplicate_agency_code,
            candidate_agency_code=decision.survivor_ref[0],
            match_method=CURATED_IDENTITY_METHOD,
            algorithm_version=CURATED_IDENTITY_ALGORITHM_VERSION,
            match_confidence=Decimal("1.0"),
            match_status=ACCEPTED,
            evidence=evidence,
            reviewer=decision.reviewer,
            reviewed_at=now,
            review_note=decision.data["reason"],
        )
        session.add(candidate)
        session.flush()
        return candidate
    candidate.source_record_id = source_record.id
    candidate.source_facility_id = duplicate.id
    candidate.candidate_facility_id = survivor.id
    candidate.source_agency_code = duplicate_agency_code
    candidate.candidate_agency_code = decision.survivor_ref[0]
    candidate.match_method = CURATED_IDENTITY_METHOD
    candidate.algorithm_version = CURATED_IDENTITY_ALGORITHM_VERSION
    candidate.match_confidence = Decimal("1.0")
    candidate.match_status = ACCEPTED
    candidate.evidence = evidence
    candidate.reviewer = decision.reviewer
    candidate.reviewed_at = now
    candidate.review_note = decision.data["reason"]
    session.flush()
    return candidate


def _summary(
    path: Path,
    decisions: list[IdentityDecision],
    plans: list[PlannedIdentityDecision],
) -> dict[str, Any]:
    return {
        "ok": True,
        "path": str(path),
        "files": sorted({str(decision.path) for decision in decisions}),
        "records": len(decisions),
        "active": len(plans),
        "would_apply": sum(1 for plan in plans if not plan.noop),
        "noops": sum(1 for plan in plans if plan.noop),
        "decisions": [
            {
                "decision_id": plan.decision.decision_id,
                "survivor_facility_id": str(plan.survivor.id),
                "duplicates": [str(item.id) for item in plan.duplicates],
                "status": "noop" if plan.noop else "merge",
            }
            for plan in plans
        ],
    }


def validate_identity(
    session: Session,
    path: Path,
    *,
    schema_path: Path | None = None,
) -> dict[str, Any]:
    """Validate files and exact references without writing."""

    decisions = load_identity_decisions(path, schema_path=schema_path)
    plans = plan_identity_decisions(session, decisions)
    result = _summary(path, decisions, plans)
    session.rollback()
    return result


def apply_identity(
    session: Session,
    path: Path,
    *,
    apply: bool = False,
    schema_path: Path | None = None,
) -> dict[str, Any]:
    """Validate and optionally apply identity decisions.

    When ``apply`` is true the function commits once per decision, so a later
    failure leaves earlier decisions committed and names the failing decision.
    The caller should not commit again.
    """

    decisions = load_identity_decisions(path, schema_path=schema_path)
    plans = plan_identity_decisions(session, decisions)
    result = _summary(path, decisions, plans)
    result["dry_run"] = not apply
    if not apply:
        session.rollback()
        return result

    active = [plan for plan in plans if not plan.noop]
    if not active:
        session.rollback()
        result.update(applied=0, noops=len(plans))
        return result

    release, _dataset, label = ensure_curated_release(
        session,
        dataset_key=CURATED_IDENTITY_DATASET_KEY,
        records=[
            (plan.decision.decision_id, plan.decision.line, plan.decision.data) for plan in active
        ],
        parser_version=CURATED_IDENTITY_PARSER_VERSION,
    )

    applied = 0
    for plan in active:
        candidate_ids: list[str] = []
        try:
            for duplicate_ref, duplicate in zip(plan.duplicate_refs, plan.duplicates, strict=True):
                if duplicate.id == plan.survivor.id:
                    continue
                # One source record per merge keeps candidate_key unique when a
                # decision names several duplicates. The key uses the stable
                # exact ref, not the facility UUID, so a rebuild reuses it.
                record_key = f"{plan.decision.decision_id}:{duplicate_ref[0]}:{duplicate_ref[1]}"
                source_records = ensure_curated_source_records(
                    session,
                    release,
                    [
                        (
                            record_key,
                            plan.decision.line,
                            plan.decision.data,
                        )
                    ],
                )
                candidate = _ensure_candidate(
                    session,
                    decision=plan.decision,
                    duplicate=duplicate,
                    survivor=plan.survivor,
                    source_record=source_records[record_key],
                    duplicate_agency_code=duplicate_ref[0],
                )
                candidate_ids.append(str(candidate.id))
                merge_match_candidate(
                    session,
                    candidate.id,
                    reviewer=plan.decision.reviewer,
                    note=plan.decision.data["reason"],
                    # An identity decision is itself the reviewed merge: exact
                    # refs plus evidence, so a mistyped duplicate may retire
                    # into a survivor of another facility type.
                    allow_facility_type_mismatch=True,
                )
            session.commit()
        except MatchingError as exc:
            session.rollback()
            raise CuratedError(
                IDENTITY_MERGE_FAILED,
                f"{plan.decision.decision_id}: {exc}",
                path=plan.decision.path,
                line=plan.decision.line,
                correction_id=plan.decision.decision_id,
                details={"matching_error": str(exc)},
            ) from exc
        except Exception:
            session.rollback()
            raise
        applied += 1
        for entry in result["decisions"]:
            if entry["decision_id"] == plan.decision.decision_id:
                entry["status"] = "merged"
                entry["candidate_ids"] = candidate_ids
    result.update(
        applied=applied,
        noops=len(plans) - applied,
        release={
            "id": str(release.id),
            "label": label,
            "sha256": release.sha256,
            "records": len(active),
        },
    )
    return result
