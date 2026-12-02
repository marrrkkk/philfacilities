from __future__ import annotations

from ..base import (
    JSONB,
    Any,
    Base,
    CheckConstraint,
    DateTime,
    Decimal,
    ForeignKey,
    Index,
    Integer,
    Mapped,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    created_at,
    datetime,
    mapped_column,
    uuid,
    uuid7_pk,
    uuid_pk,
)


class AttributeAssertion(Base):
    __tablename__ = "attribute_assertions"
    __table_args__ = (
        Index("ix_core_assertions_facility_attr", "facility_id", "attribute_name"),
        Index("ix_core_assertions_facility_record", "facility_id", "source_record_id"),
        {"schema": "core"},
    )

    id: Mapped[uuid.UUID] = uuid7_pk()
    facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    attribute_name: Mapped[str] = mapped_column(String(80), nullable=False)
    source_record_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("source.records.id", ondelete="CASCADE"), nullable=False
    )
    source_field: Mapped[str | None] = mapped_column(String(160))
    raw_value: Mapped[str | None] = mapped_column(Text)
    normalized_value: Mapped[str | None] = mapped_column(Text)
    transformation_version: Mapped[str | None] = mapped_column(String(40))
    review_status: Mapped[str] = mapped_column(
        String(40), nullable=False, default="source_supplied"
    )
    asserted_at: Mapped[datetime] = created_at()


class FacilityAttributeFusion(Base):
    """One derived, provenance-preserving value per facility attribute.

    Every source claim remains in ``core.attribute_assertions`` and the raw
    release is never rewritten. This table records which claim was selected for
    display and *every* conflicting normalized value with its provenance, so a
    disagreement is visible instead of being lost during deduplication.
    """

    __tablename__ = "facility_attribute_fusions"
    __table_args__ = (
        UniqueConstraint("facility_id", "attribute_name", name="uq_facility_attribute_fusion"),
        CheckConstraint(
            "status IN ('single_source', 'agreed', 'conflict')",
            name="fusion_status_allowed",
        ),
        CheckConstraint(
            "confidence >= 0 AND confidence <= 1",
            name="fusion_confidence_range",
        ),
        Index("ix_core_attribute_fusions_status", "status"),
        {"schema": "core"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    attribute_name: Mapped[str] = mapped_column(String(80), nullable=False)
    selected_value: Mapped[str | None] = mapped_column(Text)
    selected_normalized_value: Mapped[str | None] = mapped_column(Text)
    selected_source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source.records.id", ondelete="SET NULL")
    )
    selection_method: Mapped[str] = mapped_column(String(80), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="single_source")
    confidence: Mapped[Decimal] = mapped_column(
        Numeric(4, 3), nullable=False, default=Decimal("0.5")
    )
    distinct_value_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    claim_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    alternatives: Mapped[list[dict[str, Any]] | None] = mapped_column(JSONB)
    algorithm_version: Mapped[str] = mapped_column(String(40), nullable=False)
    computed_at: Mapped[datetime] = created_at()


class QualityIssue(Base):
    __tablename__ = "issues"
    __table_args__ = (
        Index("ix_quality_issues_status_severity", "status", "severity"),
        Index("ix_quality_issues_release_code_status", "release_id", "issue_code", "status"),
        Index("ix_quality_issues_facility", "facility_id"),
        {"schema": "quality"},
    )

    id: Mapped[uuid.UUID] = uuid7_pk()
    facility_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE")
    )
    source_record_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source.records.id", ondelete="SET NULL")
    )
    release_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("source.releases.id", ondelete="SET NULL")
    )
    issue_code: Mapped[str] = mapped_column(String(80), nullable=False)
    severity: Mapped[str] = mapped_column(String(20), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    details: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="open")
    created_at: Mapped[datetime] = created_at()
    resolved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class CorrectionSuggestion(Base):
    """An anonymous user-reported field correction awaiting maintainer review.

    A submission is a tip, not authoritative evidence. It is stored internally and
    never exposed through a public endpoint. Only a maintainer who verifies an
    official source may accept and apply it, through source-backed assertions and
    an append-only change event. No reporter identity or contact is collected.
    """

    __tablename__ = "correction_suggestions"
    __table_args__ = (
        UniqueConstraint("dedupe_key", name="uq_correction_suggestions_dedupe_key"),
        CheckConstraint(
            "status IN ('pending', 'accepted', 'rejected', 'applied')",
            name="status_allowed",
        ),
        Index("ix_quality_corrections_status_created", "status", "created_at"),
        Index("ix_quality_corrections_facility", "facility_id"),
        {"schema": "quality"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    facility_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="CASCADE"), nullable=False
    )
    attribute_name: Mapped[str] = mapped_column(String(80), nullable=False)
    # Server-side snapshot of the currently published value; the reporter's
    # claim about the old value is never trusted.
    observed_value: Mapped[str | None] = mapped_column(Text)
    proposed_value: Mapped[str] = mapped_column(Text, nullable=False)
    reason: Mapped[str] = mapped_column(Text, nullable=False)
    evidence_url: Mapped[str | None] = mapped_column(Text)
    dedupe_key: Mapped[str] = mapped_column(String(64), nullable=False)
    status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    reviewer: Mapped[str | None] = mapped_column(String(120))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
    resolution: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    change_event_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("history.facility_change_events.id", ondelete="SET NULL")
    )
    created_at: Mapped[datetime] = created_at()


class MatchCandidate(Base):
    """A deterministic cross-source identity candidate awaiting human review.

    The row is created instead of merging facilities. Accepting a candidate records the
    decision; a separate explicit merge command applies it. Rejected rows are retained so
    the same pair is not queued again for the same algorithm version.
    """

    __tablename__ = "match_candidates"
    __table_args__ = (
        UniqueConstraint("candidate_key", name="uq_match_candidates_candidate_key"),
        CheckConstraint(
            "match_status IN ('pending', 'accepted', 'rejected', 'merged')",
            name="match_status_allowed",
        ),
        CheckConstraint(
            "match_confidence >= 0 AND match_confidence <= 1",
            name="match_confidence_range",
        ),
        Index("ix_quality_match_candidates_status_created", "match_status", "created_at"),
        Index("ix_quality_match_candidates_source_record", "source_record_id"),
        {"schema": "quality"},
    )

    id: Mapped[uuid.UUID] = uuid_pk()
    candidate_key: Mapped[str] = mapped_column(String(64), nullable=False)
    source_record_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("source.records.id", ondelete="CASCADE"), nullable=False
    )
    source_facility_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="SET NULL")
    )
    candidate_facility_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("core.facilities.id", ondelete="SET NULL")
    )
    source_agency_code: Mapped[str | None] = mapped_column(String(40))
    candidate_agency_code: Mapped[str | None] = mapped_column(String(40))
    match_method: Mapped[str] = mapped_column(String(80), nullable=False)
    algorithm_version: Mapped[str] = mapped_column(String(40), nullable=False)
    match_confidence: Mapped[Decimal] = mapped_column(Numeric(4, 3), nullable=False)
    match_status: Mapped[str] = mapped_column(String(30), nullable=False, default="pending")
    evidence: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    reviewer: Mapped[str | None] = mapped_column(String(120))
    reviewed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    review_note: Mapped[str | None] = mapped_column(Text)
    resolution: Mapped[dict[str, Any] | None] = mapped_column(JSONB)
    created_at: Mapped[datetime] = created_at()
