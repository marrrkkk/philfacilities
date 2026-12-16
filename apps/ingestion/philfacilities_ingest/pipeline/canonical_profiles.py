"""Typed-profile apply helpers for canonical writes.

Extracted from ``canonical_apply``: facility functions, school/health/utility
typed profiles, and health license/accreditation rows. ``canonical_apply``
re-exports every name here so existing imports from that module keep working
unchanged. This module must not import ``canonical_apply`` or ``canonical``.
"""

from __future__ import annotations

from decimal import Decimal

from philfacilities_core.db.models import (
    Facility,
    FacilityFunction,
    HealthAccreditation,
    HealthLicense,
    HealthProfile,
    SchoolProfile,
    SourceRecord,
    UtilityProfile,
)
from philfacilities_core.domain.taxonomy import (
    CATEGORY_PRIMARY_FUNCTIONS,
    DESIGNATION_STATUS_UNKNOWN,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

import philfacilities_ingest.native as native
from philfacilities_ingest.contracts import (
    FacilityCandidate,
    FunctionData,
)
from philfacilities_ingest.pipeline.canonical_flush import (
    _queue_domain_profile,
    _sync_queued_domain,
)
from philfacilities_ingest.pipeline.canonical_identity import (
    _add_assertion,
    _is_unset,
)
from philfacilities_ingest.pipeline.release_rollback import (
    FacilityUpdatePrefetch,
)
from philfacilities_ingest.pipeline.stats import (
    IngestStats,
)


def _apply_facility_functions(
    session: Session,
    *,
    facility: Facility,
    candidate: FacilityCandidate,
    record: SourceRecord,
    parser_version: str,
    stats: IngestStats,
    assertion_keys: set[tuple[str, str]],
    created: bool,
    record_is_new: bool,
) -> None:
    functions = candidate.functions
    if not functions:
        # The source classified the facility but recorded no function. For
        # categories with one unambiguous primary function, derive it from
        # the category the source record asserts; designation stays "unknown"
        # so the row reads as derived, not source-listed.
        primary = CATEGORY_PRIMARY_FUNCTIONS.get(candidate.facility_type)
        if primary is not None:
            functions = [
                FunctionData(
                    function_code=primary,
                    designation_status=DESIGNATION_STATUS_UNKNOWN,
                    evidence={"derived_from": f"facility_type={candidate.facility_type}"},
                )
            ]
    for function in functions:
        existing_function = (
            None
            if created or record_is_new
            else session.scalars(
                select(FacilityFunction).where(
                    FacilityFunction.facility_id == facility.id,
                    FacilityFunction.function_code == function.function_code,
                    FacilityFunction.source_record_id == record.id,
                )
            ).first()
        )
        if existing_function is None:
            session.add(
                FacilityFunction(
                    facility_id=facility.id,
                    function_code=function.function_code,
                    source_record_id=record.id,
                    source_value=function.source_value,
                    valid_from=function.valid_from,
                    valid_to=function.valid_to,
                    capacity_value=(
                        Decimal(str(function.capacity_value))
                        if function.capacity_value is not None
                        else None
                    ),
                    capacity_unit=function.capacity_unit,
                    designation_status=function.designation_status,
                    evidence=function.evidence,
                )
            )
            stats["functions"] += 1
            _add_assertion(
                session,
                facility_id=facility.id,
                source_record_id=record.id,
                attribute="function_code",
                raw_value=function.source_value or function.function_code,
                normalized_value=function.function_code,
                version=parser_version,
                existing=assertion_keys,
            )


def _apply_school_profile(
    session: Session,
    *,
    facility: Facility,
    candidate: FacilityCandidate,
    record: SourceRecord,
    parser_version: str,
    assertion_keys: set[tuple[str, str]],
    created: bool,
    protect_public: bool,
    bulk_facilities: bool,
    update_prefetch: FacilityUpdatePrefetch | None,
) -> None:
    if candidate.school:
        school = candidate.school
        # School profiles are keyed by facility and DepEd ID, not by source
        # record, so a new record can still match an existing profile.
        profile = None
        if not created:
            if update_prefetch is not None:
                profile = update_prefetch.school_profile(facility.id, school.deped_school_id)
            else:
                profile = session.scalars(
                    select(SchoolProfile).where(
                        SchoolProfile.facility_id == facility.id,
                        SchoolProfile.deped_school_id == school.deped_school_id,
                    )
                ).first()
        if profile is None and not protect_public:
            profile = SchoolProfile(
                id=native.uuid7() if bulk_facilities else None,
                facility_id=facility.id,
                deped_school_id=school.deped_school_id,
                source_record_id=record.id,
            )
            if bulk_facilities:
                _queue_domain_profile(session, "school", profile)
            else:
                session.add(profile)
            if update_prefetch is not None:
                update_prefetch.remember_school_profile(profile)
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
        ):
            value = getattr(school, attribute)
            if value is not None:
                # An enrichment release fills a missing school attribute. The
                # profile's original source record keeps ownership of values it
                # already supplied.
                if (
                    profile is not None
                    and not protect_public
                    and (not candidate.enrichment_only or _is_unset(getattr(profile, attribute)))
                ):
                    setattr(profile, attribute, value)
                _add_assertion(
                    session,
                    facility_id=facility.id,
                    source_record_id=record.id,
                    attribute=f"school.{attribute}",
                    raw_value=value,
                    normalized_value=value,
                    version=parser_version,
                    existing=assertion_keys,
                    source_field=attribute,
                )
        if profile is not None and not protect_public and not candidate.enrichment_only:
            profile.source_record_id = record.id
        if profile is not None and bulk_facilities:
            _sync_queued_domain(session, "school", profile)
        if school.deped_school_id:
            _add_assertion(
                session,
                facility_id=facility.id,
                source_record_id=record.id,
                attribute="deped_school_id",
                raw_value=school.deped_school_id,
                normalized_value=school.deped_school_id,
                version=parser_version,
                existing=assertion_keys,
            )


def _apply_health_profile(
    session: Session,
    *,
    facility: Facility,
    candidate: FacilityCandidate,
    record: SourceRecord,
    parser_version: str,
    assertion_keys: set[tuple[str, str]],
    created: bool,
    protect_public: bool,
    bulk_facilities: bool,
    update_prefetch: FacilityUpdatePrefetch | None,
) -> None:
    if candidate.health:
        health = candidate.health
        # Health profiles are keyed by facility and DOH ID, not by source
        # record, so a new record can still match an existing profile.
        profile = None
        if not created:
            if update_prefetch is not None:
                profile = update_prefetch.health_profile(facility.id, health.doh_facility_id)
            else:
                profile = session.scalars(
                    select(HealthProfile).where(
                        HealthProfile.facility_id == facility.id,
                        HealthProfile.doh_facility_id == health.doh_facility_id,
                    )
                ).first()
        if profile is None and not protect_public:
            profile = HealthProfile(
                id=native.uuid7() if bulk_facilities else None,
                facility_id=facility.id,
                doh_facility_id=health.doh_facility_id,
                source_record_id=record.id,
            )
            if bulk_facilities:
                _queue_domain_profile(session, "health", profile)
            else:
                session.add(profile)
            if update_prefetch is not None:
                update_prefetch.remember_health_profile(profile)
        for attribute in (
            "facility_major_type",
            "facility_type_detail",
            "facility_category",
            "ownership_subclassification",
            "licensing_status",
            "bed_capacity",
        ):
            value = getattr(health, attribute)
            if value is not None:
                # An enrichment release fills a missing profile value but keeps
                # the source record that established an existing one.
                if (
                    profile is not None
                    and not protect_public
                    and (not candidate.enrichment_only or _is_unset(getattr(profile, attribute)))
                ):
                    setattr(profile, attribute, value)
                _add_assertion(
                    session,
                    facility_id=facility.id,
                    source_record_id=record.id,
                    attribute=f"health.{attribute}",
                    raw_value=value,
                    normalized_value=value,
                    version=parser_version,
                    existing=assertion_keys,
                    source_field=attribute,
                )
        if profile is not None and not protect_public and not candidate.enrichment_only:
            profile.source_record_id = record.id
        if profile is not None and bulk_facilities:
            _sync_queued_domain(session, "health", profile)
        if health.doh_facility_id:
            _add_assertion(
                session,
                facility_id=facility.id,
                source_record_id=record.id,
                attribute="doh_facility_id",
                raw_value=health.doh_facility_id,
                normalized_value=health.doh_facility_id,
                version=parser_version,
                existing=assertion_keys,
            )


def _apply_utility_profile(
    session: Session,
    *,
    facility: Facility,
    candidate: FacilityCandidate,
    record: SourceRecord,
    parser_version: str,
    assertion_keys: set[tuple[str, str]],
    created: bool,
    protect_public: bool,
    bulk_facilities: bool,
) -> None:
    if candidate.utility:
        utility = candidate.utility
        # Utility profiles are keyed by facility and DOE facility code, not by
        # source record, so a replayed release still matches the same profile.
        profile = None
        if not created:
            profile = session.scalars(
                select(UtilityProfile).where(
                    UtilityProfile.facility_id == facility.id,
                    UtilityProfile.doe_facility_code == utility.doe_facility_code,
                )
            ).first()
        if profile is None and not protect_public:
            profile = UtilityProfile(
                id=native.uuid7() if bulk_facilities else None,
                facility_id=facility.id,
                doe_facility_code=utility.doe_facility_code,
                source_record_id=record.id,
            )
            if bulk_facilities:
                _queue_domain_profile(session, "utility", profile)
            else:
                session.add(profile)
        for attribute in (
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
            value = getattr(utility, attribute)
            if value is not None:
                if profile is not None and not protect_public:
                    setattr(profile, attribute, value)
                _add_assertion(
                    session,
                    facility_id=facility.id,
                    source_record_id=record.id,
                    attribute=f"utility.{attribute}",
                    raw_value=value,
                    normalized_value=value,
                    version=parser_version,
                    existing=assertion_keys,
                    source_field=attribute,
                )
        if profile is not None and not protect_public:
            profile.source_record_id = record.id
        if profile is not None and bulk_facilities:
            _sync_queued_domain(session, "utility", profile)
        if utility.doe_facility_code:
            _add_assertion(
                session,
                facility_id=facility.id,
                source_record_id=record.id,
                attribute="utility.doe_facility_code",
                raw_value=utility.doe_facility_code,
                normalized_value=utility.doe_facility_code,
                version=parser_version,
                existing=assertion_keys,
            )


def _apply_health_regulatory_rows(
    session: Session,
    *,
    facility: Facility,
    candidate: FacilityCandidate,
    record: SourceRecord,
    bulk_facilities: bool,
    created: bool,
    record_is_new: bool,
    stats: IngestStats,
) -> None:
    for license_data in candidate.licenses:
        exists = (
            None
            if bulk_facilities or created or record_is_new
            else session.scalars(
                select(HealthLicense.id).where(
                    HealthLicense.facility_id == facility.id,
                    HealthLicense.license_number == license_data.license_number,
                    HealthLicense.source_record_id == record.id,
                )
            ).first()
        )
        if exists is None:
            license_row = HealthLicense(
                id=native.uuid7() if bulk_facilities else None,
                facility_id=facility.id,
                issuing_authority=license_data.issuing_authority,
                license_number=license_data.license_number,
                license_type=license_data.license_type,
                source_status=license_data.source_status,
                valid_from=license_data.valid_from,
                valid_until=license_data.valid_until,
                source_record_id=record.id,
            )
            if bulk_facilities:
                _queue_domain_profile(session, "licenses", license_row)
            else:
                session.add(license_row)
            stats["licenses"] += 1

    for accreditation in candidate.accreditations:
        exists = (
            None
            if bulk_facilities or created or record_is_new
            else session.scalars(
                select(HealthAccreditation.id).where(
                    HealthAccreditation.facility_id == facility.id,
                    HealthAccreditation.source_record_id == record.id,
                    HealthAccreditation.provider_category == accreditation.provider_category,
                    HealthAccreditation.accreditation_category
                    == accreditation.accreditation_category,
                    HealthAccreditation.valid_until == accreditation.valid_until,
                )
            ).first()
        )
        if exists is None:
            accreditation_row = HealthAccreditation(
                id=native.uuid7() if bulk_facilities else None,
                facility_id=facility.id,
                authority=accreditation.authority,
                provider_category=accreditation.provider_category,
                benefit_package=accreditation.benefit_package,
                accreditation_category=accreditation.accreditation_category,
                bed_count=accreditation.bed_count,
                sector_code=accreditation.sector_code,
                source_status=accreditation.source_status,
                valid_from=accreditation.valid_from,
                valid_until=accreditation.valid_until,
                source_as_of=accreditation.source_as_of,
                telephone=accreditation.telephone,
                email=accreditation.email,
                street_address=accreditation.street_address,
                municipality=accreditation.municipality,
                source_record_id=record.id,
                page_reference=accreditation.page_reference,
            )
            if bulk_facilities:
                _queue_domain_profile(session, "accreditations", accreditation_row)
            else:
                session.add(accreditation_row)
            stats["accreditations"] += 1
