"""Accept/reject and audited merge resolution for match candidates.

Extracted from ``matching``: candidate lookup and pending-status transitions,
relationship remapping (plan/apply/restore/verify), child-row moves,
``merge_match_candidate``, and moved-row resolution/verification used by undo.
``matching`` re-exports every name here so existing imports keep working
unchanged, with object identity preserved. Depends on ``matching_scoring``
for ``MatchingError``, status constants, and facility snapshots.
"""

from __future__ import annotations

import uuid
from collections import defaultdict
from datetime import UTC, date, datetime
from typing import Any

from philfacilities_core.db.models import (
    AttributeAssertion,
    Facility,
    FacilityChangeEvent,
    FacilityLocation,
    FacilityRelationship,
    FacilitySourceLink,
    HealthAccreditation,
    HealthLicense,
    HealthProfile,
    MatchCandidate,
    QualityIssue,
    SchoolProfile,
    UtilityProfile,
)
from sqlalchemy import or_, select, text
from sqlalchemy.orm import Session

import philfacilities_ingest.native as native
from philfacilities_ingest.domain.matching_scoring import (
    ACCEPTED,
    MERGED,
    PENDING,
    REJECTED,
    MatchingError,
    _facility_snapshot,
)

# Child tables that follow a facility when a human-confirmed merge is applied.
# School, health and utility profiles all use a ``profiles`` table in their own
# schema, so audit keys must be schema-qualified to stay unambiguous.
_MERGE_MODELS = (
    AttributeAssertion,
    SchoolProfile,
    HealthProfile,
    UtilityProfile,
    HealthLicense,
    HealthAccreditation,
    QualityIssue,
)


def _audit_key(model: type) -> str:
    return model.__table__.fullname


def _get_candidate(session: Session, candidate_id: uuid.UUID, *, lock: bool = False):
    query = select(MatchCandidate).where(MatchCandidate.id == candidate_id)
    if lock:
        query = query.with_for_update()
    candidate = session.scalars(query).first()
    if candidate is None:
        raise MatchingError(f"No match candidate exists with id {candidate_id}.")
    return candidate


def _set_pending_status(
    session: Session,
    candidate_id: uuid.UUID,
    *,
    reviewer: str,
    note: str | None,
    target: str,
    verb: str,
) -> MatchCandidate:
    if not reviewer.strip():
        raise MatchingError("A reviewer is required.")
    candidate = _get_candidate(session, candidate_id, lock=True)
    if candidate.match_status != PENDING:
        raise MatchingError(
            f"Candidate is {candidate.match_status}; only pending candidates can be {verb}."
        )
    candidate.match_status = target
    candidate.reviewer = reviewer.strip()
    candidate.reviewed_at = datetime.now(UTC)
    candidate.review_note = note
    session.flush()
    return candidate


def accept_match_candidate(
    session: Session,
    candidate_id: uuid.UUID,
    *,
    reviewer: str,
    note: str | None = None,
) -> MatchCandidate:
    return _set_pending_status(
        session, candidate_id, reviewer=reviewer, note=note, target=ACCEPTED, verb="accepted"
    )


def reject_match_candidate(
    session: Session,
    candidate_id: uuid.UUID,
    *,
    reviewer: str,
    note: str | None = None,
) -> MatchCandidate:
    return _set_pending_status(
        session, candidate_id, reviewer=reviewer, note=note, target=REJECTED, verb="rejected"
    )


MOVE_TEMP_TABLE = "tmp_merge_children"


PARENT_OF = "PARENT_OF"


def _relationship_snapshot(edge: FacilityRelationship) -> dict[str, Any]:
    return {
        "id": str(edge.id),
        "subject_facility_id": str(edge.subject_facility_id),
        "object_facility_id": str(edge.object_facility_id),
        "relationship_type": edge.relationship_type,
        "source_record_id": str(edge.source_record_id) if edge.source_record_id else None,
        "valid_from": edge.valid_from.isoformat() if edge.valid_from else None,
        "valid_to": edge.valid_to.isoformat() if edge.valid_to else None,
        "evidence": edge.evidence,
        "created_at": edge.created_at.isoformat() if edge.created_at else None,
    }


def _append_relationship_merge(
    edge: FacilityRelationship,
    deleted: dict[str, Any],
    *,
    source_id: uuid.UUID,
    target_id: uuid.UUID,
    candidate_id: uuid.UUID,
) -> None:
    evidence = dict(edge.evidence or {})
    merged_from = list(evidence.get("merged_from") or [])
    merged_from.append(
        {
            "deleted_edge": deleted,
            "merged_facility_id": str(source_id),
            "surviving_facility_id": str(target_id),
            "candidate_id": str(candidate_id),
        }
    )
    evidence["merged_from"] = merged_from
    edge.evidence = evidence


def _earliest_date(*values: date | None) -> date | None:
    present = [value for value in values if value is not None]
    return min(present) if present else None


def _plan_relationship_merge(
    session: Session, source: Facility, target: Facility
) -> dict[str, Any]:
    """Plan relationship remapping without writing.

    The plan fails before any canonical row moves when the merge would leave a
    child with two distinct ``PARENT_OF`` parents.
    """

    source_edges = list(
        session.scalars(
            select(FacilityRelationship)
            .where(
                or_(
                    FacilityRelationship.subject_facility_id == source.id,
                    FacilityRelationship.object_facility_id == source.id,
                )
            )
            .order_by(FacilityRelationship.id)
        ).all()
    )
    if not source_edges:
        return {"before": [], "operations": [], "affected_children": []}

    target_edges = list(
        session.scalars(
            select(FacilityRelationship)
            .where(
                or_(
                    FacilityRelationship.subject_facility_id == target.id,
                    FacilityRelationship.object_facility_id == target.id,
                )
            )
            .order_by(FacilityRelationship.id)
        ).all()
    )
    by_key = {
        (edge.subject_facility_id, edge.object_facility_id, edge.relationship_type): edge
        for edge in target_edges
    }

    operations: list[dict[str, Any]] = []
    final_parent_edges: list[tuple[uuid.UUID, uuid.UUID]] = [
        (edge.subject_facility_id, edge.object_facility_id)
        for edge in target_edges
        if edge.relationship_type == PARENT_OF
    ]
    for edge in source_edges:
        before = _relationship_snapshot(edge)
        new_subject = (
            target.id if edge.subject_facility_id == source.id else edge.subject_facility_id
        )
        new_object = target.id if edge.object_facility_id == source.id else edge.object_facility_id
        if new_subject == new_object:
            operations.append({"kind": "collapsed", "edge": edge, "deleted_before": before})
            continue
        key = (new_subject, new_object, edge.relationship_type)
        survivor = by_key.get(key)
        if survivor is not None:
            operations.append(
                {
                    "kind": "deduplicated",
                    "edge": edge,
                    "survivor": survivor,
                    "deleted_before": before,
                    "survivor_before": _relationship_snapshot(survivor),
                }
            )
            continue
        operations.append(
            {
                "kind": "moved",
                "edge": edge,
                "before": before,
                "new_subject": new_subject,
                "new_object": new_object,
            }
        )
        by_key[key] = edge
        if edge.relationship_type == PARENT_OF:
            final_parent_edges.append((new_subject, new_object))

    affected_children: set[uuid.UUID] = set()
    for edge in source_edges:
        if edge.relationship_type != PARENT_OF:
            continue
        affected_children.add(edge.object_facility_id)
        if edge.object_facility_id == source.id:
            affected_children.add(target.id)

    parents_by_child: dict[uuid.UUID, set[uuid.UUID]] = defaultdict(set)
    for subject_id, object_id in final_parent_edges:
        parents_by_child[object_id].add(subject_id)
    for child_id in sorted(affected_children):
        parents = parents_by_child.get(child_id, set())
        if len(parents) > 1:
            raise MatchingError(
                "RELATIONSHIP_MULTI_PARENT: the merge would leave child "
                f"{child_id} with {len(parents)} parents: "
                + ", ".join(str(parent) for parent in sorted(parents, key=str))
            )

    return {
        "before": [_relationship_snapshot(edge) for edge in source_edges],
        "operations": operations,
        "affected_children": [str(child) for child in sorted(affected_children, key=str)],
    }


def _apply_relationship_plan(
    session: Session,
    plan: dict[str, Any],
    *,
    source: Facility,
    target: Facility,
    candidate_id: uuid.UUID,
) -> dict[str, Any]:
    audit: dict[str, Any] = {
        "before": plan["before"],
        "affected_children": plan["affected_children"],
        "moved": [],
        "deduplicated": [],
        "collapsed": [],
        "final": {},
    }
    for operation in plan["operations"]:
        kind = operation["kind"]
        edge = operation["edge"]
        if kind == "collapsed":
            session.delete(edge)
            audit["collapsed"].append({"deleted": operation["deleted_before"]})
            continue
        if kind == "deduplicated":
            survivor = operation["survivor"]
            _append_relationship_merge(
                survivor,
                operation["deleted_before"],
                source_id=source.id,
                target_id=target.id,
                candidate_id=candidate_id,
            )
            survivor.valid_from = _earliest_date(survivor.valid_from, edge.valid_from)
            session.delete(edge)
            audit["deduplicated"].append(
                {
                    "deleted": operation["deleted_before"],
                    "survivor_id": str(survivor.id),
                    "survivor_before": operation["survivor_before"],
                }
            )
            continue
        edge.subject_facility_id = operation["new_subject"]
        edge.object_facility_id = operation["new_object"]
        _append_relationship_merge(
            edge,
            operation["before"],
            source_id=source.id,
            target_id=target.id,
            candidate_id=candidate_id,
        )
        audit["moved"].append(
            {
                "edge_id": str(edge.id),
                "before": operation["before"],
            }
        )
    session.flush()

    # Snapshot every surviving touched edge only after all operations. A row can
    # be moved and then act as a dedupe survivor; an intermediate snapshot would
    # make the undo verification reject a valid merge.
    touched_ids = {entry["edge_id"] for entry in audit["moved"]}
    touched_ids.update(entry["survivor_id"] for entry in audit["deduplicated"])
    for edge_id in sorted(touched_ids):
        edge = session.get(FacilityRelationship, uuid.UUID(edge_id))
        if edge is None:
            raise MatchingError(
                f"A relationship ({edge_id}) disappeared during the merge; refusing to continue."
            )
        audit["final"][edge_id] = _relationship_snapshot(edge)
    return audit


def _restore_relationship_value(edge: FacilityRelationship, snapshot: dict[str, Any]) -> None:
    edge.subject_facility_id = uuid.UUID(snapshot["subject_facility_id"])
    edge.object_facility_id = uuid.UUID(snapshot["object_facility_id"])
    edge.relationship_type = snapshot["relationship_type"]
    edge.source_record_id = (
        uuid.UUID(snapshot["source_record_id"]) if snapshot["source_record_id"] else None
    )
    edge.valid_from = date.fromisoformat(snapshot["valid_from"]) if snapshot["valid_from"] else None
    edge.valid_to = date.fromisoformat(snapshot["valid_to"]) if snapshot["valid_to"] else None
    edge.evidence = snapshot["evidence"]


def _relationship_row_exists(session: Session, edge_id: uuid.UUID) -> bool:
    return (
        session.scalar(select(FacilityRelationship.id).where(FacilityRelationship.id == edge_id))
        is not None
    )


def _verify_relationship_merge(session: Session, audit: dict[str, Any]) -> None:
    for edge_id, final in audit.get("final", {}).items():
        edge = session.get(FacilityRelationship, uuid.UUID(edge_id))
        if edge is None or _relationship_snapshot(edge) != final:
            raise MatchingError(
                "A merged relationship changed after the merge; refusing to restore."
            )
    for deduplicated in audit.get("deduplicated", []):
        deleted_id = uuid.UUID(deduplicated["deleted"]["id"])
        if _relationship_row_exists(session, deleted_id):
            raise MatchingError(
                "A relationship deleted by the merge reappeared; refusing to restore."
            )
    for collapsed in audit.get("collapsed", []):
        deleted_id = uuid.UUID(collapsed["deleted"]["id"])
        if _relationship_row_exists(session, deleted_id):
            raise MatchingError(
                "A collapsed relationship reappeared after the merge; refusing to restore."
            )


def _relationship_restore_plan(audit: dict[str, Any]) -> dict[str, dict[str, Any]]:
    """Return the exact pre-merge snapshot for every surviving touched edge."""

    restore: dict[str, dict[str, Any]] = {}
    for moved in audit.get("moved", []):
        restore[moved["edge_id"]] = moved["before"]
    for deduplicated in audit.get("deduplicated", []):
        edge_id = deduplicated["survivor_id"]
        existing = restore.get(edge_id)
        if existing is not None and existing != deduplicated["survivor_before"]:
            raise MatchingError(
                "The merge audit has conflicting restore snapshots for one relationship; "
                "refusing to restore."
            )
        restore[edge_id] = deduplicated["survivor_before"]
    return restore


def _restore_relationship_merge(session: Session, audit: dict[str, Any]) -> int:
    _verify_relationship_merge(session, audit)
    restore = _relationship_restore_plan(audit)
    restored = 0
    for edge_id in sorted(restore):
        edge = session.get(FacilityRelationship, uuid.UUID(edge_id))
        if edge is None:  # verified above, but stay defensive
            raise MatchingError("A merged relationship no longer exists; refusing to restore.")
        _restore_relationship_value(edge, restore[edge_id])
        restored += 1
    for deduplicated in audit.get("deduplicated", []):
        deleted = deduplicated["deleted"]
        session.add(
            FacilityRelationship(
                id=uuid.UUID(deleted["id"]),
                subject_facility_id=uuid.UUID(deleted["subject_facility_id"]),
                object_facility_id=uuid.UUID(deleted["object_facility_id"]),
                relationship_type=deleted["relationship_type"],
                source_record_id=(
                    uuid.UUID(deleted["source_record_id"]) if deleted["source_record_id"] else None
                ),
                valid_from=(
                    date.fromisoformat(deleted["valid_from"]) if deleted["valid_from"] else None
                ),
                valid_to=(date.fromisoformat(deleted["valid_to"]) if deleted["valid_to"] else None),
                evidence=deleted["evidence"],
                created_at=(
                    datetime.fromisoformat(deleted["created_at"])
                    if deleted["created_at"]
                    else datetime.now(UTC)
                ),
            )
        )
        restored += 1
    for collapsed in audit.get("collapsed", []):
        deleted = collapsed["deleted"]
        session.add(
            FacilityRelationship(
                id=uuid.UUID(deleted["id"]),
                subject_facility_id=uuid.UUID(deleted["subject_facility_id"]),
                object_facility_id=uuid.UUID(deleted["object_facility_id"]),
                relationship_type=deleted["relationship_type"],
                source_record_id=(
                    uuid.UUID(deleted["source_record_id"]) if deleted["source_record_id"] else None
                ),
                valid_from=(
                    date.fromisoformat(deleted["valid_from"]) if deleted["valid_from"] else None
                ),
                valid_to=(date.fromisoformat(deleted["valid_to"]) if deleted["valid_to"] else None),
                evidence=deleted["evidence"],
                created_at=(
                    datetime.fromisoformat(deleted["created_at"])
                    if deleted["created_at"]
                    else datetime.now(UTC)
                ),
            )
        )
        restored += 1
    session.flush()
    return restored


def _move_children_set(
    session: Session,
    *,
    table: str,
    row_ids: list[uuid.UUID],
    target_id: uuid.UUID,
) -> None:
    """Move a batch of child rows to the survivor with one set-based UPDATE."""

    if not row_ids:
        return
    connection = session.connection()
    connection.execute(text(f"DROP TABLE IF EXISTS pg_temp.{MOVE_TEMP_TABLE}"))
    connection.execute(text(f"CREATE TEMP TABLE {MOVE_TEMP_TABLE} (row_id uuid) ON COMMIT DROP"))
    cursor = connection.connection.dbapi_connection.cursor()
    try:
        with cursor.copy(
            f"COPY {MOVE_TEMP_TABLE} (row_id) FROM STDIN WITH (FORMAT binary)"
        ) as writer:
            writer.write(native.pg_copy_header())
            for row_id in row_ids:
                writer.write(native.pg_copy_row([native.encode_uuid(row_id.bytes)]))
            writer.write(native.pg_truncator())
    finally:
        cursor.close()
    connection.execute(
        text(
            f"UPDATE {table} child SET facility_id = :target_id "
            f"FROM {MOVE_TEMP_TABLE} staged WHERE child.id = staged.row_id"
        ),
        {"target_id": target_id},
    )


def merge_match_candidate(
    session: Session,
    candidate_id: uuid.UUID,
    *,
    reviewer: str,
    note: str | None = None,
    invalidate_fusions: bool = True,
    allow_facility_type_mismatch: bool = False,
) -> MatchCandidate:
    """Retire the source facility into the accepted candidate facility.

    The source facility row is retained as an internal tombstone so its history and the
    candidate audit remain queryable. Source evidence, locations, observations, profiles,
    licences, accreditations, assertions, and issues move to the surviving facility.

    Set ``invalidate_fusions=False`` for bulk passes that rebuild derived fusion rows
    once at the end. Per-merge invalidation is then redundant and its index lookups
    dominate the merge cost.

    ``allow_facility_type_mismatch`` is an explicit operator override for a reviewed
    cross-type candidate. The surviving facility keeps its own type; the retired
    facility remains an internal tombstone with its source evidence.
    """

    if not reviewer.strip():
        raise MatchingError("A reviewer is required.")
    candidate = _get_candidate(session, candidate_id, lock=True)
    if candidate.match_status != ACCEPTED:
        raise MatchingError(
            "Only an accepted candidate can be merged. Accept the candidate after review first."
        )
    if candidate.source_facility_id is None or candidate.candidate_facility_id is None:
        raise MatchingError("The candidate's facilities no longer exist.")
    source = session.get(Facility, candidate.source_facility_id)
    target = session.get(Facility, candidate.candidate_facility_id)
    if source is None or target is None:
        raise MatchingError("The candidate's facilities no longer exist.")
    if source.id == target.id:
        raise MatchingError("Source and candidate facilities are the same record.")
    if source.facility_type != target.facility_type and not allow_facility_type_mismatch:
        raise MatchingError("Facilities with incompatible types cannot be merged.")

    # Plan relationships before moving any rows. A multi-parent outcome fails
    # closed without touching the source or target.
    relationship_plan = _plan_relationship_merge(session, source, target)

    now = datetime.now(UTC)
    today = date.today()
    source_before = _facility_snapshot(source)
    target_before = _facility_snapshot(target)
    moved_ids: dict[str, list[str]] = {}
    location_state_before: dict[str, dict[str, Any]] = {}

    links = list(
        session.scalars(
            select(FacilitySourceLink).where(FacilitySourceLink.facility_id == source.id)
        ).all()
    )
    link_ids: list[uuid.UUID] = []
    for link in links:
        duplicate = session.scalars(
            select(FacilitySourceLink).where(
                FacilitySourceLink.facility_id == target.id,
                FacilitySourceLink.source_record_id == link.source_record_id,
            )
        ).first()
        if duplicate is not None:
            raise MatchingError(
                "The target facility is already linked to one of the source facility's records."
            )
        link_ids.append(link.id)
    _move_children_set(
        session,
        table="source.facility_source_links",
        row_ids=link_ids,
        target_id=target.id,
    )
    for link in links:
        session.expire(link, ["facility_id"])
    moved_ids["facility_source_links"] = [str(row_id) for row_id in link_ids]

    locations = list(
        session.scalars(
            select(FacilityLocation).where(FacilityLocation.facility_id == source.id)
        ).all()
    )
    target_has_current = session.scalar(
        select(FacilityLocation.id).where(
            FacilityLocation.facility_id == target.id,
            FacilityLocation.is_current.is_(True),
        )
    )
    location_ids: list[uuid.UUID] = []
    demoted_ids: list[uuid.UUID] = []
    for location in locations:
        location_state_before[str(location.id)] = {
            "is_current": location.is_current,
            "valid_to": location.valid_to.isoformat() if location.valid_to else None,
        }
        location_ids.append(location.id)
        if target_has_current and location.is_current:
            demoted_ids.append(location.id)
    if demoted_ids:
        # Close the source's current rows before moving them: the partial unique
        # index allows only one current location per facility.
        session.execute(
            text(
                "UPDATE core.facility_locations SET is_current = false, valid_to = :today "
                "WHERE id = ANY(:ids)"
            ),
            {"today": today, "ids": demoted_ids},
        )
    _move_children_set(
        session,
        table="core.facility_locations",
        row_ids=location_ids,
        target_id=target.id,
    )
    for location in locations:
        session.expire(location, ["facility_id", "is_current", "valid_to"])
    moved_ids["facility_locations"] = [str(row_id) for row_id in location_ids]

    counts: dict[str, int] = {
        "facility_source_links": len(links),
        "facility_locations": len(locations),
    }
    retained_on_source: dict[str, int] = {}

    # Profile tables are unique per (facility, official code). If the target
    # already holds the same code, keep the duplicate profile on the tombstone
    # instead of tripping the constraint; it remains queryable source evidence.
    retained_ids: set[uuid.UUID] = set()
    for model, field_name in (
        (SchoolProfile, "deped_school_id"),
        (UtilityProfile, "doe_facility_code"),
    ):
        field = getattr(model, field_name)
        for row in session.scalars(select(model).where(model.facility_id == source.id)).all():
            code = getattr(row, field_name)
            if code is None:
                continue
            duplicate = session.scalar(
                select(model.id).where(model.facility_id == target.id, field == code)
            )
            if duplicate is not None:
                retained_ids.add(row.id)

    for model in _MERGE_MODELS:
        rows = list(session.scalars(select(model).where(model.facility_id == source.id)).all())
        kept = [row for row in rows if row.id in retained_ids]
        rows = [row for row in rows if row.id not in retained_ids]
        table = model.__table__.fullname
        moved = [row.id for row in rows]
        _move_children_set(session, table=table, row_ids=moved, target_id=target.id)
        for row in rows:
            session.expire(row, ["facility_id"])
        counts[table] = len(rows)
        moved_ids[table] = [str(row_id) for row_id in moved]
        if kept:
            retained_on_source[table] = len(kept)

    relationship_audit = _apply_relationship_plan(
        session,
        relationship_plan,
        source=source,
        target=target,
        candidate_id=candidate.id,
    )
    counts["facility_relationships"] = (
        len(relationship_audit["moved"])
        + len(relationship_audit["deduplicated"])
        + len(relationship_audit["collapsed"])
    )

    source.publication_status = "internal"
    source.record_status = "merged"
    source.updated_at = now
    target.updated_at = now

    from philfacilities_ingest.domain.fusion import (
        delete_fusions_for_facilities,
    )

    if invalidate_fusions:
        delete_fusions_for_facilities(session, (source.id, target.id))

    session.add(
        FacilityChangeEvent(
            facility_id=source.id,
            change_type="facility_merged_into",
            attribute_name=None,
            old_value=source_before,
            new_value={"target_facility_id": str(target.id), "target_slug": target.slug},
            source_record_id=candidate.source_record_id,
            changed_by=f"review:{reviewer.strip()}",
        )
    )
    session.add(
        FacilityChangeEvent(
            facility_id=target.id,
            change_type="facility_merged_from",
            attribute_name=None,
            old_value=target_before,
            new_value={
                "target_facility_id": str(target.id),
                "target_slug": target.slug,
                "merged_source_facility": source_before,
            },
            source_record_id=candidate.source_record_id,
            changed_by=f"review:{reviewer.strip()}",
        )
    )

    candidate.match_status = MERGED
    candidate.reviewer = reviewer.strip()
    candidate.reviewed_at = now
    candidate.review_note = note
    candidate.resolution = {
        "merged_at": now.isoformat(),
        "source_facility_snapshot": source_before,
        "target_facility_snapshot": target_before,
        "source_facility_after": _facility_snapshot(source),
        "target_facility_after": _facility_snapshot(target),
        "moved_counts": counts,
        "moved_ids": moved_ids,
        "retained_on_source": retained_on_source,
        "location_state_before": location_state_before,
        "relationship_merge": relationship_audit,
        "merged_by": reviewer.strip(),
        "active": True,
    }
    session.flush()
    return candidate


def _resolve_moved_children(
    session: Session,
    moved_ids: dict[str, list[str]],
) -> tuple[dict[type, list[uuid.UUID]], list[str]]:
    """Resolve audit keys to model classes, accepting legacy bare table names.

    Earlier merges keyed the audit by ``__tablename__`` only. School, health and
    utility profiles share the ``profiles`` table name in different schemas, so
    a legacy key is resolved per row when more than one model matches it.
    """

    by_table: dict[str, list[type]] = defaultdict(list)
    for model in _MERGE_MODELS:
        by_table[model.__tablename__].append(model)
    resolved: dict[type, list[uuid.UUID]] = defaultdict(list)
    unresolved: list[str] = []
    for key, raw_ids in moved_ids.items():
        if key in {"facility_source_links", "facility_locations"}:
            continue
        models = [model for model in _MERGE_MODELS if _audit_key(model) == key]
        if not models:
            models = by_table.get(key, [])
        if not models:
            unresolved.extend(f"{key}:{raw_id}" for raw_id in raw_ids)
            continue
        remaining = [uuid.UUID(raw_id) for raw_id in raw_ids]
        if len(models) == 1:
            resolved[models[0]].extend(remaining)
            continue
        for model in models:
            if not remaining:
                break
            found = set(session.scalars(select(model.id).where(model.id.in_(remaining))).all())
            if found:
                resolved[model].extend(found)
                remaining = [row_id for row_id in remaining if row_id not in found]
        unresolved.extend(f"{key}:{row_id}" for row_id in remaining)
    return dict(resolved), unresolved


def _verify_moved_rows(
    session: Session,
    target_id: uuid.UUID,
    moved_ids: dict[str, list[str]],
) -> None:
    checks: list[tuple[str, Any]] = [
        ("facility_source_links", FacilitySourceLink),
        ("facility_locations", FacilityLocation),
    ]
    resolved, unresolved = _resolve_moved_children(session, moved_ids)
    checks.extend((_audit_key(model), model) for model in _MERGE_MODELS)
    missing: list[str] = list(unresolved)
    misplaced: list[str] = []
    for table, model in checks:
        if model in _MERGE_MODELS:
            ids = [str(row_id) for row_id in resolved.get(model, [])]
        else:
            ids = moved_ids.get(table, [])
        if not ids:
            continue
        parsed = [uuid.UUID(raw_id) for raw_id in ids]
        rows = session.execute(
            select(model.id, model.facility_id).where(model.id.in_(parsed))
        ).all()
        found = {row.id: row.facility_id for row in rows}
        for raw_id, row_id in zip(ids, parsed, strict=True):
            if row_id not in found:
                missing.append(f"{table}:{raw_id}")
            elif found[row_id] != target_id:
                misplaced.append(f"{table}:{raw_id}")
    if missing or misplaced:
        details = []
        if missing:
            details.append("missing=" + ",".join(missing[:10]))
        if misplaced:
            details.append("no longer on target=" + ",".join(misplaced[:10]))
        raise MatchingError(
            "The merged records changed after the merge; resolve them before undo ("
            + "; ".join(details)
            + ")."
        )
