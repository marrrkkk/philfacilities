"""Taxonomy and field-reference responses."""

from __future__ import annotations

from typing import Literal

from ._base import (
    FIELD_COVERAGE_EXAMPLE,
    BaseModel,
    ConfigDict,
    Field,
    datetime,
)


class TaxonomyTermOut(BaseModel):
    code: str
    label: str


class TaxonomyCategoryOut(TaxonomyTermOut):
    subtypes: list[TaxonomyTermOut] = Field(default_factory=list)


class TaxonomyResponse(BaseModel):
    version: str
    categories: list[TaxonomyCategoryOut]
    facility_kinds: list[TaxonomyTermOut]
    inclusion_classes: list[TaxonomyTermOut]
    ownership_types: list[TaxonomyTermOut]
    operator_types: list[TaxonomyTermOut]
    record_statuses: list[TaxonomyTermOut]
    health_capabilities: list[TaxonomyTermOut] = Field(default_factory=list)


class FieldCoverageEntry(BaseModel):
    """How fully one public field is populated, with an explicit denominator."""

    field: str
    scope: Literal["summary", "detail", "profile_school", "profile_health", "profile_utility"]
    populated: int
    total: int
    fill_ratio: float
    semantics: str


class FieldCoverageResponse(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [FIELD_COVERAGE_EXAMPLE]})

    as_of: datetime
    version: str
    fields: list[FieldCoverageEntry]
    by_category: dict[str, list[FieldCoverageEntry]] | None = None
    caveats: list[str]


__all__ = [
    "FieldCoverageEntry",
    "FieldCoverageResponse",
    "TaxonomyCategoryOut",
    "TaxonomyResponse",
    "TaxonomyTermOut",
]
