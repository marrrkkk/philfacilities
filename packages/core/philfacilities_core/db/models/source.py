from __future__ import annotations

from ...domain.taxonomy import COVERAGE_SCOPES
from ..base import (
    JSONB,
    Any,
    Base,
    Boolean,
    CheckConstraint,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Mapped,
    String,
    Text,
    UniqueConstraint,
    created_at,
    date,
    datetime,
    desc,
    func,
    mapped_column,
    uuid,
    uuid7_pk,
    uuid_pk,
)


class Agency(Base):
    __tablename__ = "agencies"
    __table_args__ = {"schema": "source"}  # noqa: RUF012

    id: Mapped[uuid.UUID] = uuid_pk()
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    short_code: Mapped[str] = mapped_column(String(40), nullable=False, unique=True)
    official_domain: Mapped[str | None] = mapped_column(String(255))
    publisher_type: Mapped[str | None] = mapped_column(String(60))
    created_at: Mapped[datetime] = created_at()


class Dataset(Base):
    __tablename__ = "datasets"
    __table_args__ = (
        UniqueConstraint("agency_id", "slug", name="uq_datasets_agency_slug"),
        CheckConstraint(
            "authority_level IN ('official', 'community', 'synthetic', 'unknown', 'curated')",
            name="authority_level_allowed",
        ),
        CheckConstraint(
            "coverage_scope IN ({})".format(", ".join(f"'{value}'" for value in COVERAGE_SCOPES)),
            name="coverage_scope_allowed",
        ),
        {"schema": "source"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    agency_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("source.agencies.id", ondelete="RESTRICT"), nullable=False
    )
    slug: Mapped[str] = mapped_column(String(80), nullable=False)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    description: Mapped[str | None] = mapped_column(Text)
    source_url: Mapped[str | None] = mapped_column(Text)
    access_method: Mapped[str | None] = mapped_column(String(80))
    terms_url: Mapped[str | None] = mapped_column(Text)
    license_identifier: Mapped[str | None] = mapped_column(String(120))
    redistribution_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="unknown"
    )
    rights_basis: Mapped[str | None] = mapped_column(Text)
    attribution_text: Mapped[str | None] = mapped_column(Text)
    personal_data_status: Mapped[str | None] = mapped_column(String(60))
    publication_status: Mapped[str] = mapped_column(String(40), nullable=False, default="blocked")
    authority_level: Mapped[str] = mapped_column(
        String(30), nullable=False, default="unknown", server_default="unknown"
    )
    coverage_scope: Mapped[str | None] = mapped_column(String(40))
    coverage_note: Mapped[str | None] = mapped_column(Text)
    update_pattern: Mapped[str | None] = mapped_column(String(80))
    schema_version: Mapped[str | None] = mapped_column(String(40))
    is_public_source: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    is_synthetic: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = created_at()


class Release(Base):
    __tablename__ = "releases"

    id: Mapped[uuid.UUID] = uuid_pk()
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("source.datasets.id", ondelete="RESTRICT"), nullable=False
    )
    source_release_label: Mapped[str] = mapped_column(String(120), nullable=False)
    source_published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    reference_period_start: Mapped[date | None] = mapped_column(Date)
    reference_period_end: Mapped[date | None] = mapped_column(Date)
    retrieved_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    processed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    raw_object_uri: Mapped[str | None] = mapped_column(Text)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False)
    file_format: Mapped[str | None] = mapped_column(String(40))
    file_size_bytes: Mapped[int | None] = mapped_column(Integer)
    row_count_reported: Mapped[int | None] = mapped_column(Integer)
    row_count_parsed: Mapped[int | None] = mapped_column(Integer)
    ingestion_status: Mapped[str] = mapped_column(String(40), nullable=False, default="discovered")
    terms_review_status: Mapped[str] = mapped_column(String(40), nullable=False, default="unknown")
    publication_status: Mapped[str] = mapped_column(String(40), nullable=False, default="blocked")
    parser_version: Mapped[str | None] = mapped_column(String(40))
    schema_version: Mapped[str | None] = mapped_column(String(60))
    notes: Mapped[str | None] = mapped_column(Text)
    created_at: Mapped[datetime] = created_at()

    __table_args__ = (
        UniqueConstraint("dataset_id", "sha256", name="uq_releases_dataset_sha256"),
        Index("ix_source_releases_dataset_label", "dataset_id", "source_release_label"),
        Index(
            "ix_source_releases_dataset_retrieved",
            "dataset_id",
            desc("retrieved_at"),
            desc("created_at"),
        ),
        {"schema": "source"},
    )


class ReleaseFacilitySnapshot(Base):
    """Pre-release canonical state used to roll back one source release.

    Ingestion updates facilities in place. This table records the facility and its
    release-visible children *before* the release first touches them, so a later
    authorised rollback can restore the prior canonical state without rewriting the
    retained source records or pretending the release never existed.
    """

    __tablename__ = "release_facility_snapshots"
    __table_args__ = (
        UniqueConstraint("release_id", "facility_id", name="uq_release_facility_snapshot"),
        Index("ix_release_facility_snapshots_release", "release_id"),
        {"schema": "source"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    release_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("source.releases.id", ondelete="CASCADE"), nullable=False
    )
    facility_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="SET NULL")
    )
    was_created: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    state: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created_at()
    restored_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    restored_by: Mapped[str | None] = mapped_column(String(120))
    restore_note: Mapped[str | None] = mapped_column(Text)


class SourceRecord(Base):
    __tablename__ = "records"
    __table_args__ = (
        UniqueConstraint("release_id", "source_record_key", name="uq_records_release_source_key"),
        Index("ix_source_records_release", "release_id"),
        Index(
            "ix_source_records_source_key_trgm",
            "source_record_key",
            postgresql_using="gin",
            postgresql_ops={"source_record_key": "gin_trgm_ops"},
        ),
        {"schema": "source"},
    )

    id: Mapped[uuid.UUID] = uuid7_pk()
    release_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("source.releases.id", ondelete="CASCADE"), nullable=False
    )
    source_record_key: Mapped[str] = mapped_column(String(200), nullable=False)
    row_number_or_page: Mapped[str | None] = mapped_column(String(80))
    raw_payload: Mapped[dict[str, Any]] = mapped_column(JSONB, nullable=False)
    raw_record_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    parsed_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )
    validation_status: Mapped[str] = mapped_column(String(40), nullable=False, default="valid")


class PublicationGate(Base):
    __tablename__ = "publication_gates"
    __table_args__ = {"schema": "quality"}  # noqa: RUF012

    id: Mapped[uuid.UUID] = uuid_pk()
    dataset_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("source.datasets.id", ondelete="CASCADE"), nullable=False, unique=True
    )
    status: Mapped[str] = mapped_column(String(40), nullable=False, default="review_required")
    scope: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    reviewer: Mapped[str | None] = mapped_column(String(120))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    notes: Mapped[str | None] = mapped_column(Text)
