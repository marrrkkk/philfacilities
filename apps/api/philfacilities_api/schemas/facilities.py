"""Facility summary, detail, compact, map and profile responses."""

from __future__ import annotations

from typing import Literal

from ._base import (
    COMPACT_EXAMPLE,
    DETAIL_EXAMPLE,
    MAP_POINT_EXAMPLE,
    SUMMARY_EXAMPLE,
    BaseModel,
    ConfigDict,
    FacilityKind,
    FacilityType,
    Field,
    InclusionClass,
    LocationPrecision,
    OperatorType,
    Ownership,
    OwnershipType,
    RecordStatus,
    date,
    datetime,
    uuid,
)
from .common import (
    FacilityFunctionOut,
    FacilityParentOut,
    FacilityQuality,
    FacilityRelationshipOut,
    FacilityRelativeOut,
    GeographyOut,
    LocationOut,
    SourceEvidence,
    SourceRefOut,
)


class AttributeAssertionOut(BaseModel):
    """One source's claim about one canonical field."""

    id: uuid.UUID
    attribute: str
    source_field: str | None = None
    raw_value: str | None = None
    normalized_value: str | None = None
    transformation_version: str | None = None
    review_status: str
    asserted_at: datetime
    source: SourceEvidence


class SchoolProfileOut(BaseModel):
    deped_school_id: str | None = None
    sector: str | None = None
    school_management: str | None = None
    division: str | None = None
    district: str | None = None
    legislative_district: str | None = None
    settlement_type: str | None = None
    offering_classification: str | None = None
    offers_es: bool | None = None
    offers_jhs: bool | None = None
    offers_shs: bool | None = None
    source_record_id: uuid.UUID | None = None


class HealthProfileOut(BaseModel):
    doh_facility_id: str | None = None
    facility_major_type: str | None = None
    facility_type_detail: str | None = None
    facility_category: str | None = None
    ownership_subclassification: str | None = None
    licensing_status: str | None = None
    bed_capacity: int | None = None
    source_record_id: uuid.UUID | None = None


class UtilityProfileOut(BaseModel):
    doe_facility_code: str | None = None
    resource_type: str | None = None
    technology_type: str | None = None
    connection_type: str | None = None
    grid: str | None = None
    owner_type: str | None = None
    installed_mw: float | None = None
    dependable_mw: float | None = None
    number_of_units: int | None = None
    date_commissioned: str | None = None
    source_record_id: uuid.UUID | None = None


class LicenseOut(BaseModel):
    id: uuid.UUID
    issuing_authority: str | None = None
    license_number: str | None = None
    license_type: str | None = None
    source_status: str | None = None
    valid_from: date | None = None
    valid_until: date | None = None
    source_record_id: uuid.UUID | None = None


class AccreditationOut(BaseModel):
    id: uuid.UUID
    authority: str
    provider_category: str
    benefit_package: str | None = None
    accreditation_category: str | None = None
    bed_count: int | None = None
    sector_code: str | None = None
    source_status: str | None = None
    valid_from: date | None = None
    valid_until: date | None = None
    source_as_of: date | None = None
    telephone: str | None = None
    email: str | None = None
    street_address: str | None = None
    municipality: str | None = None
    page_reference: str | None = None
    source_record_id: uuid.UUID | None = None


class AccreditationListItem(AccreditationOut):
    facility_id: uuid.UUID
    facility_slug: str | None = None
    facility_name: str
    facility_type: FacilityType
    is_synthetic: bool = False


class AccreditationListResponse(BaseModel):
    items: list[AccreditationListItem]
    total: int
    limit: int
    offset: int


class FacilitySummary(BaseModel):
    model_config = ConfigDict(json_schema_extra={"examples": [SUMMARY_EXAMPLE]})

    id: uuid.UUID
    slug: str | None = None
    display_name: str
    facility_type: FacilityType
    facility_subtype: str | None = None
    facility_kind: FacilityKind = "facility"
    inclusion_class: InclusionClass
    ownership: Ownership
    ownership_type: OwnershipType = "UNKNOWN"
    operator_type: OperatorType = "UNKNOWN"
    record_status: RecordStatus
    publication_status: str
    is_synthetic: bool = False
    functions: list[str] = Field(default_factory=list)
    location: LocationOut
    geography: GeographyOut
    source_count: int = 0
    source_refs: list[SourceRefOut] = Field(default_factory=list)
    parent: FacilityParentOut | None = None
    updated_at: datetime


class FacilityDetail(FacilitySummary):
    model_config = ConfigDict(json_schema_extra={"examples": [DETAIL_EXAMPLE]})

    official_name: str | None = None
    access_conditions: str | None = None
    school: SchoolProfileOut | None = None
    health: HealthProfileOut | None = None
    utility: UtilityProfileOut | None = None
    accreditations: list[AccreditationOut] = Field(default_factory=list)
    function_details: list[FacilityFunctionOut] = Field(default_factory=list)
    relationships: list[FacilityRelationshipOut] = Field(default_factory=list)
    parent: FacilityRelativeOut | None = None
    children: list[FacilityRelativeOut] = Field(default_factory=list)
    sources: list[SourceEvidence] = Field(default_factory=list)
    quality: FacilityQuality
    created_at: datetime


class CompactLocationOut(BaseModel):
    """Location fields needed to render a card; full precision data stays on detail."""

    latitude: float | None = None
    longitude: float | None = None
    precision: LocationPrecision = "unknown"
    address_text: str | None = None
    psgc_code: str | None = None


class CompactGeographyOut(BaseModel):
    """Just the labels a card needs; the full hierarchy stays on detail."""

    psgc_code: str | None = None
    region_name: str | None = None
    province_name: str | None = None
    municipality_name: str | None = None


class FacilityCompact(BaseModel):
    """Twelve-key identity and location view for cards and link resolution.

    ``name`` is an alias of ``display_name`` shared with map points so clients
    can render either surface without a field mapping. Constant fields, typed
    profiles, detail-only collections and quality are intentionally omitted.
    """

    model_config = ConfigDict(json_schema_extra={"examples": [COMPACT_EXAMPLE]})

    id: uuid.UUID
    name: str
    slug: str | None = None
    display_name: str
    facility_type: FacilityType
    facility_subtype: str | None = None
    inclusion_class: InclusionClass
    ownership: Ownership
    location: CompactLocationOut
    geography: CompactGeographyOut
    source_refs: list[SourceRefOut] = Field(default_factory=list)
    updated_at: datetime


class FacilityCompactExtended(FacilityCompact):
    """Opt-in sections attached to a compact card via ``include=``.

    Unrequested sections are omitted by the response helper rather than
    rendered as null collections that could be mistaken for "no published rows
    exist". Base compact fields keep their nulls.
    """

    school: SchoolProfileOut | None = None
    health: HealthProfileOut | None = None
    utility: UtilityProfileOut | None = None
    accreditations: list[AccreditationOut] | None = None
    licenses: list[LicenseOut] | None = None
    sources: list[SourceEvidence] | None = None
    assertions: list[AttributeAssertionOut] | None = None


class FacilityCompactListItem(BaseModel):
    """Compact card for list views.

    Same identity/location shape as ``FacilityCompact`` but ``source_refs`` is
    replaced by ``source_count``: a 100-item page stays under the 75 KiB DX
    target. Full refs remain on detail and compact detail.
    """

    id: uuid.UUID
    name: str
    slug: str | None = None
    display_name: str
    facility_type: FacilityType
    facility_subtype: str | None = None
    inclusion_class: InclusionClass
    ownership: Ownership
    location: CompactLocationOut
    geography: CompactGeographyOut
    source_count: int
    updated_at: datetime


class FacilityMapResponse(BaseModel):
    items: list[FacilitySummary]
    limit: int
    truncated: bool = False
    bbox: str | None = None


class FacilityMapPoint(BaseModel):
    """Minimal map feature; deliberately excludes detail-only summary fields."""

    model_config = ConfigDict(json_schema_extra={"examples": [MAP_POINT_EXAMPLE]})

    id: uuid.UUID
    slug: str | None = None
    name: str
    facility_type: FacilityType
    inclusion_class: InclusionClass
    precision: LocationPrecision = "unknown"
    latitude: float
    longitude: float


class FacilityMapCluster(BaseModel):
    latitude: float
    longitude: float
    count: int
    label: str


class FacilityMapPointsResponse(BaseModel):
    bbox: str
    zoom: int
    total: int
    mode: Literal["points", "clusters"]
    points: list[FacilityMapPoint] = Field(default_factory=list)
    clusters: list[FacilityMapCluster] = Field(default_factory=list)
    cell_deg: float | None = None
    truncated: bool = False


class NearbyItem(FacilitySummary):
    """A summary with its straight-line distance from the nearby centre.

    ``distance_m`` is measured from the facility's recorded point (whose
    precision travels in ``location``), never a routed travel time.
    """

    distance_m: float


class NearbyResponse(BaseModel):
    items: list[NearbyItem]
    center: dict[str, float]
    radius_m: int
    limit: int
    truncated: bool = False


class SchoolDetailResponse(BaseModel):
    """Legacy wrapper, kept as the default for /v1/schools/{id}.

    The generated client keeps ``facility: FacilityDetail``; compact variants
    are returned as explicit JSON and documented in the operation description.
    """

    facility: FacilityDetail


class HealthDetailResponse(BaseModel):
    """Legacy wrapper, kept as the default for /v1/health-facilities/{id}."""

    facility: FacilityDetail
    licenses: list[LicenseOut]
    accreditations: list[AccreditationOut]


__all__ = [
    "AccreditationListItem",
    "AccreditationListResponse",
    "AccreditationOut",
    "AttributeAssertionOut",
    "CompactGeographyOut",
    "CompactLocationOut",
    "FacilityCompact",
    "FacilityCompactExtended",
    "FacilityCompactListItem",
    "FacilityDetail",
    "FacilityMapCluster",
    "FacilityMapPoint",
    "FacilityMapPointsResponse",
    "FacilityMapResponse",
    "FacilitySummary",
    "HealthDetailResponse",
    "HealthProfileOut",
    "LicenseOut",
    "NearbyItem",
    "NearbyResponse",
    "SchoolDetailResponse",
    "SchoolProfileOut",
    "UtilityProfileOut",
]
