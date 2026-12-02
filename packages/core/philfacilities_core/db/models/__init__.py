"""SQLAlchemy models, split by schema domain. All share the single Base metadata."""

from __future__ import annotations

from ..base import NAMING_CONVENTION, Base, created_at, uuid7_pk, uuid_pk
from .evidence import (
    AttributeAssertion,
    CorrectionSuggestion,
    FacilityAttributeFusion,
    MatchCandidate,
    QualityIssue,
)
from .facility import (
    Facility,
    FacilityChangeEvent,
    FacilityFunction,
    FacilityLocation,
    FacilityRelationship,
    FacilitySlugAlias,
    FacilitySourceLink,
)
from .geography import (
    AdministrativeUnit,
    GeographicRelease,
    GeographyCrosswalk,
    OsmAdminBoundary,
    PopulationObservation,
)
from .operations import (
    IngestionRun,
    SourceCheck,
)
from .profiles import (
    HealthAccreditation,
    HealthLicense,
    HealthProfile,
    SchoolProfile,
    UtilityProfile,
)
from .source import (
    Agency,
    Dataset,
    PublicationGate,
    Release,
    ReleaseFacilitySnapshot,
    SourceRecord,
)

__all__ = [
    "NAMING_CONVENTION",
    "AdministrativeUnit",
    "Agency",
    "AttributeAssertion",
    "Base",
    "CorrectionSuggestion",
    "Dataset",
    "Facility",
    "FacilityAttributeFusion",
    "FacilityChangeEvent",
    "FacilityFunction",
    "FacilityLocation",
    "FacilityRelationship",
    "FacilitySlugAlias",
    "FacilitySourceLink",
    "GeographicRelease",
    "GeographyCrosswalk",
    "HealthAccreditation",
    "HealthLicense",
    "HealthProfile",
    "IngestionRun",
    "MatchCandidate",
    "OsmAdminBoundary",
    "PopulationObservation",
    "PublicationGate",
    "QualityIssue",
    "Release",
    "ReleaseFacilitySnapshot",
    "SchoolProfile",
    "SourceCheck",
    "SourceRecord",
    "UtilityProfile",
    "created_at",
    "uuid7_pk",
    "uuid_pk",
]
