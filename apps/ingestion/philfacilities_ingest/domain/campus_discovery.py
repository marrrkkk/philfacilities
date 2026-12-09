"""Deterministic campus candidate discovery.

This module answers one question without writing a relationship: which
published facilities look like a multi-facility campus, and what evidence is
still missing before a reviewer can link them?

The census is deliberately conservative. A name-prefix cluster, a shared PSGC,
an OSM campus tag, or an existing ``PARENT_OF`` edge can put a facility in the
queue, but none of them can create an edge. Only a reviewed campus manifest can
do that. Every candidate therefore receives a class, a reason, and (when it is
unresolved) the missing evidence and an owner role.
"""

from __future__ import annotations

import math
import re
import uuid
from collections import defaultdict
from collections.abc import Iterable
from dataclasses import dataclass, field
from decimal import Decimal
from functools import cached_property
from typing import Any

from philfacilities_core.db.models import (
    AdministrativeUnit,
    Facility,
    FacilityLocation,
    FacilityRelationship,
    FacilitySourceLink,
    SourceRecord,
)
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from philfacilities_ingest.pipeline.build_manifest import facility_key_map

PUBLISHED = "public"
MERGED = "merged"
PARENT_OF = "PARENT_OF"

# A campus name is a queue signal, not a parent claim.
CAMPUS_NAME_RE = re.compile(r"\b(campus|annex|extension)\b", re.IGNORECASE)
# A unit after its parent institution: "University of the Philippines Manila
# College of Medicine". The prefix must itself name an institution, so
# "Aurora State College of Technology" is not mistaken for a unit.
NAMED_UNIT_RE = re.compile(
    r".*\b(university|college|institute|school)\b.+\b"
    r"(college|faculty|faculties|school|institute|conservatory|department)\s+(of|for)\b",
    re.IGNORECASE,
)
ACADEMIC_UNIT_RE = re.compile(
    # A standalone unit name: "College of Medicine", "Graduate School".
    r"^\s*(college|faculty|faculties|school|institute|conservatory|department)\s+(of|for)\b"
    r"|^\s*graduate\s+school\b"
    # A department anywhere in a school name is a unit, not a campus.
    r"|\bdepartment\s+(of|for)\b"
    # A unit after its parent institution.
    r"|" + NAMED_UNIT_RE.pattern,
    re.IGNORECASE,
)
# A standalone "College of Saint Catherine" or "College of Divine Wisdom" is an
# institution, not a unit of a larger campus. A CHED-HEI ref is the stronger
# signal; this pattern covers OSM-only duplicates of the same institution.
STANDALONE_INSTITUTION_RE = re.compile(
    r"^\s*(college|school|institute)\s+(of|for)\s+"
    r"(saint|st\.?|san|santa|santo|our\s+lady|the\s+(holy|immaculate|most\s+holy|sacred)"
    r"|divine|mary|sacred|holy)\b",
    re.IGNORECASE,
)
HEI_NAME_RE = re.compile(r"\b(university|college|institute)\b", re.IGNORECASE)
# A building or landmark can be tagged amenity=college in OSM without being a
# campus. It is never a parent for nearby academic units.
BUILDING_NAME_RE = re.compile(
    r"\b(building|bldg|hall|gym|gymnasium|library|laboratory|lab|auditorium|stadium"
    r"|pavilion|covered\s+court|room|classroom|office|center|centre|centrum|complex"
    r"|clinic|guard\s+house|administration|admin|research\s*(&|and)\s*development)\b",
    re.IGNORECASE,
)
# OSM sometimes labels a campus building with a short acronym ("Farmi",
# "Isrds", "Cpadm", "Admin"). A single short token is a building/unit label,
# not a campus parent, unless it already has children or a manifest.
SHORT_LABEL_RE = re.compile(r"^[A-Za-z0-9&.'-]{1,6}$")
# The unit suffix after the parent name must *start* with an academic unit.
# Searching anywhere would let "CIT" match "City College of ..." and "INTE"
# match every "Integrated ..." school.
ACADEMIC_SUFFIX_RE = re.compile(
    r"^\s*(college|faculty|faculties|school|institute|conservatory|department)\s*(of|for)"
    r"|^\s*graduate\s*school",
    re.IGNORECASE,
)
ACRONYM_STOPWORDS = frozenset(
    {
        "of",
        "the",
        "and",
        "for",
        "at",
        "in",
        "on",
        "de",
        "del",
        "la",
        "las",
        "los",
        "ng",
        "sa",
    }
)

# Same-campus proximity is only a queue signal. 0.02 degrees is roughly 2 km.
NEAR_DEGREES = Decimal("0.02")

CLASS_LINKED = "linked"
CLASS_SINGLE_UNIT = "single_unit"
CLASS_UNRESOLVED = "unresolved"
CLASS_NOT_A_CAMPUS = "not_a_campus"

OWNER_CAMPUS_REVIEWER = "role:campus-reviewer"
OWNER_DATA_MAINTAINER = "role:data-maintainer"


@dataclass(frozen=True)
class FacilitySnapshot:
    facility_id: uuid.UUID
    slug: str
    display_name: str
    facility_type: str | None
    facility_subtype: str | None
    facility_kind: str | None
    psgc_code: str | None
    latitude: Decimal | None
    longitude: Decimal | None
    facility_key: str | None
    refs: tuple[tuple[str, str], ...]
    existing_parent_id: uuid.UUID | None
    osm_campus: bool = False
    osm_building: bool = False

    @property
    def normalized_name(self) -> str:
        return normalize_name(self.display_name)

    @property
    def is_hei_like(self) -> bool:
        return self.facility_type == "school" and (
            self.facility_subtype == "HIGHER_EDUCATION_INSTITUTION"
            or bool(HEI_NAME_RE.search(self.display_name))
        )

    @property
    def has_ched_hei_ref(self) -> bool:
        return any(ref.startswith("CHED-HEI:") for _agency, ref in self.refs)

    @property
    def is_standalone_hei(self) -> bool:
        """True when a unit-shaped name is actually a standalone institution.

        CHED recognises the record as an HEI, or the name is a saint/religious
        institution name. Neither is a unit of a larger campus. An explicit
        ``facility_unit`` kind or an existing parent still wins.
        """

        if self.existing_parent_id is not None or self.facility_kind == "facility_unit":
            return False
        if self.has_ched_hei_ref:
            return True
        if NAMED_UNIT_RE.search(self.display_name):
            return False
        return bool(STANDALONE_INSTITUTION_RE.match(self.display_name))

    @cached_property
    def is_academic_unit(self) -> bool:
        if self.is_building_name:
            return False
        if self.facility_kind == "facility_unit" and self.facility_type == "school":
            return True
        if self.is_standalone_hei:
            return False
        if self.facility_type != "school":
            return False
        return bool(ACADEMIC_UNIT_RE.search(self.display_name))

    @property
    def has_campus_name(self) -> bool:
        # "Annex" and "extension" are generic administrative suffixes (city
        # hall annex, health center extension). They are a campus signal only
        # for school records and school units.
        if self.facility_type != "school" and self.facility_kind != "facility_unit":
            return False
        return bool(CAMPUS_NAME_RE.search(self.display_name))

    @property
    def is_building_name(self) -> bool:
        name = self.display_name.strip()
        if self.facility_kind != "facility_unit" and SHORT_LABEL_RE.match(name):
            return True
        return bool(BUILDING_NAME_RE.search(self.display_name))

    @property
    def is_building_like(self) -> bool:
        # An OSM feature tagged building=* without a campus tag is a building,
        # even when its name has no building word ("Forestry Annex"). This
        # blocks it as a parent; it does not stop a named college building from
        # being an academic unit.
        if self.osm_building and not self.osm_campus:
            return True
        return self.is_building_name

    @property
    def source_count(self) -> int:
        return len(self.refs)

    @property
    def candidate_key(self) -> str:
        if self.facility_key:
            return f"facility:{self.facility_key}"
        return f"unlinked:{self.slug}"


@dataclass(frozen=True)
class SuspectedUnit:
    facility_id: uuid.UUID
    display_name: str
    facility_key: str | None
    signal: str
    distance_degrees: Decimal | None = None
    psgc_code: str | None = None

    @property
    def candidate_key(self) -> str:
        if self.facility_key:
            return f"facility:{self.facility_key}"
        return f"unlinked:{self.display_name}"


@dataclass
class CampusCandidate:
    candidate_key: str
    display_name: str
    facility_id: uuid.UUID
    facility_key: str | None
    classification: str
    reason: str
    priority: int
    priority_components: dict[str, int]
    evidence: dict[str, Any]
    missing_evidence: list[str] = field(default_factory=list)
    owner: str = OWNER_CAMPUS_REVIEWER
    suspected_units: list[SuspectedUnit] = field(default_factory=list)
    existing_child_count: int = 0
    manifest_key: str | None = None
    region_code: str | None = None
    region_name: str | None = None
    facility_type: str | None = None
    facility_subtype: str | None = None
    warnings: list[dict[str, Any]] = field(default_factory=list)

    def as_dict(self) -> dict[str, Any]:
        return {
            "candidate_key": self.candidate_key,
            "display_name": self.display_name,
            "class": self.classification,
            "reason": self.reason,
            "priority": self.priority,
            "priority_components": self.priority_components,
            "evidence": self.evidence,
            "missing_evidence": self.missing_evidence,
            "owner": self.owner,
            "parent_count": 1,
            "child_count": self.existing_child_count,
            "expected_child_count": len(self.suspected_units),
            "suspected_unit_count": len(self.suspected_units),
            "suspected_units": [
                {
                    "facility_id": str(unit.facility_id),
                    "display_name": unit.display_name,
                    "facility_key": unit.facility_key,
                    "signal": unit.signal,
                    "distance_degrees": (
                        str(unit.distance_degrees) if unit.distance_degrees is not None else None
                    ),
                    "psgc_code": unit.psgc_code,
                }
                for unit in self.suspected_units
            ],
            "manifest_key": self.manifest_key,
            "region_code": self.region_code,
            "region_name": self.region_name,
            "facility_type": self.facility_type,
            "facility_subtype": self.facility_subtype,
            "warnings": self.warnings,
            "parent": {
                "facility_id": str(self.facility_id),
                "facility_key": self.facility_key,
                "display_name": self.display_name,
            },
        }


def normalize_name(value: str | None) -> str:
    return re.sub(r"[^a-z0-9]+", "", (value or "").casefold())


def acronym(value: str) -> str:
    words = re.findall(r"[A-Za-z][A-Za-z0-9]*", value)
    letters = [word[0] for word in words if word.casefold() not in ACRONYM_STOPWORDS]
    return "".join(letters).casefold()


def _distance(a: FacilitySnapshot, b: FacilitySnapshot) -> Decimal | None:
    if a.latitude is None or a.longitude is None or b.latitude is None or b.longitude is None:
        return None
    distance = math.hypot(
        float(a.latitude) - float(b.latitude),
        float(a.longitude) - float(b.longitude),
    )
    return Decimal(str(distance))


def _grid_cell(value: Decimal) -> int:
    """Return the proximity cell for a coordinate at ``NEAR_DEGREES`` resolution."""

    return math.floor(float(value) / float(NEAR_DEGREES))


def _region_maps(session: Session) -> tuple[dict[str, str], dict[str, str]]:
    rows = session.execute(
        select(AdministrativeUnit.psgc_code, AdministrativeUnit.name).where(
            AdministrativeUnit.geographic_level == "region"
        )
    ).all()
    by_code = {str(code): str(name) for code, name in rows}
    by_prefix = {str(code)[:2]: str(name) for code, name in rows}
    return by_code, by_prefix


def _snapshots(session: Session) -> dict[uuid.UUID, FacilitySnapshot]:
    keys = facility_key_map(session)
    edges = session.execute(
        select(
            FacilityRelationship.object_facility_id,
            FacilityRelationship.subject_facility_id,
        ).where(FacilityRelationship.relationship_type == PARENT_OF)
    ).all()
    parent_by_child = {child: parent for child, parent in edges}

    # The OSM extract tags every school as amenity=school, so that value is not
    # a campus signal. Only university/college features raise a candidate.
    osm_rows = session.execute(
        select(FacilitySourceLink.facility_id)
        .join(SourceRecord, SourceRecord.id == FacilitySourceLink.source_record_id)
        .where(SourceRecord.raw_payload["amenity"].astext.in_(("university", "college")))
        .distinct()
    ).all()
    osm_campus_ids = {row[0] for row in osm_rows}
    osm_building_rows = session.execute(
        select(FacilitySourceLink.facility_id)
        .join(SourceRecord, SourceRecord.id == FacilitySourceLink.source_record_id)
        .where(SourceRecord.raw_payload["building"].astext.is_not(None))
        .distinct()
    ).all()
    osm_building_ids = {row[0] for row in osm_building_rows}

    rows = session.execute(
        select(
            Facility.id,
            Facility.slug,
            Facility.display_name,
            Facility.facility_type,
            Facility.facility_subtype,
            Facility.facility_kind,
            FacilityLocation.psgc_code,
            FacilityLocation.latitude,
            FacilityLocation.longitude,
        )
        .outerjoin(
            FacilityLocation,
            (FacilityLocation.facility_id == Facility.id) & (FacilityLocation.is_current.is_(True)),
        )
        .where(
            Facility.publication_status == PUBLISHED,
            Facility.record_status != MERGED,
            or_(
                Facility.facility_type == "school",
                Facility.facility_kind == "facility_unit",
                Facility.display_name.op("~*")(
                    r"(university|college|institute|faculty|school|campus|annex|extension)"
                ),
            ),
        )
    ).all()

    snapshots: dict[uuid.UUID, FacilitySnapshot] = {}
    for (
        facility_id,
        slug,
        display_name,
        facility_type,
        facility_subtype,
        facility_kind,
        psgc_code,
        latitude,
        longitude,
    ) in rows:
        key = keys.get(facility_id)
        refs: tuple[tuple[str, str], ...] = ()
        if key:
            refs = tuple(
                tuple(part.split(":", 1))  # type: ignore[misc]
                for part in key.split("|")
                if ":" in part
            )
        snapshots[facility_id] = FacilitySnapshot(
            facility_id=facility_id,
            slug=slug,
            display_name=display_name,
            facility_type=facility_type,
            facility_subtype=facility_subtype,
            facility_kind=facility_kind,
            psgc_code=psgc_code,
            latitude=latitude,
            longitude=longitude,
            facility_key=key,
            refs=refs,
            existing_parent_id=parent_by_child.get(facility_id),
            osm_campus=facility_id in osm_campus_ids,
            osm_building=facility_id in osm_building_ids,
        )
    return snapshots


def _assign_suspected_units(
    snapshots: dict[uuid.UUID, FacilitySnapshot],
    parents: Iterable[FacilitySnapshot],
) -> dict[uuid.UUID, list[SuspectedUnit]]:
    """Attach academic units to the most specific parent candidate.

    Prefix and acronym lookups are indexed instead of scanning every parent for
    every unit; the same-area fallback is limited to parents in the same PSGC
    and a 3x3 proximity grid. The result is still a queue signal only.
    """

    parents = list(parents)
    by_name: dict[str, list[FacilitySnapshot]] = defaultdict(list)
    by_acronym: dict[str, list[FacilitySnapshot]] = defaultdict(list)
    grid: dict[tuple[str, int, int], list[FacilitySnapshot]] = defaultdict(list)
    for parent in parents:
        normalized = parent.normalized_name
        if len(normalized) >= 12:
            by_name[normalized].append(parent)
        parent_acronym = acronym(parent.display_name)
        if len(parent_acronym) >= 3:
            by_acronym[parent_acronym].append(parent)
        if parent.psgc_code and parent.latitude is not None and parent.longitude is not None:
            grid[
                (parent.psgc_code, _grid_cell(parent.latitude), _grid_cell(parent.longitude))
            ].append(parent)
    acronym_lengths = sorted({len(key) for key in by_acronym})

    suspected: dict[uuid.UUID, list[SuspectedUnit]] = defaultdict(list)
    for unit in snapshots.values():
        if not unit.is_academic_unit:
            continue
        normalized = unit.normalized_name
        candidates: list[tuple[int, FacilitySnapshot, str]] = []
        seen: set[uuid.UUID] = set()
        for length in range(12, len(normalized) + 1):
            for parent in by_name.get(normalized[:length], ()):
                if parent.facility_id == unit.facility_id or parent.facility_id in seen:
                    continue
                suffix = normalized[length:]
                if suffix and ACADEMIC_SUFFIX_RE.match(suffix):
                    candidates.append((length, parent, "name_prefix"))
                    seen.add(parent.facility_id)
        for length in acronym_lengths:
            if length > len(normalized):
                continue
            for parent in by_acronym.get(normalized[:length], ()):
                if parent.facility_id == unit.facility_id or parent.facility_id in seen:
                    continue
                suffix = normalized[length:]
                if suffix and ACADEMIC_SUFFIX_RE.match(suffix):
                    candidates.append((len(parent.normalized_name), parent, "acronym_prefix"))
                    seen.add(parent.facility_id)
        if (
            not candidates
            and unit.psgc_code
            and unit.latitude is not None
            and unit.longitude is not None
        ):
            # A shared PSGC plus proximity is a queue signal, not a link. Both
            # sides need a PSGC so a missing code cannot silently widen the net.
            latitude_cell = _grid_cell(unit.latitude)
            longitude_cell = _grid_cell(unit.longitude)
            for lat_offset in (-1, 0, 1):
                for lon_offset in (-1, 0, 1):
                    for parent in grid.get(
                        (
                            unit.psgc_code,
                            latitude_cell + lat_offset,
                            longitude_cell + lon_offset,
                        ),
                        (),
                    ):
                        if parent.facility_id == unit.facility_id:
                            continue
                        distance = _distance(parent, unit)
                        if distance is not None and distance <= NEAR_DEGREES:
                            candidates.append((0, parent, "same_area"))
        if not candidates:
            continue
        # Prefer the longest parent name, then the closest point. This keeps a
        # college under the most specific campus rather than a system parent.
        candidates.sort(
            key=lambda item: (
                -item[0],
                _distance(item[1], unit) or Decimal("999"),
                item[1].display_name,
            )
        )
        _length, parent, signal = candidates[0]
        distance = _distance(parent, unit)
        suspected[parent.facility_id].append(
            SuspectedUnit(
                facility_id=unit.facility_id,
                display_name=unit.display_name,
                facility_key=unit.facility_key,
                signal=signal,
                distance_degrees=distance,
                psgc_code=unit.psgc_code,
            )
        )
    for units in suspected.values():
        units.sort(key=lambda item: item.display_name)
    return suspected


def _priority(
    *,
    existing_child_count: int,
    suspected_count: int,
    has_campus_name: bool,
    osm_campus: bool,
    source_count: int,
    is_academic_orphan: bool,
) -> tuple[int, dict[str, int]]:
    components = {
        "existing_edges": min(existing_child_count, 10) * 20,
        "suspected_units": min(suspected_count, 10) * 30,
        "campus_name": 40 if has_campus_name else 0,
        "osm_campus": 25 if osm_campus else 0,
        "sources": min(source_count, 3) * 5,
        "academic_orphan": 35 if is_academic_orphan else 0,
    }
    return sum(components.values()), components


def _candidate_for(
    snapshot: FacilitySnapshot,
    *,
    suspected: list[SuspectedUnit],
    existing_child_count: int,
    region_code: str | None,
    region_name: str | None,
) -> CampusCandidate:
    is_orphan = snapshot.is_academic_unit and snapshot.existing_parent_id is None and not suspected
    if snapshot.is_building_like and not existing_child_count:
        classification = CLASS_NOT_A_CAMPUS
        reason = (
            "Building or landmark name; a nearby academic unit does not make it a "
            "multi-facility campus."
        )
        missing = []
        owner = OWNER_DATA_MAINTAINER
    elif existing_child_count:
        classification = CLASS_UNRESOLVED
        reason = (
            "Existing PARENT_OF hierarchy has no reviewed campus manifest; "
            "migrate it to an exact-ref manifest."
        )
        missing = ["reviewed campus manifest with exact refs for every child"]
        owner = OWNER_CAMPUS_REVIEWER
    elif len(suspected) >= 2:
        classification = CLASS_UNRESOLVED
        reason = (
            f"{len(suspected)} academic units share this campus name, but the official "
            "unit list and exact refs have not been reviewed."
        )
        missing = ["official unit list URL", "exact ref for every unit"]
        owner = OWNER_CAMPUS_REVIEWER
    elif len(suspected) == 1:
        classification = CLASS_UNRESOLVED
        reason = (
            "One academic unit shares this campus name; verify whether the official "
            "list has more units before linking."
        )
        missing = ["official unit list"]
        owner = OWNER_CAMPUS_REVIEWER
    elif is_orphan:
        classification = CLASS_UNRESOLVED
        reason = "Academic unit has no parent campus."
        missing = ["parent campus exact ref"]
        owner = OWNER_CAMPUS_REVIEWER
    elif snapshot.has_campus_name:
        classification = CLASS_UNRESOLVED
        reason = "Campus/annex/extension name without a reviewed unit list."
        missing = ["official unit list", "exact refs for every unit"]
        owner = OWNER_CAMPUS_REVIEWER
    elif snapshot.osm_campus:
        classification = CLASS_UNRESOLVED
        reason = (
            "OSM campus feature; no structural relation membership or official unit "
            "list is stored in the snapshot."
        )
        missing = ["OSM relation membership or official unit list"]
        owner = OWNER_CAMPUS_REVIEWER
    else:
        classification = CLASS_NOT_A_CAMPUS
        reason = (
            "No academic unit, campus/annex name, OSM campus feature, or existing "
            "hierarchy signal; this is an institution record, not a confirmed "
            "multi-facility campus."
        )
        missing = []
        owner = OWNER_DATA_MAINTAINER

    priority, components = _priority(
        existing_child_count=existing_child_count,
        suspected_count=len(suspected),
        has_campus_name=snapshot.has_campus_name,
        osm_campus=snapshot.osm_campus,
        source_count=snapshot.source_count,
        is_academic_orphan=is_orphan,
    )
    evidence: dict[str, Any] = {
        "source": "campus_discovery",
        "signals": {
            "hei_like": snapshot.is_hei_like,
            "academic_unit": snapshot.is_academic_unit,
            "campus_name": snapshot.has_campus_name,
            "osm_campus": snapshot.osm_campus,
            "existing_parent_edges": existing_child_count,
            "suspected_units": len(suspected),
            "source_count": snapshot.source_count,
        },
        "psgc_code": snapshot.psgc_code,
        "has_point": snapshot.latitude is not None and snapshot.longitude is not None,
    }
    warnings: list[dict[str, Any]] = []
    if snapshot.has_campus_name and len(suspected) == 0:
        warnings.append(
            {
                "code": "CAMPUS_NAME_ONLY",
                "message": "The name says campus/annex/extension; no unit evidence is stored.",
            }
        )
    if snapshot.osm_campus and len(suspected) == 0:
        warnings.append(
            {
                "code": "CAMPUS_OSM_ONLY",
                "message": "OSM campus tag only; relation membership is not in the snapshot.",
            }
        )
    return CampusCandidate(
        candidate_key=snapshot.candidate_key,
        display_name=snapshot.display_name,
        facility_id=snapshot.facility_id,
        facility_key=snapshot.facility_key,
        classification=classification,
        reason=reason,
        priority=priority,
        priority_components=components,
        evidence=evidence,
        missing_evidence=missing,
        owner=owner,
        suspected_units=suspected,
        existing_child_count=existing_child_count,
        region_code=region_code,
        region_name=region_name,
        facility_type=snapshot.facility_type,
        facility_subtype=snapshot.facility_subtype,
        warnings=warnings,
    )


def build_candidate_census(
    session: Session,
    *,
    exclude_facility_ids: set[uuid.UUID] | None = None,
) -> list[CampusCandidate]:
    """Classify every non-manifest campus candidate in the published frame."""

    exclude = exclude_facility_ids or set()
    snapshots = _snapshots(session)
    for facility_id in exclude:
        snapshots.pop(facility_id, None)

    existing_counts: dict[uuid.UUID, int] = defaultdict(int)
    for snapshot in snapshots.values():
        if snapshot.existing_parent_id is not None:
            existing_counts[snapshot.existing_parent_id] += 1

    parent_candidates = [
        snapshot
        for snapshot in snapshots.values()
        if snapshot.facility_id not in exclude
        and (
            snapshot.is_hei_like
            or snapshot.has_campus_name
            or snapshot.osm_campus
            or snapshot.facility_id in existing_counts
        )
    ]
    # A college or a building is a unit/site, not a campus parent, unless it
    # already has children. Otherwise "College of Science" collects every
    # nearby department and "Multi-Purpose Building" becomes a campus.
    eligible_parents = [
        snapshot
        for snapshot in parent_candidates
        if (not snapshot.is_academic_unit and not snapshot.is_building_like)
        or snapshot.facility_id in existing_counts
    ]
    suspected = _assign_suspected_units(snapshots, eligible_parents)
    attached = {unit.facility_id for units in suspected.values() for unit in units}
    _region_by_code, region_by_prefix = _region_maps(session)

    candidates: list[CampusCandidate] = []
    seen: set[uuid.UUID] = set()
    for parent in parent_candidates:
        if parent.facility_id in seen:
            continue
        # Academic units without children are handled by the orphan pass below;
        # they are units, not campus parents.
        if parent.is_academic_unit and not existing_counts.get(parent.facility_id):
            continue
        # A suspected unit with no units or children of its own is evidence
        # under its parent, not a second candidate row.
        if (
            parent.facility_id in attached
            and not suspected.get(parent.facility_id)
            and not existing_counts.get(parent.facility_id)
        ):
            continue
        seen.add(parent.facility_id)
        psgc = parent.psgc_code
        region_code = str(psgc)[:2] if psgc else None
        candidates.append(
            _candidate_for(
                parent,
                suspected=suspected.get(parent.facility_id, []),
                existing_child_count=existing_counts.get(parent.facility_id, 0),
                region_code=region_code,
                region_name=region_by_prefix.get(region_code) if region_code else None,
            )
        )

    # An academic unit or building with no parent is its own candidate. It is
    # not silently dropped because it is not a campus parent.
    attached = {unit.facility_id for units in suspected.values() for unit in units}
    for snapshot in snapshots.values():
        if (
            snapshot.facility_id in seen
            or snapshot.facility_id in attached
            or snapshot.existing_parent_id is not None
            or not snapshot.is_academic_unit
        ):
            continue
        region_code = str(snapshot.psgc_code)[:2] if snapshot.psgc_code else None
        candidates.append(
            _candidate_for(
                snapshot,
                suspected=[],
                existing_child_count=0,
                region_code=region_code,
                region_name=region_by_prefix.get(region_code) if region_code else None,
            )
        )

    candidates.sort(key=lambda item: (-item.priority, item.candidate_key))
    return candidates


def coverage_aggregates(candidates: list[dict[str, Any]]) -> dict[str, Any]:
    """Build the summary, top-500 progress, and regional/type breakdowns."""

    classes: dict[str, int] = {
        CLASS_LINKED: 0,
        CLASS_SINGLE_UNIT: 0,
        CLASS_UNRESOLVED: 0,
        CLASS_NOT_A_CAMPUS: 0,
    }
    for candidate in candidates:
        classes[candidate["class"]] = classes.get(candidate["class"], 0) + 1

    ranked = [candidate for candidate in candidates if candidate.get("priority", 0) > 0]
    ranked.sort(
        key=lambda item: (
            -int(item.get("priority", 0)),
            str(item["candidate_key"]),
        )
    )
    top = ranked[:500]
    linked_top = sum(1 for candidate in top if candidate["class"] == CLASS_LINKED)
    share = (linked_top / len(top)) if top else 0.0

    by_region: dict[str, dict[str, Any]] = {}
    by_type: dict[str, dict[str, Any]] = {}
    for candidate in candidates:
        region_code = candidate.get("region_code") or "unknown"
        region = by_region.setdefault(
            region_code,
            {
                "region_code": region_code,
                "region_name": candidate.get("region_name") or "Unknown",
                "candidates": 0,
                "linked": 0,
                "single_unit": 0,
                "unresolved": 0,
                "not_a_campus": 0,
            },
        )
        region["candidates"] += 1
        region[candidate["class"]] = region.get(candidate["class"], 0) + 1
        type_key = candidate.get("facility_subtype") or candidate.get("facility_type") or "unknown"
        type_row = by_type.setdefault(
            type_key,
            {
                "facility_type": candidate.get("facility_type"),
                "facility_subtype": candidate.get("facility_subtype"),
                "candidates": 0,
                "linked": 0,
                "unresolved": 0,
            },
        )
        type_row["candidates"] += 1
        type_row[candidate["class"]] = type_row.get(candidate["class"], 0) + 1

    unresolved = [
        {
            "candidate_key": candidate["candidate_key"],
            "display_name": candidate["display_name"],
            "reason": candidate["reason"],
            "missing_evidence": candidate.get("missing_evidence", []),
            "owner": candidate.get("owner"),
            "priority": candidate.get("priority", 0),
            "suspected_unit_count": candidate.get("suspected_unit_count", 0),
        }
        for candidate in candidates
        if candidate["class"] == CLASS_UNRESOLVED
    ]
    unresolved.sort(key=lambda item: (-int(item["priority"]), item["candidate_key"]))

    return {
        "classes": classes,
        "linked_share_top_500": round(share, 6),
        "top_500_size": len(top),
        "top_500_linked": linked_top,
        "top_500_unresolved": len(top) - linked_top,
        "by_region": sorted(by_region.values(), key=lambda item: item["region_code"]),
        "by_type": sorted(
            by_type.values(),
            key=lambda item: (
                str(item.get("facility_type") or ""),
                str(item.get("facility_subtype") or ""),
            ),
        ),
        "unresolved": unresolved,
    }
