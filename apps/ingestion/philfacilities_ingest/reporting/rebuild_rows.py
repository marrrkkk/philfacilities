"""Release and inventory row builders for the rebuild evidence pack.

Extracted from ``rebuild_reports``: pure helpers (``_json_type``, region
lookups, latest-check lookup, ``FORMAT_CONTENT_TYPES``), the release-level
row builders (manifest, payload samples, coordinate methods, schema, rights,
field matrix, crosswalk, community fallback, overlap), and the LGU/agency
domain-inventory builders. ``rebuild_reports`` re-exports every name here so
existing imports from that module keep working unchanged.
"""

from __future__ import annotations

import json
import re
import urllib.parse
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from philfacilities_core.db.models import (
    AdministrativeUnit,
    Agency,
    Dataset,
    Facility,
    FacilityAttributeFusion,
    FacilityLocation,
    FacilitySourceLink,
    GeographicRelease,
    PublicationGate,
    Release,
    SourceCheck,
    SourceRecord,
)
from philfacilities_core.domain.rights import publication_decision_rule
from sqlalchemy import func, literal_column, select
from sqlalchemy.orm import Session

from philfacilities_ingest.reporting.source_report import REGIONS


def _json_type(value: Any) -> str:
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "boolean"
    if isinstance(value, int):
        return "integer"
    if isinstance(value, float):
        return "number"
    if isinstance(value, list):
        return "array"
    if isinstance(value, dict):
        return "object"
    return "string"


def _region_code(psgc: str | None) -> str | None:
    if not psgc or len(psgc) < 2 or not psgc[:2].isdigit():
        return None
    return psgc[:2] + "00000000"


def _region_name(psgc: str | None) -> str | None:
    code = _region_code(psgc)
    if code is None:
        return None
    return dict(REGIONS).get(code, code)


def _latest_checks(session: Session) -> dict[Any, SourceCheck]:
    checks: dict[Any, SourceCheck] = {}
    for check in session.scalars(select(SourceCheck).order_by(SourceCheck.checked_at)):
        checks[check.dataset_id] = check
    return checks


FORMAT_CONTENT_TYPES = {
    "json": "application/json",
    "geojson": "application/geo+json",
    "csv": "text/csv",
    "pdf": "application/pdf",
    "html": "text/html",
    "parquet": "application/vnd.apache.parquet",
    "xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
    "zip": "application/zip",
}


def _release_manifest_rows(
    session: Session, payload: dict[str, Any] | None = None
) -> list[dict[str, Any]]:
    checks = _latest_checks(session)
    probes_by_url: dict[str, dict[str, Any]] = {}
    for source in (payload or {}).get("sources") or []:
        for probe in source.get("probes") or []:
            url = probe.get("url")
            if not url:
                continue
            existing = probes_by_url.get(url)
            if existing is None or (
                existing.get("outcome") != "HTTP_200" and probe.get("outcome") == "HTTP_200"
            ):
                probes_by_url[url] = probe
    rows = session.execute(
        select(Release, Dataset, Agency)
        .join(Dataset, Release.dataset_id == Dataset.id)
        .join(Agency, Dataset.agency_id == Agency.id)
        .order_by(Agency.short_code, Dataset.slug, Release.retrieved_at)
    ).all()
    manifest: list[dict[str, Any]] = []
    for release, dataset, agency in rows:
        check = checks.get(dataset.id)
        probe = probes_by_url.get(dataset.source_url or "")
        uri = release.raw_object_uri or ""
        filename = Path(uri).name.split("-", 1)[-1] if uri else None
        recorded_type = check.content_type if check and check.content_type else None
        if not recorded_type and probe:
            recorded_type = probe.get("content_type")
        derived_type = FORMAT_CONTENT_TYPES.get((release.file_format or "").lower())
        content_type = recorded_type or derived_type
        final_url = (
            check.final_url
            if check and check.final_url
            else (probe.get("final_url") if probe and probe.get("final_url") else None)
        )
        http_status = (
            check.http_status
            if check and check.http_status is not None
            else (probe.get("http_status") if probe else None)
        )
        url_evidence = (
            "source_check"
            if check and check.final_url
            else "probe_ledger"
            if probe
            else "NOT_RECORDED"
        )
        url_checked_at = (
            check.checked_at.isoformat()
            if url_evidence == "source_check" and check and check.checked_at
            else (probe.get("observed_at") if url_evidence == "probe_ledger" else None)
        )
        manifest.append(
            {
                "source_key": dataset.slug,
                "dataset": dataset.name,
                "agency": agency.name,
                "publisher_domain": agency.official_domain,
                "release_label": release.source_release_label,
                "retrieved_at": release.retrieved_at.isoformat() if release.retrieved_at else None,
                "processed_at": release.processed_at.isoformat() if release.processed_at else None,
                "source_url": dataset.source_url or "NOT_RECORDED",
                "final_url": final_url or "NOT_RECORDED",
                "http_status": http_status if http_status is not None else "NOT_RECORDED",
                "url_evidence": url_evidence,
                "url_checked_at": url_checked_at,
                "content_type": content_type or "UNKNOWN",
                "content_type_source": (
                    "recorded"
                    if recorded_type
                    else (
                        "derived_from_verified_file_format"
                        if derived_type
                        else "UNKNOWN_NOT_RECORDED"
                    )
                ),
                "content_length": release.file_size_bytes,
                "size_bytes": release.file_size_bytes,
                "sha256": release.sha256,
                "checksum_sha256": release.sha256,
                "filename": filename,
                "format": release.file_format,
                "acquisition_status": "ACQUIRED" if release.raw_object_uri else "NOT_ACQUIRED",
                "row_count_reported": release.row_count_reported,
                "row_count_parsed": release.row_count_parsed,
                "ingestion_status": release.ingestion_status,
                "publication_status": release.publication_status,
                "redistribution_status": dataset.redistribution_status,
                "authority_level": dataset.authority_level,
                "source_published_at": release.source_published_at.isoformat()
                if release.source_published_at
                else None,
                "reference_period_start": release.reference_period_start.isoformat()
                if release.reference_period_start
                else None,
                "reference_period_end": release.reference_period_end.isoformat()
                if release.reference_period_end
                else None,
                "raw_object_uri": release.raw_object_uri,
                "notes": release.notes,
            }
        )
    return manifest


def _payload_samples(
    session: Session, release_ids: list[Any], *, limit_per_release: int = 10
) -> dict[Any, list[dict[str, Any]]]:
    if not release_ids:
        return {}
    # A window function over source.records materializes every raw JSON payload
    # before filtering to the first ten rows per release. The lateral form uses
    # ix_source_records_release and reads only the sampled payloads, which keeps
    # report generation within a memory-constrained host.
    sample = (
        select(SourceRecord.raw_payload)
        .where(SourceRecord.release_id == Release.id)
        .order_by(SourceRecord.id)
        .limit(limit_per_release)
        .lateral("sample")
    )
    rows = session.execute(
        select(Release.id, sample.c.raw_payload)
        .where(Release.id.in_(release_ids))
        .order_by(Release.id)
    ).all()
    samples: dict[Any, list[dict[str, Any]]] = defaultdict(list)
    for release_id, payload in rows:
        if isinstance(payload, dict):
            samples[release_id].append(payload)
    return samples


def _coordinate_methods(session: Session) -> dict[Any, list[str]]:
    rows = session.execute(
        select(
            SourceRecord.release_id,
            FacilityLocation.method,
            FacilityLocation.precision,
        )
        .join(FacilitySourceLink, FacilitySourceLink.source_record_id == SourceRecord.id)
        .join(
            FacilityLocation,
            (FacilityLocation.facility_id == FacilitySourceLink.facility_id)
            & (FacilityLocation.is_current.is_(True)),
        )
        .group_by(SourceRecord.release_id, FacilityLocation.method, FacilityLocation.precision)
    ).all()
    methods: dict[Any, set[str]] = defaultdict(set)
    for release_id, method, precision in rows:
        label = f"{method or 'unknown'} ({precision or 'unknown'})"
        methods[release_id].add(label)
    return {key: sorted(value) for key, value in methods.items()}


def _schema_rows(session: Session) -> list[dict[str, Any]]:
    releases = session.execute(
        select(Release, Dataset).join(Dataset, Release.dataset_id == Dataset.id)
    ).all()
    samples = _payload_samples(session, [release.id for release, _ in releases])
    methods = _coordinate_methods(session)
    rows: list[dict[str, Any]] = []
    for release, dataset in releases:
        payloads = samples.get(release.id, [])
        field_names: list[str] = []
        types: dict[str, Counter[str]] = defaultdict(Counter)
        nulls: Counter[str] = Counter()
        for payload in payloads:
            for key, value in payload.items():
                if key not in field_names:
                    field_names.append(key)
                types[key][_json_type(value)] += 1
                if value in (None, ""):
                    nulls[key] += 1
        geographic = [
            key
            for key in field_names
            if re.search(
                r"psgc|region|province|city|municipality|barangay|purok|address",
                key,
                re.I,
            )
        ]
        rows.append(
            {
                "source_key": dataset.slug,
                "dataset": dataset.name,
                "authority_level": dataset.authority_level,
                "release_label": release.source_release_label,
                "release_date": release.source_published_at.date().isoformat()
                if release.source_published_at
                else None,
                "reference_period_start": release.reference_period_start.isoformat()
                if release.reference_period_start
                else None,
                "reference_period_end": release.reference_period_end.isoformat()
                if release.reference_period_end
                else None,
                "row_count_parsed": release.row_count_parsed,
                "original_fields": ";".join(field_names),
                "observed_types": ";".join(
                    f"{key}={'|'.join(sorted(counter))}" for key, counter in types.items()
                ),
                "null_tokens": ";".join(
                    f"{key}={count}" for key, count in sorted(nulls.items()) if count
                ),
                "source_record_key": "source_record_key",
                "unique_keys": "release_id + source_record_key",
                "geographic_levels": ";".join(geographic) or "NOT_OBSERVED",
                "coordinate_methods": ";".join(methods.get(release.id, [])) or "NO_LINKED_POINT",
                "facility_granularity": "FACILITY" if dataset.authority_level else "UNKNOWN",
                "sample_size": len(payloads),
                "notes": (
                    "Field names and types are sampled from retained raw source payloads; "
                    "absence in the sample is not proof that a field is absent from the release."
                ),
            }
        )
    return rows


def _rights_rows(session: Session) -> list[dict[str, Any]]:
    rows = session.execute(
        select(Dataset, Agency, PublicationGate, func.count(Release.id))
        .join(Agency, Dataset.agency_id == Agency.id)
        .outerjoin(PublicationGate, PublicationGate.dataset_id == Dataset.id)
        .outerjoin(Release, Release.dataset_id == Dataset.id)
        .group_by(Dataset.id, Agency.id, PublicationGate.id)
        .order_by(Agency.short_code, Dataset.slug)
    ).all()
    rights: list[dict[str, Any]] = []
    for dataset, agency, gate, release_count in rows:
        rule = publication_decision_rule(
            redistribution_status=dataset.redistribution_status,
            publication_status=dataset.publication_status,
            gate_status=gate.status if gate else None,
            is_synthetic=dataset.is_synthetic,
        )
        restricted = dataset.redistribution_status in {
            "restricted_non_redistributable",
            "denied",
            "expired",
        }
        publisher_domain = agency.official_domain
        if not publisher_domain and dataset.source_url:
            host = urllib.parse.urlparse(dataset.source_url).netloc.casefold()
            publisher_domain = host[4:] if host.startswith("www.") else host or None
        rights.append(
            {
                "source_key": dataset.slug,
                "dataset": dataset.name,
                "agency": agency.name,
                "publisher_domain": publisher_domain,
                "release_count": release_count,
                "license_identifier": dataset.license_identifier,
                "terms_url": dataset.terms_url,
                "rights_basis": dataset.rights_basis,
                "redistribution_status": dataset.redistribution_status,
                "publication_status": dataset.publication_status,
                "gate_status": gate.status if gate else None,
                "date_checked": (gate.reviewed_at or dataset.created_at).isoformat(),
                "explicit_restriction": (
                    "YES" if restricted else "NO" if rule["public"] else "UNKNOWN"
                ),
                "personal_data_status": dataset.personal_data_status or "NOT_RECORDED",
                "personal_data_fields": "WITHHELD_OR_NOT_OBSERVED"
                if dataset.personal_data_status in {"withheld", "redacted", "not_collected"}
                else "NOT_RECORDED",
                "security_sensitive_fields": "NOT_RECORDED",
                "attribution_text": dataset.attribution_text,
                "takedown_route": "docs/data-policy.md (takedown process)",
                "automated_decision": "PUBLISH" if rule["public"] else "INTERNAL_ONLY",
                "rule_identifier": rule["rule"],
                "notes": (
                    "Public official, verified release with no explicit prohibition."
                    if rule["rule"] == "AUTOMATED_PUBLICLY_AVAILABLE_VERIFIED"
                    else None
                ),
            }
        )
    return rights


def _field_rows(
    schema_rows: list[dict[str, Any]], inventory: dict[str, Any]
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for schema in schema_rows:
        fields = [field for field in (schema["original_fields"] or "").split(";") if field]
        if not fields:
            rows.append(
                {
                    "source_id": schema["source_key"],
                    "source_key": schema["source_key"],
                    "authority_tier": schema.get("authority_level"),
                    "reference_period": schema["reference_period_end"],
                    "field_name": "NOT_OBSERVED",
                    "field_status": "UNVERIFIED",
                    "notes": schema["notes"],
                }
            )
            continue
        for field in fields:
            rows.append(
                {
                    "source_id": schema["source_key"],
                    "source_key": schema["source_key"],
                    "authority_tier": schema.get("authority_level"),
                    "reference_period": schema["reference_period_end"],
                    "field_name": field,
                    "field_status": "OBSERVED",
                    "notes": "Sampled from the retained raw release.",
                }
            )
    for source in inventory.get("sources") or []:
        observed = source.get("data_fields_observed") or []
        if not observed:
            rows.append(
                {
                    "source_id": source.get("source_id"),
                    "source_key": None,
                    "authority_tier": None,
                    "reference_period": None,
                    "field_name": "NOT_VERIFIED",
                    "field_status": "UNVERIFIED",
                    "notes": "No field-level observation recorded in the source register.",
                }
            )
            continue
        for field in observed:
            rows.append(
                {
                    "source_id": source.get("source_id"),
                    "source_key": None,
                    "authority_tier": None,
                    "reference_period": None,
                    "field_name": field,
                    "field_status": "OBSERVED",
                    "notes": "Recorded in the candidate/register inventory.",
                }
            )
    return rows


def _crosswalk_rows(
    schema_rows: list[dict[str, Any]], sources: list[dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    for schema in schema_rows:
        fields = [field for field in (schema["original_fields"] or "").split(";") if field]
        candidates = [
            field
            for field in fields
            if re.search(r"(^id$|_id$|code$|psgc|number$|_no$|station|branch)", field, re.I)
        ]
        if not candidates:
            rows.append(
                {
                    "source_key": schema["source_key"],
                    "dataset": schema["dataset"],
                    "key_name": "NO_STABLE_KEY_VERIFIED",
                    "key_type": "UNKNOWN",
                    "observed_in": "sampled raw payload",
                    "stable": "UNKNOWN",
                    "notes": (
                        "No identifier-like field appeared in the sample; not asserted as a key."
                    ),
                }
            )
            continue
        for field in candidates:
            rows.append(
                {
                    "source_key": schema["source_key"],
                    "dataset": schema["dataset"],
                    "key_name": field,
                    "key_type": "source_field",
                    "observed_in": "sampled raw payload",
                    "stable": "UNKNOWN",
                    "notes": "Candidate join key only; never an asserted merge.",
                }
            )
    for source in sources or []:
        if source.get("access_state") != "SKIPPED":
            continue
        rows.append(
            {
                "source_key": source.get("source_id"),
                "dataset": source.get("title"),
                "key_name": "NO_ACQUIRED_RELEASE",
                "key_type": "UNKNOWN",
                "observed_in": "no acquired artifact",
                "stable": "UNKNOWN",
                "notes": (
                    "Source was skipped because its tested public route failed; no release "
                    "exists to inspect. This is an explicit no-key finding, not an asserted key. "
                    "See skipped-sources.jsonl for the reason and retry."
                ),
            }
        )
    return rows


def _community_rows(session: Session) -> list[dict[str, Any]]:
    # A correlated NOT EXISTS uses the facility_source_links index and avoids
    # materialising a large NOT IN set. On the national rebuild the old NOT IN
    # form spent several minutes in a parallel hash join and exhausted /dev/shm.
    official_exists = (
        select(1)
        .select_from(FacilitySourceLink)
        .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .join(Release, SourceRecord.release_id == Release.id)
        .join(Dataset, Release.dataset_id == Dataset.id)
        .where(
            FacilitySourceLink.facility_id == Facility.id,
            Dataset.authority_level == "official",
        )
        .exists()
    )
    # Select only the columns needed for the register and stream the result.
    # Loading full ORM Facility/FacilityLocation objects (including geometry)
    # for every community-only facility exhausted memory on the national
    # rebuild; the narrow, streamed query keeps the report reproducible.
    statement = (
        select(
            Facility.id,
            Facility.slug,
            Facility.display_name,
            Facility.facility_type,
            FacilityLocation.psgc_code,
            Dataset.slug,
            Dataset.attribution_text,
            SourceRecord.source_record_key,
            Release.source_release_label,
        )
        .select_from(Facility)
        .join(FacilitySourceLink, FacilitySourceLink.facility_id == Facility.id)
        .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .join(Release, SourceRecord.release_id == Release.id)
        .join(Dataset, Release.dataset_id == Dataset.id)
        .outerjoin(
            FacilityLocation,
            (FacilityLocation.facility_id == Facility.id) & (FacilityLocation.is_current.is_(True)),
        )
        .where(
            Dataset.authority_level == "community",
            ~official_exists,
        )
        .order_by(Facility.display_name)
    )
    output: list[dict[str, Any]] = []
    seen: set[str] = set()
    rows = session.execute(statement).yield_per(1000)
    for (
        facility_id,
        facility_slug,
        display_name,
        facility_type,
        psgc_code,
        dataset_slug,
        attribution_text,
        record_key,
        release_label,
    ) in rows:
        if str(facility_id) in seen:
            continue
        seen.add(str(facility_id))
        output.append(
            {
                "facility_id": str(facility_id),
                "facility_slug": facility_slug,
                "name": display_name,
                "facility_type": facility_type,
                "region": _region_name(psgc_code),
                "region_code": _region_code(psgc_code),
                "psgc_code": psgc_code,
                "osm_source": dataset_slug,
                "osm_record_key": record_key,
                "osm_id": record_key,
                "osm_snapshot": release_label,
                "match_state": "community_only",
                "attribution": attribution_text,
            }
        )
    return output


def _overlap_rows(session: Session) -> list[dict[str, Any]]:
    pair_rows = session.execute(
        select(
            Dataset.slug,
            Dataset.name,
            Dataset.authority_level,
            Dataset.coverage_scope,
            func.count(func.distinct(FacilitySourceLink.facility_id)),
        )
        .join(Release, Release.dataset_id == Dataset.id)
        .join(SourceRecord, SourceRecord.release_id == Release.id)
        .join(FacilitySourceLink, FacilitySourceLink.source_record_id == SourceRecord.id)
        .group_by(Dataset.id)
        .order_by(func.count(func.distinct(FacilitySourceLink.facility_id)).desc())
    ).all()
    link_counts = session.execute(
        select(
            FacilitySourceLink.facility_id,
            func.count(func.distinct(Release.dataset_id)),
        )
        .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
        .join(Release, SourceRecord.release_id == Release.id)
        .group_by(FacilitySourceLink.facility_id)
    ).all()
    multi = sum(1 for _facility, count in link_counts if count > 1)
    rows: list[dict[str, Any]] = []
    for slug, name, authority, coverage, linked in pair_rows:
        rows.append(
            {
                "source_key": slug,
                "dataset": name,
                "authority_level": authority,
                "coverage_scope": coverage,
                "facilities_linked": linked,
                "facilities_with_multiple_sources": multi,
                "conflict_fusions": session.scalar(
                    select(func.count())
                    .select_from(FacilityAttributeFusion)
                    .where(FacilityAttributeFusion.status == "conflict")
                )
                or 0,
            }
        )
    return rows


def load_lgu_probes(path: str | Path | None) -> dict[str, dict[str, Any]]:
    if path is None or not Path(path).exists():
        return {}
    document = json.loads(Path(path).read_text(encoding="utf-8"))
    return {
        str(row.get("psgc_code")): row
        for row in document.get("targets") or []
        if row.get("psgc_code")
    }


def _name_tokens(value: str) -> frozenset[str]:
    """Token set used to match an agency name to an inventory custodian.

    Source custodians are often acronyms (``DepEd``, ``DTI``), so the source-ID
    prefix is matched as well. A custodian-name match always wins over the
    prefix fallback, which avoids attributing a parent department's domain to a
    more specific operating unit such as MRT-3.
    """

    tokens = re.findall(r"[a-z0-9]+", value.casefold())
    return frozenset(token for token in tokens if token not in {"of", "the", "and", "via"})


def _inventory_domain_index(
    sources: list[dict[str, Any]],
) -> tuple[dict[frozenset[str], list[str]], dict[str, list[str]]]:
    hosts_by_id: dict[str, list[str]] = {}
    for source in sources:
        hosts: list[str] = []
        for url in [*(source.get("official_urls") or []), *(source.get("alternate_urls") or [])]:
            host = urllib.parse.urlparse(str(url)).netloc.casefold()
            if host.startswith("www."):
                host = host[4:]
            if host and host not in hosts:
                hosts.append(host)
        hosts_by_id[str(source.get("source_id") or "")] = hosts
    by_custodian: dict[frozenset[str], list[str]] = defaultdict(list)
    by_prefix: dict[str, list[str]] = defaultdict(list)
    for source in sources:
        identity = _name_tokens(str(source.get("custodian") or ""))
        source_id = str(source.get("source_id") or "")
        prefix = source_id.split(".", 1)[0].casefold()
        # A layer hosted in a shared catalogue is not the layer owner's
        # publisher domain. Drop only the parent catalogue's hosts; the layer
        # owner's own hosts still identify the publisher.
        parent_hosts = set(hosts_by_id.get(str(source.get("parent_source_id") or ""), []))
        hosts = [host for host in hosts_by_id.get(source_id, []) if host not in parent_hosts]
        for host in hosts:
            if host not in by_custodian[identity]:
                by_custodian[identity].append(host)
            if prefix and host not in by_prefix[prefix]:
                by_prefix[prefix].append(host)
    return by_custodian, by_prefix


def _agency_inventory_hosts(
    agency_name: str,
    short_code: str,
    by_custodian: dict[frozenset[str], list[str]],
    by_prefix: dict[str, list[str]],
) -> list[str]:
    """Inventory hosts for one agency, preferring a custodian-name match.

    A token match wins over the source-ID prefix because a short code can name a
    parent department while the dataset belongs to a specific operating unit.
    The prefix rule is only a fallback for custodians recorded as acronyms.
    """

    matched = by_custodian.get(_name_tokens(agency_name), [])
    if matched:
        return list(matched)
    return list(by_prefix.get(short_code.casefold(), []))


def _preferred_domains(hosts: list[str]) -> list[str]:
    """Reduce observed hosts to the shortest publisher-level domains.

    A subdomain is dropped when a shorter parent host is already present. This
    keeps ``dti.gov.ph`` rather than ``negosyocenter.dti.gov.ph`` while still
    preserving an agency-specific subdomain such as ``heida.ched.gov.ph`` when
    no shorter parent was observed.
    """

    ordered = sorted(dict.fromkeys(hosts), key=lambda host: (host.count("."), len(host), host))
    kept: list[str] = []
    for host in ordered:
        if any(host == parent or host.endswith("." + parent) for parent in kept):
            continue
        kept.append(host)
    return kept


def _agency_rows(
    session: Session,
    probes: dict[str, dict[str, Any]] | None = None,
    inventory: dict[str, Any] | None = None,
) -> list[dict[str, Any]]:
    rows = session.execute(
        select(
            Agency,
            func.count(func.distinct(Dataset.id)),
            func.count(func.distinct(Release.id)),
            func.max(Release.retrieved_at),
        )
        .outerjoin(Dataset, Dataset.agency_id == Agency.id)
        .outerjoin(Release, Release.dataset_id == Dataset.id)
        .group_by(Agency.id)
        .order_by(Agency.name)
    ).all()
    source_urls = session.execute(
        select(Dataset.agency_id, Dataset.source_url).where(Dataset.source_url.is_not(None))
    ).all()
    by_agency: dict[Any, list[str]] = defaultdict(list)
    for agency_id, source_url in source_urls:
        host = urllib.parse.urlparse(source_url or "").netloc.casefold()
        if host.startswith("www."):
            host = host[4:]
        if host and host not in by_agency[agency_id]:
            by_agency[agency_id].append(host)
    by_custodian, by_prefix = _inventory_domain_index(list((inventory or {}).get("sources") or []))
    output = []
    for agency, datasets, releases, last_seen in rows:
        derived = by_agency.get(agency.id, [])
        inventory_hosts = _agency_inventory_hosts(
            agency.name, agency.short_code, by_custodian, by_prefix
        )
        preferred = [
            host
            for host in [*derived, *inventory_hosts]
            if host == "gov.ph" or host.endswith(".gov.ph")
        ]
        domain = agency.official_domain or (";".join(_preferred_domains(preferred)) or None)
        if agency.official_domain:
            source_of_domain = "source register"
        elif domain and inventory_hosts:
            source_of_domain = "derived from dataset and inventory official URLs"
        elif domain:
            source_of_domain = "derived from dataset source_url"
        else:
            source_of_domain = None
        observed_hosts = ", ".join(dict.fromkeys([*derived, *inventory_hosts]))
        output.append(
            {
                "agency": agency.name,
                "agency_code": agency.short_code,
                "agency_level": "national",
                "region": None,
                "province": None,
                "city_municipality": None,
                "publisher_type": agency.publisher_type,
                "official_domain": domain,
                "datasets": datasets,
                "releases": releases,
                "last_retrieved_at": last_seen.isoformat() if last_seen else None,
                "source_of_domain": source_of_domain,
                "verified_at": last_seen.date().isoformat() if last_seen else None,
                "notes": (
                    None
                    if domain
                    else (
                        f"No official domain recorded; observed dataset host(s): {observed_hosts}."
                        if observed_hosts
                        else "No official domain recorded; see dataset source_url."
                    )
                ),
            }
        )
    for code, probe in sorted((probes or {}).items()):
        parent = probe.get("parent_psgc_code") or ""
        parent_name = None
        if parent:
            parent_name = (
                session.scalar(
                    select(AdministrativeUnit.name).where(AdministrativeUnit.psgc_code == parent)
                )
                or None
            )
        output.append(
            {
                "agency": probe.get("name"),
                "agency_code": code,
                "agency_level": (
                    "province" if probe.get("level") == "province" else "highly_urbanized_city"
                ),
                "region": _region_name(code),
                "province": parent_name if probe.get("level") != "province" else None,
                "city_municipality": (
                    probe.get("name") if probe.get("level") != "province" else None
                ),
                "publisher_type": "government",
                "official_domain": probe.get("official_domain"),
                "datasets": 0,
                "releases": 0,
                "last_retrieved_at": None,
                "source_of_domain": "Wikidata P856 / Wikipedia external links",
                "verified_at": probe.get("last_verified"),
                "notes": f"{probe.get('state')}: {probe.get('notes') or ''}".strip(),
            }
        )
    return output


def _lgu_rows(
    session: Session, probes: dict[str, dict[str, Any]] | None = None
) -> list[dict[str, Any]]:
    latest = session.scalars(
        select(GeographicRelease).order_by(GeographicRelease.retrieved_at.desc())
    ).first()
    if latest is None:
        return []
    all_units = session.scalars(
        select(AdministrativeUnit)
        .where(AdministrativeUnit.release_id == latest.id)
        .order_by(AdministrativeUnit.psgc_code)
    ).all()
    by_code = {unit.psgc_code: unit for unit in all_units}
    units = [
        unit
        for unit in all_units
        if unit.geographic_level in ("province", "city", "municipality", "city_municipality")
    ]
    psgc_prefix = literal_column("substr(psgc_code, 1, 7)")
    facility_counts = dict(
        session.execute(
            select(
                psgc_prefix,
                func.count(func.distinct(FacilityLocation.facility_id)),
            )
            .where(
                FacilityLocation.is_current.is_(True),
                FacilityLocation.latitude.is_not(None),
            )
            .group_by(psgc_prefix)
        ).all()
    )
    type_rows = session.execute(
        select(
            psgc_prefix,
            Facility.facility_type,
            func.count(func.distinct(Facility.id)),
        )
        .select_from(FacilityLocation)
        .join(Facility, Facility.id == FacilityLocation.facility_id)
        .where(FacilityLocation.is_current.is_(True))
        .group_by(psgc_prefix, Facility.facility_type)
    ).all()
    types: dict[str, list[str]] = defaultdict(list)
    for prefix, facility_type, _count in type_rows:
        types[prefix].append(facility_type)
    probe_index = probes or {}
    rows: list[dict[str, Any]] = []
    for unit in units:
        prefix = unit.psgc_code[:7]
        parent = by_code.get(unit.parent_psgc_code or "")
        probe = probe_index.get(unit.psgc_code)
        if probe:
            official_domain = probe.get("official_domain")
            probe_urls = ";".join(probe.get("probe_urls") or []) or None
            result = probe.get("state") or "UNKNOWN"
            last_verified = probe.get("last_verified")
            notes = probe.get("notes")
        else:
            official_domain = None
            probe_urls = None
            result = (
                "FACILITIES_PRESENT_NO_DIRECTORY_PROBE"
                if facility_counts.get(prefix)
                else "NO_DIRECTORY_PROBE"
            )
            last_verified = None
            notes = (
                "Derived from the released PSGC geography and canonical facility points. "
                "No dedicated LGU directory probe is recorded for this row; presence in "
                "the canonical data is not evidence that the LGU directory was searched."
            )
        rows.append(
            {
                "lgu_psgc_code": unit.psgc_code,
                "lgu_name": unit.name,
                "region": _region_name(unit.psgc_code),
                "province": (
                    parent.name
                    if parent and parent.geographic_level in ("province", "region")
                    else None
                ),
                "official_domain": official_domain,
                "probe_urls": probe_urls,
                "result": result,
                "facility_types_found": ";".join(sorted(set(types.get(prefix, [])))) or None,
                "facility_count": facility_counts.get(prefix, 0),
                "last_verified": last_verified,
                "notes": notes,
            }
        )
    return rows
