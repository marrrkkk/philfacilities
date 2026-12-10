from __future__ import annotations

from ...domain.taxonomy import (
    DESIGNATION_STATUSES,
    FACILITY_CATEGORIES,
    FACILITY_SUBTYPES,
    FUNCTION_CODES,
    OPERATOR_TYPES,
    OWNERSHIP_TYPES,
    RECORD_STATUSES,
    RELATIONSHIP_TYPES,
)
from ..base import (
    JSONB,
    Any,
    Base,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    Decimal,
    ForeignKey,
    Geography,
    Index,
    Mapped,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    _default_inclusion_class,
    created_at,
    date,
    datetime,
    desc,
    func,
    mapped_column,
    text,
    uuid,
    uuid7_pk,
    uuid_pk,
)


class Facility(Base):
    __tablename__ = "facilities"
    __table_args__ = (
        Index(
            "ix_core_facilities_display_name_trgm",
            "display_name",
            postgresql_using="gin",
            postgresql_ops={"display_name": "gin_trgm_ops"},
        ),
        Index(
            "ix_core_facilities_official_name_trgm",
            "official_name",
            postgresql_using="gin",
            postgresql_ops={"official_name": "gin_trgm_ops"},
        ),
        Index("ix_core_facilities_type", "facility_type"),
        Index("ix_core_facilities_publication", "publication_status"),
        Index(
            "ix_core_facilities_public_feed",
            "publication_status",
            desc("updated_at"),
            desc("id"),
        ),
        Index(
            "ix_core_facilities_updated_feed",
            desc("updated_at"),
            desc("id"),
        ),
        Index("ix_core_facilities_inclusion", "inclusion_class"),
        Index("ix_core_facilities_ownership_type", "ownership_type"),
        CheckConstraint(
            "facility_kind IN ('facility', 'site', 'building', 'facility_unit', "
            "'infrastructure_asset', 'project')",
            name="facility_kind_allowed",
        ),
        CheckConstraint(
            "inclusion_class IN ('GOVERNMENT_FACILITY', 'PRIVATE_PUBLIC_SERVICE_PROVIDER', "
            "'PUBLIC_ACCESS_VENUE', 'DISCOVERY_CANDIDATE')",
            name="inclusion_class_allowed",
        ),
        CheckConstraint(
            "facility_type IN ({})".format(
                ", ".join(f"'{value}'" for value in FACILITY_CATEGORIES)
            ),
            name="facility_type_allowed",
        ),
        CheckConstraint(
            "ownership_type IN ({})".format(", ".join(f"'{value}'" for value in OWNERSHIP_TYPES)),
            name="ownership_type_allowed",
        ),
        CheckConstraint(
            "operator_type IN ({})".format(", ".join(f"'{value}'" for value in OPERATOR_TYPES)),
            name="operator_type_allowed",
        ),
        CheckConstraint(
            "record_status IN ({})".format(", ".join(f"'{value}'" for value in RECORD_STATUSES)),
            name="record_status_allowed",
        ),
        CheckConstraint(
            "facility_subtype IN ({})".format(
                ", ".join(f"'{value}'" for value in FACILITY_SUBTYPES)
            ),
            name="facility_subtype_allowed",
        ),
        {"schema": "core"},
    )

    id: Mapped[uuid.UUID] = uuid7_pk()
    slug: Mapped[str | None] = mapped_column(String(180), unique=True)
    display_name: Mapped[str] = mapped_column(String(300), nullable=False)
    official_name: Mapped[str | None] = mapped_column(String(300))
    facility_type: Mapped[str] = mapped_column(String(40), nullable=False)
    facility_subtype: Mapped[str | None] = mapped_column(String(80))
    facility_kind: Mapped[str] = mapped_column(String(30), nullable=False, default="facility")
    inclusion_class: Mapped[str] = mapped_column(
        String(40), nullable=False, default=_default_inclusion_class
    )
    ownership: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    ownership_type: Mapped[str] = mapped_column(String(50), nullable=False, default="UNKNOWN")
    operator_type: Mapped[str] = mapped_column(String(50), nullable=False, default="UNKNOWN")
    access_conditions: Mapped[str | None] = mapped_column(Text)
    record_status: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    publication_status: Mapped[str] = mapped_column(String(40), nullable=False, default="internal")
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = created_at()
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )


class FacilitySlugAlias(Base):
    """A retired public slug that still resolves to a facility.

    Source-derived suffixes (for example ``-osm`` or ``-doh``) are removed once
    duplicate records are consolidated. Keeping the old slug as an alias
    preserves bookmarks, exports and inbound links without retaining a second
    facility record.
    """

    __tablename__ = "facility_slug_aliases"
    __table_args__ = (
        Index("ix_core_facility_slug_aliases_facility", "facility_id"),
        {"schema": "core"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    slug: Mapped[str] = mapped_column(String(180), nullable=False, unique=True)
    facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    created_at: Mapped[datetime] = created_at()


class FacilityFunction(Base):
    """A source-backed purpose or designation of a physical facility.

    A barangay multipurpose hall that is also an evacuation centre keeps one
    canonical facility and two dated function rows. The raw source vocabulary is
    retained in ``evidence``; ``function_code`` is the normalized taxonomy value.
    """

    __tablename__ = "facility_functions"
    __table_args__ = (
        UniqueConstraint(
            "facility_id", "function_code", "source_record_id", name="uq_facility_function_source"
        ),
        CheckConstraint(
            "function_code IN ({})".format(", ".join(f"'{value}'" for value in FUNCTION_CODES)),
            name="function_code_allowed",
        ),
        CheckConstraint(
            "designation_status IN ({})".format(
                ", ".join(f"'{value}'" for value in DESIGNATION_STATUSES)
            ),
            name="designation_status_allowed",
        ),
        Index("ix_core_facility_functions_code", "function_code"),
        {"schema": "core"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    function_code: Mapped[str] = mapped_column(String(60), nullable=False)
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source.records.id", ondelete="SET NULL")
    )
    source_value: Mapped[str | None] = mapped_column(String(200))
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    capacity_value: Mapped[Decimal | None] = mapped_column(Numeric(14, 2))
    capacity_unit: Mapped[str | None] = mapped_column(String(40))
    designation_status: Mapped[str | None] = mapped_column(String(40))
    evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created_at()


class FacilityRelationship(Base):
    """A typed link between two canonical facilities or a facility and its site.

    ``LOCATED_WITHIN`` and ``SHARED_SITE`` let a service unit and its host property
    coexist without duplicating either record or inferring that the host qualifies.
    """

    __tablename__ = "facility_relationships"
    __table_args__ = (
        UniqueConstraint(
            "subject_facility_id",
            "object_facility_id",
            "relationship_type",
            name="uq_facility_relationship",
        ),
        CheckConstraint(
            "relationship_type IN ({})".format(
                ", ".join(f"'{value}'" for value in RELATIONSHIP_TYPES)
            ),
            name="facility_relationship_type_allowed",
        ),
        {"schema": "core"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    subject_facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    object_facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    relationship_type: Mapped[str] = mapped_column(String(40), nullable=False)
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source.records.id", ondelete="SET NULL")
    )
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created_at()


class FacilitySourceLink(Base):
    __tablename__ = "facility_source_links"
    __table_args__ = (
        UniqueConstraint("facility_id", "source_record_id", name="uq_links_facility_source_record"),
        Index(
            "ix_links_facility_id",
            "facility_id",
            postgresql_include=["source_record_id"],
        ),
        Index("ix_links_source_record", "source_record_id"),
        Index("ix_links_source_entity", "source_entity_id"),
        {"schema": "source"},
    )

    id: Mapped[uuid.UUID] = uuid7_pk()
    facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    source_record_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("source.records.id", ondelete="CASCADE"), nullable=False
    )
    source_entity_id: Mapped[str | None] = mapped_column(String(200))
    match_method: Mapped[str] = mapped_column(String(80), nullable=False)
    match_confidence: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, default=Decimal("1.000")
    )
    match_status: Mapped[str] = mapped_column(String(40), nullable=False)
    evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    reviewed_by: Mapped[str | None] = mapped_column(String(120))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()


class FacilityLocation(Base):
    __tablename__ = "facility_locations"
    __table_args__ = (
        Index("ix_core_facility_locations_geom", "geom", postgresql_using="gist"),
        Index(
            "ix_core_facility_locations_current_geom",
            "geom",
            postgresql_using="gist",
            postgresql_where=text("is_current"),
        ),
        # The map endpoint filters current locations by numeric viewport bounds
        # and only needs facility_id for the publication join. A covering
        # partial btree lets sparse viewports stop after one page instead of
        # building a national bitmap from the GiST index.
        Index(
            "ix_core_facility_locations_current_lat_lon",
            "latitude",
            "longitude",
            postgresql_include=["facility_id"],
            postgresql_where=text("is_current"),
        ),
        Index("ix_core_facility_locations_psgc", "psgc_code"),
        # The unique current-location index is partial, so every merge, undo,
        # and profile read still scanned the whole table by facility_id.
        Index("ix_core_facility_locations_facility", "facility_id"),
        Index(
            "ix_core_facility_locations_address_trgm",
            "address_text",
            postgresql_using="gin",
            postgresql_ops={"address_text": "gin_trgm_ops"},
        ),
        Index(
            "uq_core_facility_locations_current",
            "facility_id",
            unique=True,
            postgresql_where=text("is_current"),
        ),
        {"schema": "core"},
    )

    id: Mapped[uuid.UUID] = uuid7_pk()
    facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source.records.id", ondelete="SET NULL")
    )
    # The explicit ix_core_facility_locations_geom index below already indexes
    # this column as GiST. GeoAlchemy's automatic spatial index would build a
    # second, redundant GiST index and pay for it on every location write.
    geom: Mapped[Any | None] = mapped_column(
        Geography(geometry_type="POINT", srid=4326, spatial_index=False), nullable=True
    )
    latitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    longitude: Mapped[Decimal | None] = mapped_column(Numeric(9, 6))
    precision: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    method: Mapped[str | None] = mapped_column(String(80))
    address_text: Mapped[str | None] = mapped_column(Text)
    postal_code: Mapped[str | None] = mapped_column(String(20))
    psgc_code: Mapped[str | None] = mapped_column(String(12))
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)
    review_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="source_supplied"
    )
    is_current: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = created_at()


class FacilityChangeEvent(Base):
    __tablename__ = "facility_change_events"
    __table_args__ = (
        Index("ix_history_changes_facility_changed", "facility_id", "changed_at"),
        {"schema": "history"},
    )

    id: Mapped[uuid.UUID] = uuid7_pk()
    facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    change_type: Mapped[str] = mapped_column(String(60), nullable=False)
    attribute_name: Mapped[str | None] = mapped_column(String(80))
    old_value: Mapped[Any | None] = mapped_column(JSONB)
    new_value: Mapped[Any | None] = mapped_column(JSONB)
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source.records.id", ondelete="SET NULL")
    )
    changed_at: Mapped[datetime] = created_at()
    changed_by: Mapped[str | None] = mapped_column(String(120))
