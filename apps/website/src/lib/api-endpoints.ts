/**
 * Endpoint catalogue for the /api reference page. Paths and behaviour come from
 * the OpenAPI contract; this is a navigation aid, not a second API definition.
 */
export interface ApiEndpoint {
  path: string;
  family: string;
  description: string;
  /** Concrete request that can be opened in a browser; omitted when placeholders remain. */
  example?: string;
}

export const API_ENDPOINT_FAMILIES = [
  "Facilities",
  "Schools and health",
  "Geography and population",
  "Sources and quality",
  "Downloads",
] as const;

export const API_ENDPOINTS: ApiEndpoint[] = [
  // Facilities
  {
    family: "Facilities",
    path: "/v1/facilities",
    description: "Search published facilities by name, type, place, source, and date filters.",
    example: "/v1/facilities?limit=5",
  },
  {
    family: "Facilities",
    path: "/v1/facilities/{id}",
    description: "One facility by UUID or public slug. Merged slugs resolve to the survivor.",
  },
  {
    family: "Facilities",
    path: "/v1/facilities/{id}/sources",
    description: "Publication-cleared source records behind the canonical record.",
  },
  {
    family: "Facilities",
    path: "/v1/facilities/{id}/assertions",
    description: "Source claims for canonical fields, including conflicting values.",
  },
  {
    family: "Facilities",
    path: "/v1/facilities/{id}/history",
    description: "Append-only canonical change events.",
  },
  {
    family: "Facilities",
    path: "/v1/facilities/{id}/accreditations",
    description: "Dated accreditation rows linked to the facility.",
  },
  {
    family: "Facilities",
    path: "/v1/facilities/{id}/export.csv",
    description: "One flat CSV row for the facility.",
  },
  {
    family: "Facilities",
    path: "/v1/facilities/within?bbox=min_lon,min_lat,max_lon,max_lat",
    description: "Full facility rows inside a bounding box, capped at 25 square degrees.",
    example: "/v1/facilities/within?bbox=120.9,14.5,121.1,14.7",
  },
  {
    family: "Facilities",
    path: "/v1/facilities/map?bbox=&zoom=",
    description: "Map markers up to 500 points, then bounded count clusters.",
    example: "/v1/facilities/map?bbox=120.9,14.5,121.1,14.7&zoom=12",
  },
  {
    family: "Facilities",
    path: "/v1/facilities/nearby?lat=&lon=&radius_m=",
    description: "Facilities within a radius capped at 50 km.",
    example: "/v1/facilities/nearby?lat=14.6&lon=121.0&radius_m=2000",
  },

  // Schools and health
  {
    family: "Schools and health",
    path: "/v1/schools",
    description: "Published schools, filtered to facility_type=school.",
    example: "/v1/schools?limit=5",
  },
  {
    family: "Schools and health",
    path: "/v1/schools/{id}",
    description: "School detail with optional sources, assertions, and domain sections.",
  },
  {
    family: "Schools and health",
    path: "/v1/schools/{id}/resources",
    description: "Dated school resource observations by school year.",
  },
  {
    family: "Schools and health",
    path: "/v1/health-facilities",
    description: "Published health facilities, filtered to facility_type=health_facility.",
    example: "/v1/health-facilities?limit=5",
  },
  {
    family: "Schools and health",
    path: "/v1/health-facilities/{id}",
    description: "Health detail with licences and accreditations.",
  },
  {
    family: "Schools and health",
    path: "/v1/health-facilities/{id}/licenses",
    description: "Time-bounded licence rows with issuing authority and source status.",
  },
  {
    family: "Schools and health",
    path: "/v1/health-facilities/{id}/accreditations",
    description: "Accreditation rows for one facility.",
  },
  {
    family: "Schools and health",
    path: "/v1/accreditations",
    description: "Accreditations across facilities, with authority and validity filters.",
    example: "/v1/accreditations?limit=5",
  },

  // Geography and population
  {
    family: "Geography and population",
    path: "/v1/geographies",
    description: "Administrative units in the current geography release.",
    example: "/v1/geographies?level=region",
  },
  {
    family: "Geography and population",
    path: "/v1/geographies/{psgc_code}",
    description: "One administrative unit by string PSGC code.",
  },
  {
    family: "Geography and population",
    path: "/v1/geographies/{psgc_code}/facilities",
    description: "Facilities in a PSGC unit and its descendants.",
  },
  {
    family: "Geography and population",
    path: "/v1/geography-releases",
    description: "Versioned geography releases and their reference dates.",
    example: "/v1/geography-releases",
  },
  {
    family: "Geography and population",
    path: "/v1/geography-crosswalk?from_release=&to_release=",
    description: "Code changes between two geography releases.",
  },
  {
    family: "Geography and population",
    path: "/v1/population",
    description: "Saved PSA population observations by code, level, and indicator.",
    example: "/v1/population?limit=5",
  },

  // Sources and quality
  {
    family: "Sources and quality",
    path: "/v1/sources",
    description: "Dataset catalogue with rights, publication, and freshness state.",
    example: "/v1/sources",
  },
  {
    family: "Sources and quality",
    path: "/v1/sources/{source_id}",
    description: "One dataset with its attribution and release history.",
  },
  {
    family: "Sources and quality",
    path: "/v1/source-releases?dataset=",
    description: "Immutable release rows with checksums and row counts.",
  },
  {
    family: "Sources and quality",
    path: "/v1/source-checks?dataset=",
    description: "Append-only reachability checks for a dataset.",
  },
  {
    family: "Sources and quality",
    path: "/v1/monitoring",
    description: "Latest source check and ingestion run per dataset.",
    example: "/v1/monitoring",
  },
  {
    family: "Sources and quality",
    path: "/v1/quality/summary",
    description: "Issue counts and match-candidate counts by status.",
    example: "/v1/quality/summary",
  },
  {
    family: "Sources and quality",
    path: "/v1/quality/issues",
    description: "Validation and coverage issues with severity and status.",
    example: "/v1/quality/issues",
  },
  {
    family: "Sources and quality",
    path: "/v1/quality/match-candidates?status=pending",
    description: "Identity candidates with evidence. Reviewer notes are not public.",
    example: "/v1/quality/match-candidates?status=pending",
  },
  {
    family: "Sources and quality",
    path: "/v1/coverage",
    description: "Counts by category, inclusion class, ownership, and region.",
    example: "/v1/coverage",
  },
  {
    family: "Sources and quality",
    path: "/v1/statistics",
    description: "Published counts, including counts by taxonomy category.",
    example: "/v1/statistics",
  },
  {
    family: "Sources and quality",
    path: "/v1/changes?since=",
    description: "Canonical change feed with a cursor and a since filter.",
    example: "/v1/changes?limit=5",
  },
  {
    family: "Sources and quality",
    path: "/v1/taxonomy",
    description: "Controlled codes and labels for categories, ownership, access, and status.",
    example: "/v1/taxonomy",
  },
  {
    family: "Sources and quality",
    path: "/v1/fields",
    description: "Field coverage with populated counts and explicit denominators.",
    example: "/v1/fields",
  },

  // Downloads
  {
    family: "Downloads",
    path: "/v1/downloads/facilities.csv",
    description: "Filtered CSV export of published facilities.",
    example: "/v1/downloads/facilities.csv?limit=5",
  },
  {
    family: "Downloads",
    path: "/v1/downloads/facilities.parquet",
    description: "Filtered Parquet export of published facilities.",
  },
  {
    family: "Downloads",
    path: "/v1/downloads/schools.csv",
    description: "CSV export of published schools.",
    example: "/v1/downloads/schools.csv",
  },
  {
    family: "Downloads",
    path: "/v1/downloads/health-facilities.csv",
    description: "CSV export of published health facilities.",
    example: "/v1/downloads/health-facilities.csv",
  },
];
