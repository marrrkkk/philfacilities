"""Bulk staging keys and set-based flushes for canonical writes.

Extracted from ``canonical``: the ``session.info`` staging keys and
``DOMAIN_SPECS``, the queued domain/location/facility sync helpers, binary-COPY
staging (``_copy_mappings``), and every ``flush_*`` set-based writer plus
``_flush_new_facilities``. ``canonical`` re-exports every name here so existing
imports from that module keep working unchanged. The queued sync helpers,
``DOMAIN_SPECS``, and ``flush_typed_domain_profiles`` live in
``canonical_flush_sync`` and are re-exported here.
"""

from __future__ import annotations

import warnings
from typing import Any

from philfacilities_core.db.models import (
    Facility,
)
from philfacilities_core.db.models import (
    FacilityLocation as FacilityLocation,
)
from sqlalchemy import text
from sqlalchemy.exc import SADeprecationWarning
from sqlalchemy.orm import Session

import philfacilities_ingest.native as native
from philfacilities_ingest.pipeline.canonical_flush_sync import (
    DOMAIN_SPECS as DOMAIN_SPECS,
)
from philfacilities_ingest.pipeline.canonical_flush_sync import (
    PENDING_DOMAIN_KEY as PENDING_DOMAIN_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush_sync import (
    QUEUED_DOMAIN_KEY as QUEUED_DOMAIN_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush_sync import (
    QUEUED_FACILITIES_KEY as QUEUED_FACILITIES_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush_sync import (
    QUEUED_LOCATIONS_KEY as QUEUED_LOCATIONS_KEY,
)
from philfacilities_ingest.pipeline.canonical_flush_sync import (
    _queue_domain_profile as _queue_domain_profile,
)
from philfacilities_ingest.pipeline.canonical_flush_sync import (
    _sync_queued_domain as _sync_queued_domain,
)
from philfacilities_ingest.pipeline.canonical_flush_sync import (
    _sync_queued_facility as _sync_queued_facility,
)
from philfacilities_ingest.pipeline.canonical_flush_sync import (
    _sync_queued_location as _sync_queued_location,
)
from philfacilities_ingest.pipeline.canonical_flush_sync import (
    flush_typed_domain_profiles as flush_typed_domain_profiles,
)

BULK_ASSERTIONS_KEY = "philfacilities_bulk_assertions"
BULK_FACILITIES_KEY = "philfacilities_bulk_facilities"
PENDING_ASSERTIONS_KEY = "philfacilities_pending_assertions"
PENDING_LINKS_KEY = "philfacilities_pending_links"
PENDING_LOCATIONS_KEY = "philfacilities_pending_locations"
PENDING_FACILITIES_KEY = "philfacilities_pending_facilities"
FACILITY_TEMP_TABLE = "tmp_stage_facilities"

LINK_TEMP_TABLE = "tmp_stage_links"
LOCATION_TEMP_TABLE = "tmp_stage_locations"


def _copy_mappings(
    session: Session,
    *,
    table: str,
    columns: tuple[str, ...],
    rows: list[dict[str, Any]],
) -> None:
    """Stream insert mappings through PostgreSQL's COPY protocol.

    A large release produces well over a million assertion rows. SQLAlchemy's
    executable insert sends one statement per mapping through psycopg, which
    turns the release into millions of round trips and dominates the apply
    stage. COPY streams the same rows on the session's transaction in batches,
    which is both faster and far cheaper in memory because no ORM instances are
    created.
    """

    if not rows:
        return
    connection = session.connection().connection.driver_connection
    statement = f"COPY {table} ({', '.join(columns)}) FROM STDIN WITH (FORMAT binary)"
    uuid_columns = {"id", "facility_id", "source_record_id"}
    with connection.cursor() as cursor, cursor.copy(statement) as copy:
        copy.write(native.pg_copy_header())
        for row in rows:
            fields: list[bytes | None] = []
            for column in columns:
                value = row[column]
                if value is None:
                    fields.append(None)
                elif column in uuid_columns:
                    raw = value.bytes if hasattr(value, "bytes") else bytes(value)
                    fields.append(native.encode_uuid(raw))
                else:
                    fields.append(native.encode_text(str(value)))
            copy.write(native.pg_copy_row(fields))
        copy.write(native.pg_truncator())


def flush_facility_source_links(session: Session) -> None:
    """Upsert queued source links with one COPY and one set-based statement.

    A link records how an agency entity was matched to a canonical facility.
    On conflict the original ``match_method`` and ``match_confidence`` are kept:
    a replay must not rewrite an explicit crosswalk as an agency-ID match. The
    entity id, status, and evidence are refreshed from the current release.
    """

    pending = session.info.pop(PENDING_LINKS_KEY, None)
    if not pending:
        return
    connection = session.connection()
    connection.execute(text(f"DROP TABLE IF EXISTS pg_temp.{LINK_TEMP_TABLE}"))
    connection.execute(
        text(
            f"CREATE TEMP TABLE {LINK_TEMP_TABLE} ("
            "id uuid, facility_id uuid, source_record_id uuid, source_entity_id text, "
            "match_method text, match_confidence text, match_status text, "
            "evidence jsonb) ON COMMIT DROP"
        )
    )
    cursor = connection.connection.dbapi_connection.cursor()
    try:
        with cursor.copy(
            f"COPY {LINK_TEMP_TABLE} "
            "(id, facility_id, source_record_id, source_entity_id, match_method, "
            "match_confidence, match_status, evidence) "
            "FROM STDIN WITH (FORMAT binary)"
        ) as writer:
            writer.write(native.pg_copy_header())
            for row in pending:
                writer.write(
                    native.pg_copy_row(
                        [
                            native.encode_uuid(native.uuid7().bytes),
                            native.encode_uuid(row["facility_id"].bytes),
                            native.encode_uuid(row["source_record_id"].bytes),
                            None
                            if row["source_entity_id"] is None
                            else native.encode_text(row["source_entity_id"]),
                            native.encode_text(row["match_method"]),
                            native.encode_text("1.000"),
                            native.encode_text(row["match_status"]),
                            native.jsonb_bytes(row["evidence"]),
                        ]
                    )
                )
            writer.write(native.pg_truncator())
    finally:
        cursor.close()

    session.execute(
        text(
            """
            INSERT INTO source.facility_source_links (
                id, facility_id, source_record_id, source_entity_id, match_method,
                match_confidence, match_status, evidence
            )
            SELECT id, facility_id, source_record_id, source_entity_id, match_method,
                   match_confidence::numeric(4,3), match_status, evidence
            FROM tmp_stage_links
            ON CONFLICT (facility_id, source_record_id) DO UPDATE SET
                source_entity_id = EXCLUDED.source_entity_id,
                match_status = EXCLUDED.match_status,
                evidence = EXCLUDED.evidence
            """
        )
    )


def flush_facility_locations(session: Session) -> None:
    """Insert queued locations with one COPY and one set-based statement.

    Precedence (which claim becomes current, whether an address is carried onto
    a coordinate-only enrichment row, and which earlier row is retired) is
    decided in the apply loop using its prefetched current location. This flush
    only persists those decisions. EWKB points are built natively, so no
    `WKTElement` string is parsed by PostGIS and no ORM instance is retained
    for the batch.
    """

    pending = session.info.pop(PENDING_LOCATIONS_KEY, None)
    if not pending:
        return
    connection = session.connection()
    connection.execute(text(f"DROP TABLE IF EXISTS pg_temp.{LOCATION_TEMP_TABLE}"))
    connection.execute(
        text(
            f"CREATE TEMP TABLE {LOCATION_TEMP_TABLE} ("
            "id uuid, facility_id uuid, source_record_id uuid, geom bytea, "
            "latitude text, longitude text, precision text, method text, "
            "address_text text, postal_code text, psgc_code text, "
            "review_status text, is_current boolean, valid_to text) ON COMMIT DROP"
        )
    )
    cursor = connection.connection.dbapi_connection.cursor()
    try:
        with cursor.copy(
            f"COPY {LOCATION_TEMP_TABLE} "
            "(id, facility_id, source_record_id, geom, latitude, longitude, precision, "
            "method, address_text, postal_code, psgc_code, review_status, is_current, valid_to) "
            "FROM STDIN WITH (FORMAT binary)"
        ) as writer:
            writer.write(native.pg_copy_header())
            for row in pending:
                text_fields: dict[str, bytes | None] = {}
                for column in (
                    "latitude",
                    "longitude",
                    "precision",
                    "method",
                    "address_text",
                    "postal_code",
                    "psgc_code",
                    "review_status",
                ):
                    value = row[column]
                    text_fields[column] = None if value is None else native.encode_text(str(value))
                writer.write(
                    native.pg_copy_row(
                        [
                            native.encode_uuid(row["id"].bytes),
                            native.encode_uuid(row["facility_id"].bytes),
                            native.encode_uuid(row["source_record_id"].bytes),
                            row["geom"],
                            text_fields["latitude"],
                            text_fields["longitude"],
                            text_fields["precision"],
                            text_fields["method"],
                            text_fields["address_text"],
                            text_fields["postal_code"],
                            text_fields["psgc_code"],
                            text_fields["review_status"],
                            native.encode_bool(row["is_current"]),
                            None
                            if row.get("valid_to") is None
                            else native.encode_text(row["valid_to"].isoformat()),
                        ]
                    )
                )
            writer.write(native.pg_truncator())
    finally:
        cursor.close()

    session.execute(
        text(
            """
            INSERT INTO core.facility_locations (
                id, facility_id, source_record_id, geom, latitude, longitude,
                precision, method, address_text, postal_code, psgc_code,
                review_status, is_current, valid_to
            )
            SELECT id, facility_id, source_record_id,
                   CASE WHEN geom IS NULL THEN NULL
                        ELSE ST_GeomFromEWKB(geom)::geography END,
                   latitude::numeric, longitude::numeric, precision, method,
                   address_text, postal_code, psgc_code, review_status, is_current,
                   valid_to::date
            FROM tmp_stage_locations
            """
        )
    )
    session.info.pop(QUEUED_LOCATIONS_KEY, None)


def flush_attribute_assertions(session: Session) -> None:
    """Insert batched assertion mappings collected by ``_add_assertion``."""

    pending = session.info.pop(PENDING_ASSERTIONS_KEY, None)
    if not pending:
        return
    for assertion in pending:
        assertion.setdefault("id", native.uuid7())
    _copy_mappings(
        session,
        table="core.attribute_assertions",
        columns=(
            "id",
            "facility_id",
            "attribute_name",
            "source_record_id",
            "source_field",
            "raw_value",
            "normalized_value",
            "transformation_version",
            "review_status",
        ),
        rows=pending,
    )


def flush_new_facilities_set(session: Session) -> None:
    """Insert queued new facilities with one COPY and one set-based statement."""

    pending = session.info.pop(PENDING_FACILITIES_KEY, None)
    if not pending:
        return
    text_columns = (
        "slug",
        "display_name",
        "official_name",
        "facility_type",
        "facility_subtype",
        "facility_kind",
        "inclusion_class",
        "ownership",
        "ownership_type",
        "operator_type",
        "access_conditions",
        "record_status",
        "publication_status",
        "updated_at",
    )
    connection = session.connection()
    connection.execute(text(f"DROP TABLE IF EXISTS pg_temp.{FACILITY_TEMP_TABLE}"))
    connection.execute(
        text(
            f"CREATE TEMP TABLE {FACILITY_TEMP_TABLE} ("
            "id uuid, " + " text, ".join(text_columns) + " text, "
            "is_synthetic boolean) ON COMMIT DROP"
        )
    )
    cursor = connection.connection.dbapi_connection.cursor()
    try:
        with cursor.copy(
            f"COPY {FACILITY_TEMP_TABLE} (id, {', '.join(text_columns)}, is_synthetic) "
            "FROM STDIN WITH (FORMAT binary)"
        ) as writer:
            writer.write(native.pg_copy_header())
            for row in pending:
                fields: list[bytes | None] = [native.encode_uuid(row["id"].bytes)]
                for column in text_columns:
                    value = row[column]
                    fields.append(None if value is None else native.encode_text(str(value)))
                fields.append(native.encode_bool(row["is_synthetic"]))
                writer.write(native.pg_copy_row(fields))
            writer.write(native.pg_truncator())
    finally:
        cursor.close()

    select_columns = ", ".join(
        column + "::timestamptz" if column == "updated_at" else column for column in text_columns
    )
    session.info.pop(QUEUED_FACILITIES_KEY, None)
    session.execute(
        text(
            f"""
            INSERT INTO core.facilities (
                id, {", ".join(text_columns)}, is_synthetic
            )
            SELECT id, {select_columns}, is_synthetic
            FROM {FACILITY_TEMP_TABLE}
            """
        )
    )


def _flush_new_facilities(session: Session, facilities: list[Facility]) -> None:
    """Insert a batch of new facilities before their child rows.

    SQLAlchemy's unit of work orders mappers by mapper name rather than by the
    database foreign-key graph, so without relationships ``AttributeAssertion``
    and the other children sort before ``Facility``. Flushing the facility batch
    first keeps the child inserts batched while making the FK order explicit.

    ``Session.flush(objects=...)`` is the supported way to flush a subset of
    pending objects. It is soft-deprecated in SQLAlchemy 2.1 but remains the
    only API that avoids either a per-row flush or model-wide relationship
    changes; the warning filter is deliberately scoped to this call.
    """

    if session.info.get(PENDING_FACILITIES_KEY):
        # Bulk path: rows were staged with binary COPY, so there is nothing for
        # the unit of work to flush for these transient objects.
        flush_new_facilities_set(session)
        facilities.clear()
        return
    if not facilities:
        return
    with warnings.catch_warnings():
        warnings.filterwarnings(
            "ignore",
            message=r"The `objects` parameter of `Session\.flush` is deprecated.*",
            category=SADeprecationWarning,
        )
        session.flush(objects=facilities)
    facilities.clear()
