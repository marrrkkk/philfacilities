"""Shared query helpers that turn rows into public API payloads.

The implementation is split into focused modules; every public name is
re-exported here so existing ``from ..services import ...`` imports keep working.
"""

from philfacilities_core.db.publication import (
    latest_public_release_cte as latest_public_release_cte,
)
from philfacilities_core.db.publication import (
    latest_published_release_id as latest_published_release_id,
)
from philfacilities_core.db.publication import (
    public_dataset_condition as public_dataset_condition,
)
from philfacilities_core.db.publication import (
    public_dataset_release_condition as public_dataset_release_condition,
)
from philfacilities_core.db.publication import (
    public_source_record_condition as public_source_record_condition,
)

from .detail import (
    build_facility_compact as build_facility_compact,
)
from .detail import (
    build_facility_compact_extended as build_facility_compact_extended,
)
from .detail import (
    build_facility_detail as build_facility_detail,
)
from .detail import (
    build_summaries as build_summaries,
)
from .detail import (
    project_compact as project_compact,
)
from .detail import (
    project_compact_list_item as project_compact_list_item,
)
from .field_coverage import (
    COVERAGE_CAVEATS as COVERAGE_CAVEATS,
)
from .field_coverage import (
    FIELD_COVERAGE_VERSION as FIELD_COVERAGE_VERSION,
)
from .field_coverage import (
    collect_field_coverage as collect_field_coverage,
)
from .filters import (
    facility_is_public as facility_is_public,
)
from .filters import (
    public_facility_filter as public_facility_filter,
)
from .filters import (
    public_facility_index_filter as public_facility_index_filter,
)
from .filters import (
    public_source_condition as public_source_condition,
)
from .filters import (
    resolve_merged_facility as resolve_merged_facility,
)
from .loaders import (
    _chunked as _chunked,
)
from .loaders import (
    _walk_ancestors as _walk_ancestors,
)
from .loaders import (
    latest_geographic_release as latest_geographic_release,
)
from .loaders import (
    latest_geographic_release_id as latest_geographic_release_id,
)
from .loaders import (
    load_attribute_assertions as load_attribute_assertions,
)
from .loaders import (
    load_current_locations as load_current_locations,
)
from .loaders import (
    load_functions as load_functions,
)
from .loaders import (
    load_geography as load_geography,
)
from .loaders import (
    load_source_evidence as load_source_evidence,
)
from .map_cells import (
    choose_resolution as choose_resolution,
)
from .map_cells import (
    map_cells_available as map_cells_available,
)
from .map_cells import (
    read_map_cells as read_map_cells,
)
from .quality import (
    _urban_rural as _urban_rural,
)
from .quality import (
    quality_for as quality_for,
)
from .search import (
    SearchPlan as SearchPlan,
)
from .search import (
    decimal_to_float as decimal_to_float,
)
from .search import (
    facility_search_condition as facility_search_condition,
)
from .search import (
    facility_search_scores as facility_search_scores,
)
from .search import (
    utcnow as utcnow,
)
from .search_query import (
    IntentFilter as IntentFilter,
)
from .search_query import (
    ParsedQuery as ParsedQuery,
)
from .search_query import (
    PlaceMatch as PlaceMatch,
)
from .search_query import (
    parse_query as parse_query,
)
from .search_query import (
    place_level_label as place_level_label,
)
from .search_terms import (
    did_you_mean as did_you_mean,
)
from .search_terms import (
    facility_trigram_threshold as facility_trigram_threshold,
)
from .search_terms import (
    lookup_places as lookup_places,
)
from .search_terms import (
    refresh_search_terms_mv as refresh_search_terms_mv,
)
from .search_terms import (
    suggest_facilities_by_name as suggest_facilities_by_name,
)
from .stats_read import (
    coverage_projections_available as coverage_projections_available,
)
from .stats_read import (
    read_coverage_dimension_groups as read_coverage_dimension_groups,
)
from .stats_read import (
    read_coverage_region_groups as read_coverage_region_groups,
)
from .stats_read import (
    read_state_timestamp as read_state_timestamp,
)
from .stats_read import (
    read_statistics_groups as read_statistics_groups,
)
from .stats_read import (
    statistics_projection_available as statistics_projection_available,
)
