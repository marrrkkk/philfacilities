from __future__ import annotations

import uuid
from datetime import date, datetime
from typing import Any, Literal

from philfacilities_core.domain.taxonomy import (
    FACILITY_CATEGORIES,
    INCLUSION_CLASSES,
    OWNERSHIP_TYPES,
    OWNERSHIP_VALUES,
    RECORD_STATUSES,
)
from pydantic import BaseModel, ConfigDict, Field

from philfacilities_api.examples import (
    COMPACT_EXAMPLE,
    DETAIL_EXAMPLE,
    ERROR_EXAMPLES,
    FIELD_COVERAGE_EXAMPLE,
    MAP_POINT_EXAMPLE,
    SUMMARY_EXAMPLE,
)

FacilityType = Literal[*FACILITY_CATEGORIES]
InclusionClass = Literal[*INCLUSION_CLASSES]
Ownership = Literal[*OWNERSHIP_VALUES]
OwnershipType = Literal[*OWNERSHIP_TYPES]
OperatorType = OwnershipType
FacilityKind = Literal[
    "facility",
    "site",
    "building",
    "facility_unit",
    "infrastructure_asset",
    "project",
]
CoverageScope = Literal[
    # Legacy value still present in earlier retained source datasets.
    "NATIONAL",
    "NATIONAL_OFFICIAL_INVENTORY",
    "NATIONAL_PARTIAL",
    "REGIONAL",
    "PARTICIPATING_LGUS",
    "SELECTED_LGUS",
    "SINGLE_LGU",
    "DIRECTORY_SUBSET",
    "DISCOVERY_LAYER",
    "UNKNOWN_COVERAGE",
]
RecordStatus = Literal[*RECORD_STATUSES]
LocationPrecision = Literal[
    "gps_verified",
    "field_verified",
    "source_gps",
    "map_geocoded",
    "barangay_centroid",
    "unknown",
]


class ORMModel(BaseModel):
    model_config = ConfigDict(from_attributes=True)


__all__ = [
    "COMPACT_EXAMPLE",
    "DETAIL_EXAMPLE",
    "ERROR_EXAMPLES",
    "FACILITY_CATEGORIES",
    "FIELD_COVERAGE_EXAMPLE",
    "INCLUSION_CLASSES",
    "MAP_POINT_EXAMPLE",
    "OWNERSHIP_TYPES",
    "OWNERSHIP_VALUES",
    "RECORD_STATUSES",
    "SUMMARY_EXAMPLE",
    "Any",
    "BaseModel",
    "ConfigDict",
    "CoverageScope",
    "FacilityKind",
    "FacilityType",
    "Field",
    "InclusionClass",
    "Literal",
    "LocationPrecision",
    "ORMModel",
    "OperatorType",
    "Ownership",
    "OwnershipType",
    "RecordStatus",
    "annotations",
    "date",
    "datetime",
    "uuid",
]
