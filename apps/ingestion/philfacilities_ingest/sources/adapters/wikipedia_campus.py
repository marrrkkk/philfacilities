"""Curated Wikipedia campus pages as parent/child facility evidence.

This adapter does not crawl Wikipedia. A reviewed seed list names one campus
parent and the degree-granting units whose articles are read. The acquisition
step stores one JSON artifact with the page identity, revision, coordinates and
a short intro extract. Only factual page metadata (article title, page ID, URL
and article-level coordinates) is published; the prose extract stays in the
preserved artifact.

Wikipedia text is available under CC BY-SA 4.0. Attribution is retained on the
source release. Wikipedia is a community-edited source, not an official
registry: a page does not establish current operation, ownership or public
access, and its coordinates are article-level map points rather than surveyed
building locations.
"""

from __future__ import annotations

import json
from dataclasses import asdict, dataclass
from datetime import UTC, datetime
from typing import Any
from urllib.parse import quote, urlencode

from philfacilities_core.domain.taxonomy import (
    GOVERNMENT_FACILITY,
    OWNERSHIP_GOVERNMENT,
    OWNERSHIP_PRIVATE,
    PRIVATE_PUBLIC_SERVICE_PROVIDER,
    SCHOOL,
)
from philfacilities_ingest.acquisition.acquisition import (
    AcquisitionError,
    HttpAcquirer,
)
from philfacilities_ingest.contracts import (
    FacilityCandidate,
    FacilityRef,
    FunctionData,
    LocationData,
    ParentRef,
    ParsedRelease,
    ParsedRow,
    ReleaseSpec,
    ValidationIssue,
    ValidationResult,
)
from philfacilities_ingest.sources.common import (
    clean_text,
)

WIKIPEDIA_API_URL = "https://en.wikipedia.org/w/api.php"
WIKIPEDIA_BASE_URL = "https://en.wikipedia.org/wiki/"
WIKIPEDIA_TERMS_URL = "https://foundation.wikimedia.org/wiki/Policy:Terms_of_Use"
WIKIPEDIA_LICENSE = "CC BY-SA 4.0"
WIKIPEDIA_CHECK_URL = (
    "https://en.wikipedia.org/w/api.php?action=query&titles="
    "University%20of%20the%20Philippines%20Los%20Ba%C3%B1os&format=json"
)

# Only the first part of an article intro is retained. It is evidence in the
# private artifact, not a published description field.
MAX_EXTRACT_CHARS = 4000
# The API applies its property limits across a multi-page query. Batches of ten
# keep every article's extract and coordinate rather than silently dropping the
# properties of later pages.
TITLES_PER_REQUEST = 10


@dataclass(frozen=True)
class Crosswalk:
    """An exact pointer to an existing facility from another source agency."""

    agency_code: str
    source_entity_id: str


@dataclass(frozen=True)
class CampusChild:
    title: str
    crosswalk: Crosswalk | None = None


@dataclass(frozen=True)
class CampusSeed:
    key: str
    parent_title: str
    parent_crosswalk: Crosswalk
    ownership: str
    ownership_type: str
    inclusion_class: str
    children: tuple[CampusChild, ...]
    # The reviewed campus manifest becomes the only source of PARENT_OF edges.
    # A retired seed keeps its factual enrichment and crosswalks but stops
    # writing the hierarchy.
    writes_parent_edges: bool = True


# The seed list is deliberately small and reviewed. Adding a campus is a data
# change: the parent crosswalk must identify the existing canonical university
# and every child title must name a degree-granting unit, not a generic building
# or an article about a person.
CAMPUS_SEEDS: tuple[CampusSeed, ...] = (
    CampusSeed(
        key="uplb",
        parent_title="University of the Philippines Los Baños",
        parent_crosswalk=Crosswalk(
            agency_code="ched",
            source_entity_id=("CHED-HEI:4:04129:UNIVERSITY-OF-THE-PHILIPPINES-LOS-BA-OS:52841bb0"),
        ),
        ownership=OWNERSHIP_GOVERNMENT,
        ownership_type="PUBLIC_EDUCATIONAL_INSTITUTION",
        inclusion_class=GOVERNMENT_FACILITY,
        children=(
            CampusChild(
                "University of the Philippines Los Baños College of Agriculture and Food Science"
            ),
            CampusChild("University of the Philippines Los Baños College of Arts and Sciences"),
            CampusChild(
                "University of the Philippines Los Baños College of Development Communication"
            ),
            CampusChild(
                "University of the Philippines Los Baños College of Economics and Management"
            ),
            CampusChild(
                "University of the Philippines Los Baños College of Engineering and "
                "Agro-Industrial Technology"
            ),
            CampusChild(
                "University of the Philippines Los Baños College of Forestry and Natural Resources"
            ),
            CampusChild("University of the Philippines Los Baños College of Human Ecology"),
            CampusChild("University of the Philippines Los Baños College of Veterinary Medicine"),
            CampusChild(
                "University of the Philippines Los Baños School of Environmental Science and "
                "Management"
            ),
        ),
        writes_parent_edges=False,
    ),
    CampusSeed(
        key="ust",
        parent_title="University of Santo Tomas",
        parent_crosswalk=Crosswalk(
            agency_code="ched",
            source_entity_id="CHED-HEI:13:13203:UNIVERSITY-OF-SANTO-TOMAS:37522278",
        ),
        ownership=OWNERSHIP_PRIVATE,
        ownership_type="RELIGIOUS_FAITH_BASED",
        inclusion_class=PRIVATE_PUBLIC_SERVICE_PROVIDER,
        children=(
            CampusChild(
                "University of Santo Tomas College of Architecture",
                Crosswalk("osm", "osm:node/2545181890"),
            ),
            CampusChild(
                "University of Santo Tomas College of Commerce and Business Administration",
                Crosswalk("osm", "osm:node/11555902072"),
            ),
            CampusChild(
                "University of Santo Tomas College of Education",
                Crosswalk("osm", "osm:node/11555902074"),
            ),
            CampusChild(
                "University of Santo Tomas College of Fine Arts and Design",
                Crosswalk("osm", "osm:node/1732605876"),
            ),
            CampusChild(
                "University of Santo Tomas Conservatory of Music",
                Crosswalk("osm", "osm:node/11555902108"),
            ),
            CampusChild(
                "University of Santo Tomas Faculty of Arts and Letters",
                Crosswalk("osm", "osm:node/1732605845"),
            ),
            CampusChild(
                "University of Santo Tomas Faculty of Civil Law",
                Crosswalk("osm", "osm:node/4539666192"),
            ),
            CampusChild(
                "University of Santo Tomas Faculty of Engineering",
                Crosswalk("osm", "osm:node/1732605874"),
            ),
            CampusChild(
                "University of Santo Tomas Faculty of Medicine and Surgery",
                Crosswalk("osm", "osm:node/1732605921"),
            ),
            CampusChild(
                "University of Santo Tomas Faculties of Ecclesiastical Studies",
                Crosswalk("osm", "osm:node/5205122121"),
            ),
        ),
        # The reviewed UST manifest is the only source of PARENT_OF edges.
        writes_parent_edges=False,
    ),
)


def _chunks(values: list[str], size: int) -> list[list[str]]:
    return [values[start : start + size] for start in range(0, len(values), size)]


def _api_url(titles: list[str]) -> str:
    params = {
        "action": "query",
        "titles": "|".join(titles),
        "prop": "extracts|coordinates|pageprops|revisions",
        "exintro": "1",
        "explaintext": "1",
        "exlimit": "max",
        "colimit": "max",
        "rvprop": "ids|timestamp",
        "format": "json",
        "formatversion": "2",
        "redirects": "1",
    }
    return f"{WIKIPEDIA_API_URL}?{urlencode(params)}"


def _article_url(title: str) -> str:
    return f"{WIKIPEDIA_BASE_URL}{quote(title.replace(' ', '_'))}"


def _page_record(
    requested_title: str,
    page: dict[str, Any] | None,
    crosswalk: Crosswalk | None,
) -> dict[str, Any]:
    if page is None or page.get("missing"):
        return {
            "title": requested_title,
            "status": "missing",
            "crosswalk": asdict(crosswalk) if crosswalk else None,
        }
    coordinates = (page.get("coordinates") or [None])[0] or {}
    revision = (page.get("revisions") or [None])[0] or {}
    page_title = clean_text(page.get("title")) or requested_title
    return {
        "title": requested_title,
        "page_title": page_title,
        "pageid": page.get("pageid"),
        "status": "ok",
        "url": _article_url(page_title),
        "extract": (page.get("extract") or "")[:MAX_EXTRACT_CHARS],
        "latitude": coordinates.get("lat"),
        "longitude": coordinates.get("lon"),
        "coordinate_precision": "map_geocoded",
        "wikibase_item": (page.get("pageprops") or {}).get("wikibase_item"),
        "revision_id": revision.get("revid"),
        "revision_timestamp": revision.get("timestamp"),
        "crosswalk": asdict(crosswalk) if crosswalk else None,
    }


def _resolve_page(
    title: str,
    pages_by_title: dict[str, dict[str, Any]],
    normalized: dict[str, str],
    redirects: dict[str, str],
) -> dict[str, Any] | None:
    seen: set[str] = set()
    current = title
    while current not in pages_by_title:
        if current in seen:
            return None
        seen.add(current)
        current = normalized.get(current) or redirects.get(current) or ""
        if not current:
            return None
    return pages_by_title[current]


def build_artifact(campuses: list[dict[str, Any]], retrieved_at: datetime | None = None) -> bytes:
    payload = {
        "api_url": WIKIPEDIA_API_URL,
        "retrieved_at": (retrieved_at or datetime.now(UTC)).isoformat(),
        "license": WIKIPEDIA_LICENSE,
        "license_url": WIKIPEDIA_TERMS_URL,
        "note": (
            "Curated Wikipedia campus articles. Only article identity and "
            "article-level coordinates are published; prose extracts remain in "
            "this preserved artifact."
        ),
        "campuses": campuses,
    }
    return json.dumps(payload, indent=2, ensure_ascii=False).encode("utf-8")


def fetch_wikipedia_campus_pages(
    acquirer: HttpAcquirer,
) -> tuple[bytes, dict[str, Any]]:
    """Read the reviewed campus pages and return one preserved JSON artifact."""

    requested_titles: list[str] = []
    for seed in CAMPUS_SEEDS:
        requested_titles.append(seed.parent_title)
        requested_titles.extend(child.title for child in seed.children)
    unique_titles = list(dict.fromkeys(requested_titles))

    pages_by_title: dict[str, dict[str, Any]] = {}
    normalized: dict[str, str] = {}
    redirects: dict[str, str] = {}
    for chunk in _chunks(unique_titles, TITLES_PER_REQUEST):
        result = acquirer.fetch(_api_url(chunk))
        if result.status_code >= 400:
            raise AcquisitionError(
                f"Wikipedia API returned HTTP {result.status_code}.", result=result
            )
        try:
            payload = json.loads(result.content)
        except json.JSONDecodeError as exc:
            raise AcquisitionError("Wikipedia API did not return JSON.") from exc
        query = payload.get("query") or {}
        for mapping in query.get("normalized") or []:
            normalized[mapping["from"]] = mapping["to"]
        for mapping in query.get("redirects") or []:
            redirects[mapping["from"]] = mapping["to"]
        for page in query.get("pages") or []:
            title = clean_text(page.get("title"))
            if title:
                pages_by_title[title] = page

    campuses: list[dict[str, Any]] = []
    found = 0
    missing = 0
    for seed in CAMPUS_SEEDS:
        parent_page = _resolve_page(seed.parent_title, pages_by_title, normalized, redirects)
        parent = _page_record(seed.parent_title, parent_page, seed.parent_crosswalk)
        if parent.get("status") == "ok":
            found += 1
        else:
            missing += 1
        children = []
        for child in seed.children:
            page = _resolve_page(child.title, pages_by_title, normalized, redirects)
            record = _page_record(child.title, page, child.crosswalk)
            if record.get("status") == "ok":
                found += 1
            else:
                missing += 1
            children.append(record)
        campuses.append({"key": seed.key, "parent": parent, "children": children})

    if found == 0:
        raise AcquisitionError("Wikipedia API returned no usable campus pages.")
    metadata = {
        "campuses": len(campuses),
        "pages_requested": len(unique_titles),
        "pages_found": found,
        "pages_missing": missing,
        "api_url": WIKIPEDIA_API_URL,
    }
    return build_artifact(campuses), metadata


class WikipediaCampusAdapter:
    source_code = "wikipedia-campus"
    parser_version = "wikipedia-campus-1.0.0"
    schema_version = "wikipedia-campus-json-v1"

    def __init__(self, spec: ReleaseSpec) -> None:
        self.spec = spec

    def parse(self, spec: ReleaseSpec) -> ParsedRelease:
        try:
            payload = json.loads(spec.content)
        except json.JSONDecodeError as exc:
            raise ValueError("Wikipedia campus release is not a JSON artifact.") from exc
        campuses = payload.get("campuses") if isinstance(payload, dict) else None
        if not isinstance(campuses, list) or not campuses:
            raise ValueError("Wikipedia campus artifact contains no campuses.")

        rows: list[ParsedRow] = []
        for campus in campuses:
            key = clean_text(campus.get("key"))
            parent = campus.get("parent") or {}
            parent_title = clean_text(parent.get("page_title") or parent.get("title"))
            parent_pageid = parent.get("pageid")
            if not key or not parent_title or not parent_pageid:
                continue
            parent_record = {
                **parent,
                "role": "parent",
                "campus_key": key,
                "parent_key": None,
            }
            parent_key = f"wikipedia:en:{parent_pageid}"
            rows.append(
                ParsedRow(
                    source_record_key=parent_key,
                    # Source row references are stored in a bounded column; the
                    # page ID is stable and the full title stays in the payload.
                    row_reference=f"wikipedia:parent:{parent_pageid}",
                    raw_payload=parent_record,
                    normalized_payload=parent_record,
                )
            )
            for child in campus.get("children") or []:
                child_title = clean_text(child.get("page_title") or child.get("title"))
                child_pageid = child.get("pageid")
                if not child_title or not child_pageid:
                    continue
                child_record = {
                    **child,
                    "role": "child",
                    "campus_key": key,
                    "parent_key": parent_key,
                    "parent_title": parent_title,
                    "parent_pageid": parent_pageid,
                    "parent_crosswalk": parent.get("crosswalk"),
                    "parent_latitude": parent.get("latitude"),
                    "parent_longitude": parent.get("longitude"),
                }
                rows.append(
                    ParsedRow(
                        source_record_key=f"wikipedia:en:{child_pageid}",
                        row_reference=f"wikipedia:child:{child_pageid}",
                        raw_payload=child_record,
                        normalized_payload=child_record,
                    )
                )
        if not rows:
            raise ValueError("Wikipedia campus artifact contained no usable pages.")
        return ParsedRelease(
            rows=rows,
            parser_version=self.parser_version,
            schema_version=self.schema_version,
            warnings=[
                {
                    "code": "community_source",
                    "message": (
                        "Wikipedia is community-edited. Article-level coordinates and "
                        "page identity are evidence, not an official registry or a "
                        "surveyed building location."
                    ),
                }
            ],
        )

    def validate(self, parsed: ParsedRelease) -> ValidationResult:
        issues: list[ValidationIssue] = []
        seen: set[str] = set()
        parent_keys: set[str] = set()
        rejected = 0
        for row in parsed.rows:
            record = row.normalized_payload
            key = row.source_record_key
            role = record.get("role")
            title = clean_text(record.get("page_title") or record.get("title"))
            if key in seen:
                issues.append(
                    ValidationIssue(
                        "duplicate_wikipedia_page",
                        "error",
                        f"Wikipedia page {key} appears more than once.",
                        {"source_record_key": key},
                        row.row_reference,
                    )
                )
                rejected += 1
                continue
            seen.add(key)
            if not title:
                issues.append(
                    ValidationIssue(
                        "missing_wikipedia_title",
                        "fatal",
                        "A Wikipedia page has no title.",
                        row_reference=row.row_reference,
                    )
                )
                rejected += 1
                continue
            crosswalk = record.get("crosswalk")
            if role == "parent":
                parent_keys.add(key)
                if (
                    not isinstance(crosswalk, dict)
                    or not crosswalk.get("agency_code")
                    or not crosswalk.get("source_entity_id")
                ):
                    issues.append(
                        ValidationIssue(
                            "missing_parent_crosswalk",
                            "error",
                            (
                                f"Campus parent {title} has no exact crosswalk to an "
                                "existing facility."
                            ),
                            row_reference=row.row_reference,
                        )
                    )
                    rejected += 1
                    continue
            elif role == "child":
                if record.get("parent_key") not in parent_keys:
                    # Rows are emitted parent-first per campus, but the check is
                    # explicit so a hand-edited artifact cannot create an orphan.
                    issues.append(
                        ValidationIssue(
                            "missing_parent_page",
                            "error",
                            (
                                f"Campus child {title} does not point at a parent page "
                                "in this release."
                            ),
                            row_reference=row.row_reference,
                        )
                    )
                    rejected += 1
                    continue
                if record.get("latitude") is None and not crosswalk:
                    issues.append(
                        ValidationIssue(
                            "child_without_location",
                            "error",
                            (
                                f"Campus child {title} has no article coordinate and no "
                                "exact crosswalk; it would be an unmapped orphan."
                            ),
                            row_reference=row.row_reference,
                        )
                    )
                    rejected += 1
                    continue
            else:
                issues.append(
                    ValidationIssue(
                        "unknown_wikipedia_role",
                        "error",
                        f"Wikipedia row {key} has no parent/child role.",
                        row_reference=row.row_reference,
                    )
                )
                rejected += 1
        return ValidationResult(
            issues=issues, accepted_rows=len(parsed.rows) - rejected, rejected_rows=rejected
        )

    def normalize(self, parsed: ParsedRelease) -> list[FacilityCandidate]:
        candidates: list[FacilityCandidate] = []
        seed_by_key = {seed.key: seed for seed in CAMPUS_SEEDS}
        for row in parsed.rows:
            record = row.normalized_payload
            if record.get("role") != "parent":
                continue
            seed = seed_by_key.get(record.get("campus_key") or "")
            if seed is None:
                continue
            candidates.append(self._parent_candidate(row, record, seed))
        for row in parsed.rows:
            record = row.normalized_payload
            if record.get("role") != "child":
                continue
            seed = seed_by_key.get(record.get("campus_key") or "")
            if seed is None:
                continue
            candidate = self._child_candidate(row, record, seed)
            if candidate is not None:
                candidates.append(candidate)
        return candidates

    def _location(self, record: dict[str, Any]) -> LocationData:
        latitude = record.get("latitude")
        longitude = record.get("longitude")
        if latitude is None or longitude is None:
            return LocationData(precision="unknown")
        return LocationData(
            latitude=float(latitude),
            longitude=float(longitude),
            precision="map_geocoded",
            method="wikipedia_page_coordinate",
        )

    def _function(self, record: dict[str, Any]) -> FunctionData:
        return FunctionData(
            function_code="EDUCATION",
            source_value="Wikipedia campus article",
            evidence={
                "wikipedia_pageid": record.get("pageid"),
                "wikipedia_url": record.get("url"),
                "wikipedia_revision_id": record.get("revision_id"),
                "wikipedia_revision_timestamp": record.get("revision_timestamp"),
            },
        )

    def _parent_candidate(
        self, row: ParsedRow, record: dict[str, Any], seed: CampusSeed
    ) -> FacilityCandidate:
        crosswalk = seed.parent_crosswalk
        return FacilityCandidate(
            source_record_key=row.source_record_key,
            source_entity_id=row.source_record_key,
            row_reference=row.row_reference,
            display_name=clean_text(record.get("page_title")) or seed.parent_title,
            facility_type=SCHOOL,
            facility_subtype="HIGHER_EDUCATION_INSTITUTION",
            facility_kind="facility",
            inclusion_class=seed.inclusion_class,
            ownership=seed.ownership,
            ownership_type=seed.ownership_type,
            operator_type=seed.ownership_type,
            access_conditions=None,
            record_status="unknown",
            location=self._location(record),
            functions=[self._function(record)],
            link_refs=[
                FacilityRef(
                    agency_code=crosswalk.agency_code,
                    source_entity_id=crosswalk.source_entity_id,
                    display_name=seed.parent_title,
                )
            ],
            # The parent already exists as a CHED institution. Wikipedia may
            # fill a missing fact, but it must never rename or reclassify the
            # canonical record or create a duplicate university.
            enrichment_only=True,
            link_only=True,
        )

    def _child_candidate(
        self, row: ParsedRow, record: dict[str, Any], seed: CampusSeed
    ) -> FacilityCandidate | None:
        crosswalk = record.get("crosswalk")
        link_refs: list[FacilityRef] = []
        if (
            isinstance(crosswalk, dict)
            and crosswalk.get("agency_code")
            and crosswalk.get("source_entity_id")
        ):
            link_refs.append(
                FacilityRef(
                    agency_code=crosswalk["agency_code"],
                    source_entity_id=crosswalk["source_entity_id"],
                    display_name=clean_text(record.get("page_title")),
                )
            )
        parent_crosswalk = seed.parent_crosswalk
        parent = None
        if seed.writes_parent_edges:
            parent = ParentRef(
                agency_code=parent_crosswalk.agency_code,
                source_entity_id=parent_crosswalk.source_entity_id,
                display_name=seed.parent_title,
                evidence={
                    "wikipedia_parent_pageid": record.get("parent_pageid"),
                    "wikipedia_parent_title": record.get("parent_title"),
                    "wikipedia_child_pageid": record.get("pageid"),
                    "wikipedia_child_title": record.get("page_title"),
                },
            )
        return FacilityCandidate(
            source_record_key=row.source_record_key,
            source_entity_id=row.source_record_key,
            row_reference=row.row_reference,
            display_name=clean_text(record.get("page_title")) or "",
            facility_type=SCHOOL,
            facility_subtype="HIGHER_EDUCATION_INSTITUTION",
            facility_kind="facility_unit",
            inclusion_class=seed.inclusion_class,
            ownership=seed.ownership,
            ownership_type=seed.ownership_type,
            operator_type=seed.ownership_type,
            access_conditions=None,
            record_status="unknown",
            location=self._location(record),
            functions=[self._function(record)],
            link_refs=link_refs,
            parent=parent,
            # A crosswalked child already exists under another source. Without a
            # crosswalk the child is new, but a replay must still not rename it.
            enrichment_only=True,
            link_only=bool(link_refs),
        )
