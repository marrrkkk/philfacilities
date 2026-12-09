"""DB and query statistics for the final rebuild report.

Extracted from ``rebuild_final``: the probe-outcome and rejected-row
retention queries (``_probe_outcome_counts``, ``_rejected_row_retention``)
and the ``_final_*`` publication/inventory/run/retention/category/OSM/skip/
probe/stale/check-failure/region-LGU/location statistics used by
``_final_report``. ``rebuild_final`` re-exports every name here so existing
imports from that module keep working unchanged. ``DEFAULT_OUTPUT_DIR`` is
defined here (same value as in ``rebuild_final``) because ``_final_run_state``
and ``_final_region_lgu_stats`` default to it.
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from philfacilities_core.db.models import (
    Agency,
    Dataset,
    Facility,
    FacilityLocation,
    FacilitySourceLink,
    IngestionRun,
    Release,
    SourceRecord,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from philfacilities_ingest.reporting.rebuild_delta import (
    ROOT,
    _missing_baseline_sources,
    _stale_release_summary,
)
from philfacilities_ingest.reporting.rebuild_rows import _latest_checks, _region_code
from philfacilities_ingest.reporting.source_report import load_region_searches
from philfacilities_ingest.sources.catalog import SOURCES

DEFAULT_OUTPUT_DIR = ROOT / "var" / "reports" / "rebuild"


def _probe_outcome_counts(payload: dict[str, Any], ledger_path: Path | None = None) -> Counter[str]:
    """Count each probe once, preferring the canonical JSONL ledger.

    A probe is attached to every source that shares its host, so counting the
    inventory attachments directly multiplies observations. The ledger is the
    deliverable and the source of truth when it is present.
    """

    counts: Counter[str] = Counter()
    if ledger_path is not None and ledger_path.exists():
        for line in ledger_path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            probe = json.loads(line)
            counts[str(probe.get("outcome") or "UNKNOWN")] += 1
        return counts

    seen: set[tuple[str, str, str]] = set()
    probes = [
        probe for source in payload.get("sources") or [] for probe in source.get("probes") or []
    ]
    probes.extend(payload.get("unmatched_probes") or [])
    for probe in probes:
        key = (
            str(probe.get("probe_key") or ""),
            str(probe.get("url") or ""),
            str(probe.get("observed_at") or ""),
        )
        if key in seen:
            continue
        seen.add(key)
        counts[str(probe.get("outcome") or "UNKNOWN")] += 1
    return counts


def _rejected_row_retention(session: Session) -> list[dict[str, Any]]:
    """Return per-release staged-row retention and rejected-code counts."""

    latest_run_stats: dict[Any, dict[str, Any]] = {}
    for run in session.scalars(
        select(IngestionRun)
        .where(IngestionRun.status == "published", IngestionRun.release_id.is_not(None))
        .order_by(IngestionRun.release_id, IngestionRun.started_at.desc())
    ):
        if run.release_id not in latest_run_stats:
            latest_run_stats[run.release_id] = run.stats if isinstance(run.stats, dict) else {}
    rows = session.execute(
        select(
            Dataset.slug,
            Release.source_release_label,
            Release.id,
            Release.row_count_parsed,
            func.count(SourceRecord.id),
            func.count(SourceRecord.id).filter(SourceRecord.validation_status == "rejected"),
            func.count(SourceRecord.id).filter(SourceRecord.validation_status == "valid"),
        )
        .join(Release, Release.dataset_id == Dataset.id)
        .outerjoin(SourceRecord, SourceRecord.release_id == Release.id)
        .where(Release.ingestion_status == "published")
        .group_by(
            Dataset.slug,
            Release.source_release_label,
            Release.id,
            Release.row_count_parsed,
        )
        .order_by(Dataset.slug, Release.source_release_label)
    ).all()
    retention: list[dict[str, Any]] = []
    for slug, label, release_id, parsed, staged, rejected, valid in rows:
        stats = latest_run_stats.get(release_id) or {}
        codes = stats.get("rejected_rows_by_code") or {}
        retention.append(
            {
                "dataset_slug": slug,
                "release_label": label,
                "parsed_rows": int(parsed or 0),
                "staged_records": int(staged or 0),
                "rejected_records": int(rejected or 0),
                "valid_records": int(valid or 0),
                "rejected_by_code": "; ".join(
                    f"{code}={count}" for code, count in sorted(codes.items())
                ),
            }
        )
    return retention


def _final_approved_publication(
    session: Session, community: list[dict[str, Any]]
) -> tuple[int, int, list[str], list[str], list[str], dict[str, list[str]], str]:
    from philfacilities_ingest.sources.definitions import (
        GROUP_APPROVED,
    )

    official = (
        session.scalar(
            select(func.count(func.distinct(FacilitySourceLink.facility_id)))
            .join(SourceRecord, FacilitySourceLink.source_record_id == SourceRecord.id)
            .join(Release, SourceRecord.release_id == Release.id)
            .join(Dataset, Release.dataset_id == Dataset.id)
            .where(Dataset.authority_level == "official")
        )
        or 0
    )
    community_count = len(community)
    approved = [key for key, source in SOURCES.items() if source.group == GROUP_APPROVED]
    published_datasets = set(
        session.scalars(
            select(Dataset.slug)
            .join(Release, Release.dataset_id == Dataset.id)
            .where(Release.ingestion_status == "published")
            .distinct()
        )
    )
    approved_published = [
        key for key in approved if SOURCES[key].dataset.slug in published_datasets
    ]
    approved_missing = [
        key for key in approved if SOURCES[key].dataset.slug not in published_datasets
    ]
    missing_with_agency_releases: dict[str, list[str]] = {}
    for key in approved_missing:
        agency_code = SOURCES[key].agency.code
        same_agency = set(
            session.scalars(
                select(Dataset.slug)
                .join(Agency, Dataset.agency_id == Agency.id)
                .join(Release, Release.dataset_id == Dataset.id)
                .where(
                    Agency.short_code == agency_code,
                    Release.ingestion_status == "published",
                )
                .distinct()
            )
        )
        extras = sorted(same_agency - {SOURCES[key].dataset.slug})
        if extras:
            missing_with_agency_releases[key] = extras
    status_rows = session.execute(
        select(Release.ingestion_status, func.count())
        .select_from(Release)
        .group_by(Release.ingestion_status)
        .order_by(Release.ingestion_status)
    ).all()
    statuses = ", ".join(f"{status}={count}" for status, count in status_rows) or "none"
    return (
        official,
        community_count,
        approved,
        approved_published,
        approved_missing,
        missing_with_agency_releases,
        statuses,
    )


def _final_inventory_stats(
    payload: dict[str, Any],
) -> tuple[list[dict[str, Any]], int, int, list[dict[str, Any]]]:
    inventory_sources = payload.get("sources") or []
    probed = sum(1 for source in inventory_sources if source.get("probe_date"))
    inventory_skipped = sum(
        1 for source in inventory_sources if source.get("access_state") == "SKIPPED"
    )
    inventory_reconciled = [
        source
        for source in inventory_sources
        if source.get("published_release_count") and source.get("register_skip_reason")
    ]
    return (
        inventory_sources,
        probed,
        inventory_skipped,
        inventory_reconciled,
    )


def _final_published_counts(session: Session) -> tuple[int, int, str, int, int, int, int, int]:
    published_dataset_count = (
        session.scalar(
            select(func.count(func.distinct(Dataset.id)))
            .join(Release, Release.dataset_id == Dataset.id)
            .where(Release.ingestion_status == "published")
        )
        or 0
    )
    published_release_count = (
        session.scalar(
            select(func.count()).select_from(Release).where(Release.ingestion_status == "published")
        )
        or 0
    )
    published_authority_rows = session.execute(
        select(Dataset.authority_level, func.count(func.distinct(Dataset.id)))
        .join(Release, Release.dataset_id == Dataset.id)
        .where(Release.ingestion_status == "published")
        .group_by(Dataset.authority_level)
    ).all()
    published_by_authority = ", ".join(
        f"{authority}={count}" for authority, count in published_authority_rows
    )
    pav_rows = session.execute(
        select(Dataset, func.count(Release.id))
        .outerjoin(
            Release,
            (Release.dataset_id == Dataset.id) & (Release.ingestion_status == "published"),
        )
        .where(
            Dataset.publication_status == "published",
            Dataset.redistribution_status == "publicly_available_verified",
        )
        .group_by(Dataset.id)
    ).all()
    pav_datasets = len(pav_rows)
    pav_releases = sum(count for _dataset, count in pav_rows)
    pav_no_license = sum(
        1 for dataset, _count in pav_rows if not (dataset.license_identifier or "").strip()
    )
    pav_no_terms = sum(1 for dataset, _count in pav_rows if not (dataset.terms_url or "").strip())
    approved_no_license_or_terms = (
        session.scalar(
            select(func.count(func.distinct(Dataset.id))).where(
                Dataset.publication_status == "published",
                Dataset.redistribution_status == "approved_with_attribution",
                func.coalesce(Dataset.license_identifier, "") == "",
                func.coalesce(Dataset.terms_url, "") == "",
            )
        )
        or 0
    )
    return (
        published_dataset_count,
        published_release_count,
        published_by_authority,
        pav_datasets,
        pav_releases,
        pav_no_license,
        pav_no_terms,
        approved_no_license_or_terms,
    )


def _final_run_state(
    session: Session, target: Path | None
) -> tuple[list[dict[str, Any]], str, set[str], set[str], set[str], set[str], list[str]]:
    run_summary: dict[str, int] = {}
    run_rows: list[dict[str, Any]] = []
    run_path = (Path(target) if target is not None else DEFAULT_OUTPUT_DIR) / "rebuild-run.json"
    if run_path.exists():
        try:
            loaded_run_rows = json.loads(run_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            loaded_run_rows = []
        if isinstance(loaded_run_rows, list):
            run_rows = loaded_run_rows
            run_summary = dict(Counter(str(row.get("status")) for row in run_rows))
    run_text = ", ".join(f"{status}={count}" for status, count in sorted(run_summary.items()))
    published_release_ids = {
        str(value)
        for value in session.scalars(
            select(Release.id).where(Release.ingestion_status == "published")
        )
    }
    run_release_ids = {str(row.get("release_id")) for row in run_rows if row.get("release_id")}
    run_published_release_ids = run_release_ids & published_release_ids
    run_unpublished_release_ids = run_release_ids - published_release_ids
    prior_published_release_ids = published_release_ids - run_release_ids
    run_unpublished_keys = sorted(
        {
            str(row.get("key") or "UNKNOWN")
            for row in run_rows
            if row.get("release_id") and str(row.get("release_id")) in run_unpublished_release_ids
        }
    )
    return (
        run_rows,
        run_text,
        run_release_ids,
        run_published_release_ids,
        run_unpublished_release_ids,
        prior_published_release_ids,
        run_unpublished_keys,
    )


def _final_retention_stats(
    session: Session,
) -> tuple[
    list[dict[str, Any]],
    int,
    int,
    int,
    list[dict[str, Any]],
    Counter[str],
    int,
    list[dict[str, Any]],
]:
    retention_rows = _rejected_row_retention(session)
    retention_parsed = sum(row["parsed_rows"] for row in retention_rows)
    retention_staged = sum(row["staged_records"] for row in retention_rows)
    retention_rejected = sum(row["rejected_records"] for row in retention_rows)
    retention_gaps = [row for row in retention_rows if row["parsed_rows"] != row["staged_records"]]
    rejected_by_code: Counter[str] = Counter()
    for row in retention_rows:
        for part in str(row["rejected_by_code"]).split("; "):
            if not part:
                continue
            code, _, count = part.partition("=")
            rejected_by_code[code] += int(count or 0)
    rejected_with_code = sum(rejected_by_code.values())
    rejected_release_rows = [row for row in retention_rows if row["rejected_records"] > 0]
    return (
        retention_rows,
        retention_parsed,
        retention_staged,
        retention_rejected,
        retention_gaps,
        rejected_by_code,
        rejected_with_code,
        rejected_release_rows,
    )


def _final_category_stats(
    payload: dict[str, Any], inventory_sources: list[dict[str, Any]]
) -> tuple[list[str], list[str], list[tuple[str, int, int, int]]]:
    category_rows: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for source in inventory_sources:
        category_rows[str(source.get("category") or "UNKNOWN")].append(source)
    no_open_categories = sorted(
        category
        for category, rows in category_rows.items()
        if not any(str(row.get("access_state") or "").upper() == "OPEN" for row in rows)
    )
    taxonomy_categories = [str(category) for category in (payload.get("taxonomy_categories") or [])]
    no_source_categories = sorted(
        category for category in taxonomy_categories if category not in category_rows
    )
    category_table_rows = []
    for category in sorted(category_rows):
        rows = category_rows[category]
        open_count = sum(1 for row in rows if str(row.get("access_state") or "").upper() == "OPEN")
        category_table_rows.append((category, len(rows), open_count, len(rows) - open_count))
    return (
        no_open_categories,
        no_source_categories,
        category_table_rows,
    )


def _final_osm_buckets(
    session: Session, community: list[dict[str, Any]]
) -> tuple[Counter[str], Counter[str], list[Any]]:
    osm_type_counts = Counter(str(row.get("facility_type") or "UNKNOWN") for row in community)
    osm_region_counts = Counter(str(row.get("region_code") or "UNKNOWN") for row in community)
    official_rows = session.execute(
        select(Facility.facility_type, FacilityLocation.psgc_code)
        .join(FacilitySourceLink, FacilitySourceLink.facility_id == Facility.id)
        .join(SourceRecord, SourceRecord.id == FacilitySourceLink.source_record_id)
        .join(Release, Release.id == SourceRecord.release_id)
        .join(Dataset, Dataset.id == Release.dataset_id)
        .outerjoin(
            FacilityLocation,
            (FacilityLocation.facility_id == Facility.id) & (FacilityLocation.is_current.is_(True)),
        )
        .where(Dataset.authority_level == "official")
        .distinct()
    ).all()
    official_buckets = {
        (str(facility_type or "UNKNOWN"), _region_code(psgc) or "UNKNOWN")
        for facility_type, psgc in official_rows
    }
    osm_buckets = Counter(
        (str(row.get("facility_type") or "UNKNOWN"), str(row.get("region_code") or "UNKNOWN"))
        for row in community
    )
    only_buckets = sorted(
        (
            (bucket, count)
            for bucket, count in osm_buckets.items()
            if bucket not in official_buckets
        ),
        key=lambda item: (-item[1], item[0]),
    )
    return (
        osm_type_counts,
        osm_region_counts,
        only_buckets,
    )


def _final_skip_stats(
    skipped: list[dict[str, Any]],
) -> tuple[
    str, dict[str, dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]], list[dict[str, Any]]
]:
    skip_counts = Counter(str(row.get("skip_reason") or "UNKNOWN") for row in skipped)
    skip_text = ", ".join(f"{reason}={count}" for reason, count in sorted(skip_counts.items()))
    skipped_by_id = {str(row.get("source_id")): row for row in skipped}
    human_sources = [
        row for row in skipped if str(row.get("skip_reason")) == "HUMAN_ACCESS_REQUIRED"
    ]
    foi_sources = [row for row in skipped if str(row.get("skip_reason")) == "FOI_REQUIRED"]
    explicit_sources = [
        row
        for row in skipped
        if str(row.get("skip_reason")) in {"EXPLICIT_RESTRICTION", "PRIVACY_RESTRICTION"}
    ]
    return (
        skip_text,
        skipped_by_id,
        human_sources,
        foi_sources,
        explicit_sources,
    )


def _final_probe_text(payload: dict[str, Any], target: Path | None) -> str:
    ledger_path = (target / "probe-ledger.jsonl") if target is not None else None
    probe_outcomes = _probe_outcome_counts(payload, ledger_path)
    probe_text = ", ".join(
        f"{outcome}={count}" for outcome, count in sorted(probe_outcomes.items())
    )
    return probe_text


def _final_stale_stats(session: Session) -> tuple[list[Any], int, int, int, int]:
    stale_summary = _stale_release_summary(session)
    stale_rows = stale_summary["rows"]
    stale_release_count = stale_summary["count"]
    unknown_reference_end = stale_summary["unknown_reference_end"]
    unknown_published_at = stale_summary["unknown_published_at"]
    stale_published_at = stale_summary["stale_published_at"]
    return (
        stale_rows,
        stale_release_count,
        unknown_reference_end,
        unknown_published_at,
        stale_published_at,
    )


def _final_check_failures(session: Session) -> list[tuple[str, str, int | None]]:
    published_dataset_ids = set(
        session.scalars(
            select(Dataset.id)
            .join(Release, Release.dataset_id == Dataset.id)
            .where(Release.ingestion_status == "published")
            .distinct()
        )
    )
    check_failures: list[tuple[str, str, int | None]] = []
    for dataset_id, check in _latest_checks(session).items():
        if dataset_id not in published_dataset_ids:
            continue
        if check.status in {"ok", "not_modified", "update_available"} and (
            check.http_status is None or check.http_status < 400
        ):
            continue
        slug = session.scalar(select(Dataset.slug).where(Dataset.id == dataset_id))
        check_failures.append((str(slug or dataset_id), check.status, check.http_status))
    check_failures.sort()
    return check_failures


def _final_run_skip_stats(
    session: Session, run_rows: list[dict[str, Any]]
) -> tuple[list[dict[str, Any]], str, list[Any]]:
    run_skip_rows = [row for row in run_rows if str(row.get("status")) == "skipped"]
    run_skip_counts = Counter(
        str((row.get("skip") or {}).get("skip_reason") or "UNKNOWN") for row in run_skip_rows
    )
    run_skip_text = ", ".join(
        f"{reason}={count}" for reason, count in sorted(run_skip_counts.items())
    )
    missing_baseline = _missing_baseline_sources(session, run_rows)
    return (
        run_skip_rows,
        run_skip_text,
        missing_baseline,
    )


def _final_region_lgu_stats(target: Path | None) -> tuple[int, int, str, int, int, int, int]:
    region_ledger = load_region_searches()
    region_searches = region_ledger.get("searches") or []
    region_codes = {
        str(entry.get("region_psgc")) for entry in region_searches if entry.get("region_psgc")
    }
    region_attempts = len(region_searches)
    region_code_count = len(region_codes)
    refactor_note = "See `ingestion-refactor.md`."
    refactor_path = (
        Path(target) if target is not None else DEFAULT_OUTPUT_DIR
    ) / "ingestion-refactor.md"
    if refactor_path.exists():
        for line in refactor_path.read_text(encoding="utf-8").splitlines():
            if line.startswith("Modules above roughly 800 lines:"):
                refactor_note = line
                break
    lgu_path = (
        Path(target) if target is not None else DEFAULT_OUTPUT_DIR
    ) / "lgu-search-ledger.csv"
    lgu_total = 0
    lgu_probed = 0
    lgu_probe_attempted = 0
    lgu_no_domain = 0
    lgu_unverified = 0
    if lgu_path.exists():
        with lgu_path.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                lgu_total += 1
                if (row.get("official_domain") or "").strip():
                    lgu_probed += 1
                if (row.get("probe_urls") or "").strip():
                    lgu_probe_attempted += 1
                if row.get("result") == "NO_OFFICIAL_DOMAIN_VERIFIED":
                    lgu_no_domain += 1
                if row.get("result") == "OFFICIAL_DOMAIN_UNREACHABLE_OR_UNVERIFIED":
                    lgu_unverified += 1
    return (
        region_attempts,
        region_code_count,
        refactor_note,
        lgu_total,
        lgu_probed,
        lgu_no_domain,
        lgu_unverified,
    )


def _final_no_location_rows(session: Session) -> list[Any]:
    no_location_rows = session.execute(
        select(Facility.facility_type, func.count())
        .select_from(Facility)
        .where(
            Facility.is_synthetic.is_(False),
            ~select(FacilityLocation.id)
            .where(
                FacilityLocation.facility_id == Facility.id,
                FacilityLocation.is_current.is_(True),
            )
            .exists(),
        )
        .group_by(Facility.facility_type)
        .order_by(func.count().desc(), Facility.facility_type)
    ).all()
    return no_location_rows
