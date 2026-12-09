"""Generate the complete data.md section 11.1 rebuild evidence pack.

The pack deliberately separates four kinds of evidence:

* the merged source inventory and probe ledger (candidate and register evidence);
* release-level database facts (downloads, schemas, rights, overlap);
* community-fallback and OSM coordinate-fill evidence;
* the narrative change/rollback/refactor notes required by the rebuild brief.

Every field is either read from the database/register/raw payload or written as
``UNKNOWN``/``NOT_VERIFIED``. Nothing is inferred to fill a gap.
"""

from __future__ import annotations

import csv as csv
import json as json
import re as re
import shutil as shutil
from collections import Counter as Counter
from collections import defaultdict as defaultdict
from dataclasses import dataclass as dataclass
from datetime import UTC as UTC
from datetime import date as date
from datetime import datetime as datetime
from datetime import timedelta as timedelta
from pathlib import Path as Path
from typing import Any as Any

from philfacilities_core.db.models import (
    AdministrativeUnit as AdministrativeUnit,
)
from philfacilities_core.db.models import (
    Agency as Agency,
)
from philfacilities_core.db.models import (
    Dataset as Dataset,
)
from philfacilities_core.db.models import (
    Facility as Facility,
)
from philfacilities_core.db.models import (
    FacilityAttributeFusion as FacilityAttributeFusion,
)
from philfacilities_core.db.models import (
    FacilityLocation as FacilityLocation,
)
from philfacilities_core.db.models import (
    FacilitySourceLink as FacilitySourceLink,
)
from philfacilities_core.db.models import (
    GeographicRelease as GeographicRelease,
)
from philfacilities_core.db.models import (
    IngestionRun as IngestionRun,
)
from philfacilities_core.db.models import (
    MatchCandidate as MatchCandidate,
)
from philfacilities_core.db.models import (
    PublicationGate as PublicationGate,
)
from philfacilities_core.db.models import (
    Release as Release,
)
from philfacilities_core.db.models import (
    SourceCheck as SourceCheck,
)
from philfacilities_core.db.models import (
    SourceRecord as SourceRecord,
)
from philfacilities_core.domain.rights import (
    publication_decision_rule as publication_decision_rule,
)
from sqlalchemy import func as func
from sqlalchemy import literal_column as literal_column
from sqlalchemy import select as select
from sqlalchemy import text as text
from sqlalchemy.orm import Session as Session

from philfacilities_ingest.domain.skip_reasons import (
    SKIP_REASON_SET as SKIP_REASON_SET,
)
from philfacilities_ingest.domain.skip_reasons import (
    SkipDecision as SkipDecision,
)
from philfacilities_ingest.domain.skip_reasons import (
    next_retry as next_retry,
)
from philfacilities_ingest.domain.skip_reasons import (
    skip_for_source as skip_for_source,
)
from philfacilities_ingest.reporting.rebuild_delta import (
    ROOT as ROOT,
)
from philfacilities_ingest.reporting.rebuild_delta import (
    _count_delta_table as _count_delta_table,
)
from philfacilities_ingest.reporting.rebuild_delta import (
    _delta as _delta,
)
from philfacilities_ingest.reporting.rebuild_delta import (
    _delta_metric_sections as _delta_metric_sections,
)
from philfacilities_ingest.reporting.rebuild_delta import (
    _delta_metrics as _delta_metrics,
)
from philfacilities_ingest.reporting.rebuild_delta import (
    _delta_text as _delta_text,
)
from philfacilities_ingest.reporting.rebuild_delta import (
    _latest_backup_file as _latest_backup_file,
)
from philfacilities_ingest.reporting.rebuild_delta import (
    _markdown_delta as _markdown_delta,
)
from philfacilities_ingest.reporting.rebuild_delta import (
    _missing_baseline_sources as _missing_baseline_sources,
)
from philfacilities_ingest.reporting.rebuild_delta import (
    _now as _now,
)
from philfacilities_ingest.reporting.rebuild_delta import (
    _stale_release_summary as _stale_release_summary,
)
from philfacilities_ingest.reporting.rebuild_final import (
    DEFAULT_OUTPUT_DIR as DEFAULT_OUTPUT_DIR,
)
from philfacilities_ingest.reporting.rebuild_final import (
    RebuildPackPaths as RebuildPackPaths,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _adapter_handoff as _adapter_handoff,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _candidate_skip_decision as _candidate_skip_decision,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _final_report as _final_report,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _ingestion_refactor as _ingestion_refactor,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _osm_fill_rows as _osm_fill_rows,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _pipeline_adjustments as _pipeline_adjustments,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _probe_outcome_counts as _probe_outcome_counts,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _rebuild_plan as _rebuild_plan,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _rejected_row_retention as _rejected_row_retention,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _skipped_rows as _skipped_rows,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _source_url_key as _source_url_key,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _unresolved as _unresolved,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _write_csv as _write_csv,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _write_jsonl as _write_jsonl,
)
from philfacilities_ingest.reporting.rebuild_final import (
    _write_text as _write_text,
)
from philfacilities_ingest.reporting.rebuild_final import (
    write_rebuild_pack as write_rebuild_pack,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    FORMAT_CONTENT_TYPES as FORMAT_CONTENT_TYPES,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _agency_inventory_hosts as _agency_inventory_hosts,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _agency_rows as _agency_rows,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _community_rows as _community_rows,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _coordinate_methods as _coordinate_methods,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _crosswalk_rows as _crosswalk_rows,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _field_rows as _field_rows,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _inventory_domain_index as _inventory_domain_index,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _json_type as _json_type,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _latest_checks as _latest_checks,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _lgu_rows as _lgu_rows,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _name_tokens as _name_tokens,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _overlap_rows as _overlap_rows,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _payload_samples as _payload_samples,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _preferred_domains as _preferred_domains,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _region_code as _region_code,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _region_name as _region_name,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _release_manifest_rows as _release_manifest_rows,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _rights_rows as _rights_rows,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    _schema_rows as _schema_rows,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    load_lgu_probes as load_lgu_probes,
)
from philfacilities_ingest.reporting.rebuild_rows import (
    urllib as urllib,
)
from philfacilities_ingest.reporting.source_inventory import (
    write_source_inventory as write_source_inventory,
)
from philfacilities_ingest.reporting.source_report import (
    REGIONS as REGIONS,
)
from philfacilities_ingest.reporting.source_report import (
    attach_published_release_evidence as attach_published_release_evidence,
)
from philfacilities_ingest.reporting.source_report import (
    build_acquisition_queue as build_acquisition_queue,
)
from philfacilities_ingest.reporting.source_report import (
    build_gap_report as build_gap_report,
)
from philfacilities_ingest.reporting.source_report import (
    build_probe_ledger as build_probe_ledger,
)
from philfacilities_ingest.reporting.source_report import (
    enrich_source_inventory as enrich_source_inventory,
)
from philfacilities_ingest.reporting.source_report import (
    load_region_searches as load_region_searches,
)
from philfacilities_ingest.reporting.source_report import (
    validate_report_fields as validate_report_fields,
)
from philfacilities_ingest.sources.catalog import (
    SOURCES as SOURCES,
)
