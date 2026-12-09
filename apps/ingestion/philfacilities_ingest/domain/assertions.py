"""Backfill source-linked field claims without re-acquiring source files.

The ingestion pipeline writes an assertion for every field a source row
supplies. Older releases were ingested before that behaviour existed, but their
child rows already retain the exact ``source_record_id`` that supplied each
value. This module reconstructs only those exact claims: locations, functions,
services, roles, and school/health/utility profile fields. It deliberately does not
guess which source supplied a facility-level field when several sources could
have done so.
"""

from __future__ import annotations

import uuid
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

from philfacilities_core.db.models import (
    AttributeAssertion,
    FacilityFunction,
    FacilityLocation,
    HealthProfile,
    SchoolProfile,
    UtilityProfile,
)
from sqlalchemy import select, text
from sqlalchemy.orm import Session

import philfacilities_ingest.native as native
from philfacilities_ingest.pipeline.bulk_copy import (
    stage_rows,
)

BACKFILL_VERSION = "assertion-backfill-v1"
ASSERTION_TEMP_TABLE = "tmp_backfill_assertions"
ASSERTION_COLUMNS = (
    "id",
    "facility_id",
    "source_record_id",
    "attribute_name",
    "source_field",
    "raw_value",
    "normalized_value",
    "transformation_version",
    "review_status",
)

LOCATION_ATTRIBUTES = (
    "location.latitude",
    "location.longitude",
    "location.precision",
    "location.method",
    "location.address_text",
    "psgc_code",
)
FUNCTION_ATTRIBUTES = ("function_code",)
SERVICE_ATTRIBUTES = ("service_code",)
ROLE_ATTRIBUTES = ("role_type", "role_entity_name")
SCHOOL_ATTRIBUTES = (
    "school.sector",
    "school.school_management",
    "school.division",
    "school.district",
    "school.legislative_district",
    "school.settlement_type",
    "school.offering_classification",
    "school.offers_es",
    "school.offers_jhs",
    "school.offers_shs",
    "deped_school_id",
)
HEALTH_ATTRIBUTES = (
    "health.facility_major_type",
    "health.facility_type_detail",
    "health.facility_category",
    "health.ownership_subclassification",
    "health.licensing_status",
    "health.bed_capacity",
    "doh_facility_id",
)
UTILITY_ATTRIBUTES = (
    "utility.doe_facility_code",
    "utility.resource_type",
    "utility.technology_type",
    "utility.connection_type",
    "utility.grid",
    "utility.owner_type",
    "utility.installed_mw",
    "utility.dependable_mw",
    "utility.number_of_units",
    "utility.date_commissioned",
)
ALL_ATTRIBUTES = (
    *LOCATION_ATTRIBUTES,
    *FUNCTION_ATTRIBUTES,
    *SERVICE_ATTRIBUTES,
    *ROLE_ATTRIBUTES,
    *SCHOOL_ATTRIBUTES,
    *HEALTH_ATTRIBUTES,
    *UTILITY_ATTRIBUTES,
)


@dataclass
class AssertionBackfillStats:
    examined: int = 0
    created: int = 0
    skipped_existing: int = 0
    by_attribute: Counter[str] = field(default_factory=Counter)

    def as_dict(self) -> dict[str, Any]:
        return {
            "examined": self.examined,
            "created": self.created,
            "skipped_existing": self.skipped_existing,
            "by_attribute": dict(sorted(self.by_attribute.items())),
            "version": BACKFILL_VERSION,
        }


def _value(value: Any) -> str | None:
    if value is None:
        return None
    text = str(value)
    if not text.strip() or text.strip().lower() == "unknown":
        return None
    return text


def _existing_claim_keys(session: Session) -> set[tuple[uuid.UUID, uuid.UUID, str, str]]:
    rows = session.execute(
        select(
            AttributeAssertion.facility_id,
            AttributeAssertion.source_record_id,
            AttributeAssertion.attribute_name,
            AttributeAssertion.normalized_value,
        ).where(AttributeAssertion.attribute_name.in_(ALL_ATTRIBUTES))
    ).all()
    return {
        (facility_id, source_record_id, attribute, normalized_value or "")
        for facility_id, source_record_id, attribute, normalized_value in rows
    }


def _add(
    session: Session,
    stats: AssertionBackfillStats,
    existing: set[tuple[uuid.UUID, uuid.UUID, str, str]],
    *,
    facility_id: uuid.UUID,
    source_record_id: uuid.UUID,
    attribute: str,
    raw_value: Any,
    normalized_value: Any,
    source_field: str | None = None,
    review_status: str = "source_supplied",
) -> None:
    normalized = _value(normalized_value)
    if normalized is None:
        return
    stats.examined += 1
    key = (facility_id, source_record_id, attribute, normalized)
    if key in existing:
        stats.skipped_existing += 1
        return
    existing.add(key)
    session.info.setdefault("backfill_claims", []).append(
        {
            "id": native.uuid7(),
            "facility_id": facility_id,
            "source_record_id": source_record_id,
            "attribute_name": attribute,
            "source_field": source_field or attribute,
            "raw_value": None if raw_value is None else str(raw_value),
            "normalized_value": normalized,
            "transformation_version": BACKFILL_VERSION,
            "review_status": review_status,
        }
    )
    stats.created += 1
    stats.by_attribute[attribute] += 1


def _flush_claims(session: Session) -> None:
    pending = session.info.pop("backfill_claims", [])
    if not pending:
        return
    stage_rows(
        session,
        temp_table=ASSERTION_TEMP_TABLE,
        columns=ASSERTION_COLUMNS,
        rows=pending,
    )
    session.execute(
        text(
            f"""
            INSERT INTO core.attribute_assertions (
                id, facility_id, source_record_id, attribute_name, source_field,
                raw_value, normalized_value, transformation_version, review_status
            )
            SELECT id::uuid, facility_id::uuid, source_record_id::uuid,
                   attribute_name, source_field, raw_value, normalized_value,
                   transformation_version, review_status
            FROM {ASSERTION_TEMP_TABLE}
            """
        )
    )


def backfill_assertions(session: Session) -> AssertionBackfillStats:
    """Insert exact source-linked claims already represented by child rows.

    The operation is idempotent for the attributes it manages: an identical
    facility/source-record/attribute/value claim is not inserted twice.
    """

    stats = AssertionBackfillStats()
    existing = _existing_claim_keys(session)

    for row in session.scalars(
        select(FacilityLocation).where(
            FacilityLocation.is_current.is_(True),
            FacilityLocation.source_record_id.is_not(None),
        )
    ):
        assert row.source_record_id is not None
        values = (
            ("location.latitude", row.latitude, row.latitude),
            ("location.longitude", row.longitude, row.longitude),
            ("location.precision", row.precision, row.precision),
            ("location.method", row.method, row.method),
            ("location.address_text", row.address_text, row.address_text),
            ("psgc_code", row.psgc_code, row.psgc_code),
        )
        for attribute, raw_value, normalized_value in values:
            _add(
                session,
                stats,
                existing,
                facility_id=row.facility_id,
                source_record_id=row.source_record_id,
                attribute=attribute,
                raw_value=raw_value,
                normalized_value=normalized_value,
            )

    for row in session.scalars(
        select(FacilityFunction).where(FacilityFunction.source_record_id.is_not(None))
    ):
        assert row.source_record_id is not None
        _add(
            session,
            stats,
            existing,
            facility_id=row.facility_id,
            source_record_id=row.source_record_id,
            attribute="function_code",
            raw_value=row.source_value or row.function_code,
            normalized_value=row.function_code,
            source_field="function_code",
        )

    for row in session.scalars(
        select(SchoolProfile).where(SchoolProfile.source_record_id.is_not(None))
    ):
        assert row.source_record_id is not None
        for attribute in (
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
            "deped_school_id",
        ):
            value = getattr(row, attribute)
            _add(
                session,
                stats,
                existing,
                facility_id=row.facility_id,
                source_record_id=row.source_record_id,
                attribute=(
                    "deped_school_id" if attribute == "deped_school_id" else f"school.{attribute}"
                ),
                raw_value=value,
                normalized_value=value,
                source_field=attribute,
            )

    for row in session.scalars(
        select(HealthProfile).where(HealthProfile.source_record_id.is_not(None))
    ):
        assert row.source_record_id is not None
        for attribute in (
            "facility_major_type",
            "facility_type_detail",
            "facility_category",
            "ownership_subclassification",
            "licensing_status",
            "bed_capacity",
            "doh_facility_id",
        ):
            value = getattr(row, attribute)
            _add(
                session,
                stats,
                existing,
                facility_id=row.facility_id,
                source_record_id=row.source_record_id,
                attribute=(
                    "doh_facility_id" if attribute == "doh_facility_id" else f"health.{attribute}"
                ),
                raw_value=value,
                normalized_value=value,
                source_field=attribute,
            )

    for row in session.scalars(
        select(UtilityProfile).where(UtilityProfile.source_record_id.is_not(None))
    ):
        assert row.source_record_id is not None
        for attribute in (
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
        ):
            value = getattr(row, attribute)
            _add(
                session,
                stats,
                existing,
                facility_id=row.facility_id,
                source_record_id=row.source_record_id,
                attribute=f"utility.{attribute}",
                raw_value=value,
                normalized_value=value,
                source_field=attribute,
            )

    if stats.created:
        _flush_claims(session)
        session.flush()
    return stats
