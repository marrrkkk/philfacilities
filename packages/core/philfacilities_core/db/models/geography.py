from __future__ import annotations

from ..base import (
    JSONB,
    Any,
    Base,
    BigInteger,
    Boolean,
    Date,
    DateTime,
    Decimal,
    Float,
    ForeignKey,
    Geometry,
    Index,
    Integer,
    Mapped,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    created_at,
    date,
    datetime,
    mapped_column,
    uuid,
    uuid_pk,
)


class GeographicRelease(Base):
    __tablename__ = "geographic_releases"
    __table_args__ = {"schema": "geo"}  # noqa: RUF012

    id: Mapped[uuid.UUID] = uuid_pk()
    release_label: Mapped[str] = mapped_column(String(80), nullable=False, unique=True)
    reference_date: Mapped[date | None] = mapped_column(Date)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    raw_object_uri: Mapped[str | None] = mapped_column(Text)
    sha256: Mapped[str | None] = mapped_column(String(64))
    source_url: Mapped[str | None] = mapped_column(Text)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = created_at()


class AdministrativeUnit(Base):
    __tablename__ = "administrative_units"
    __table_args__ = (
        UniqueConstraint("release_id", "psgc_code", name="uq_admin_units_release_code"),
        Index("ix_geo_admin_units_code", "psgc_code"),
        Index("ix_geo_admin_units_parent", "parent_psgc_code"),
        Index(
            "ix_geo_admin_units_name_trgm",
            "name",
            postgresql_using="gin",
            postgresql_ops={"name": "gin_trgm_ops"},
        ),
        {"schema": "geo"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    release_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("geo.geographic_releases.id", ondelete="CASCADE"), nullable=False
    )
    psgc_code: Mapped[str] = mapped_column(String(12), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    geographic_level: Mapped[str] = mapped_column(String(40), nullable=False)
    parent_psgc_code: Mapped[str | None] = mapped_column(String(12))
    correspondence_code: Mapped[str | None] = mapped_column(String(12))
    urban_rural: Mapped[str | None] = mapped_column(String(20))
    island_region: Mapped[str | None] = mapped_column(String(80))
    valid_from: Mapped[date | None] = mapped_column(Date)
    valid_to: Mapped[date | None] = mapped_column(Date)


class OsmAdminBoundary(Base):
    """An OSM administrative boundary polygon used for map-location resolution.

    The polygon layer is derived from one Geofabrik PBF snapshot. ``ref`` is the
    raw OSM tag; ``psgc_code`` is the resolved current-release code. A boundary
    whose code cannot be resolved stays in the table with a null code so it can
    be re-evaluated when the PSGC release or boundary snapshot changes.
    """

    __tablename__ = "osm_admin_boundaries"
    __table_args__ = (
        UniqueConstraint("osm_type", "osm_id", name="uq_geo_osm_admin_boundaries_osm"),
        Index("ix_geo_osm_admin_boundaries_geom", "geom", postgresql_using="gist"),
        Index("ix_geo_osm_admin_boundaries_psgc", "psgc_code"),
        Index("ix_geo_osm_admin_boundaries_level", "admin_level"),
        {"schema": "geo"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    osm_type: Mapped[str] = mapped_column(String(10), nullable=False)
    osm_id: Mapped[int] = mapped_column(BigInteger, nullable=False)
    admin_level: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str | None] = mapped_column(Text)
    ref: Mapped[str | None] = mapped_column(String(40))
    psgc_code: Mapped[str | None] = mapped_column(String(12))
    geographic_level: Mapped[str | None] = mapped_column(String(40))
    parent_psgc_code: Mapped[str | None] = mapped_column(String(12))
    resolution_method: Mapped[str | None] = mapped_column(String(40))
    geom: Mapped[Any] = mapped_column(
        Geometry(geometry_type="MULTIPOLYGON", srid=4326, spatial_index=False),
        nullable=False,
    )
    area_deg2: Mapped[float | None] = mapped_column(Float)
    release_label: Mapped[str] = mapped_column(String(120), nullable=False)
    source_url: Mapped[str] = mapped_column(Text, nullable=False)
    source_sha256: Mapped[str | None] = mapped_column(String(64))
    source_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    imported_at: Mapped[datetime] = created_at()


class GeographyCrosswalk(Base):
    __tablename__ = "geography_crosswalk"
    __table_args__ = (
        UniqueConstraint(
            "from_release_id",
            "to_release_id",
            "from_psgc_code",
            name="uq_crosswalk_releases_from_code",
        ),
        {"schema": "geo"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    from_release_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("geo.geographic_releases.id", ondelete="CASCADE"), nullable=False
    )
    to_release_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("geo.geographic_releases.id", ondelete="CASCADE"), nullable=False
    )
    from_psgc_code: Mapped[str] = mapped_column(String(12), nullable=False)
    to_psgc_code: Mapped[str | None] = mapped_column(String(12))
    change_type: Mapped[str] = mapped_column(String(40), nullable=False)
    evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB)


class PopulationObservation(Base):
    """A population or household count published for a named geography.

    These are statistical observations, not facility records. They are kept in a
    separate schema so a population count can never be mistaken for a facility
    attribute. The original PSA/OpenSTAT table, release and dimension codes are
    retained alongside every value.
    """

    __tablename__ = "population_observations"
    __table_args__ = (
        UniqueConstraint(
            "release_id", "source_record_key", name="uq_population_release_source_key"
        ),
        Index("ix_stats_population_psgc", "psgc_code"),
        Index("ix_stats_population_release", "release_id"),
        {"schema": "stats"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    release_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("source.releases.id", ondelete="CASCADE"), nullable=False
    )
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source.records.id", ondelete="SET NULL")
    )
    source_record_key: Mapped[str] = mapped_column(String(200), nullable=False)
    psgc_code: Mapped[str] = mapped_column(String(12), nullable=False)
    geographic_level: Mapped[str | None] = mapped_column(String(40))
    geographic_name: Mapped[str | None] = mapped_column(String(200))
    indicator_code: Mapped[str] = mapped_column(String(20), nullable=False)
    indicator_label: Mapped[str] = mapped_column(String(160), nullable=False)
    value: Mapped[Decimal | None] = mapped_column(Numeric(18, 2))
    unit: Mapped[str | None] = mapped_column(String(80))
    reference_date: Mapped[date | None] = mapped_column(Date)
    reference_period: Mapped[str | None] = mapped_column(String(80))
    dimensions: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    source_url: Mapped[str | None] = mapped_column(Text)
    source_updated_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    retrieved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    created_at: Mapped[datetime] = created_at()
