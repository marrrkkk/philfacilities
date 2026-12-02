"""Guard the schema-qualified table set against accidental renames in the split."""

from __future__ import annotations

from philfacilities_core.db.models import Base

EXPECTED_TABLES = {
    ("core", "attribute_assertions"),
    ("core", "facilities"),
    ("core", "facility_attribute_fusions"),
    ("core", "facility_functions"),
    ("core", "facility_locations"),
    ("core", "facility_relationships"),
    ("core", "facility_slug_aliases"),
    ("geo", "administrative_units"),
    ("geo", "geographic_releases"),
    ("geo", "geography_crosswalk"),
    ("geo", "osm_admin_boundaries"),
    ("health", "accreditations"),
    ("health", "licenses"),
    ("health", "profiles"),
    ("history", "facility_change_events"),
    ("quality", "correction_suggestions"),
    ("quality", "issues"),
    ("quality", "match_candidates"),
    ("quality", "publication_gates"),
    ("school", "profiles"),
    ("source", "agencies"),
    ("source", "datasets"),
    ("source", "facility_source_links"),
    ("source", "ingestion_runs"),
    ("source", "records"),
    ("source", "release_facility_snapshots"),
    ("source", "releases"),
    ("source", "source_checks"),
    ("stats", "population_observations"),
    ("utility", "profiles"),
}


def test_metadata_has_exactly_the_expected_tables() -> None:
    actual = {(table.schema, table.name) for table in Base.metadata.tables.values()}
    assert actual == EXPECTED_TABLES


def test_all_tables_keep_a_naming_convention() -> None:
    assert Base.metadata.naming_convention["pk"] == "pk_%(table_name)s"
    assert all(table.columns for table in Base.metadata.tables.values())
