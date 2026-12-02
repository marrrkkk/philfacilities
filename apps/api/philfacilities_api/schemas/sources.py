"""Source, dataset, release and monitoring responses."""

from __future__ import annotations

from typing import Any

from ._base import (
    BaseModel,
    CoverageScope,
    date,
    datetime,
    uuid,
)
from .geography import (
    GeographyReleaseOut,
)


class LatestReleaseOut(BaseModel):
    id: uuid.UUID
    label: str
    retrieved_at: datetime
    source_published_at: datetime | None = None
    reference_period_start: date | None = None
    reference_period_end: date | None = None
    ingestion_status: str
    terms_review_status: str
    publication_status: str = "blocked"
    row_count_parsed: int | None = None
    sha256: str


class IngestionRunSummary(BaseModel):
    dataset: str
    status: str
    started_at: datetime | None = None
    finished_at: datetime | None = None
    report_path: str | None = None


class DatasetOut(BaseModel):
    id: uuid.UUID
    agency: str
    agency_code: str
    slug: str
    name: str
    description: str | None = None
    source_url: str | None = None
    access_method: str | None = None
    terms_url: str | None = None
    license_identifier: str | None = None
    redistribution_status: str
    rights_basis: str | None = None
    attribution_text: str | None = None
    personal_data_status: str | None = None
    publication_status: str = "blocked"
    coverage_scope: CoverageScope | None = None
    coverage_note: str | None = None
    update_pattern: str | None = None
    schema_version: str | None = None
    is_public_source: bool
    is_synthetic: bool
    publication_gate_status: str | None = None
    latest_release: LatestReleaseOut | None = None
    latest_geography_release: GeographyReleaseOut | None = None


class ReleaseOut(BaseModel):
    id: uuid.UUID
    dataset_slug: str
    dataset_name: str
    agency: str
    source_release_label: str
    source_published_at: datetime | None = None
    reference_period_start: date | None = None
    reference_period_end: date | None = None
    retrieved_at: datetime
    processed_at: datetime | None = None
    file_format: str | None = None
    file_size_bytes: int | None = None
    row_count_parsed: int | None = None
    ingestion_status: str
    terms_review_status: str
    publication_status: str = "blocked"
    parser_version: str | None = None
    sha256: str


class SourceCheckOut(BaseModel):
    id: uuid.UUID
    dataset_id: uuid.UUID
    dataset_slug: str
    agency_code: str | None = None
    checked_at: datetime
    status: str
    url: str
    final_url: str | None = None
    http_status: int | None = None
    etag: str | None = None
    last_modified: str | None = None
    content_type: str | None = None
    content_length: int | None = None
    sha256: str | None = None
    duration_ms: int | None = None
    message: str | None = None
    details: dict[str, Any] | None = None
    next_check_at: datetime | None = None


class SourceMonitoringOut(BaseModel):
    dataset_id: uuid.UUID
    dataset_slug: str
    dataset_name: str
    agency: str
    agency_code: str
    access_method: str | None = None
    rights_status: str
    publication_status: str
    last_checked_at: datetime | None = None
    last_successful_at: datetime | None = None
    check_status: str | None = None
    http_status: int | None = None
    last_message: str | None = None
    latest_release_label: str | None = None
    latest_release_at: datetime | None = None
    latest_release_rows: int | None = None
    latest_run_acceptance_rate: float | None = None
    latest_run_rejection_rate: float | None = None
    latest_run_status: str | None = None
    latest_run_at: datetime | None = None
    latest_run_duration_ms: float | None = None
    next_check_at: datetime | None = None
    warning: str | None = None


__all__ = [
    "DatasetOut",
    "IngestionRunSummary",
    "LatestReleaseOut",
    "ReleaseOut",
    "SourceCheckOut",
    "SourceMonitoringOut",
]
