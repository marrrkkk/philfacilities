"""Statistics, coverage and population responses."""

from __future__ import annotations

from typing import Any, Literal

from ._base import (
    BaseModel,
    Field,
    date,
    datetime,
    uuid,
)


class StatisticsOut(BaseModel):
    as_of: datetime
    facilities_total: int
    published_facilities: int
    schools: int
    health_facilities: int
    with_coordinates: int
    synthetic: int
    by_precision: dict[str, int]
    by_region: list[dict[str, Any]]
    by_inclusion_class: dict[str, int] = Field(default_factory=dict)
    by_ownership_type: dict[str, int] = Field(default_factory=dict)
    by_category: dict[str, int] = Field(default_factory=dict)
    source_releases: int
    caveats: list[str] = Field(default_factory=list)


class CoverageRow(BaseModel):
    key: str
    label: str | None = None
    facility_count: int
    published_count: int
    with_coordinates: int = 0


class CoverageSubtypeRow(BaseModel):
    category: str
    subtype: str
    label: str | None = None
    facility_count: int
    published_count: int
    with_coordinates: int = 0


class LguCoverageRow(BaseModel):
    state: Literal["NATIONAL", "REGIONAL", "PARTICIPATING_LGUS", "SELECTED_LGUS", "UNKNOWN"]
    label: str
    source_count: int
    dataset_slugs: list[str] = Field(default_factory=list)


class SourceCoverageRow(BaseModel):
    dataset_slug: str
    dataset_name: str
    agency_code: str
    coverage_scope: str = "UNKNOWN_COVERAGE"
    coverage_note: str | None = None
    latest_release_label: str | None = None
    source_published_at: datetime | None = None
    reference_period_end: date | None = None
    retrieved_at: datetime | None = None
    row_count_parsed: int | None = None
    publication_status: str = "blocked"
    rights_status: str = "unknown"
    freshness_days: int | None = None
    is_stale: bool | None = None


class CoverageOut(BaseModel):
    as_of: datetime
    registry_records: int
    published_records: int
    by_inclusion_class: list[CoverageRow]
    by_category: list[CoverageRow]
    by_subtype: list[CoverageSubtypeRow] = Field(default_factory=list)
    by_ownership_type: list[CoverageRow]
    by_region: list[CoverageRow]
    by_lgu_coverage: list[LguCoverageRow] = Field(default_factory=list)
    source_coverage: list[SourceCoverageRow]
    coverage_stale_after_days: int = 365
    stale_source_count: int = 0
    caveats: list[str] = Field(default_factory=list)


class PopulationObservationOut(BaseModel):
    id: uuid.UUID
    psgc_code: str
    geographic_level: str | None = None
    geographic_name: str | None = None
    indicator_code: str
    indicator_label: str
    value: float | None = None
    unit: str | None = None
    reference_date: date | None = None
    reference_period: str | None = None
    dimensions: dict[str, Any] | None = None
    source_url: str | None = None
    source_updated_at: datetime | None = None
    retrieved_at: datetime | None = None
    release_id: uuid.UUID
    release_label: str
    dataset_slug: str
    attribution_text: str | None = None


class PopulationListResponse(BaseModel):
    items: list[PopulationObservationOut]
    total: int
    limit: int
    offset: int
    caveats: list[str] = Field(default_factory=list)


__all__ = [
    "CoverageOut",
    "CoverageRow",
    "CoverageSubtypeRow",
    "LguCoverageRow",
    "PopulationListResponse",
    "PopulationObservationOut",
    "SourceCoverageRow",
    "StatisticsOut",
]
