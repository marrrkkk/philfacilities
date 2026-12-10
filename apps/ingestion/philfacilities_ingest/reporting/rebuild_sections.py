"""Prose builders for the final rebuild report.

Extracted from ``rebuild_final``: the narrative builders
(``_pipeline_adjustments``, ``_ingestion_refactor``, ``_adapter_handoff``,
``_rebuild_plan``), the ``_final_*_lines`` section builders,
``_overlap_report_lines`` and ``_rebuild_inventory_metrics``, plus the
skipped/OSM row builders (``_skipped_rows``, ``_candidate_skip_decision``,
``_unresolved``, ``_osm_fill_rows``).
``rebuild_final`` re-exports every name here so existing imports from that
module keep working unchanged.
"""

from __future__ import annotations

import json
from collections import Counter
from pathlib import Path
from typing import Any

from philfacilities_core.db.models import (
    Dataset,
    Facility,
    FacilityLocation,
    Release,
    SourceRecord,
)
from sqlalchemy import select
from sqlalchemy.orm import Session

from philfacilities_ingest.domain.skip_reasons import (
    SKIP_REASON_SET,
    SkipDecision,
    next_retry,
    skip_for_source,
)
from philfacilities_ingest.reporting.rebuild_delta import ROOT
from philfacilities_ingest.reporting.rebuild_rows import _region_name
from philfacilities_ingest.reporting.reporting import source_url_key as _source_url_key
from philfacilities_ingest.sources.catalog import SOURCES


def _pipeline_adjustments(baseline: dict[str, Any], current: dict[str, Any]) -> str:
    b = baseline
    c = current

    def measure(source: dict[str, Any], key: str) -> Any:
        return source.get(key, "UNKNOWN")

    coord_b = measure(b, "locations_with_coordinates")
    coord_c = measure(c, "locations_with_coordinates")
    address_b = measure(b, "locations_address_only")
    address_c = measure(c, "locations_address_only")

    return f"""# Pipeline adjustments

This rebuild changed eight pipeline concerns. Each change is deterministic, tested,
and keeps the integrity guardrails in `data.md` section 9.2.

## 1. Machine-readable skip states replace blocked/manual queues

- Source: DOH NHFR, DepEd Machine-Ready Files, PSA PSGC, TESDA TVI.
- Stage: `source_runner.run_source`, `sources/catalog._group_for`, `skip_reasons.py`.
- Before: sources could carry `ACCESS_BLOCKED` or a human-review state; groups were
  `approved`/`manual`/`blocked`.
- After: groups are `approved` and `skipped`. A skipped source returns `status=skipped`
  with `skip_reason`, `skip_detail`, `alternate_route` and `next_retry_at`.
- Tests: `apps/ingestion/tests/test_skip_reasons.py`.
- Rollback: remove the skip branch in `source_runner.run_source` and restore the old
  group mapping; raw releases and register evidence are untouched.

## 2. Address-only and PSGC-only locations are retained

- Source: facility rows with a postal address or PSGC code but no point.
- Stage: `pipeline/canonical.py`, `pipeline/stats.py`.
- Before: a row without coordinates produced no current `FacilityLocation`.
- After: the row is stored with null geometry/coordinates; coordinates are never
  invented, and an address-only claim cannot displace a coordinate-bearing location.
- Measured before: {baseline.get("locations_address_only", "UNKNOWN")} address-only rows.
- Measured after: {current.get("locations_address_only", "UNKNOWN")} address-only rows.
- Tests: `tests/test_data_quality.py`, plus the canonical-location assertions in the
  integration suite.
- Rollback: restore the coordinate-only guard in `canonical.py`.

## 3. Deterministic OSM coordinate gap-fill

- Source: approved OSM/HOT/Geofabrik community layers.
- Stage: `location_fill.py`, CLI `fill-locations-from-osm`.
- Rule: exact normalized name + same city/municipality + unique candidate; accept only
  a point inside the Philippine plausibility box. Output is
  `precision=map_geocoded`, `method=openstreetmap_match`,
  `review_status=community_fallback`, with OSM id/snapshot and ODbL attribution.
- Never overwrites an official point; ambiguous candidates remain unmapped.
- Tests: `apps/ingestion/tests/test_location_fill.py`.
- Rollback: remove the command call; no official data is changed by the fill.

## 4. Fresh probe and rebuild report commands

- Stage: `probe.py`, CLI `probe-sources`, `rebuild_reports.py`,
  CLI `rebuild-report`.
- The probe command makes one unauthenticated GET per URL, records transport errors
  and WAF challenges, and writes both a text ledger compatible with
  `source_inventory.parse_probes` and `probe-ledger.jsonl`.
- The report command writes every file in `data.md` section 11.1 from the inventory,
  the database, the retained raw payloads and the OSM fill report.
- Tests: `apps/ingestion/tests/test_probe.py`, `apps/ingestion/tests/test_source_report.py`.

## 5. Per-item skip isolation for multi-file catalogues

- Source: PhilHealth provider-category catalogue (one PDF per category).
- Stage: `sources/connectors/philhealth.py`, `source_runner.run_source`,
  `sources/connectors/base.SkippedRelease`.
- Before: the first unreachable PDF raised out of `discover()` and aborted the
  remaining catalogue entries; later categories disappeared from the run without
  a per-item record.
- After: a failed PDF yields a `SkippedRelease` with the controlled `skip_reason`,
  detail, alternate route and retry date; the runner records it as `skipped` and
  continues with the remaining PDFs.
- Measured on 17 Nov 2026: `MCP_073126.pdf` returned HTTP 404 while the other
  catalogue entries remained independently acquirable.
- Tests: `apps/ingestion/tests/test_philhealth_connector.py`.
- Rollback: remove the `SkippedRelease` branch in `source_runner.run_source` and
  restore the single `raise` in `PhilHealthConnector.discover`.

## 6. Custom-fetcher releases record their declared source URL

- Source: 33 datasets acquired through custom fetchers (LGU directories, CHED
  HEIDA, DTI Negosyo, PAGASA, NBI, SSS, LRTA, MRT-3, National Museum, PhilHealth
  offices and EBEIS regional result sets).
- Stage: `sources/catalog.py`, `sources/connectors/ebeis.py`,
  `sources/connectors/single_file.py`, `rebuild_reports._release_manifest_rows`.
- Before: `_single(..., fetcher=...)` left `url=None`, so
  `AcquiredRelease.source_url` was empty. The affected dataset rows and 35
  release rows had no URL, and `download-manifest.jsonl` recorded
  `NOT_RECORDED` for source URL, final URL and HTTP status.
- After: every custom-fetcher connector carries the source definition's declared
  URL, EBEIS carries the public masterlist URL, and the 33 affected dataset rows
  were backfilled from those same declarations. The manifest now records the
  URL and uses the dated probe ledger for final URL and HTTP status when a
  separate source check is absent. A final audit added dated HEAD checks for the
  80 published datasets that had no `source_checks` row, so every manifest row
  records `url_evidence` and `url_checked_at`; no HTTP status was inferred.
- Tests: `test_single_file_connectors_record_the_declared_source_url` and the
  EBEIS connector test.
- Rollback: remove the added `url=` arguments and the manifest probe fallback;
  no raw artifact or facility record changes.

## 7. Published-release evidence supersedes stale inventory skips

- Source: inventory candidates whose register or candidate row still said
  UNVERIFIED, `NO_PUBLIC_RELEASE` or HTTP 403 after a later public acquisition
  (for example CHED HEIDA, DSWD CRCF, PPA ports, PhilHealth offices, 19 EBEIS
  regional result sets and the single-LGU directories).
- Stage: `source_report.attach_published_release_evidence`,
  `source_report.enrich_source_inventory`,
  `rebuild_reports.write_rebuild_pack`.
- Before: the pack printed `access_state=SKIPPED` and
  `publication_state=internal_only` for sources with published releases, so the
  inventory contradicted the final report and the download manifest.
- After: an exact source-URL match attaches the published dataset slugs, release
  labels, retrieval time and rights state. The row becomes OPEN/PUBLISHED, while
  the original register access, publication and skip decision remain in
  `register_*` fields. Host-only matches and alternate URLs that another
  candidate claims as its primary URL are not promoted.
- Measured on 17 Nov 2026: 11 inventory rows reconciled; `skipped-sources.jsonl`
  and the crosswalk no longer claim those sources have no acquired release.
- Tests:
  `test_published_release_evidence_supersedes_stale_register_skip` and
  `test_release_evidence_matches_primary_and_unique_alternate_urls` in
  `apps/ingestion/tests/test_source_report.py`.
- Rollback: remove the attach call; release rows and raw artifacts are unchanged.

## 8. Every parsed row is retained with its validation status

- Source: OSM education, OSM health, OSM PBF, CHED HEIDA and OSM airports releases
  containing repeated source keys or validator-rejected rows.
- Stage: `pipeline/staging.py` (`_staged_record_keys`,
  `_reconcile_source_record_keys`, `stage_source_records`) and
  `pipeline/runner.py` run statistics.
- Before: `source.records` is unique on `(release_id, source_record_key)`, and
  repeated business keys were skipped. Across the five releases, 930 parsed rows
  had no staged record (OSM education 817, OSM health 108, CHED 5). The staged
  row also copied the parser's default status instead of the validator's
  `rejected_row_references`, so the 40 rejected rows that were staged were
  stored as `valid`.
- After: repeated business keys receive deterministic distinct staging keys,
  repeated row references are retained by position, and rejected rows are
  stamped `validation_status='rejected'` with their linked quality issues.
  `ingestion_runs.stats.rejected_rows_by_code` records the per-code breakdown.
- Measured after reprocessing the preserved artifacts on 17 Nov 2026: 447,823
  parsed rows and 447,823 staged source records (0 staging gaps); 970 rejected
  rows retained (`duplicate_osm_id` 925, `missing_facility_name` 30,
  `coordinate_outside_philippines_bbox` 10, `duplicate_institution_key` 5).
- Tests: `test_validation_failure_skips_canonical_apply`,
  `test_duplicate_business_key_rows_are_retained_and_rejected` and
  `test_reprocess_retains_rows_from_an_older_key_scheme`.
- Rollback: restore the duplicate-key skip and the status copy in
  `stage_source_records`; canonical facilities are unchanged, and the five
  releases can be reprocessed again from their preserved artifacts.

## Retention measurement

| Measure | Pre-rebuild | Post-rebuild |
|---|---:|---:|
| Facilities | {measure(b, "facilities")} | {measure(c, "facilities")} |
| Public facilities | {measure(b, "public_facilities")} | {measure(c, "public_facilities")} |
| Current locations | {measure(b, "current_locations")} | {measure(c, "current_locations")} |
| With coordinates | {coord_b} | {coord_c} |
| Address-only | {address_b} | {address_c} |
| Source records | {measure(b, "source_records")} | {measure(c, "source_records")} |

Validation commands and results are recorded in `validation.txt`; the complete test
suite is run with `uv run pytest`.
"""


def _ingestion_refactor() -> str:
    package = ROOT / "apps" / "ingest" / "philfacilities_ingest"
    rows: list[tuple[str, int]] = []
    for path in sorted(package.rglob("*.py")):
        if "__pycache__" in path.parts:
            continue
        rows.append(
            (
                str(path.relative_to(package)),
                len(path.read_text(encoding="utf-8").splitlines()),
            )
        )
    rows.sort(key=lambda item: item[1], reverse=True)
    large = [f"`{name}` ({lines} lines)" for name, lines in rows if lines > 800]
    tree = "\n".join(f"- `{name}`: {lines}" for name, lines in rows[:40])
    return f"""# Ingestion refactor

## Before and after

The pre-rebuild tree had one `pipeline.py` module that mixed release lifecycle,
validation, canonical writes and reporting. The working tree replaces it with a
`pipeline/` package: `runner.py` (lifecycle and stage orchestration),
`release.py` (release and duplicate handling), `staging.py`, `canonical.py`
(identity, locations, assertions and profiles), `geography.py`, `stats.py`,
`common.py` and `locking.py`. Matching and fusion remain separate top-level
modules, one adapter per source lives under `sources/`, and no forwarding module
or parallel pipeline path was left behind.

## Current module sizes

{tree}

Modules above roughly 800 lines: {", ".join(large) if large else "none"}.

## Behaviour-preservation evidence

- `uv run pytest` is the gate; the full suite passed after the move and after the
  rebuild changes. See `validation.txt` for the captured command output.
- Parser and adapter tests run against the same fixtures
  (`apps/ingestion/tests/test_parsers.py`, `test_adapter_contract.py`).
- The CLI keeps its public commands; the new commands (`probe-sources`,
  `fill-locations-from-osm`, `rebuild-report`) are additive.
- Raw releases are content-addressed by SHA-256, so a move cannot rewrite evidence.

## Remaining review items

- `sources/registry.py` remains large because it is the single source catalogue;
  it is declarative and is not a second pipeline implementation.
- `cli.py` remains the command surface; business logic lives in the service modules.
"""


def _adapter_handoff(inventory: dict[str, Any]) -> str:
    lines = [
        "# Adapter handoff",
        "",
        "Every registered source with its acquisition shape and validation contract. "
        "The connector owns acquisition; the adapter owns parsing and normalization.",
        "",
        "| Source key | Dataset | Connector | Access | URL | Rights | Publication |",
        "|---|---|---|---|---|---|---|",
    ]
    for key, definition in sorted(SOURCES.items()):
        lines.append(
            f"| `{key}` | `{definition.dataset.slug}` | `{definition.connector}` | "
            f"`{definition.access.method}` | {definition.access.source_url} | "
            f"`{definition.rights.status}` | `{definition.rights.requested_publication_status}` |"
        )
    lines.extend(
        [
            "",
            "## Per-source parser requirements",
            "",
            "The adapter contract is documented in `docs/adding-a-source.md`. For each",
            "source the required invariants are: stable source-record key, original field",
            "names in `raw_payload`, PSGC leading zeros preserved, missing kept distinct",
            "from zero/false, coordinate method and precision recorded, and a validation",
            "floor that fails closed on a schema change.",
            "",
            "## Open questions",
            "",
            "- Sources with `UNKNOWN` update cadence need a publisher refresh statement.",
            "- Candidate sources that are still human-only or `FOI_REQUIRED` are listed in",
            "  `unresolved.md`; they are not adapter gaps.",
            "",
        ]
    )
    return "\n".join(lines)


def _rebuild_plan() -> str:
    return """# Rebuild plan

## Pre-flight evidence

- Database dump: `var/backups/rebuild-20261117/philfacilities-preflight-20261117.dump`
  (SHA-256 recorded in the preflight session; 1.6 GB).
- Table exports: `var/backups/rebuild-20261117/*.csv`.
- Raw store manifest: `var/backups/rebuild-20261117/raw-store-sha256.txt`
  (120 objects, 246 MB, SHA-256 per object).
- Source inventory/status/monitoring/release manifest: `var/reports/rebuild/preflight-*`.
- Baseline counts: `var/reports/rebuild/rebuild-baseline.json`.

## Dependency order

1. PSA/BetterGov PSGC geography and administrative units.
2. Population/geographic enrichment.
3. National facility registries.
4. Regional/field-office releases.
5. LGU and barangay releases.
6. Regulated private-provider and public-access-venue registries.
7. Approved OSM/HOT community layers.
8. Attribute fusion, matching and quality reports.
9. API, web and exports; final reconciliation.

## Acquisition order and commands

```bash
uv run philfacilities-ingest probe-sources
uv run philfacilities-ingest source-inventory \\
  --json-output var/reports/rebuild/source-inventory.json \\
  --csv-output var/reports/rebuild/source-inventory.csv
uv run philfacilities-ingest source-report --output-dir var/reports/rebuild
uv run philfacilities-ingest source run --group approved
uv run philfacilities-ingest fuse-attributes --apply
uv run philfacilities-ingest match-candidates-generate
uv run philfacilities-ingest fill-locations-from-osm --apply \\
  --report var/reports/rebuild/osm-location-fills.json
uv run python scripts/verify_release_urls.py
uv run philfacilities-ingest rebuild-report
```

`rebuild-report` re-reads the register and candidate index after acquisition,
overlays exact published-release evidence on each matching inventory row, and
rewrites the inventory, gap report, skip list and crosswalk. A register row that
recorded a skip but later acquired a release is written as OPEN/PUBLISHED with
the original decision preserved in `register_*` fields; the command does not
change any release or facility record.

## Rollback

- The database is disposable; the preflight dump is the restore point.
- Raw objects are never deleted by a rebuild. A failed release leaves the previous
  verified artifact in the raw store and the source is recorded as skipped.
- Pipeline changes are code-only and reversible by revert; no raw release is rewritten.
"""


def _final_osm_fill_lines(
    fill_document: dict[str, Any] | None,
    fills: list[dict[str, Any]],
    current: dict[str, Any],
    no_location_rows: list[Any],
) -> list[str]:
    lines: list[str] = []
    if fill_document:
        unlocated = int(fill_document.get("unlocated") or 0)
        matched = int(fill_document.get("matched") or len(fills))
        lines.extend(
            [
                f"- Gap-fill target set (no current point, with PSGC/address evidence): "
                f"{unlocated}.",
                f"- OSM candidates considered: {fill_document.get('candidates', 'UNKNOWN')}.",
                f"- Matched and applied: {matched}.",
                f"- Total current OSM fills (including earlier runs): {len(fills)}.",
                f"- Ambiguous (left unmapped): {fill_document.get('ambiguous', 'UNKNOWN')}.",
                f"- No deterministic candidate: {fill_document.get('unmatched', 'UNKNOWN')}.",
                f"- Already had an OSM fill: {fill_document.get('already_filled', 'UNKNOWN')}.",
                f"- Remaining target rows after this fill: {unlocated - matched}.",
                f"- Facilities still without a current coordinate (live): "
                f"{current.get('facilities_without_current_coordinates', 'UNKNOWN')} "
                f"({current.get('locations_address_only', 'UNKNOWN')} address-only plus "
                f"{current.get('facilities_without_any_current_location', 'UNKNOWN')} with no "
                "current location row).",
            ]
        )
        unresolved = fill_document.get("unresolved_by_category_region") or {}
        if unresolved:
            lines.extend(
                [
                    "",
                    "Remaining address-only by category/region (top 20; facilities with no "
                    "current location row cannot be assigned a region):",
                    "",
                    "| Category \\| region | Count |",
                    "|---|---:|",
                ]
            )
            for bucket, count in sorted(
                unresolved.items(), key=lambda item: (-int(item[1]), item[0])
            )[:20]:
                lines.append(f"| `{bucket}` | {count} |")
        if no_location_rows:
            lines.extend(
                [
                    "",
                    "Facilities with no current location row, by category "
                    f"({sum(count for _, count in no_location_rows)}); region is `UNKNOWN` "
                    "because no current location row records a PSGC:",
                    "",
                    "| Category | Region | Count |",
                    "|---|---|---:|",
                ]
            )
            for facility_type, count in no_location_rows:
                lines.append(f"| `{facility_type}` | UNKNOWN | {count} |")
    else:
        lines.append(
            "No OSM fill report was available; the fill counts are UNKNOWN and no "
            "coordinate was inferred."
        )
    return lines


def _final_osm_only_lines(
    community_count: int,
    osm_type_counts: Counter[str],
    osm_region_counts: Counter[str],
    only_buckets: list[Any],
) -> list[str]:
    lines: list[str] = []
    lines.extend(
        [
            "",
            "## OSM-only coverage",
            "",
            f"- OSM-only community facilities: {community_count}.",
            "- Top facility types: "
            + ", ".join(f"{name}={count}" for name, count in osm_type_counts.most_common(10))
            + ".",
            f"- Facilities with no PSGC region: {osm_region_counts.get('UNKNOWN', 0)} of "
            f"{community_count}; the region is not guessed.",
            f"- Facility-type/region buckets where no official facility of the same type and "
            f"region exists: {len(only_buckets)}. Top 10:",
            "",
            "| Facility type | Region | OSM-only count |",
            "|---|---|---:|",
        ]
    )
    for (facility_type, region), count in only_buckets[:10]:
        region_label = "UNKNOWN" if region == "UNKNOWN" else (_region_name(region) or region)
        lines.append(f"| `{facility_type}` | {region_label} | {count} |")
    return lines


def _final_missing_notes(
    approved_missing: list[str], missing_with_agency_releases: dict[str, list[str]]
) -> tuple[str, list[str]]:
    approved_missing_text = (
        ", ".join(f"`{key}` (`{SOURCES[key].dataset.slug}`)" for key in approved_missing) or "none"
    )
    missing_notes = [
        f"- `{key}` is not counted as published, but the same agency has "
        f"{len(slugs)} published dataset(s) acquired separately "
        f"({', '.join(f'`{slug}`' for slug in slugs[:3])}"
        f"{'…' if len(slugs) > 3 else ''}); those releases are not coverage of "
        f"`{SOURCES[key].dataset.slug}`."
        for key, slugs in missing_with_agency_releases.items()
    ]
    return (
        approved_missing_text,
        missing_notes,
    )


def _final_priority_skipped_lines(skipped_by_id: dict[str, dict[str, Any]]) -> list[str]:
    lines: list[str] = []
    priority_skipped_ids = [
        "doh.nhfr",
        "deped.school_masterlist",
        "tesda.providers",
        "doh.licensed_facilities",
        "bfp.fire_stations",
        "pnp.police_stations",
        "ocd.evacuation_centres",
        "caap.airports",
        "marina.ports",
        "bfar.fisheries_facilities",
        "nfa.grain_facilities",
        "psa.psgc",
    ]
    lines.extend(
        [
            "## Highest-value skipped sources",
            "",
            "Selected P0/P1 sources that would add national or regional coverage. The full "
            "list and every alternate route are in `skipped-sources.jsonl` and `unresolved.md`.",
            "",
            "| Source | Reason | Official alternate route |",
            "|---|---|---|",
        ]
    )
    for source_id in priority_skipped_ids:
        row = skipped_by_id.get(source_id)
        if row is None:
            continue
        route = str(row.get("alternate_route") or "NONE_VERIFIED").replace("|", "\\|")
        if len(route) > 240:
            route = route[:237] + "..."
        title = str(row.get("title") or source_id)
        lines.append(f"| `{source_id}` — {title} | `{row.get('skip_reason')}` | {route} |")
    return lines


def _final_skipped_lines(
    skipped: list[dict[str, Any]],
    skip_text: str,
    human_sources: list[dict[str, Any]],
    foi_sources: list[dict[str, Any]],
    explicit_sources: list[dict[str, Any]],
) -> list[str]:
    lines: list[str] = []
    lines.extend(
        [
            "",
            "## Skipped and unresolved",
            "",
            f"{len(skipped)} source rows are skipped or unresolved. Controlled reasons: "
            f"{skip_text}.",
            f"- HUMAN_ACCESS_REQUIRED: {len(human_sources)} — "
            + (", ".join(f"`{row.get('source_id')}`" for row in human_sources) or "none")
            + ".",
            f"- FOI_REQUIRED: {len(foi_sources)} — "
            + (", ".join(f"`{row.get('source_id')}`" for row in foi_sources) or "none")
            + ".",
            f"- EXPLICIT_RESTRICTION or PRIVACY_RESTRICTION: {len(explicit_sources)} — "
            + (", ".join(f"`{row.get('source_id')}`" for row in explicit_sources) or "none")
            + ".",
            "The exact machine-readable rows are in `skipped-sources.jsonl`.",
            "",
        ]
    )
    return lines


def _final_stale_lines(
    stale_release_count: int,
    stale_rows: list[Any],
    unknown_reference_end: int,
    unknown_published_at: int,
    stale_published_at: int,
    check_failures: list[tuple[str, str, int | None]],
    missing_baseline: list[Any],
) -> list[str]:
    lines: list[str] = []
    lines.extend(
        [
            "## Stale, lost and technically failing sources",
            "",
            f"- Published releases with a reference period older than 24 months: "
            f"{stale_release_count} across {len(stale_rows)} datasets "
            f"({', '.join(f'`{slug}`={count}' for slug, count in stale_rows) or 'none'}). "
            "A fixed reference period is not by itself a missed update; the 2024 Census "
            "release remains the latest official census.",
            f"- Published releases with no reference-period end: {unknown_reference_end}; "
            f"no source publication date: {unknown_published_at}. Freshness is unknown for "
            "these rows and is not inferred.",
            f"- Published releases with a source publication date older than 24 months: "
            f"{stale_published_at}.",
            f"- Current artifact-URL checks with an HTTP failure: {len(check_failures)} "
            + (
                "("
                + ", ".join(
                    f"`{slug}`={status} {http if http is not None else 'no status'}"
                    for slug, status, http in check_failures
                )
                + "). "
                if check_failures
                else "(none). "
            )
            + "A failing current URL does not erase the preserved release; it flags the "
            "publisher's changed route for re-discovery.",
            f"- Baseline datasets absent from the fresh database: {len(missing_baseline)}.",
        ]
    )
    if missing_baseline:
        lines.extend(["", "| Baseline dataset | Recorded reason |", "|---|---|"])
        for slug, reason in missing_baseline:
            lines.append(f"| `{slug}` | `{reason}` |")
    return lines


def _final_retention_lines(
    retention_rows: list[dict[str, Any]],
    retention_parsed: int,
    retention_staged: int,
    retention_gaps: list[dict[str, Any]],
    retention_rejected: int,
    rejected_with_code: int,
    rejected_by_code: Counter[str],
    rejected_release_rows: list[dict[str, Any]],
) -> list[str]:
    lines: list[str] = []
    lines.extend(
        [
            "## Rejected-row retention",
            "",
            f"- Published releases: {len(retention_rows)}.",
            f"- Parsed rows: {retention_parsed}; staged source records: {retention_staged}; "
            f"releases where staged rows differ from parsed rows: {len(retention_gaps)}.",
            f"- Rejected rows retained with `validation_status='rejected'`: "
            f"{retention_rejected}; rejected rows without a recorded rejection code: "
            f"{max(retention_rejected - rejected_with_code, 0)}.",
            "- Rejected rows are never applied to canonical facilities. They remain in "
            "`source.records` with their linked quality issues; the per-release evidence is "
            "in `rejected-row-retention.csv`.",
            "",
            "| Rejection code | Retained rows |",
            "|---|---:|",
        ]
    )
    for code, count in sorted(rejected_by_code.items()):
        lines.append(f"| `{code}` | {count} |")
    if rejected_release_rows:
        lines.extend(
            [
                "",
                "| Dataset | Release | Parsed | Staged | Rejected | Codes |",
                "|---|---|---:|---:|---:|---|",
            ]
        )
        for row in rejected_release_rows:
            lines.append(
                f"| `{row['dataset_slug']}` | `{row['release_label']}` | "
                f"{row['parsed_rows']} | {row['staged_records']} | "
                f"{row['rejected_records']} | {row['rejected_by_code'] or 'UNKNOWN'} |"
            )
    return lines


def _final_refactor_lines(refactor_note: str) -> list[str]:
    lines: list[str] = []
    lines.extend(
        [
            "",
            "The full gap matrix is `gap-report.md`. Categories and regions with no verified "
            "official release remain gaps; OSM coverage is never counted as official coverage.",
            "",
            "## Refactor",
            "",
            "- `pipeline.py` was replaced by the `pipeline/` package: `runner.py`, `release.py`, "
            "`staging.py`, `canonical.py`, `geography.py`, `stats.py`, `common.py` and "
            "`locking.py`. Matching and fusion remain single top-level modules; no forwarding "
            "module or parallel pipeline path remains.",
            f"- {refactor_note}",
            "- OSM adapters now reject punctuation-only names; 3 legacy community-only "
            "facilities were retired with evidence in `osm-invalid-name-purge.json`.",
            "- See `ingestion-refactor.md` and `pipeline-adjustments.md` for the before/after "
            "tree, removed duplication and rollback paths.",
            "",
            "## Next 10 actions",
            "",
            "1. Recover DOH NHFR/HFSRB through a public route; use the NHA DOH HF layer as a "
            "partial alternate.",
            "2. Acquire the DepEd Machine-Ready Files; 19 EBEIS regional result sets are "
            "already published, but the machine-ready school masterlist remains HTTP 403.",
            "3. Acquire TESDA TVI/assessment-centre directories; CHED HEIDA is published.",
            "4. Recover the missing PhilHealth accredited-providers index PDF "
            "(`MCP_073126.pdf` returns HTTP 404); 27 category datasets are published.",
            "5. Acquire DSWD Standards Bureau directories; the DSWD CRCF directory is published.",
            "6. Add BFP, PNP, OCD/NDRRMC, BJMP, BuCor and DILG evacuation-centre sources.",
            "7. Add CAAP airport directories, MARINA ports, DOTr, PNR, LRTA, MRT-3 and LTFRB "
            "transport facilities; the PPA port list is published.",
            "8. Add LWUA, MWSS, NWRB, DOE and NEA utility facilities.",
            "9. Add DA, BFAR, NFA, PCA, NIA, BAI and PFDA agriculture/fisheries facilities, "
            "plus DENR/EMB/BMB/MGB/NAMRIA environment layers; NMIS NARIS remains blocked by "
            "a TLS failure.",
            "10. Extend the province/HUC official-domain sweep to every municipality and "
            "barangay, and probe facility directories on the 55 verified LGU domains.",
            "",
            "Do not read this report as a claim of complete Philippine facility coverage. It "
            "records what was verified, acquired, skipped and left unknown.",
            "",
        ]
    )
    return lines


def _overlap_report_lines(overlap: list[dict[str, Any]]) -> list[str]:
    lines = [
        "# Overlap and unique value",
        "",
        "A source is retained when it adds fields, identifiers, coverage or corroboration.",
        "The table below measures linked facilities, not identity. A high overlap is not a",
        "reason to discard a source.",
        "",
        "| Source | Authority | Coverage | Facilities linked | Conflict fusions |",
        "|---|---|---|---:|---:|",
    ]
    for row in overlap:
        lines.append(
            f"| `{row['source_key']}` | {row['authority_level']} | "
            f"{row['coverage_scope']} | {row['facilities_linked']} | "
            f"{row['conflict_fusions']} |"
        )
    lines.extend(
        [
            "",
            "## Unique field evidence",
            "",
            "Field-level observations are in `field-matrix.csv`. A field sampled from only one",
            "source is a candidate unique field, not a claim of exclusive value.",
            "",
        ]
    )
    return lines


def _rebuild_inventory_metrics(
    metrics: dict[str, Any],
    field_matrix: list[dict[str, Any]],
    schema: list[dict[str, Any]],
    payload: dict[str, Any],
    skipped: list[dict[str, Any]],
    target: Path,
) -> dict[str, Any]:
    metrics["field_matrix_rows"] = len(field_matrix)
    metrics["field_matrix_sources"] = len(
        {str(row.get("source_id")) for row in field_matrix if row.get("source_id")}
    )
    metrics["schema_rows"] = len(schema)
    inventory_rows = payload.get("sources") or []
    inventory_access = Counter(str(row.get("access_state") or "UNKNOWN") for row in inventory_rows)
    inventory_current = {
        "total": len(inventory_rows),
        "OPEN": inventory_access.get("OPEN", 0),
        "SKIPPED": inventory_access.get("SKIPPED", 0),
        "published": sum(
            1
            for row in inventory_rows
            if str(row.get("publication_state") or "").lower() == "published"
        ),
        "reconciled": sum(1 for row in inventory_rows if row.get("register_skip_reason")),
    }
    inventory_baseline: dict[str, int] = {}
    preflight_inventory = target / "preflight-source-inventory.json"
    if preflight_inventory.exists():
        try:
            preflight_payload = json.loads(preflight_inventory.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            preflight_payload = {}
        preflight_counts = preflight_payload.get("counts") or {}
        if preflight_counts:
            inventory_baseline["total"] = int(preflight_counts.get("total") or 0)
            for state, count in (preflight_counts.get("by_access_state") or {}).items():
                key = str(state)
                inventory_baseline[key] = inventory_baseline.get(key, 0) + int(count)
            inventory_baseline["published"] = int(preflight_counts.get("published") or 0)
    metrics["inventory"] = {
        "baseline": inventory_baseline,
        "current": inventory_current,
        "skipped_rows": len(skipped),
        "reconciled": inventory_current["reconciled"],
    }
    return metrics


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
