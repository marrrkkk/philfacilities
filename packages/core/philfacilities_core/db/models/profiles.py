from __future__ import annotations

from ..base import (
    Base,
    Boolean,
    Date,
    Decimal,
    ForeignKey,
    Index,
    Integer,
    Mapped,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    date,
    mapped_column,
    uuid,
    uuid_pk,
)


class SchoolProfile(Base):
    __tablename__ = "profiles"
    __table_args__ = (
        UniqueConstraint("facility_id", "deped_school_id", name="uq_school_profile_facility_deped"),
        Index("ix_school_profiles_facility", "facility_id"),
        {"schema": "school"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    deped_school_id: Mapped[str | None] = mapped_column(String(40), index=True)
    sector: Mapped[str | None] = mapped_column(String(60))
    school_management: Mapped[str | None] = mapped_column(String(80))
    division: Mapped[str | None] = mapped_column(String(120))
    district: Mapped[str | None] = mapped_column(String(120))
    legislative_district: Mapped[str | None] = mapped_column(String(120))
    settlement_type: Mapped[str | None] = mapped_column(String(40))
    offering_classification: Mapped[str | None] = mapped_column(String(60))
    offers_es: Mapped[bool | None] = mapped_column(Boolean)
    offers_jhs: Mapped[bool | None] = mapped_column(Boolean)
    offers_shs: Mapped[bool | None] = mapped_column(Boolean)
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source.records.id", ondelete="SET NULL")
    )
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)


class HealthProfile(Base):
    __tablename__ = "profiles"
    __table_args__ = (
        Index("ix_health_profiles_facility", "facility_id"),
        {"schema": "health"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    doh_facility_id: Mapped[str | None] = mapped_column(String(80), index=True)
    facility_major_type: Mapped[str | None] = mapped_column(String(120))
    facility_type_detail: Mapped[str | None] = mapped_column(String(120))
    facility_category: Mapped[str | None] = mapped_column(String(120))
    ownership_subclassification: Mapped[str | None] = mapped_column(String(120))
    licensing_status: Mapped[str | None] = mapped_column(String(80))
    bed_capacity: Mapped[int | None] = mapped_column(Integer)
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source.records.id", ondelete="SET NULL")
    )
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)


class UtilityProfile(Base):
    __tablename__ = "profiles"
    __table_args__ = (
        UniqueConstraint(
            "facility_id", "doe_facility_code", name="uq_utility_profile_facility_code"
        ),
        Index("ix_utility_profiles_facility", "facility_id"),
        {"schema": "utility"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    doe_facility_code: Mapped[str | None] = mapped_column(String(120), index=True)
    resource_type: Mapped[str | None] = mapped_column(String(80))
    technology_type: Mapped[str | None] = mapped_column(String(160))
    connection_type: Mapped[str | None] = mapped_column(String(40))
    grid: Mapped[str | None] = mapped_column(String(40))
    owner_type: Mapped[str | None] = mapped_column(String(80))
    installed_mw: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    dependable_mw: Mapped[Decimal | None] = mapped_column(Numeric(12, 2))
    number_of_units: Mapped[int | None] = mapped_column(Integer)
    date_commissioned: Mapped[str | None] = mapped_column(String(160))
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source.records.id", ondelete="SET NULL")
    )
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)


class HealthLicense(Base):
    __tablename__ = "licenses"
    __table_args__ = (
        UniqueConstraint(
            "facility_id", "license_number", "source_record_id", name="uq_health_license_source"
        ),
        Index("ix_health_licenses_facility", "facility_id"),
        {"schema": "health"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    issuing_authority: Mapped[str | None] = mapped_column(String(120))
    license_number: Mapped[str | None] = mapped_column(String(120))
    license_type: Mapped[str | None] = mapped_column(String(120))
    source_status: Mapped[str | None] = mapped_column(String(80))
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source.records.id", ondelete="SET NULL")
    )


class HealthAccreditation(Base):
    __tablename__ = "accreditations"
    __table_args__ = (
        UniqueConstraint(
            "facility_id",
            "provider_category",
            "accreditation_category",
            "valid_until",
            "source_record_id",
            name="uq_health_accreditation_source",
        ),
        Index("ix_health_accreditations_facility", "facility_id"),
        {"schema": "health"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    authority: Mapped[str] = mapped_column(String(120), nullable=False)
    provider_category: Mapped[str] = mapped_column(String(120), nullable=False)
    benefit_package: Mapped[str | None] = mapped_column(String(120))
    accreditation_category: Mapped[str | None] = mapped_column(String(120))
    bed_count: Mapped[int | None] = mapped_column(Integer)
    sector_code: Mapped[str | None] = mapped_column(String(20))
    source_status: Mapped[str | None] = mapped_column(String(80))
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_until: Mapped[date | None] = mapped_column(Date)
    source_as_of: Mapped[date | None] = mapped_column(Date)
    telephone: Mapped[str | None] = mapped_column(String(160))
    email: Mapped[str | None] = mapped_column(String(200))
    street_address: Mapped[str | None] = mapped_column(Text)
    municipality: Mapped[str | None] = mapped_column(String(120))
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source.records.id", ondelete="SET NULL")
    )
    page_reference: Mapped[str | None] = mapped_column(String(80))
