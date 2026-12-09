"""Quality, correction, match and change responses."""

from __future__ import annotations

from typing import Any

from ._base import (
    BaseModel,
    ConfigDict,
    Field,
    datetime,
    uuid,
)
from .sources import (
    IngestionRunSummary,
)


class QualityIssueOut(BaseModel):
    id: uuid.UUID
    facility_id: uuid.UUID | None = None
    release_id: uuid.UUID | None = None
    issue_code: str
    severity: str
    message: str
    details: dict[str, Any] | None = None
    status: str
    created_at: datetime
    resolved_at: datetime | None = None


class CorrectionIntakeIn(BaseModel):
    """Anonymous correction report. No reporter identity or contact is collected."""

    model_config = ConfigDict(extra="forbid")

    facility_id: str = Field(min_length=1, max_length=200)
    attribute_name: str = Field(
        min_length=1,
        max_length=80,
        description=(
            "One of: facility_subtype, ownership, ownership_type, operator_type, "
            "record_status. Other fields cannot be proposed."
        ),
    )
    proposed_value: str = Field(min_length=1, max_length=500)
    reason: str = Field(min_length=1, max_length=1000)
    evidence_url: str | None = Field(default=None, max_length=2000)
    turnstile_token: str | None = Field(default=None, max_length=4096)


class CorrectionIntakeOut(BaseModel):
    id: uuid.UUID
    status: str
    facility_id: uuid.UUID
    attribute_name: str
    observed_value: str | None = None
    created_at: datetime
    message: str


class QualitySummary(BaseModel):
    as_of: datetime
    facility_count: int
    published_facility_count: int
    synthetic_facility_count: int
    coordinate_precision: dict[str, int]
    open_issues_by_severity: dict[str, int]
    match_candidates_by_status: dict[str, int] = Field(default_factory=dict)
    datasets_by_redistribution_status: dict[str, int]
    last_successful_runs: list[IngestionRunSummary]
    caveats: list[str] = Field(default_factory=list)


class MatchCandidateOut(BaseModel):
    id: uuid.UUID
    candidate_key: str
    match_status: str
    match_method: str
    algorithm_version: str
    match_confidence: float
    source_record_id: uuid.UUID
    source_facility_id: uuid.UUID | None = None
    source_facility_name: str | None = None
    source_facility_slug: str | None = None
    candidate_facility_id: uuid.UUID | None = None
    candidate_facility_name: str | None = None
    candidate_facility_slug: str | None = None
    source_agency_code: str | None = None
    candidate_agency_code: str | None = None
    evidence: dict[str, Any] | None = None
    reviewed_at: datetime | None = None
    resolution: dict[str, Any] | None = None
    created_at: datetime


class MatchCandidateListResponse(BaseModel):
    items: list[MatchCandidateOut]
    total: int
    by_status: dict[str, int] = Field(default_factory=dict)
    limit: int


class ChangeEventOut(BaseModel):
    id: uuid.UUID
    facility_id: uuid.UUID
    change_type: str
    attribute_name: str | None = None
    old_value: Any | None = None
    new_value: Any | None = None
    changed_at: datetime
    changed_by: str | None = None
    source_record_id: uuid.UUID | None = None


class ChangeListResponse(BaseModel):
    items: list[ChangeEventOut]
    next_cursor: str | None = None
    has_more: bool = False


__all__ = [
    "ChangeEventOut",
    "ChangeListResponse",
    "CorrectionIntakeIn",
    "CorrectionIntakeOut",
    "MatchCandidateListResponse",
    "MatchCandidateOut",
    "QualityIssueOut",
    "QualitySummary",
]
