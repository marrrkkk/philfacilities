"""Final report, narrative and write-pack for the rebuild evidence pack.

Extracted from ``rebuild_reports``: the narrative builders
(``_pipeline_adjustments``, ``_ingestion_refactor``, ``_adapter_handoff``,
``_rebuild_plan`` and ``_unresolved``), the skipped/OSM/rejected/probe
helpers used by ``_final_report`` and ``write_rebuild_pack``,
``RebuildPackPaths``, ``_final_report`` and ``write_rebuild_pack``.
``rebuild_reports`` re-exports every name here so existing imports from
that module keep working unchanged. ``DEFAULT_OUTPUT_DIR`` lives here
because the write-pack defaults to it; it resolves to the same path as
before via the ``ROOT`` imported from ``rebuild_delta``.
"""

from __future__ import annotations

import csv as csv
import json
import shutil
from collections import Counter as Counter
from collections import defaultdict as defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from philfacilities_core.db.models import (
    Agency as Agency,
)
from philfacilities_core.db.models import (
    Dataset,
    Facility,
    FacilityLocation,
    Release,
    SourceRecord,
)
from philfacilities_core.db.models import (
    FacilitySourceLink as FacilitySourceLink,
)
from philfacilities_core.db.models import (
    IngestionRun as IngestionRun,
)
from sqlalchemy import func as func
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.skip_reasons import (
    SKIP_REASON_SET,
    SkipDecision,
    next_retry,
    skip_for_source,
)
from philfacilities_ingest.reporting.rebuild_delta import (
    ROOT,
    _delta,
    _delta_metrics,
    _markdown_delta,
    _missing_baseline_sources,
    _stale_release_summary,
)
from philfacilities_ingest.reporting.rebuild_queries import (
    _final_approved_publication,
    _final_category_stats,
    _final_check_failures,
    _final_inventory_stats,
    _final_no_location_rows,
    _final_osm_buckets,
    _final_probe_text,
    _final_published_counts,
    _final_region_lgu_stats,
    _final_retention_stats,
    _final_run_skip_stats,
    _final_run_state,
    _final_skip_stats,
    _final_stale_stats,
    _rejected_row_retention,
)
from philfacilities_ingest.reporting.rebuild_queries import (
    _probe_outcome_counts as _probe_outcome_counts,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _agency_rows,
    _community_rows,
    _crosswalk_rows,
    _field_rows,
    _lgu_rows,
    _overlap_rows,
    _region_name,
    _release_manifest_rows,
    _rights_rows,
    _schema_rows,
    load_lgu_probes,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _latest_checks as _latest_checks,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _region_code as _region_code,
)
from philfacilities_ingest.reporting.rebuild_sections import (
    _adapter_handoff,
    _final_missing_notes,
    _final_osm_fill_lines,
    _final_osm_only_lines,
    _final_priority_skipped_lines,
    _final_refactor_lines,
    _final_retention_lines,
    _final_skipped_lines,
    _final_stale_lines,
    _ingestion_refactor,
    _overlap_report_lines,
    _pipeline_adjustments,
    _rebuild_inventory_metrics,
    _rebuild_plan,
)
from philfacilities_ingest.reporting.reporting import (
    source_url_key as _source_url_key,
)
from philfacilities_ingest.reporting.reporting import (
    write_csv as _write_csv,
)
from philfacilities_ingest.reporting.reporting import (
    write_jsonl as _write_jsonl,
)
from philfacilities_ingest.reporting.reporting import (
    write_text as _write_text,
)
from philfacilities_ingest.reporting.source_inventory import write_source_inventory
from philfacilities_ingest.reporting.source_report import (
    attach_published_release_evidence,
    build_acquisition_queue,
    build_gap_report,
    build_probe_ledger,
    enrich_source_inventory,
    validate_report_fields,
)
from philfacilities_ingest.reporting.source_report import (
    load_region_searches as load_region_searches,
)
from philfacilities_ingest.sources.catalog import SOURCES

DEFAULT_OUTPUT_DIR = ROOT / "var" / "reports" / "rebuild"


@dataclass
class RebuildPackPaths:
    source_inventory_json: Path
    source_inventory_csv: Path
    probe_ledger: Path
    gap_report: Path
    skipped_sources: Path
    acquisition_plan: Path
    download_manifest: Path
    schema_observations: Path
    rights_register: Path
    rebuild_plan: Path
    pipeline_adjustments: Path
    ingestion_refactor: Path
    rebuild_delta: Path
    adapter_handoff: Path
    field_matrix: Path
    rejected_row_retention: Path
    crosswalk_candidates: Path
    community_fallback: Path
    osm_location_fills: Path
    overlap_report: Path
    agency_domain_census: Path
    lgu_search_ledger: Path
    region_search_ledger: Path
    unresolved: Path
    final_report: Path


def _skipped_rows(inventory: dict[str, Any]) -> list[dict[str, Any]]:
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    inventory_skips = [
        source
        for source in inventory.get("sources") or []
        if str(source.get("access_state") or "").upper()
        in {"SKIPPED", "ACCESS_BLOCKED", "FOI_REQUIRED", "MANUAL"}
    ]
    inventory_urls = {
        _source_url_key(str(url))
        for source in inventory_skips
        for url in (source.get("official_urls") or [])
        if url
    }
    for key, definition in sorted(SOURCES.items()):
        if _source_url_key(definition.access.source_url) in inventory_urls:
            # The inventory row is the canonical identity for this URL; keeping a
            # second catalog-key row would duplicate one source under two IDs.
            continue
        decision = skip_for_source(key)
        if decision is None:
            continue
        seen.add(key)
        rows.append(
            {
                "source_id": key,
                "source_key": key,
                "title": definition.dataset.name,
                "custodian": definition.agency.name,
                "url": definition.access.source_url,
                "access_state": "SKIPPED",
                "skip_reason": decision.reason,
                "skip_detail": decision.detail,
                "alternate_route": decision.alternate_route,
                "next_retry_at": decision.next_retry_at,
                "last_probe": None,
            }
        )
    for source in inventory.get("sources") or []:
        source_id = str(source.get("source_id") or "")
        access = str(source.get("access_state") or "").upper()
        if access not in {"SKIPPED", "ACCESS_BLOCKED", "FOI_REQUIRED", "MANUAL"}:
            continue
        if source_id in seen:
            continue
        decision = _candidate_skip_decision(source)
        rows.append(
            {
                "source_id": source_id,
                "source_key": source_id,
                "title": source.get("title"),
                "custodian": source.get("custodian"),
                "url": (source.get("official_urls") or [None])[0],
                "access_state": "SKIPPED",
                "skip_reason": decision.reason,
                "skip_detail": decision.detail,
                "alternate_route": decision.alternate_route,
                "next_retry_at": decision.next_retry_at,
                "last_probe": source.get("probe_date"),
            }
        )
        seen.add(source_id)
    return rows


def _candidate_skip_decision(source: dict[str, Any]) -> SkipDecision:
    access = str(source.get("access_state") or "").upper()
    raw_access = str(source.get("access_state_raw") or "").upper()
    probes = source.get("probes") or []
    statuses = [probe.get("http_status") for probe in probes]
    recorded_reason = str(source.get("skip_reason") or "").upper()
    if recorded_reason in SKIP_REASON_SET:
        return SkipDecision(
            reason=recorded_reason,
            detail=str(
                source.get("skip_detail")
                or (
                    f"Recorded access state {raw_access or access}; "
                    "no automatic public route verified."
                )
            ),
            alternate_route=source.get("alternate_route") or source.get("next_action"),
            next_retry_at=source.get("next_retry_at") or next_retry(),
        )
    if raw_access in {"FOI_REQUIRED", "FOI_ACCESS_CONFIRMED"}:
        return SkipDecision(
            reason="FOI_REQUIRED",
            detail="The public route requires an FOI request; no human step was submitted.",
            alternate_route=source.get("alternate_route") or source.get("next_action"),
            next_retry_at=source.get("next_retry_at") or next_retry(),
        )
    if access in {"FOI_REQUIRED", "FOI_ACCESS_CONFIRMED"}:
        return SkipDecision(
            reason="FOI_REQUIRED",
            detail="The public route requires an FOI request; no human step was submitted.",
            alternate_route=source.get("next_action"),
            next_retry_at=next_retry(),
        )
    if access == "MANUAL":
        return SkipDecision(
            reason="HUMAN_ACCESS_REQUIRED",
            detail="No automatic public acquisition route was verified.",
            alternate_route=source.get("next_action"),
            next_retry_at=next_retry(),
        )
    if 403 in statuses:
        return SkipDecision(
            reason="HTTP_403",
            detail="The probe returned HTTP 403; the access control was not bypassed.",
            alternate_route=source.get("next_action"),
            next_retry_at=next_retry(),
        )
    if 404 in statuses:
        return SkipDecision(
            reason="HTTP_404",
            detail="The probe returned HTTP 404.",
            alternate_route=source.get("next_action"),
            next_retry_at=next_retry(),
        )
    return SkipDecision(
        reason="NO_PUBLIC_RELEASE",
        detail="No automatic public release route was verified.",
        alternate_route=source.get("next_action"),
        next_retry_at=next_retry(),
    )


def _unresolved(skipped: list[dict[str, Any]]) -> str:
    lines = [
        "# Unresolved sources",
        "",
        "Skipped or unverified candidates. No manual approval queue exists; each row is",
        "retried automatically when a public route appears.",
        "",
        "| Source | Custodian | Reason | Route tried | Alternate route | Next retry |",
        "|---|---|---|---|---|---|",
    ]
    for row in skipped[:200]:
        lines.append(
            f"| `{row.get('source_id')}` | {row.get('custodian') or 'UNKNOWN'} | "
            f"`{row.get('skip_reason')}` | {row.get('url') or 'UNKNOWN'} | "
            f"{row.get('alternate_route') or 'NONE_VERIFIED'} | "
            f"{row.get('next_retry_at') or 'NOT_SCHEDULED'} |"
        )
    lines.extend(
        [
            "",
            f"Total rows: {len(skipped)}.",
            "",
            "The exact machine-readable rows are in `skipped-sources.jsonl`.",
            "",
        ]
    )
    return "\n".join(lines)


def _osm_fill_rows(session: Session, fill_path: Path | None) -> list[dict[str, Any]]:
    # The current fill table is the source of truth: it includes fills from
    # earlier runs that are still current. The latest run report is overlaid
    # to retain its more specific match evidence, but it must not hide earlier
    # fills from the deliverable.
    report_by_id: dict[str, dict[str, Any]] = {}
    if fill_path is not None and fill_path.exists():
        document = json.loads(fill_path.read_text(encoding="utf-8"))
        for item in document.get("fills") or []:
            facility_id = str(item.get("facility_id") or "")
            if facility_id:
                report_by_id[facility_id] = item
    rows = session.execute(
        select(Facility, FacilityLocation, SourceRecord, Release, Dataset)
        .join(FacilityLocation, FacilityLocation.facility_id == Facility.id)
        .outerjoin(SourceRecord, FacilityLocation.source_record_id == SourceRecord.id)
        .outerjoin(Release, SourceRecord.release_id == Release.id)
        .outerjoin(Dataset, Release.dataset_id == Dataset.id)
        .where(
            FacilityLocation.is_current.is_(True),
            FacilityLocation.method == "openstreetmap_match",
        )
        .order_by(Facility.display_name)
    ).all()
    output = []
    for facility, location, record, release, dataset in rows:
        item = {
            "facility_id": str(facility.id),
            "facility_slug": facility.slug,
            "facility_name": facility.display_name,
            "facility_type": facility.facility_type,
            "psgc_code": location.psgc_code,
            "address_text": location.address_text,
            "osm_id": record.source_record_key if record else None,
            "osm_name": (record.raw_payload or {}).get("name") if record else None,
            "osm_dataset": dataset.slug if dataset else None,
            "osm_snapshot": release.source_release_label if release else None,
            "match_method": location.method,
            "match_evidence": "openstreetmap_match",
            "precision": location.precision,
            "latitude": location.latitude,
            "longitude": location.longitude,
            "community_fallback": True,
            "attribution": dataset.attribution_text if dataset else None,
            "match_state": "applied",
        }
        detail = report_by_id.get(str(facility.id))
        if detail:
            for key in (
                "osm_id",
                "osm_name",
                "osm_dataset",
                "osm_snapshot",
                "match_evidence",
                "precision",
                "latitude",
                "longitude",
                "match_state",
            ):
                if detail.get(key) is not None:
                    item[key] = detail[key]
        output.append(item)
    return output


def _final_report(
    session: Session,
    baseline: dict[str, Any],
    current: dict[str, Any],
    community: list[dict[str, Any]],
    fills: list[dict[str, Any]],
    skipped: list[dict[str, Any]],
    payload: dict[str, Any],
    fill_document: dict[str, Any] | None = None,
    target: Path | None = None,
) -> str:
    (
        official,
        community_count,
        approved,
        approved_published,
        approved_missing,
        missing_with_agency_releases,
        statuses,
    ) = _final_approved_publication(session, community)
    inventory_sources, probed, inventory_skipped, inventory_reconciled = _final_inventory_stats(
        payload
    )

    (
        published_dataset_count,
        published_release_count,
        published_by_authority,
        pav_datasets,
        pav_releases,
        pav_no_license,
        pav_no_terms,
        approved_no_license_or_terms,
    ) = _final_published_counts(session)

    (
        run_rows,
        run_text,
        run_release_ids,
        run_published_release_ids,
        run_unpublished_release_ids,
        prior_published_release_ids,
        run_unpublished_keys,
    ) = _final_run_state(session, target)
    (
        retention_rows,
        retention_parsed,
        retention_staged,
        retention_rejected,
        retention_gaps,
        rejected_by_code,
        rejected_with_code,
        rejected_release_rows,
    ) = _final_retention_stats(session)

    no_open_categories, no_source_categories, category_table_rows = _final_category_stats(
        payload, inventory_sources
    )

    osm_type_counts, osm_region_counts, only_buckets = _final_osm_buckets(session, community)

    skip_text, skipped_by_id, human_sources, foi_sources, explicit_sources = _final_skip_stats(
        skipped
    )

    probe_text = _final_probe_text(payload, target)

    (
        stale_rows,
        stale_release_count,
        unknown_reference_end,
        unknown_published_at,
        stale_published_at,
    ) = _final_stale_stats(session)

    check_failures = _final_check_failures(session)

    run_skip_rows, run_skip_text, missing_baseline = _final_run_skip_stats(session, run_rows)

    (
        region_attempts,
        region_code_count,
        refactor_note,
        lgu_total,
        lgu_probed,
        lgu_no_domain,
        lgu_unverified,
    ) = _final_region_lgu_stats(target)

    no_location_rows = _final_no_location_rows(session)

    lines = [
        "# Final rebuild report",
        "",
        "## What changed",
        "",
        f"- Canonical facilities: {baseline.get('facilities', 'UNKNOWN')} → "
        f"{current.get('facilities', 'UNKNOWN')}.",
        f"- Public facilities: {baseline.get('public_facilities', 'UNKNOWN')} → "
        f"{current.get('public_facilities', 'UNKNOWN')}.",
        f"- Source records: {baseline.get('source_records', 'UNKNOWN')} → "
        f"{current.get('source_records', 'UNKNOWN')}.",
        f"- Official-linked facilities: {official}.",
        f"- OSM-only community facilities: {community_count}.",
        f"- OSM coordinate fills: {len(fills)}.",
        f"- Published releases: {published_release_count} across "
        f"{published_dataset_count} datasets "
        f"({published_by_authority or 'authority UNKNOWN'}).",
        "",
        "## Newly discovered and acquired",
        "",
        f"- Inventory sources: {len(inventory_sources)} "
        f"(from the register: {payload.get('counts', {}).get('from_register', 'UNKNOWN')}; "
        "from the candidate registry: "
        f"{payload.get('counts', {}).get('from_candidates', 'UNKNOWN')}).",
        f"- No new source identifier was invented in this pass; the {len(inventory_sources)}-"
        "source universe is the preserved inventory, re-probed in this pass. Every public "
        "artifact on an available route was re-acquired; unavailable routes are skipped with "
        "a recorded reason. `osm.sea-ports` is recorded as an alias of `osm.sea_ports`, and "
        "duplicate register entries are linked through `alias_source_ids`, not counted twice.",
        f"- Clean-run outcomes: {run_text or 'UNKNOWN'}.",
        "- `skipped_duplicate` means the identical raw artifact was already preserved by SHA-256; "
        "it is not a new release.",
        f"- The clean-run evidence references {len(run_release_ids)} release IDs: "
        f"{len(run_published_release_ids)} correspond to published releases; "
        f"{len(run_unpublished_release_ids)} "
        + ("has" if len(run_unpublished_release_ids) == 1 else "have")
        + " no persisted published release"
        + (
            " (" + ", ".join(f"`{key}`" for key in run_unpublished_keys) + ")"
            if run_unpublished_keys
            else ""
        )
        + f". {len(prior_published_release_ids)} earlier published releases are retained for "
        f"comparison, so the live total is {published_release_count} published releases across "
        f"{published_dataset_count} datasets.",
        "",
        "## OSM coordinate gap-fill",
        "",
    ]
    lines.extend(_final_osm_fill_lines(fill_document, fills, current, no_location_rows))
    lines.extend(
        _final_osm_only_lines(community_count, osm_type_counts, osm_region_counts, only_buckets)
    )
    approved_missing_text, missing_notes = _final_missing_notes(
        approved_missing, missing_with_agency_releases
    )
    lines.extend(
        [
            "",
            "## Verified acquisition",
            "",
            f"- Approved catalogue sources with at least one published release: "
            f"{len(approved_published)} of {len(approved)}. Not published: "
            f"{approved_missing_text}.",
            *missing_notes,
            f"- Release statuses: {statuses}.",
            f"- Inventory sources with a recorded probe date: {probed} of "
            f"{len(inventory_sources)}; inventory skips: {inventory_skipped}.",
            f"- Inventory rows whose recorded skip was superseded by a published release: "
            f"{len(inventory_reconciled)}"
            + (
                " ("
                + ", ".join(f"`{source.get('source_id')}`" for source in inventory_reconciled)
                + "). The original register state and skip reason are preserved in "
                "`register_*` fields; the exact acquired dataset and release labels are "
                "recorded on each row."
                if inventory_reconciled
                else "."
            ),
            f"- Province/HUC official-domain sweep: 115 targets (82 provinces, 33 highly "
            f"urbanised cities); {lgu_probed} verified official homepages probed, "
            f"{lgu_unverified} attempted but unreachable or unverified, {lgu_no_domain} with "
            "no official domain verified. Evidence: `lgu-domain-probes.json`, "
            "`lgu-search-ledger.csv`, `agency-domain-census.csv`.",
            f"- `publicly_available_verified`: {pav_releases} published releases across "
            f"{pav_datasets} datasets; {pav_no_license} of those datasets have no explicit "
            f"licence identifier and {pav_no_terms} have no recorded terms page.",
            "- Those releases were published with attribution and a takedown route; a missing "
            "licence or terms page was not treated as a prohibition.",
            f"- Separately, {approved_no_license_or_terms} published datasets use "
            "`approved_with_attribution` and record neither a licence nor a terms URL; their "
            "rights evidence is in `rights-register.csv`.",
            "",
            "Approved sources were re-downloaded from their original publisher through the",
            "normal unauthenticated route where that route was available. Raw releases are",
            "preserved by SHA-256; the download manifest records URL, final URL, status,",
            "content type, size and checksum. Sources that could not be acquired are not",
            "presented as covered; they appear in `unresolved.md`.",
            "",
        ]
    )

    lines.extend(_final_priority_skipped_lines(skipped_by_id))

    lines.extend(
        _final_skipped_lines(skipped, skip_text, human_sources, foi_sources, explicit_sources)
    )
    lines.extend(
        _final_stale_lines(
            stale_release_count,
            stale_rows,
            unknown_reference_end,
            unknown_published_at,
            stale_published_at,
            check_failures,
            missing_baseline,
        )
    )
    lines.extend(
        [
            "",
            f"- Probe outcomes across all targets: {probe_text or 'none recorded'}.",
            f"- Run-level skipped releases: {len(run_skip_rows)} ({run_skip_text or 'none'}).",
            "- Per-release skips are recorded in `rebuild-run.json`; source-level skips are "
            "in `skipped-sources.jsonl`. Neither is treated as a published release.",
            "",
        ]
    )
    lines.extend(
        _final_retention_lines(
            retention_rows,
            retention_parsed,
            retention_staged,
            retention_gaps,
            retention_rejected,
            rejected_with_code,
            rejected_by_code,
            rejected_release_rows,
        )
    )
    lines.extend(
        [
            "",
            "## Remaining gaps",
            "",
            f"- Categories with no OPEN inventory source: "
            f"{', '.join(f'`{category}`' for category in no_open_categories) or 'none'}.",
            f"- Taxonomy categories with no inventoried source: "
            f"{', '.join(f'`{category}`' for category in no_source_categories) or 'none'}.",
            f"- Region-level probes: {region_attempts} observations across {region_code_count} "
            f"of 18 regions. The LGU ledger has {lgu_total} rows; {lgu_probed} of the 115 "
            f"province/highly-urbanised-city targets have a verified official-domain homepage "
            f"probe, {lgu_unverified} were attempted but unreachable or not verified, and "
            f"{lgu_no_domain} have no official domain verified from the discovery leads. Every "
            "province/HUC therefore has a dated probe or a documented negative result; a "
            "homepage probe is not a facility-directory search.",
            "",
            "| Category | Sources | OPEN | SKIPPED |",
            "|---|---:|---:|---:|",
        ]
    )
    for category, total, open_count, skipped_count in category_table_rows:
        lines.append(f"| `{category}` | {total} | {open_count} | {skipped_count} |")
    lines.extend(
        [
            "",
            "Largest OSM-only facility-type/region buckets with no official facility of the "
            "same type/region:",
            "",
            "| Facility type | Region | OSM-only count |",
            "|---|---|---:|",
        ]
    )
    for (facility_type, region), count in only_buckets[:10]:
        region_label = "UNKNOWN" if region == "UNKNOWN" else (_region_name(region) or region)
        lines.append(f"| `{facility_type}` | {region_label} | {count} |")
    lines.extend(_final_refactor_lines(refactor_note))
    return "\n".join(lines)


def write_rebuild_pack(
    session: Session,
    payload: dict[str, Any],
    *,
    output_dir: str | Path | None = None,
    baseline_path: str | Path | None = None,
    region_ledger_path: str | Path | None = None,
    osm_fill_path: str | Path | None = None,
    probe_ledger_path: str | Path | None = None,
    lgu_probe_path: str | Path | None = None,
) -> RebuildPackPaths:
    target = Path(output_dir) if output_dir is not None else DEFAULT_OUTPUT_DIR
    target.mkdir(parents=True, exist_ok=True)
    # The pack scans the full national dataset. Parallel workers multiply the
    # memory used by the large community/schema aggregations, which can exhaust
    # a memory-constrained host; a single worker is fast enough with the narrow,
    # streamed queries and keeps generation reproducible.
    session.execute(text("SET max_parallel_workers_per_gather = 0"))
    attach_published_release_evidence(payload, session)
    enrich_source_inventory(payload)
    errors = validate_report_fields(payload)
    if errors:
        raise ValueError("Source inventory is missing data.md fields: " + "; ".join(errors[:20]))

    inventory_json, inventory_csv = write_source_inventory(
        payload,
        target / "source-inventory.json",
        target / "source-inventory.csv",
    )

    probe = target / "probe-ledger.jsonl"
    if probe_ledger_path is not None and Path(probe_ledger_path).exists():
        source_probe = Path(probe_ledger_path).resolve()
        if source_probe != probe.resolve():
            shutil.copyfile(source_probe, probe)
    elif not probe.exists():
        _write_jsonl(probe, build_probe_ledger(payload))

    region_ledger = load_region_searches(region_ledger_path)
    _write_text(target / "gap-report.md", build_gap_report(payload, region_ledger))
    _write_text(target / "acquisition-plan.md", build_acquisition_queue(payload))
    _write_text(target / "region-search-ledger.json", json.dumps(region_ledger, indent=2))

    skipped = _skipped_rows(payload)
    _write_jsonl(target / "skipped-sources.jsonl", skipped)
    _write_text(target / "unresolved.md", _unresolved(skipped))

    manifest = _release_manifest_rows(session, payload)
    _write_jsonl(target / "download-manifest.jsonl", manifest)

    schema = _schema_rows(session)
    _write_csv(
        target / "schema-observations.csv",
        schema,
        [
            "source_key",
            "dataset",
            "release_label",
            "release_date",
            "reference_period_start",
            "reference_period_end",
            "row_count_parsed",
            "original_fields",
            "observed_types",
            "null_tokens",
            "source_record_key",
            "unique_keys",
            "geographic_levels",
            "coordinate_methods",
            "facility_granularity",
            "sample_size",
            "notes",
        ],
    )

    rights = _rights_rows(session)
    _write_csv(
        target / "rights-register.csv",
        rights,
        [
            "source_key",
            "dataset",
            "agency",
            "publisher_domain",
            "release_count",
            "license_identifier",
            "terms_url",
            "rights_basis",
            "redistribution_status",
            "publication_status",
            "gate_status",
            "date_checked",
            "explicit_restriction",
            "personal_data_status",
            "personal_data_fields",
            "security_sensitive_fields",
            "attribution_text",
            "takedown_route",
            "automated_decision",
            "rule_identifier",
            "notes",
        ],
    )

    field_matrix = _field_rows(schema, payload)
    _write_csv(
        target / "field-matrix.csv",
        field_matrix,
        [
            "source_id",
            "source_key",
            "authority_tier",
            "reference_period",
            "field_name",
            "field_status",
            "notes",
        ],
    )

    crosswalk = _crosswalk_rows(schema, payload.get("sources") or [])
    _write_csv(
        target / "crosswalk-candidates.csv",
        crosswalk,
        ["source_key", "dataset", "key_name", "key_type", "observed_in", "stable", "notes"],
    )

    community = _community_rows(session)
    _write_csv(
        target / "community-fallback-register.csv",
        community,
        [
            "facility_id",
            "facility_slug",
            "name",
            "facility_type",
            "region",
            "region_code",
            "psgc_code",
            "osm_source",
            "osm_record_key",
            "osm_id",
            "osm_snapshot",
            "match_state",
            "attribution",
        ],
    )

    fill_target = Path(osm_fill_path) if osm_fill_path is not None else None
    fill_document = None
    if fill_target is not None and fill_target.exists():
        try:
            fill_document = json.loads(fill_target.read_text(encoding="utf-8"))
        except json.JSONDecodeError:
            fill_document = None
    fills = _osm_fill_rows(session, fill_target)
    _write_csv(
        target / "osm-location-fills.csv",
        fills,
        [
            "facility_id",
            "facility_slug",
            "facility_name",
            "facility_type",
            "psgc_code",
            "address_text",
            "osm_id",
            "osm_name",
            "osm_dataset",
            "osm_snapshot",
            "match_method",
            "match_evidence",
            "precision",
            "latitude",
            "longitude",
            "community_fallback",
            "attribution",
            "match_state",
        ],
    )

    overlap = _overlap_rows(session)
    _write_text(target / "overlap-and-unique-value.md", "\n".join(_overlap_report_lines(overlap)))

    lgu_probes = load_lgu_probes(lgu_probe_path)
    agencies = _agency_rows(session, lgu_probes, payload)
    _write_csv(
        target / "agency-domain-census.csv",
        agencies,
        [
            "agency",
            "agency_code",
            "agency_level",
            "region",
            "province",
            "city_municipality",
            "publisher_type",
            "official_domain",
            "datasets",
            "releases",
            "last_retrieved_at",
            "source_of_domain",
            "verified_at",
            "notes",
        ],
    )

    lgu_rows = _lgu_rows(session, lgu_probes)
    _write_csv(
        target / "lgu-search-ledger.csv",
        lgu_rows,
        [
            "lgu_psgc_code",
            "lgu_name",
            "region",
            "province",
            "official_domain",
            "probe_urls",
            "result",
            "facility_types_found",
            "facility_count",
            "last_verified",
            "notes",
        ],
    )

    baseline, current = _delta(session, Path(baseline_path) if baseline_path is not None else None)
    run_rows: list[dict[str, Any]] = []
    run_path = target / "rebuild-run.json"
    if run_path.exists():
        try:
            loaded_runs = json.loads(run_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            loaded_runs = []
        if isinstance(loaded_runs, list):
            run_rows = loaded_runs
    missing_baseline = _missing_baseline_sources(session, run_rows)
    stale_summary = _stale_release_summary(session)
    metrics = _delta_metrics(session, run_rows, target)
    metrics = _rebuild_inventory_metrics(metrics, field_matrix, schema, payload, skipped, target)
    _write_text(
        target / "rebuild-delta.md",
        _markdown_delta(
            baseline,
            current,
            metrics=metrics,
            missing_baseline=missing_baseline,
            stale=stale_summary,
        ),
    )
    _write_text(target / "pipeline-adjustments.md", _pipeline_adjustments(baseline, current))
    _write_text(target / "ingestion-refactor.md", _ingestion_refactor())
    _write_text(target / "adapter-handoff.md", _adapter_handoff(payload))
    _write_text(target / "rebuild-plan.md", _rebuild_plan())
    _write_csv(
        target / "rejected-row-retention.csv",
        _rejected_row_retention(session),
        [
            "dataset_slug",
            "release_label",
            "parsed_rows",
            "staged_records",
            "rejected_records",
            "valid_records",
            "rejected_by_code",
        ],
    )
    _write_text(
        target / "final-report.md",
        _final_report(
            session,
            baseline,
            current,
            community,
            fills,
            skipped,
            payload,
            fill_document,
            target=target,
        ),
    )

    return RebuildPackPaths(
        source_inventory_json=inventory_json,
        source_inventory_csv=inventory_csv,
        probe_ledger=probe,
        gap_report=target / "gap-report.md",
        skipped_sources=target / "skipped-sources.jsonl",
        acquisition_plan=target / "acquisition-plan.md",
        download_manifest=target / "download-manifest.jsonl",
        schema_observations=target / "schema-observations.csv",
        rights_register=target / "rights-register.csv",
        rebuild_plan=target / "rebuild-plan.md",
        pipeline_adjustments=target / "pipeline-adjustments.md",
        ingestion_refactor=target / "ingestion-refactor.md",
        rebuild_delta=target / "rebuild-delta.md",
        adapter_handoff=target / "adapter-handoff.md",
        field_matrix=target / "field-matrix.csv",
        rejected_row_retention=target / "rejected-row-retention.csv",
        crosswalk_candidates=target / "crosswalk-candidates.csv",
        community_fallback=target / "community-fallback-register.csv",
        osm_location_fills=target / "osm-location-fills.csv",
        overlap_report=target / "overlap-and-unique-value.md",
        agency_domain_census=target / "agency-domain-census.csv",
        lgu_search_ledger=target / "lgu-search-ledger.csv",
        region_search_ledger=target / "region-search-ledger.json",
        unresolved=target / "unresolved.md",
        final_report=target / "final-report.md",
    )
