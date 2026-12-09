"""Queued bulk-row sync helpers and typed-profile flush for canonical writes.

Extracted from ``canonical_flush``: ``DOMAIN_SPECS`` and the staging keys
the queued helpers read, ``_queue_domain_profile``,
``flush_typed_domain_profiles``, and the ``_sync_queued_*`` helpers that
copy in-memory mutations into queued bulk rows. ``canonical_flush``
re-exports every name here so existing imports from that module keep
working unchanged. This module must not import ``canonical_flush``.
"""

from __future__ import annotations

from typing import Any

from philfacilities_core.db.models import (
    Facility,
    FacilityLocation,
)
from sqlalchemy import text
from sqlalchemy.orm import Session

import philfacilities_ingest.native as native

QUEUED_LOCATIONS_KEY = "philfacilities_queued_locations_by_id"
QUEUED_FACILITIES_KEY = "philfacilities_queued_facilities_by_id"
PENDING_DOMAIN_KEY = "philfacilities_pending_domain"
QUEUED_DOMAIN_KEY = "philfacilities_queued_domain_by_id"

# Typed domain profiles are keyed by facility plus the agency's own identifier,
# not by source record. The set-based flush mirrors those natural keys so a
# replayed release updates the same profile instead of duplicating it.
DOMAIN_SPECS = {
    "school": {
        "table": "school.profiles",
        "key": "deped_school_id",
        "columns": (
            "facility_id",
            "deped_school_id",
            "sector",
            "school_management",
            "division",
            "district",
            "legislative_district",
            "settlement_type",
            "offering_classification",
            "offers_es",
            "offers_jhs",
            "offers_shs",
            "source_record_id",
        ),
        "types": {
            "facility_id": "uuid",
            "source_record_id": "uuid",
            "offers_es": "boolean",
            "offers_jhs": "boolean",
            "offers_shs": "boolean",
        },
        "conflict": ("facility_id", "deped_school_id"),
    },
    "health": {
        "table": "health.profiles",
        "key": "doh_facility_id",
        "columns": (
            "facility_id",
            "doh_facility_id",
            "facility_major_type",
            "facility_type_detail",
            "facility_category",
            "ownership_subclassification",
            "licensing_status",
            "bed_capacity",
            "source_record_id",
        ),
        "types": {
            "facility_id": "uuid",
            "source_record_id": "uuid",
            "bed_capacity": "integer",
        },
        # No unique constraint on (facility_id, doh_facility_id); in-batch
        # duplicate prevention is handled by the profile prefetch cache.
        "conflict": None,
    },
    "utility": {
        "table": "utility.profiles",
        "key": "doe_facility_code",
        "columns": (
            "facility_id",
            "doe_facility_code",
            "resource_type",
            "technology_type",
            "connection_type",
            "grid",
            "owner_type",
            "installed_mw",
            "dependable_mw",
            "number_of_units",
            "date_commissioned",
            "source_record_id",
        ),
        "types": {
            "facility_id": "uuid",
            "source_record_id": "uuid",
            "installed_mw": "numeric",
            "dependable_mw": "numeric",
            "number_of_units": "integer",
        },
        "conflict": ("facility_id", "doe_facility_code"),
    },
    "licenses": {
        "table": "health.licenses",
        "columns": (
            "facility_id",
            "issuing_authority",
            "license_number",
            "license_type",
            "source_status",
            "valid_from",
            "valid_until",
            "source_record_id",
        ),
        "types": {
            "facility_id": "uuid",
            "source_record_id": "uuid",
            "valid_from": "date",
            "valid_until": "date",
        },
        "conflict": ("facility_id", "license_number", "source_record_id"),
        # The old path only inserts: an existing claim is never rewritten.
        "do_nothing": True,
    },
    "accreditations": {
        "table": "health.accreditations",
        "columns": (
            "facility_id",
            "authority",
            "provider_category",
            "benefit_package",
            "accreditation_category",
            "bed_count",
            "sector_code",
            "source_status",
            "valid_from",
            "valid_until",
            "source_as_of",
            "telephone",
            "email",
            "street_address",
            "municipality",
            "source_record_id",
            "page_reference",
        ),
        "types": {
            "facility_id": "uuid",
            "source_record_id": "uuid",
            "bed_count": "integer",
            "valid_from": "date",
            "valid_until": "date",
            "source_as_of": "date",
        },
        "conflict": (
            "facility_id",
            "provider_category",
            "accreditation_category",
            "valid_until",
            "source_record_id",
        ),
        "do_nothing": True,
    },
}


def _queue_domain_profile(session: Session, domain: str, profile: Any) -> None:
    spec = DOMAIN_SPECS[domain]
    row = {
        "domain": domain,
        "values": {
            "id": profile.id,
            **{column: getattr(profile, column) for column in spec["columns"]},
        },
    }
    session.info.setdefault(PENDING_DOMAIN_KEY, []).append(row)
    session.info.setdefault(QUEUED_DOMAIN_KEY, {})[(domain, profile.id)] = row


def _sync_queued_domain(session: Session, domain: str, profile: Any) -> None:
    row = session.info.get(QUEUED_DOMAIN_KEY, {}).get((domain, profile.id))
    if row is None:
        return
    for column in DOMAIN_SPECS[domain]["columns"]:
        row["values"][column] = getattr(profile, column)


def _sync_queued_location(session: Session, location: FacilityLocation) -> None:
    """Copy in-memory precedence changes into a queued bulk location row."""

    queued = session.info.get(QUEUED_LOCATIONS_KEY, {}).get(location.id)
    if queued is None:
        return
    queued.update(
        {
            "latitude": location.latitude,
            "longitude": location.longitude,
            "precision": location.precision,
            "method": location.method,
            "address_text": location.address_text,
            "postal_code": location.postal_code,
            "psgc_code": location.psgc_code,
            "review_status": location.review_status,
            "is_current": location.is_current,
            "valid_to": location.valid_to,
            "geom": (
                native.ewkb_point(float(location.longitude), float(location.latitude))
                if location.latitude is not None and location.longitude is not None
                else None
            ),
        }
    )


def _sync_queued_facility(session: Session, facility: Facility) -> None:
    """Copy in-memory canonical mutations into a queued bulk facility row."""

    queued = session.info.get(QUEUED_FACILITIES_KEY, {}).get(facility.id)
    if queued is None:
        return
    for column in (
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
        "is_synthetic",
        "updated_at",
    ):
        queued[column] = getattr(facility, column)


def flush_typed_domain_profiles(session: Session) -> None:
    """Upsert queued school/health/utility profiles with one COPY per table."""

    pending = session.info.pop(PENDING_DOMAIN_KEY, None)
    if not pending:
        session.info.pop(QUEUED_DOMAIN_KEY, None)
        return
    grouped: dict[str, list[dict[str, Any]]] = {}
    for row in pending:
        grouped.setdefault(row["domain"], []).append(row["values"])
    connection = session.connection()
    for domain, rows in grouped.items():
        spec = DOMAIN_SPECS[domain]
        columns = spec["columns"]
        temp_table = f"tmp_stage_{domain}_profiles"
        connection.execute(text(f"DROP TABLE IF EXISTS pg_temp.{temp_table}"))
        connection.execute(
            text(
                f"CREATE TEMP TABLE {temp_table} (id text, "
                + ", ".join(f"{column} text" for column in columns)
                + ") ON COMMIT DROP"
            )
        )
        cursor = connection.connection.dbapi_connection.cursor()
        try:
            with cursor.copy(
                f"COPY {temp_table} (id, {', '.join(columns)}) FROM STDIN WITH (FORMAT binary)"
            ) as writer:
                writer.write(native.pg_copy_header())
                for values in rows:
                    fields = []
                    for column in ("id", *columns):
                        value = values[column]
                        if value is None:
                            fields.append(None)
                        elif isinstance(value, bool):
                            fields.append(native.encode_text("true" if value else "false"))
                        else:
                            fields.append(native.encode_text(str(value)))
                    writer.write(native.pg_copy_row(fields))
                writer.write(native.pg_truncator())
        finally:
            cursor.close()

        typed_columns = ", ".join(
            ("id::uuid" if column == "id" else f"{column}::{spec['types'].get(column, 'text')}")
            for column in ("id", *columns)
        )
        if spec["conflict"] is None or spec.get("do_nothing"):
            conflict_clause = "ON CONFLICT DO NOTHING"
        else:
            conflict = ", ".join(spec["conflict"])
            updatable = [column for column in columns if column not in spec["conflict"]]
            assignments = ", ".join(f"{column} = EXCLUDED.{column}" for column in updatable)
            conflict_clause = f"ON CONFLICT ({conflict}) DO UPDATE SET {assignments}"
        session.execute(
            text(
                f"""
                INSERT INTO {spec["table"]} (id, {", ".join(columns)})
                SELECT {typed_columns} FROM {temp_table}
                {conflict_clause}
                """
            )
        )
    session.info.pop(QUEUED_DOMAIN_KEY, None)
