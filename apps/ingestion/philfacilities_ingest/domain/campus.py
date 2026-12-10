"""Reviewed campus manifests and the ``PARENT_OF`` reconcile pipeline.

A campus manifest is the only reviewed source of a campus hierarchy. It names
the parent and every unit by exact ``(agency_code, source_entity_id)`` refs.
Applying a manifest creates the curated release and source records, fills the
parent and child PSGC through new current location rows, and upserts one
``PARENT_OF`` edge per unit. It never links by name, never invents a point, and
never overwrites an existing PSGC.

Manifest/schema/validation lives in ``campus_manifest``, ref resolution,
planning, and coverage in ``campus_planning``, and the apply/write and
``reconcile_campuses`` in ``campus_reconcile``; all are re-exported here
(redundant-alias style) so every import that worked from this module
keeps working unchanged, with object identity preserved.
"""

from __future__ import annotations

import hashlib as hashlib
import json as json
import uuid as uuid
from dataclasses import dataclass as dataclass
from datetime import UTC as UTC
from datetime import datetime as datetime
from decimal import Decimal as Decimal
from pathlib import Path as Path
from typing import Any as Any

import jsonschema as jsonschema  # type: ignore[import-untyped]
from geoalchemy2 import WKTElement as WKTElement
from philfacilities_core.db.models import AdministrativeUnit as AdministrativeUnit
from philfacilities_core.db.models import Agency as Agency
from philfacilities_core.db.models import AttributeAssertion as AttributeAssertion
from philfacilities_core.db.models import Dataset as Dataset
from philfacilities_core.db.models import Facility as Facility
from philfacilities_core.db.models import FacilityChangeEvent as FacilityChangeEvent
from philfacilities_core.db.models import FacilityLocation as FacilityLocation
from philfacilities_core.db.models import FacilityRelationship as FacilityRelationship
from philfacilities_core.db.models import FacilitySourceLink as FacilitySourceLink
from philfacilities_core.db.models import Release as Release
from philfacilities_core.db.models import SourceRecord as SourceRecord
from philfacilities_core.domain.taxonomy import derive_inclusion_class as derive_inclusion_class
from sqlalchemy import select as select
from sqlalchemy.orm import Session as Session

from philfacilities_ingest.domain.campus_discovery import CLASS_LINKED as CLASS_LINKED
from philfacilities_ingest.domain.campus_discovery import CLASS_SINGLE_UNIT as CLASS_SINGLE_UNIT
from philfacilities_ingest.domain.campus_discovery import CLASS_UNRESOLVED as CLASS_UNRESOLVED
from philfacilities_ingest.domain.campus_discovery import (
    OWNER_CAMPUS_REVIEWER as OWNER_CAMPUS_REVIEWER,
)
from philfacilities_ingest.domain.campus_discovery import (
    build_candidate_census as build_candidate_census,
)
from philfacilities_ingest.domain.campus_discovery import coverage_aggregates as coverage_aggregates
from philfacilities_ingest.domain.campus_manifest import (
    _CREATE_FIELDS as _CREATE_FIELDS,
)
from philfacilities_ingest.domain.campus_manifest import (
    _INHERITABLE as _INHERITABLE,
)
from philfacilities_ingest.domain.campus_manifest import (
    CAMPUS_CHANGE_TYPE as CAMPUS_CHANGE_TYPE,
)
from philfacilities_ingest.domain.campus_manifest import (
    CAMPUS_CREATE_TYPE as CAMPUS_CREATE_TYPE,
)
from philfacilities_ingest.domain.campus_manifest import (
    CAMPUS_DATASET_KEY as CAMPUS_DATASET_KEY,
)
from philfacilities_ingest.domain.campus_manifest import (
    CAMPUS_PARSER_VERSION as CAMPUS_PARSER_VERSION,
)
from philfacilities_ingest.domain.campus_manifest import (
    CAMPUS_RELEASE_PREFIX as CAMPUS_RELEASE_PREFIX,
)
from philfacilities_ingest.domain.campus_manifest import (
    CAMPUS_TRANSFORMATION_VERSION as CAMPUS_TRANSFORMATION_VERSION,
)
from philfacilities_ingest.domain.campus_manifest import (
    CHILD_AMBIGUOUS as CHILD_AMBIGUOUS,
)
from philfacilities_ingest.domain.campus_manifest import (
    CHILD_METHOD as CHILD_METHOD,
)
from philfacilities_ingest.domain.campus_manifest import (
    CHILD_PSGC_DIFFERS as CHILD_PSGC_DIFFERS,
)
from philfacilities_ingest.domain.campus_manifest import (
    CREATE_EVIDENCE_MISSING as CREATE_EVIDENCE_MISSING,
)
from philfacilities_ingest.domain.campus_manifest import (
    CREATE_UNRESOLVED as CREATE_UNRESOLVED,
)
from philfacilities_ingest.domain.campus_manifest import (
    DEFAULT_CAMPUS_ROOT as DEFAULT_CAMPUS_ROOT,
)
from philfacilities_ingest.domain.campus_manifest import (
    DEFAULT_SCHEMA_PATH as DEFAULT_SCHEMA_PATH,
)
from philfacilities_ingest.domain.campus_manifest import (
    DUPLICATE_CAMPUS as DUPLICATE_CAMPUS,
)
from philfacilities_ingest.domain.campus_manifest import (
    DUPLICATE_REF as DUPLICATE_REF,
)
from philfacilities_ingest.domain.campus_manifest import (
    EDGE_MISSING as EDGE_MISSING,
)
from philfacilities_ingest.domain.campus_manifest import (
    EXTRACTION_INVALID as EXTRACTION_INVALID,
)
from philfacilities_ingest.domain.campus_manifest import (
    LOCATION_UNSUPPORTED as LOCATION_UNSUPPORTED,
)
from philfacilities_ingest.domain.campus_manifest import (
    MANIFEST_MISSING as MANIFEST_MISSING,
)
from philfacilities_ingest.domain.campus_manifest import (
    MULTI_PARENT as MULTI_PARENT,
)
from philfacilities_ingest.domain.campus_manifest import (
    OFFICIAL_LIST_MISSING as OFFICIAL_LIST_MISSING,
)
from philfacilities_ingest.domain.campus_manifest import (
    PARENT_AMBIGUOUS as PARENT_AMBIGUOUS,
)
from philfacilities_ingest.domain.campus_manifest import (
    PARENT_METHOD as PARENT_METHOD,
)
from philfacilities_ingest.domain.campus_manifest import (
    PARENT_MISMATCH as PARENT_MISMATCH,
)
from philfacilities_ingest.domain.campus_manifest import (
    PARENT_OF as PARENT_OF,
)
from philfacilities_ingest.domain.campus_manifest import (
    PSGC_CONFLICT as PSGC_CONFLICT,
)
from philfacilities_ingest.domain.campus_manifest import (
    PSGC_UNRESOLVED as PSGC_UNRESOLVED,
)
from philfacilities_ingest.domain.campus_manifest import (
    REF_AMBIGUOUS as REF_AMBIGUOUS,
)
from philfacilities_ingest.domain.campus_manifest import (
    REF_NOT_FOUND as REF_NOT_FOUND,
)
from philfacilities_ingest.domain.campus_manifest import (
    REF_TOMBSTONE as REF_TOMBSTONE,
)
from philfacilities_ingest.domain.campus_manifest import (
    REPO_ROOT as REPO_ROOT,
)
from philfacilities_ingest.domain.campus_manifest import (
    REVIEWER_INVALID as REVIEWER_INVALID,
)
from philfacilities_ingest.domain.campus_manifest import (
    SCHEMA_INVALID as SCHEMA_INVALID,
)
from philfacilities_ingest.domain.campus_manifest import (
    SELF_PARENT as SELF_PARENT,
)
from philfacilities_ingest.domain.campus_manifest import (
    STATUS_INVALID as STATUS_INVALID,
)
from philfacilities_ingest.domain.campus_manifest import (
    UNIT_COUNT_MISMATCH as UNIT_COUNT_MISMATCH,
)
from philfacilities_ingest.domain.campus_manifest import (
    UNIT_DUPLICATE as UNIT_DUPLICATE,
)
from philfacilities_ingest.domain.campus_manifest import (
    UNIT_INVALID as UNIT_INVALID,
)
from philfacilities_ingest.domain.campus_manifest import (
    CampusError as CampusError,
)
from philfacilities_ingest.domain.campus_manifest import (
    CampusManifest as CampusManifest,
)
from philfacilities_ingest.domain.campus_manifest import (
    _ref_key as _ref_key,
)
from philfacilities_ingest.domain.campus_manifest import (
    _schema as _schema,
)
from philfacilities_ingest.domain.campus_manifest import (
    _validate_evidence as _validate_evidence,
)
from philfacilities_ingest.domain.campus_manifest import (
    load_campus_manifests as load_campus_manifests,
)
from philfacilities_ingest.domain.campus_manifest import (
    validate_campus_manifest as validate_campus_manifest,
)
from philfacilities_ingest.domain.campus_planning import (
    CampusPlan as CampusPlan,
)
from philfacilities_ingest.domain.campus_planning import (
    CampusUnitPlan as CampusUnitPlan,
)
from philfacilities_ingest.domain.campus_planning import (
    _campus_records as _campus_records,
)
from philfacilities_ingest.domain.campus_planning import (
    _check_cross_plan_conflicts as _check_cross_plan_conflicts,
)
from philfacilities_ingest.domain.campus_planning import (
    _check_existing_parents as _check_existing_parents,
)
from philfacilities_ingest.domain.campus_planning import (
    _check_parent_psgc as _check_parent_psgc,
)
from philfacilities_ingest.domain.campus_planning import (
    _create_record_key as _create_record_key,
)
from philfacilities_ingest.domain.campus_planning import (
    _current_location as _current_location,
)
from philfacilities_ingest.domain.campus_planning import (
    _facility_for_create_key as _facility_for_create_key,
)
from philfacilities_ingest.domain.campus_planning import (
    _manifest_candidate_fields as _manifest_candidate_fields,
)
from philfacilities_ingest.domain.campus_planning import (
    _region_lookup as _region_lookup,
)
from philfacilities_ingest.domain.campus_planning import (
    _resolve_ref as _resolve_ref,
)
from philfacilities_ingest.domain.campus_planning import (
    _resolve_refs_to_one as _resolve_refs_to_one,
)
from philfacilities_ingest.domain.campus_planning import (
    _unit_warnings as _unit_warnings,
)
from philfacilities_ingest.domain.campus_planning import (
    campus_coverage_report as campus_coverage_report,
)
from philfacilities_ingest.domain.campus_planning import (
    classify_campus_candidates as classify_campus_candidates,
)
from philfacilities_ingest.domain.campus_planning import (
    plan_campuses as plan_campuses,
)
from philfacilities_ingest.domain.campus_reconcile import (
    _create_unit as _create_unit,
)
from philfacilities_ingest.domain.campus_reconcile import (
    _ensure_assertion as _ensure_assertion,
)
from philfacilities_ingest.domain.campus_reconcile import (
    _ensure_edge as _ensure_edge,
)
from philfacilities_ingest.domain.campus_reconcile import (
    _ensure_link as _ensure_link,
)
from philfacilities_ingest.domain.campus_reconcile import (
    _ensure_psgc_location as _ensure_psgc_location,
)
from philfacilities_ingest.domain.campus_reconcile import (
    _LocationResult as _LocationResult,
)
from philfacilities_ingest.domain.campus_reconcile import (
    _retract_edges as _retract_edges,
)
from philfacilities_ingest.domain.campus_reconcile import (
    _unique_slug as _unique_slug,
)
from philfacilities_ingest.domain.campus_reconcile import (
    _write_location_event as _write_location_event,
)
from philfacilities_ingest.domain.campus_reconcile import (
    reconcile_campuses as reconcile_campuses,
)
from philfacilities_ingest.domain.curated import _canonical_record as _canonical_record
from philfacilities_ingest.domain.curated import ensure_curated_release as ensure_curated_release
from philfacilities_ingest.domain.curated import (
    ensure_curated_source_records as ensure_curated_source_records,
)
from philfacilities_ingest.pipeline.build_manifest import facility_key_map as facility_key_map
from philfacilities_ingest.pipeline.common import _slug as _slug
from philfacilities_ingest.sources.registry_data import CURATED_AGENCY_CODE as CURATED_AGENCY_CODE
