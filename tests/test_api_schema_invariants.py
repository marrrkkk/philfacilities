"""API-scoped invariant pins for docs/invariants.md rows 7, 8 and 23.

These tests import ``philfacilities_api``; they live under ``tests/`` (not
``apps/ingestion/tests/``) because the import-boundary checker forbids
ingestion tests from depending on the API package. All are pure: schema
enumeration and SQL compilation, no database.
"""

from __future__ import annotations

import importlib
import pkgutil
import re


def _api_schema_field_names() -> set[str]:
    import philfacilities_api.schemas as package
    from pydantic import BaseModel

    fields: set[str] = set()
    for info in pkgutil.iter_modules(package.__path__):
        module = importlib.import_module(f"philfacilities_api.schemas.{info.name}")
        for name in dir(module):
            obj = getattr(module, name)
            if isinstance(obj, type) and issubclass(obj, BaseModel):
                fields.update(obj.model_fields)
    return fields


# `open_issues_by_severity` (quality counts) is intentionally not matched.
_OPERATIONAL_FIELD = re.compile(
    r"operational|operating_status|open_now|currently_open|is_open|open_status"
)


def test_api_schemas_have_no_operational_status_field() -> None:
    fields = _api_schema_field_names()
    assert fields  # the enumeration itself found the schema surface
    assert not {f for f in fields if _OPERATIONAL_FIELD.search(f)}


def test_rights_fields_exist_and_no_availability_field_mirrors_them() -> None:
    from philfacilities_api.schemas.common import SourceEvidence
    from philfacilities_api.schemas.facilities import FacilitySummary, HealthProfileOut

    assert "rights_status" in SourceEvidence.model_fields
    assert "publication_status" in SourceEvidence.model_fields
    assert "publication_status" in FacilitySummary.model_fields
    assert "licensing_status" in HealthProfileOut.model_fields
    fields = _api_schema_field_names()
    # Scoped pin: rights/accreditation vocabulary has no availability twin in
    # the response schemas. (Prose/UI presentation is out of scope here.)
    assert not {f for f in fields if "availab" in f or _OPERATIONAL_FIELD.search(f)}


def test_public_source_condition_compiles_to_distinct_on_cte_shape() -> None:
    """Row 23: the public set is built once (e761578 DISTINCT ON CTE shape)."""
    from philfacilities_api.services.filters import public_source_condition
    from philfacilities_core.db.models import Facility
    from philfacilities_core.db.publication import latest_public_release_cte
    from sqlalchemy import select
    from sqlalchemy.dialects import postgresql

    dialect = postgresql.dialect()
    cte = latest_public_release_cte()
    latest_sql = str(select(cte.c.id).select_from(cte).compile(dialect=dialect)).upper()
    assert "DISTINCT ON" in latest_sql
    assert "LATEST_PUBLIC_RELEASE" in latest_sql

    stmt = select(Facility.id).where(public_source_condition())
    sql = str(stmt.compile(dialect=dialect)).upper()
    assert "PUBLIC_FACILITY_LINKS" in sql
    assert "LATEST_PUBLIC_RELEASE" in sql
    assert "DISTINCT ON" in sql
