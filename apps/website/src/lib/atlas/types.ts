import type { Feature, FeatureCollection, Geometry } from "geojson";

/**
 * The atlas uses the same 9/10-digit PSGC identifiers that the reference map
 * publishes. PhilFacilities stores the current 10-digit form, which is the
 * reference id left-padded with one zero when the reference id is 9 digits.
 */
export type AtlasLevel =
  | "country"
  | "region"
  | "province"
  | "municipality"
  | "barangay";

/** The three map presentations offered at `/map`. */
export type AtlasView = "3d" | "2d" | "satellite";

export type AtlasSelection = {
  region: string | null;
  province: string | null;
  municipality: string | null;
  barangay: string | null;
};

export const EMPTY_ATLAS_SELECTION: AtlasSelection = {
  region: null,
  province: null,
  municipality: null,
  barangay: null,
};

export type AtlasArea = {
  id: string;
  name: string;
  parent: string | null;
  c: [number, number];
  b: [number, number, number, number];
  level: Exclude<AtlasLevel, "country">;
  area?: number;
};

export type AtlasIndex = {
  regions: AtlasArea[];
  provinces: AtlasArea[];
  municipalities: AtlasArea[];
};

export type AtlasFeatureProperties = {
  id: string;
  name: string;
  level?: string;
  area?: number;
  parent?: string;
};

export type AtlasFeature = Feature<Geometry, AtlasFeatureProperties>;
export type AtlasFeatureCollection = FeatureCollection<Geometry, AtlasFeatureProperties>;

/**
 * A marker drawn over the atlas. Points are individual facilities; clusters
 * are the API's bounded grid cells used when a viewport holds more facilities
 * than the map endpoint will return one by one.
 */
export type AtlasMarker =
  | {
      kind: "point";
      id: string;
      slug: string | null;
      name: string;
      facilityType: string;
      precision: string;
      latitude: number;
      longitude: number;
    }
  | {
      kind: "cluster";
      id: string;
      count: number;
      label: string;
      latitude: number;
      longitude: number;
    };

/** PhilFacilities API filters for the currently selected atlas area. */
export type AtlasAreaFilter = {
  region_code?: string;
  province_code?: string;
  municipality_code?: string;
  barangay_code?: string;
};

/**
 * Directory filters carried into `/map`. The atlas area selection remains the
 * primary control; these narrow the facility records inside that area.
 */
export type AtlasFacilityFilters = {
  type?: string;
  q?: string;
  location_precision?: string;
  updated_since?: string;
  source?: string;
  inclusion_class?: string;
  ownership_type?: string;
  facility_kind?: string;
  reference_period_start?: string;
  reference_period_end?: string;
};

export const ATLAS_FILTER_KEYS = [
  "type",
  "q",
  "location_precision",
  "updated_since",
  "source",
  "inclusion_class",
  "ownership_type",
  "facility_kind",
  "reference_period_start",
  "reference_period_end",
] as const satisfies readonly (keyof AtlasFacilityFilters)[];
