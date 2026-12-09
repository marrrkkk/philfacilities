"""Delta metrics and markdown delta rendering for the rebuild pack.

Extracted from ``rebuild_reports``: baseline/current capture (``_delta``),
section 8.4 metric collection (``_delta_metrics`` and helpers), stale-release
and missing-baseline summaries, and the markdown delta renderer
(``_markdown_delta``). ``rebuild_reports`` re-exports every name here so
existing imports from that module keep working unchanged. ``ROOT`` lives here
because the preserved-backup lookup is part of this group; it resolves to the
same repository root as before (same directory depth).
"""

from __future__ import annotations

import csv
import json
from collections import Counter, defaultdict
from datetime import UTC, date, datetime, timedelta
from pathlib import Path
from typing import Any

from philfacilities_core.db.models import (
    AdministrativeUnit,
    Dataset,
    Facility,
    FacilityAttributeFusion,
    FacilityLocation,
    FacilitySourceLink,
    IngestionRun,
    MatchCandidate,
    Release,
    SourceRecord,
)
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.skip_reasons import skip_for_source
from philfacilities_ingest.reporting.rebuild_rows import _region_name
from philfacilities_ingest.reporting.reporting import (
    now_iso as _now,
)
from philfacilities_ingest.sources.catalog import SOURCES

ROOT = Path(__file__).resolve().parents[4]


def _delta(session: Session, baseline_path: Path | None) -> tuple[dict[str, Any], dict[str, Any]]:
    baseline: dict[str, Any] = {}
    if baseline_path is not None and baseline_path.exists():
        baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    current = {
        "captured_at": _now(),
        "facilities": session.scalar(select(func.count()).select_from(Facility)) or 0,
        "public_facilities": session.scalar(
            select(func.count())
            .select_from(Facility)
            .where(Facility.publication_status == "public")
        )
        or 0,
        "datasets": session.scalar(select(func.count()).select_from(Dataset)) or 0,
        "releases": session.scalar(select(func.count()).select_from(Release)) or 0,
        "source_records": session.scalar(select(func.count()).select_from(SourceRecord)) or 0,
        "facility_source_links": session.scalar(
            select(func.count()).select_from(FacilitySourceLink)
        )
        or 0,
        "current_locations": session.scalar(
            select(func.count())
            .select_from(FacilityLocation)
            .where(FacilityLocation.is_current.is_(True))
        )
        or 0,
        "locations_with_coordinates": session.scalar(
            select(func.count())
            .select_from(FacilityLocation)
            .where(
                FacilityLocation.is_current.is_(True),
                FacilityLocation.latitude.is_not(None),
            )
        )
        or 0,
        "locations_address_only": session.scalar(
            select(func.count())
            .select_from(FacilityLocation)
            .where(
                FacilityLocation.is_current.is_(True),
                FacilityLocation.latitude.is_(None),
            )
        )
        or 0,
        "facilities_without_current_coordinates": session.scalar(
            select(func.count())
            .select_from(Facility)
            .where(
                Facility.is_synthetic.is_(False),
                ~select(FacilityLocation.id)
                .where(
                    FacilityLocation.facility_id == Facility.id,
                    FacilityLocation.is_current.is_(True),
                    FacilityLocation.latitude.is_not(None),
                )
                .exists(),
            )
        )
        or 0,
        "facilities_without_any_current_location": session.scalar(
            select(func.count())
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
        )
        or 0,
        "match_candidates": session.scalar(select(func.count()).select_from(MatchCandidate)) or 0,
        "attribute_fusions": session.scalar(
            select(func.count()).select_from(FacilityAttributeFusion)
        )
        or 0,
        "administrative_units": session.scalar(select(func.count()).select_from(AdministrativeUnit))
        or 0,
    }
    return baseline, current


def _delta_metrics(
    session: Session,
    run_rows: list[dict[str, Any]],
    target: Path,
) -> dict[str, Any]:
    """Collect the section 8.4 coverage, key, matching and schema metrics."""

    def grouped(column: Any, *conditions: Any) -> dict[str, int]:
        statement = select(column, func.count())
        for condition in conditions:
            statement = statement.where(condition)
        statement = statement.group_by(column)
        return {str(key): int(count) for key, count in session.execute(statement).all()}

    def read_json(name: str) -> dict[str, Any]:
        path = target / name
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return {}
        return payload if isinstance(payload, dict) else {}

    facilities_by_region: Counter[str] = Counter()
    facilities_distinct_by_region: Counter[str] = Counter()
    for psgc, count, distinct_count in session.execute(
        select(
            FacilityLocation.psgc_code,
            func.count(),
            func.count(func.distinct(FacilityLocation.facility_id)),
        )
        .where(FacilityLocation.is_current.is_(True))
        .group_by(FacilityLocation.psgc_code)
    ).all():
        region = _region_name(psgc) or "UNKNOWN"
        facilities_by_region[region] += int(count)
        facilities_distinct_by_region[region] += int(distinct_count)

    location_methods = [
        {
            "precision": str(precision),
            "method": str(method or "UNKNOWN"),
            "count": int(count),
        }
        for precision, method, count in session.execute(
            select(FacilityLocation.precision, FacilityLocation.method, func.count())
            .where(FacilityLocation.is_current.is_(True))
            .group_by(FacilityLocation.precision, FacilityLocation.method)
            .order_by(func.count().desc())
        ).all()
    ]

    current_locations = (
        session.scalar(
            select(func.count())
            .select_from(FacilityLocation)
            .where(FacilityLocation.is_current.is_(True))
        )
        or 0
    )
    locations_with_psgc = (
        session.scalar(
            select(func.count())
            .select_from(FacilityLocation)
            .where(
                FacilityLocation.is_current.is_(True),
                FacilityLocation.psgc_code.is_not(None),
            )
        )
        or 0
    )
    facilities_with_location = (
        session.scalar(
            select(func.count(func.distinct(FacilityLocation.facility_id))).where(
                FacilityLocation.is_current.is_(True)
            )
        )
        or 0
    )
    facilities_with_psgc = (
        session.scalar(
            select(func.count(func.distinct(FacilityLocation.facility_id))).where(
                FacilityLocation.is_current.is_(True),
                FacilityLocation.psgc_code.is_not(None),
            )
        )
        or 0
    )

    stat_fields = (
        "parsed_rows",
        "accepted_rows",
        "rejected_rows",
        "excluded_rows",
        "duplicate_source_ids",
        "facilities_created",
        "facilities_updated",
        "address_only_locations",
        "with_coordinates",
        "psgc_provided",
        "psgc_matched",
    )
    dataset_slugs = {
        dataset_id: slug for dataset_id, slug in session.execute(select(Dataset.id, Dataset.slug))
    }
    latest_current_run: dict[str, tuple[datetime, dict[str, Any]]] = {}
    for run in session.scalars(select(IngestionRun).where(IngestionRun.status == "published")):
        slug = dataset_slugs.get(run.dataset_id)
        stats = run.stats if isinstance(run.stats, dict) else None
        if not slug or not stats:
            continue
        if slug not in latest_current_run or run.started_at > latest_current_run[slug][0]:
            latest_current_run[slug] = (run.started_at, stats)
    run_totals: dict[str, Counter] = defaultdict(Counter)
    for slug, (_started, stats) in latest_current_run.items():
        for field in stat_fields:
            if field in stats:
                run_totals[slug][field] += int(stats.get(field) or 0)
    if not latest_current_run:
        # Tests and callers without a database run table fall back to the runner
        # log, which only carries stats for releases ingested in that invocation.
        for row in run_rows:
            if str(row.get("status") or "") != "published":
                continue
            key = str(row.get("dataset") or row.get("key") or "UNKNOWN")
            stats = row.get("stats") or {}
            for field in stat_fields:
                run_totals[key][field] += int(stats.get(field) or 0)

    preflight_run_totals: dict[str, Counter] = defaultdict(Counter)
    preflight_dataset_ids: dict[str, str] = {}
    preflight_parser_versions: Counter[str] = Counter()
    preflight_dataset_publication: Counter[str] = Counter()
    preflight_dataset_rights: Counter[str] = Counter()
    preflight_dataset_authority: Counter[str] = Counter()
    preflight_slugs: set[str] = set()
    release_file = _latest_backup_file("source_releases.csv")
    if release_file is not None:
        with release_file.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if str(row.get("ingestion_status") or "") == "published":
                    preflight_parser_versions[str(row.get("parser_version") or "UNKNOWN")] += 1
    dataset_file = _latest_backup_file("source_datasets.csv")
    if dataset_file is not None:
        with dataset_file.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                slug = str(row.get("slug") or "")
                if slug:
                    preflight_slugs.add(slug)
                    if row.get("id"):
                        preflight_dataset_ids[str(row["id"])] = slug
                preflight_dataset_publication[str(row.get("publication_status") or "UNKNOWN")] += 1
                preflight_dataset_rights[str(row.get("redistribution_status") or "UNKNOWN")] += 1
                preflight_dataset_authority[str(row.get("authority_level") or "UNKNOWN")] += 1
    run_file = _latest_backup_file("source_ingestion_runs.csv")
    if run_file is not None:
        latest_preflight_run: dict[str, tuple[str, dict[str, Any]]] = {}
        with run_file.open(newline="", encoding="utf-8") as handle:
            for row in csv.DictReader(handle):
                if str(row.get("status") or "") != "published":
                    continue
                slug = preflight_dataset_ids.get(str(row.get("dataset_id") or ""))
                if not slug:
                    continue
                try:
                    stats = json.loads(row.get("stats") or "{}")
                except json.JSONDecodeError:
                    continue
                if not isinstance(stats, dict):
                    continue
                started = str(row.get("started_at") or "")
                if slug not in latest_preflight_run or started > latest_preflight_run[slug][0]:
                    latest_preflight_run[slug] = (started, stats)
        for slug, (_started, stats) in latest_preflight_run.items():
            for field in stat_fields:
                if field in stats:
                    preflight_run_totals[slug][field] += int(stats.get(field) or 0)

    current_parser_versions = Counter(
        str(value or "UNKNOWN")
        for value in session.scalars(
            select(Release.parser_version).where(Release.ingestion_status == "published")
        )
    )
    current_schema_versions = Counter(
        str(value or "UNKNOWN")
        for value in session.scalars(
            select(Release.schema_version).where(Release.ingestion_status == "published")
        )
    )
    current_slugs = set(session.scalars(select(Dataset.slug)))

    return {
        "facilities_by_type": grouped(Facility.facility_type),
        "facilities_by_inclusion": grouped(Facility.inclusion_class),
        "facilities_by_publication": grouped(Facility.publication_status),
        "facilities_by_region": dict(sorted(facilities_by_region.items())),
        "facilities_distinct_by_region": dict(sorted(facilities_distinct_by_region.items())),
        "locations_by_precision": grouped(
            FacilityLocation.precision, FacilityLocation.is_current.is_(True)
        ),
        "location_methods": location_methods,
        "psgc": {
            "current_locations": current_locations,
            "locations_with_psgc": locations_with_psgc,
            "facilities_with_location": facilities_with_location,
            "facilities_with_psgc": facilities_with_psgc,
        },
        "run_totals": {key: dict(value) for key, value in sorted(run_totals.items())},
        "preflight_run_totals": {
            key: dict(value) for key, value in sorted(preflight_run_totals.items())
        },
        "match": read_json("match-candidates-generate.json"),
        "fusion": read_json("fusion-apply.json").get("fusion", {}),
        "preflight_parser_versions": dict(preflight_parser_versions),
        "current_parser_versions": dict(current_parser_versions),
        "current_schema_versions": dict(current_schema_versions),
        "datasets_by_publication": grouped(Dataset.publication_status),
        "datasets_by_rights": grouped(Dataset.redistribution_status),
        "datasets_by_authority": grouped(Dataset.authority_level),
        "preflight_dataset_publication": dict(preflight_dataset_publication),
        "preflight_dataset_rights": dict(preflight_dataset_rights),
        "preflight_dataset_authority": dict(preflight_dataset_authority),
        "releases_by_status": grouped(Release.ingestion_status),
        "added_datasets": sorted(current_slugs - preflight_slugs),
    }


def _latest_backup_file(name: str) -> Path | None:
    """Return the newest preserved preflight export with ``name``."""

    candidates = sorted(
        (ROOT / "var" / "backups").glob(f"rebuild-*/{name}"),
        key=lambda path: path.stat().st_mtime,
    )
    return candidates[-1] if candidates else None


def _missing_baseline_sources(
    session: Session, run_rows: list[dict[str, Any]]
) -> list[tuple[str, str]]:
    """Return preflight datasets absent from the fresh database with a reason."""

    dataset_file = _latest_backup_file("source_datasets.csv")
    if dataset_file is None:
        return []
    with dataset_file.open(newline="", encoding="utf-8") as handle:
        baseline_slugs = {str(row.get("slug")) for row in csv.DictReader(handle)}
    current_slugs = set(session.scalars(select(Dataset.slug)))
    run_skip_by_dataset = {
        str(row.get("dataset")): str((row.get("skip") or {}).get("skip_reason"))
        for row in run_rows
        if str(row.get("status")) == "skipped" and row.get("dataset")
    }
    missing: list[tuple[str, str]] = []
    for slug in sorted(baseline_slugs - current_slugs):
        reason = None
        for key, source in SOURCES.items():
            if source.dataset.slug == slug:
                decision = skip_for_source(key)
                if decision is not None:
                    reason = decision.reason
                break
        if reason is None:
            reason = run_skip_by_dataset.get(slug)
        missing.append((slug, reason or "UNACCOUNTED"))
    return missing


def _stale_release_summary(session: Session) -> dict[str, Any]:
    """Published releases whose reference period is older than 24 months."""

    cutoff = date.today() - timedelta(days=730)
    rows = session.execute(
        select(Dataset.slug, func.count(Release.id))
        .join(Release, Release.dataset_id == Dataset.id)
        .where(
            Release.ingestion_status == "published",
            Release.reference_period_end < cutoff,
        )
        .group_by(Dataset.slug)
        .order_by(Dataset.slug)
    ).all()
    unknown_reference_end = (
        session.scalar(
            select(func.count())
            .select_from(Release)
            .where(
                Release.ingestion_status == "published",
                Release.reference_period_end.is_(None),
            )
        )
        or 0
    )
    unknown_published_at = (
        session.scalar(
            select(func.count())
            .select_from(Release)
            .where(
                Release.ingestion_status == "published",
                Release.source_published_at.is_(None),
            )
        )
        or 0
    )
    stale_published_at = (
        session.scalar(
            select(func.count())
            .select_from(Release)
            .where(
                Release.ingestion_status == "published",
                Release.source_published_at < datetime.combine(cutoff, datetime.min.time(), UTC),
            )
        )
        or 0
    )
    return {
        "cutoff": cutoff,
        "rows": [(str(slug), int(count)) for slug, count in rows],
        "count": sum(int(count) for _slug, count in rows),
        "unknown_reference_end": unknown_reference_end,
        "unknown_published_at": unknown_published_at,
        "stale_published_at": stale_published_at,
    }


def _count_delta_table(
    title: str,
    old: dict[str, int] | None,
    new: dict[str, int],
) -> list[str]:
    """Render one comparable count table, preserving UNKNOWN where no baseline exists."""

    keys = sorted(set(old or {}) | set(new))
    lines = [
        "",
        f"### {title}",
        "",
        "| Value | Pre-rebuild | Post-rebuild | Delta |",
        "|---|---:|---:|---:|",
    ]
    for key in keys:
        before = (old or {}).get(key)
        after = int(new.get(key, 0))
        if isinstance(before, int):
            delta = f"{after - before:+d}"
            before_text = str(before)
        else:
            delta = "UNKNOWN"
            before_text = "UNKNOWN"
        lines.append(f"| `{key}` | {before_text} | {after} | {delta} |")
    return lines


def _delta_metric_sections(
    baseline: dict[str, Any],
    metrics: dict[str, Any],
) -> list[str]:
    """Render the section 8.4 coverage, key, matching and decision deltas."""

    def total(runs: dict[str, dict[str, Any]], field: str) -> int | None:
        values = [int(row[field]) for row in runs.values() if field in row]
        return sum(values) if values else None

    def rate(matched: int | None, provided: int | None) -> str:
        if not provided or matched is None:
            return "UNKNOWN"
        return f"{100 * matched / provided:.2f}%"

    pre_runs = metrics.get("preflight_run_totals") or {}
    cur_runs = metrics.get("run_totals") or {}
    lines = [
        "",
        "`UNKNOWN` means the pre-rebuild breakdown was not preserved in the preflight "
        "exports; no historical value is inferred.",
        "",
        "## Coverage",
    ]
    lines.extend(
        _count_delta_table(
            "Facilities by type",
            baseline.get("facilities_by_type"),
            metrics.get("facilities_by_type") or {},
        )
    )
    lines.extend(
        _count_delta_table(
            "Facilities by inclusion class",
            None,
            metrics.get("facilities_by_inclusion") or {},
        )
    )
    lines.extend(
        _count_delta_table(
            "Facilities by publication state",
            None,
            metrics.get("facilities_by_publication") or {},
        )
    )
    lines.extend(
        _count_delta_table(
            "Facilities by region (distinct facilities)",
            None,
            metrics.get("facilities_distinct_by_region") or {},
        )
    )
    lines.extend(
        _count_delta_table(
            "Current locations by region",
            None,
            metrics.get("facilities_by_region") or {},
        )
    )

    lines.extend(["", "## Coordinate precision and method", ""])
    lines.extend(
        _count_delta_table(
            "Current locations by precision",
            None,
            metrics.get("locations_by_precision") or {},
        )
    )
    lines.extend(
        [
            "",
            "The preflight export recorded only the aggregate coordinate count, not a "
            "precision or method breakdown, so those deltas are `UNKNOWN`.",
            "",
            "| Method | Precision | Post-rebuild |",
            "|---|---|---:|",
        ]
    )
    for row in metrics.get("location_methods") or []:
        lines.append(f"| `{row['method']}` | `{row['precision']}` | {row['count']} |")

    lines.extend(["", "## PSGC matching", ""])
    lines.extend(
        _count_delta_table(
            "Current location rows",
            None,
            metrics.get("psgc") or {},
        )
    )
    provided_before = total(pre_runs, "psgc_provided")
    matched_before = total(pre_runs, "psgc_matched")
    provided_after = total(cur_runs, "psgc_provided")
    matched_after = total(cur_runs, "psgc_matched")
    lines.extend(
        [
            "",
            "Source-record PSGC fields from the latest published preflight run per dataset "
            "and from the fresh rebuild:",
            "",
            "| Measure | Pre-rebuild | Post-rebuild |",
            "|---|---:|---:|",
            f"| PSGC code provided by source | "
            f"{provided_before if provided_before is not None else 'UNKNOWN'} | "
            f"{provided_after if provided_after is not None else 'UNKNOWN'} |",
            f"| PSGC code matched | "
            f"{matched_before if matched_before is not None else 'UNKNOWN'} | "
            f"{matched_after if matched_after is not None else 'UNKNOWN'} |",
            f"| PSGC match rate | {rate(matched_before, provided_before)} | "
            f"{rate(matched_after, provided_after)} |",
        ]
    )

    slugs = sorted(set(cur_runs))
    if slugs:
        lines.extend(
            [
                "",
                "## Per-source record retention",
                "",
                "Counts come from the latest published preflight ingestion run per dataset "
                "and the latest published ingestion run in the fresh database. `UNKNOWN` "
                "means that run did not record the field; a zero is a recorded zero. "
                "Datasets skipped rather than re-ingested appear under Source changes, not "
                "here.",
                "",
                "| Dataset | Pre parsed | Post parsed | Pre accepted | Post accepted | "
                "Pre rejected | Post rejected |",
                "|---|---:|---:|---:|---:|---:|---:|",
            ]
        )
        for slug in slugs:
            before = pre_runs.get(slug) or {}
            after = cur_runs.get(slug) or {}

            def value(row: dict[str, Any], field: str) -> str:
                return str(row[field]) if field in row else "UNKNOWN"

            lines.append(
                f"| `{slug}` | {value(before, 'parsed_rows')} | "
                f"{value(after, 'parsed_rows')} | {value(before, 'accepted_rows')} | "
                f"{value(after, 'accepted_rows')} | {value(before, 'rejected_rows')} | "
                f"{value(after, 'rejected_rows')} |"
            )
        lines.extend(
            [
                "",
                "`psgc-bettergov-q2-2024` is the PSGC geography release; its 43,760 "
                "administrative units are counted in `administrative_units`, not as facility "
                "rows.",
            ]
        )

    match = metrics.get("match") or {}
    fusion = metrics.get("fusion") or {}
    current_candidates = match.get("created")
    lines.extend(
        [
            "",
            "## Matching and fusion",
            "",
            "Detailed matching and fusion counters are post-rebuild only; the preflight "
            "export preserved just the two table totals. Rows without a preserved baseline "
            "are `UNKNOWN`.",
            "",
            "| Measure | Pre-rebuild | Post-rebuild | Delta |",
            "|---|---:|---:|---:|",
            f"| `match_candidates` table | {baseline.get('match_candidates', 'UNKNOWN')} | "
            f"{current_candidates if current_candidates is not None else 'UNKNOWN'} | "
            f"{_delta_text(baseline.get('match_candidates'), current_candidates)} |",
        ]
    )
    for label, field in (
        ("Matching facilities scanned", "facilities_scanned"),
        ("Matching groups considered", "groups_considered"),
        ("Matching pairs considered", "pairs_considered"),
        ("Matching candidates created", "created"),
        ("Matching candidates already existing", "existing"),
        ("Matching pairs skipped (same agency)", "skipped_same_agency"),
        ("Matching pairs skipped (subtype)", "skipped_subtype"),
    ):
        new = match.get(field)
        lines.append(f"| {label} | UNKNOWN | {new if new is not None else 'UNKNOWN'} | UNKNOWN |")
    duplicates_before = total(pre_runs, "duplicate_source_ids")
    duplicates_after = total(cur_runs, "duplicate_source_ids")
    lines.append(
        f"| Duplicate source identifiers | "
        f"{duplicates_before if duplicates_before is not None else 'UNKNOWN'} | "
        f"{duplicates_after if duplicates_after is not None else 'UNKNOWN'} | "
        f"{_delta_text(duplicates_before, duplicates_after)} |"
    )
    lines.append(
        f"| `attribute_fusions` table | {baseline.get('attribute_fusions', 'UNKNOWN')} | "
        f"{fusion.get('attributes_written', 'UNKNOWN')} | "
        f"{_delta_text(baseline.get('attribute_fusions'), fusion.get('attributes_written'))} |"
    )
    for label, field in (
        ("Fusion facilities scanned", "facilities_scanned"),
        ("Fusion facilities with claims", "facilities_with_claims"),
        ("Fusion attributes written", "attributes_written"),
        ("Fusion single-source attributes", "single_source"),
        ("Fusion agreed attributes", "agreed"),
        ("Fusion conflicting attributes", "conflict"),
        ("Fusion skipped attributes", "skipped"),
        ("Fusion removed attributes", "removed"),
    ):
        new = fusion.get(field)
        lines.append(f"| {label} | UNKNOWN | {new if new is not None else 'UNKNOWN'} | UNKNOWN |")

    lines.extend(["", "## Parser and schema versions", ""])
    lines.extend(
        _count_delta_table(
            "Published releases by parser version",
            metrics.get("preflight_parser_versions"),
            metrics.get("current_parser_versions") or {},
        )
    )
    lines.extend(["", "### Published releases by schema version", ""])
    lines.extend(
        [
            "| Schema version | Pre-rebuild | Post-rebuild | Delta |",
            "|---|---:|---:|---:|",
        ]
    )
    for version, count in sorted((metrics.get("current_schema_versions") or {}).items()):
        lines.append(f"| `{version}` | UNKNOWN | {count} | UNKNOWN |")

    lines.extend(["", "## Schema and field changes", ""])
    lines.extend(
        [
            f"- `field-matrix.csv` records {metrics.get('field_matrix_rows', 'UNKNOWN')} "
            f"source/field rows across "
            f"{metrics.get('field_matrix_sources', 'UNKNOWN')} sources.",
            f"- `schema-observations.csv` records {metrics.get('schema_rows', 'UNKNOWN')} "
            "release schemas.",
            "- The pre-rebuild field matrix was not preserved in the preflight exports, so "
            "field additions, removals and per-field null-rate deltas are `UNKNOWN`; no "
            "historical value is inferred.",
        ]
    )

    lines.extend(["", "## Dataset decisions", ""])
    lines.extend(
        _count_delta_table(
            "Datasets by authority level",
            metrics.get("preflight_dataset_authority"),
            metrics.get("datasets_by_authority") or {},
        )
    )
    lines.extend(
        _count_delta_table(
            "Datasets by publication state",
            metrics.get("preflight_dataset_publication"),
            metrics.get("datasets_by_publication") or {},
        )
    )
    lines.extend(
        _count_delta_table(
            "Datasets by redistribution status",
            metrics.get("preflight_dataset_rights"),
            metrics.get("datasets_by_rights") or {},
        )
    )
    lines.extend(
        [
            "",
            "Datasets present after the rebuild but absent from the preflight export: "
            + (", ".join(f"`{slug}`" for slug in metrics.get("added_datasets") or []) or "none")
            + ".",
        ]
    )

    inventory = metrics.get("inventory")
    if inventory:
        lines.extend(["", "## Source inventory", ""])
        lines.extend(
            _count_delta_table(
                "Source inventory access states",
                inventory.get("baseline"),
                inventory.get("current") or {},
            )
        )
        lines.extend(
            [
                "",
                "The preflight inventory used `ACCESS_BLOCKED`, `UNVERIFIED`, "
                "`FOI_REQUIRED` and `HUMAN_DOWNLOAD_REQUIRED`; the clean rebuild records "
                "every non-open source as `SKIPPED` with a machine-readable reason. The "
                "state names are therefore not directly interchangeable, and only the "
                "`total` and `OPEN` rows are directly comparable.",
                "",
                f"- Skipped-source rows written: {inventory.get('skipped_rows', 'UNKNOWN')}.",
                f"- Inventory rows reconciling a preflight skip with published release "
                f"evidence: {inventory.get('reconciled', 'UNKNOWN')}.",
            ]
        )
    return lines


def _delta_text(before: Any, after: Any) -> str:
    if isinstance(before, int) and isinstance(after, int):
        return f"{after - before:+d}"
    return "UNKNOWN"


def _markdown_delta(
    baseline: dict[str, Any],
    current: dict[str, Any],
    *,
    metrics: dict[str, Any] | None = None,
    missing_baseline: list[tuple[str, str]] | None = None,
    stale: dict[str, Any] | None = None,
) -> str:
    keys = [
        "facilities",
        "public_facilities",
        "datasets",
        "releases",
        "source_records",
        "facility_source_links",
        "current_locations",
        "locations_with_coordinates",
        "locations_address_only",
        "match_candidates",
        "attribute_fusions",
        "administrative_units",
    ]
    lines = [
        "# Rebuild delta",
        "",
        f"Baseline captured: {baseline.get('captured_at', 'UNKNOWN')}",
        f"Fresh state captured: {current.get('captured_at', 'UNKNOWN')}",
        "",
        "| Measure | Pre-rebuild | Post-rebuild | Delta |",
        "|---|---:|---:|---:|",
    ]
    for key in keys:
        old = baseline.get(key)
        new = current.get(key)
        delta = (new - old) if isinstance(old, int) and isinstance(new, int) else None
        lines.append(
            f"| `{key}` | {old if old is not None else 'UNKNOWN'} | "
            f"{new if new is not None else 'UNKNOWN'} | "
            f"{delta:+d} |"
            if delta is not None
            else f"| `{key}` | {old} | {new} | UNKNOWN |"
        )
    lines.extend(
        [
            "",
            "## Source changes",
            "",
            "The preflight dataset list is preserved in "
            "`var/backups/rebuild-20261117/source_datasets.csv`; the fresh list is derived "
            "from the post-rebuild database.",
            "",
        ]
    )
    if missing_baseline:
        lines.extend(
            [
                "| Baseline dataset absent after rebuild | Recorded reason |",
                "|---|---|",
            ]
        )
        for slug, reason in missing_baseline:
            lines.append(f"| `{slug}` | `{reason}` |")
    else:
        lines.append("No baseline dataset is absent from the fresh database.")
    if metrics is not None:
        inventory = metrics.get("inventory") or {}
        lines.extend(
            [
                "",
                "### Change summary",
                "",
                f"- Baseline datasets absent after rebuild: "
                f"{len(missing_baseline) if missing_baseline is not None else 'UNKNOWN'}.",
                f"- Datasets present after rebuild but absent from the preflight export: "
                f"{len(metrics.get('added_datasets') or [])}.",
                f"- Inventory rows newly covered by published-release evidence: "
                f"{inventory.get('reconciled', 'UNKNOWN')}.",
                f"- Skipped sources with a machine-readable reason: "
                f"{inventory.get('skipped_rows', 'UNKNOWN')}.",
                f"- Stale published releases: "
                f"{stale['count'] if stale is not None else 'UNKNOWN'} across "
                f"{len(stale['rows']) if stale is not None else 'UNKNOWN'} datasets.",
                "- `compare-releases` has no pre/post release pair for this rebuild because "
                "the derived release set was replaced; the preserved preflight CSV exports "
                "and database dump are the baseline.",
            ]
        )
        lines.extend(_delta_metric_sections(baseline, metrics))
    if stale is not None:
        lines.extend(
            [
                "",
                "## Freshness",
                "",
                f"- Published releases with a reference period older than 24 months: "
                f"{stale['count']} across {len(stale['rows'])} datasets "
                f"({', '.join(f'`{slug}`={count}' for slug, count in stale['rows']) or 'none'}).",
                f"- Published releases with no reference-period end: "
                f"{stale['unknown_reference_end']}; no source publication date: "
                f"{stale['unknown_published_at']}.",
                f"- Published releases with a source publication date older than 24 months: "
                f"{stale['stale_published_at']}.",
            ]
        )
    lines.extend(
        [
            "",
            "## Publication decisions",
            "",
            "Rights and publication decisions for the fresh release set are in "
            "`rights-register.csv`. A public, official, verified release with no explicit "
            "prohibition is recorded as `publicly_available_verified` and published; "
            "internal-only sources remain in the database as evidence.",
            "",
        ]
    )
    return "\n".join(lines)
