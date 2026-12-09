from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import MISSING, asdict, dataclass, field
from datetime import date, datetime
from typing import Any, Protocol, overload

from philfacilities_core.domain.taxonomy import (
    FACILITY,
    LOCATION_PRECISION_UNKNOWN,
    REVIEW_STATUS_SOURCE_SUPPLIED,
    UNKNOWN,
)

# A release that rejects more than 10% of its rows is treated as schema drift
# rather than a slightly dirty snapshot. The row floor keeps tiny releases
# (a handful of offices) from being failed on one legitimately malformed row.
DEFAULT_MINIMUM_ACCEPTANCE_RATE = 0.90
DEFAULT_MINIMUM_ACCEPTANCE_ROWS = 20


@dataclass
class ReleaseSpec:
    agency_code: str
    agency_name: str
    dataset_slug: str
    dataset_name: str
    release_label: str
    filename: str
    content: bytes
    description: str | None = None
    source_url: str | None = None
    source_published_at: datetime | None = None
    retrieved_at: datetime | None = None
    reference_period_start: date | None = None
    reference_period_end: date | None = None
    terms_url: str | None = None
    redistribution_status: str = "unknown"
    rights_basis: str | None = None
    attribution_text: str | None = None
    personal_data_status: str | None = None
    requested_publication_status: str | None = None
    access_method: str = "fixture"
    update_pattern: str | None = None
    license_identifier: str | None = None
    authority_level: str | None = None
    coverage_scope: str | None = None
    coverage_note: str | None = None
    is_synthetic: bool = False
    enqueue_cross_source_matches: bool = True
    notes: str | None = None
    # Release-level acceptance policy. A release below the floor is quarantined
    # before any canonical row is touched.
    minimum_acceptance_rate: float = DEFAULT_MINIMUM_ACCEPTANCE_RATE
    minimum_acceptance_rows: int = DEFAULT_MINIMUM_ACCEPTANCE_ROWS
    # Recorded on the publication gate when an operator reviews a manual import
    # or reconciles a registry rights decision.
    rights_reviewer: str | None = None
    rights_review_note: str | None = None


@dataclass
class ParsedRow:
    source_record_key: str
    row_reference: str
    raw_payload: dict[str, Any]
    normalized_payload: dict[str, Any]
    validation_status: str = "valid"


@dataclass
class ParsedRelease:
    rows: list[ParsedRow]
    parser_version: str
    schema_version: str
    warnings: list[dict[str, Any]] = field(default_factory=list)
    # Optional columnar/native payload for a future zero-copy apply path. It is
    # metadata only: every adapter contract and existing list-based consumer
    # keeps working without knowing the extension is installed.
    native_batch: CandidateBatch | None = None


@dataclass
class ValidationIssue:
    code: str
    severity: str
    message: str
    details: dict[str, Any] | None = None
    row_reference: str | None = None


@dataclass
class ValidationResult:
    issues: list[ValidationIssue]
    accepted_rows: int
    rejected_rows: int
    # Row references whose validation failed. The pipeline uses this set to
    # exclude rejected rows from candidate application without re-scanning the
    # issue list, and records it in the run report for reconciliation.
    rejected_row_references: set[str] = field(default_factory=set)
    # True when the release must not touch canonical rows at all (for example a
    # schema-valid file whose rows all failed validation). The pipeline decides
    # this before candidate application, not after.
    failed: bool = False


@dataclass
class LocationData:
    latitude: float | None = None
    longitude: float | None = None
    precision: str = LOCATION_PRECISION_UNKNOWN
    method: str | None = None
    address_text: str | None = None
    postal_code: str | None = None
    psgc_code: str | None = None
    review_status: str = REVIEW_STATUS_SOURCE_SUPPLIED

    def __post_init__(self) -> None:
        # Invariant: precision and method travel with every point (AGENTS.md).
        # Mirrors the curated-input rule in domain/curated.py.
        if (self.latitude is None) != (self.longitude is None):
            raise ValueError("LocationData must supply both latitude and longitude.")
        if self.latitude is not None and not self.method:
            raise ValueError("LocationData.method is required with coordinates.")


@dataclass
class SchoolData:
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


@dataclass
class HealthData:
    doh_facility_id: str | None = None
    facility_major_type: str | None = None
    facility_type_detail: str | None = None
    facility_category: str | None = None
    ownership_subclassification: str | None = None
    licensing_status: str | None = None
    bed_capacity: int | None = None


@dataclass
class UtilityData:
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


@dataclass
class LicenseData:
    issuing_authority: str | None = None
    license_number: str | None = None
    license_type: str | None = None
    source_status: str | None = None
    valid_from: date | None = None
    valid_until: date | None = None


@dataclass
class AccreditationData:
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


@dataclass
class FunctionData:
    function_code: str
    source_value: str | None = None
    valid_from: date | None = None
    valid_to: date | None = None
    capacity_value: float | None = None
    capacity_unit: str | None = None
    designation_status: str | None = None
    evidence: dict[str, Any] | None = None


@dataclass
class FacilityRef:
    """An exact cross-agency reference to a facility.

    The pair ``(agency_code, source_entity_id)`` is resolved through the stored
    source link, never by name. Curated crosswalks use this to attach a new
    source record to an existing canonical facility without inventing a merge.
    """

    agency_code: str
    source_entity_id: str
    display_name: str | None = None


@dataclass
class ParentRef:
    """The containing facility for a candidate that is a unit of a campus.

    ``PARENT_OF`` is stored with the parent as the subject and the child as the
    object. The reference must resolve exactly; a child whose parent cannot be
    resolved is left as source evidence instead of becoming an orphan facility.
    """

    agency_code: str
    source_entity_id: str
    display_name: str | None = None
    evidence: dict[str, Any] | None = None


@dataclass
class FacilityCandidate:
    source_record_key: str
    row_reference: str
    display_name: str
    facility_type: str
    facility_subtype: str | None
    ownership: str
    record_status: str
    location: LocationData
    source_entity_id: str | None = None
    facility_kind: str = FACILITY
    inclusion_class: str | None = None
    ownership_type: str = UNKNOWN
    operator_type: str = UNKNOWN
    access_conditions: str | None = None
    functions: list[FunctionData] = field(default_factory=list)
    school: SchoolData | None = None
    health: HealthData | None = None
    utility: UtilityData | None = None
    licenses: list[LicenseData] = field(default_factory=list)
    accreditations: list[AccreditationData] = field(default_factory=list)
    # An enrichment release fills only missing or placeholder canonical values
    # on an existing facility. It never renames the facility, never replaces an
    # established classification, and never changes the source record that owns
    # an existing school profile.
    enrichment_only: bool = False
    # Some enrichment releases are stale or community-compiled snapshots whose
    # rows must never become new facilities. They link only to a facility that
    # already carries the same agency entity ID; unmatched rows stay as source
    # evidence and are recorded as unresolved.
    link_only: bool = False
    # Curated, exact crosswalks to facilities published by another agency. They
    # are consulted only when the candidate's own agency entity ID does not
    # match, and the resolved pair is recorded in the link evidence.
    link_refs: list[FacilityRef] = field(default_factory=list)
    # A campus unit points at its containing facility. The relationship is
    # written only after the parent resolves; unresolved parents never produce
    # a child facility.
    parent: ParentRef | None = None


class CandidateBatch(Sequence[FacilityCandidate]):
    """Lazy, list-compatible view over compact candidate rows.

    Native parsers can hand the pipeline contiguous row buffers (JSON mappings)
    without allocating a ``FacilityCandidate`` per source row up front. The
    objects are materialised on first access, indexed or iterated, so the
    existing ``SourceAdapter`` contract, golden replay, and contract tests all
    see ordinary candidates. ``native_rows`` exposes the untouched buffer to a
    future binary-COPY apply stage.
    """

    def __init__(
        self,
        rows: Sequence[dict[str, Any]],
        *,
        parser_version: str = "",
        native: bool = False,
    ) -> None:
        self.native_rows = rows
        self.parser_version = parser_version
        self.native = native
        self.columns: tuple[str, ...] = tuple(rows[0]) if rows else ()
        self._cache: dict[int, FacilityCandidate] = {}

    def __len__(self) -> int:
        return len(self.native_rows)

    def __iter__(self) -> Iterator[FacilityCandidate]:
        for index in range(len(self)):
            yield self[index]

    @overload
    def __getitem__(self, index: int) -> FacilityCandidate: ...

    @overload
    def __getitem__(self, index: slice) -> Sequence[FacilityCandidate]: ...

    def __getitem__(self, index):
        if isinstance(index, slice):
            return [self[position] for position in range(*index.indices(len(self)))]
        candidate = self._cache.get(index)
        if candidate is None:
            candidate = _candidate_from_mapping(self.native_rows[index])
            self._cache[index] = candidate
        return candidate

    def release_cache(self) -> None:
        """Drop materialised candidates after their batch has been applied."""

        self._cache.clear()


def candidate_batch_from_candidates(
    candidates: list[FacilityCandidate], *, parser_version: str = "", native: bool = False
) -> CandidateBatch:
    """Wrap already-built candidates as a lazy batch without losing fields."""

    return CandidateBatch(
        [asdict(candidate) for candidate in candidates],
        parser_version=parser_version,
        native=native,
    )


_SINGLE_NESTED = {
    "location": LocationData,
    "school": SchoolData,
    "health": HealthData,
    "utility": UtilityData,
    "parent": ParentRef,
}
_LIST_NESTED = {
    "functions": FunctionData,
    "licenses": LicenseData,
    "accreditations": AccreditationData,
    "link_refs": FacilityRef,
}


def _candidate_from_mapping(mapping: dict[str, Any]) -> FacilityCandidate:
    """Build one dataclass candidate from a compact native row mapping."""

    values: dict[str, Any] = {}
    for field_info in FacilityCandidate.__dataclass_fields__.values():
        name = field_info.name
        if name not in mapping:
            if field_info.default is MISSING and field_info.default_factory is MISSING:
                values[name] = None
            continue
        if mapping[name] is None:
            if field_info.default is MISSING and field_info.default_factory is MISSING:
                values[name] = None
            continue
        raw = mapping[name]
        if name in _SINGLE_NESTED and isinstance(raw, dict):
            values[name] = _SINGLE_NESTED[name](**raw)
        elif name in _LIST_NESTED and isinstance(raw, list):
            item_type = _LIST_NESTED[name]
            values[name] = [
                item if isinstance(item, item_type) else item_type(**item) for item in raw
            ]
        else:
            values[name] = raw
    return FacilityCandidate(**values)


class SourceAdapter(Protocol):
    """Contract every source adapter must satisfy.

    Acquisition belongs to the connector (see ``sources.connectors``).  The
    generic pipeline owns preserve/resolve/publish/report; adapters own only
    parse, validation, and normalization.
    """

    source_code: str
    parser_version: str
    schema_version: str

    def parse(self, spec: ReleaseSpec) -> ParsedRelease: ...

    def validate(self, parsed: ParsedRelease) -> ValidationResult: ...

    def normalize(self, parsed: ParsedRelease) -> Sequence[FacilityCandidate]: ...
