"""Shared response primitives and envelopes."""

from __future__ import annotations

from typing import Any, Literal

from ._base import (
    ERROR_EXAMPLES,
    BaseModel,
    ConfigDict,
    FacilityKind,
    FacilityType,
    Field,
    LocationPrecision,
    date,
    datetime,
    uuid,
)


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class LocationOut(BaseModel):
    latitude: float | None = None
    longitude: float | None = None
    precision: LocationPrecision = "unknown"
    method: str | None = None
    address_text: str | None = None
    postal_code: str | None = None
    psgc_code: str | None = None
    review_status: str | None = None


class GeographyOut(BaseModel):
    psgc_code: str | None = None
    psgc_release: str | None = None
    region_code: str | None = None
    region_name: str | None = None
    province_code: str | None = None
    province_name: str | None = None
    municipality_code: str | None = None
    municipality_name: str | None = None
    barangay_code: str | None = None
    barangay_name: str | None = None
    # PSGC barangay classification (``U``/``R``), normalised for clients. A
    # blank or ``-`` value in the source stays unknown rather than being guessed.
    urban_rural: Literal["urban", "rural"] | None = None


class QualityWarning(BaseModel):
    code: str
    severity: str
    message: str


class FacilityQuality(BaseModel):
    identity_status: str = "source_linked"
    location_precision: LocationPrecision = "unknown"
    warnings: list[QualityWarning] = Field(default_factory=list)
    source_count: int = 0


class SourceEvidence(BaseModel):
    id: uuid.UUID
    agency: str
    agency_code: str
    dataset: str
    dataset_slug: str
    release_id: uuid.UUID
    release_label: str
    source_record_id: str
    source_record_uuid: uuid.UUID
    row_reference: str | None = None
    source_published_at: datetime | None = None
    reference_period_start: date | None = None
    reference_period_end: date | None = None
    retrieved_at: datetime
    processed_at: datetime | None = None
    match_method: str
    match_status: str
    match_confidence: float
    rights_status: str = "unknown"
    publication_status: str = "blocked"
    license_identifier: str | None = None
    attribution_text: str | None = None
    is_synthetic: bool = False


class FacilityFunctionOut(BaseModel):
    function_code: str
    source_value: str | None = None
    source_record_id: uuid.UUID | None = None
    valid_from: date | None = None
    valid_to: date | None = None
    capacity_value: float | None = None
    capacity_unit: str | None = None
    designation_status: str | None = None


class SourceRefOut(BaseModel):
    """Compact public identity of one source record behind a facility.

    Raw source values are preserved in the source record; this ref exists so a
    list result can distinguish registries that publish the same facility name.
    """

    agency_code: str
    dataset_slug: str
    source_record_id: str


class FacilityRelationshipOut(BaseModel):
    relationship_type: str
    direction: Literal["outgoing", "incoming"]
    related_facility_id: uuid.UUID
    related_facility_name: str | None = None
    related_facility_slug: str | None = None


class FacilityRelativeOut(BaseModel):
    """A parent or child shown on a facility profile.

    The relationship is a typed edge, not a merge: the related facility keeps
    its own identity, map point and directory entry. ``source_refs`` describes
    the related facility's own registry identity. On a child profile, the
    parent's refs are inherited context (for example its CHED or DepEd code);
    they are not copied into the child's source links.
    """

    id: uuid.UUID
    slug: str | None = None
    display_name: str
    facility_type: FacilityType
    facility_kind: FacilityKind = "facility"
    relationship_type: str = "PARENT_OF"
    source_refs: list[SourceRefOut] = Field(default_factory=list)


class FacilityParentOut(BaseModel):
    """Compact parent link on list and card payloads.

    The full parent object on ``FacilityDetail`` also carries the parent's
    public ``source_refs`` so a child profile can present inherited registry
    identifiers as context.
    """

    id: uuid.UUID
    slug: str | None = None
    display_name: str
    relationship_type: str = "PARENT_OF"


class ErrorBody(BaseModel):
    """The flat error envelope returned by every /v1 handler.

    ``details`` is ``None`` when there is no structured context and a list of
    validation issues for 422 responses. The object is never wrapped under an
    ``error`` key inside /v1; doing so would be a breaking change.
    """

    model_config = ConfigDict(json_schema_extra={"examples": list(ERROR_EXAMPLES.values())})

    code: str
    message: str
    details: Any | None = None
    request_id: str


__all__ = [
    "ErrorBody",
    "FacilityFunctionOut",
    "FacilityParentOut",
    "FacilityQuality",
    "FacilityRelationshipOut",
    "FacilityRelativeOut",
    "GeographyOut",
    "LocationOut",
    "ORMModel",
    "QualityWarning",
    "SourceEvidence",
    "SourceRefOut",
]
