import { geoBounds, geoCentroid, geoMercator, geoPath } from "d3-geo";
import type { GeoPermissibleObjects, GeoProjection } from "d3-geo";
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

export function isAtlasView(value: string | null | undefined): value is AtlasView {
  return value === "3d" || value === "2d" || value === "satellite";
}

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

export function atlasSelectionLevel(selection: AtlasSelection): AtlasLevel {
  if (selection.barangay) return "barangay";
  if (selection.municipality) return "municipality";
  if (selection.province) return "province";
  if (selection.region) return "region";
  return "country";
}

/**
 * A hand-written URL may omit a parent code or carry a code from another
 * geography release. Repair it so the map never points at an absent boundary.
 */
export function repairAtlasSelection(
  input: AtlasSelection,
  index: AtlasIndex | null,
): AtlasSelection {
  if (!index) return input;
  let { region, province, municipality, barangay } = input;

  if (region && !index.regions.some((item) => item.id === region)) {
    region = null;
    province = null;
    municipality = null;
    barangay = null;
  }
  if (province && !index.provinces.some((item) => item.id === province)) {
    province = null;
    municipality = null;
    barangay = null;
  }
  if (municipality && !index.municipalities.some((item) => item.id === municipality)) {
    municipality = null;
    barangay = null;
  }
  if (!municipality) {
    barangay = null;
  }
  if (municipality) {
    const area = index.municipalities.find((item) => item.id === municipality);
    province = area?.parent ?? province;
  }
  if (province) {
    const area = index.provinces.find((item) => item.id === province);
    region = area?.parent ?? region;
  }
  return { region, province, municipality, barangay };
}

/** The API uses 10-digit PSGC codes; the atlas boundary files use 9 digits. */
export function atlasIdFromPsgc(code: string | null | undefined): string | null {
  const value = code?.trim();
  if (!value) return null;
  return value.length === 10 && value.startsWith("0") ? value.slice(1) : value;
}

export function psgcFromAtlasId(id: string | null | undefined): string | null {
  return id ? toPsgc10(id) : null;
}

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

const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH ?? "/facilities";
const GEO_ROOT = `${BASE_PATH}/atlas/geo`;

/**
 * The reference atlas tints each boundary from a seven-colour sequence keyed by
 * the area's position and PSGC id length. Keeping the same function makes the
 * 2D and 3D renderers agree.
 */
const ATLAS_SHADES = [
  "#dbe8ff",
  "#e6efff",
  "#d2e1ff",
  "#eaf2ff",
  "#cddcfc",
  "#dfeaff",
  "#d7e5ff",
];

export function atlasShade(id: string, index: number): string {
  return ATLAS_SHADES[(7 * index + id.length) % ATLAS_SHADES.length];
}

const geoCache = new Map<string, Promise<AtlasFeatureCollection>>();

async function fetchJson<T>(url: string): Promise<T> {
  const response = await fetch(url, { headers: { Accept: "application/json" } });
  if (!response.ok) {
    throw new Error(`Boundary request failed with ${response.status}.`);
  }
  return (await response.json()) as T;
}

type LinearRing = [number, number][];

function ringArea(ring: LinearRing): number {
  let sum = 0;
  for (let index = 0, length = ring.length - 1; index < length; index += 1) {
    const [x1, y1] = ring[index];
    const [x2, y2] = ring[index + 1];
    sum += x1 * y2 - x2 * y1;
  }
  return sum / 2;
}

function rewindRing(ring: LinearRing, clockwise: boolean): LinearRing {
  if (ring.length < 4) return ring;
  const isClockwise = ringArea(ring) < 0;
  if (isClockwise === clockwise) return ring;
  return [...ring].reverse();
}

/**
 * d3-geo treats GeoJSON rings as spherical polygons: exterior rings must run
 * clockwise and holes counter-clockwise. The published atlas files follow RFC
 * 7946 (the opposite planar convention), so without this pass each region is
 * interpreted as the rest of the globe and fills the whole frame.
 */
function rewindGeometry(geometry: Geometry): Geometry {
  if (geometry.type === "Polygon") {
    return {
      ...geometry,
      coordinates: geometry.coordinates.map((ring, position) =>
        rewindRing(ring as LinearRing, position === 0),
      ),
    };
  }
  if (geometry.type === "MultiPolygon") {
    return {
      ...geometry,
      coordinates: geometry.coordinates.map((polygon) =>
        polygon.map((ring, position) => rewindRing(ring as LinearRing, position === 0)),
      ),
    };
  }
  return geometry;
}

function rewindCollection(collection: AtlasFeatureCollection): AtlasFeatureCollection {
  return {
    ...collection,
    features: collection.features.map((feature) => ({
      ...feature,
      geometry: rewindGeometry(feature.geometry),
    })),
  };
}

export function loadAtlasIndex(): Promise<AtlasIndex> {
  return fetchJson<AtlasIndex>(`${GEO_ROOT}/index.json`);
}

function geoUrl(level: AtlasLevel, areaId?: string, parentId?: string): string {
  if (level === "country") return `${GEO_ROOT}/country.json`;
  if (level === "region") return `${GEO_ROOT}/r/${areaId}.json`;
  if (level === "province") return `${GEO_ROOT}/p/${areaId}.json`;
  if (level === "municipality") return `${GEO_ROOT}/m/${areaId}.json`;
  // A barangay view reuses its municipality collection, so switching between a
  // municipality and one of its barangays never discards the loaded shapes.
  return `${GEO_ROOT}/m/${parentId}.json`;
}

/**
 * Load the collection that is drawn when `level` is the selected area. The
 * collection contains that area's children (regions, provinces, municipalities
 * or barangays); a barangay view owns the selected municipality's collection.
 */
export function loadAtlasFeatures(
  level: AtlasLevel,
  areaId?: string,
  parentId?: string,
): Promise<AtlasFeatureCollection> {
  const url = geoUrl(level, areaId, parentId);
  const cached = geoCache.get(url);
  if (cached) return cached;
  const request = fetchJson<AtlasFeatureCollection>(url)
    .then(rewindCollection)
    .catch((error: unknown) => {
      geoCache.delete(url);
      throw error;
    });
  geoCache.set(url, request);
  return request;
}

export function toPsgc10(id: string): string {
  return id.length === 9 ? `0${id}` : id;
}

export function isAtlasLevel(value: string | null | undefined): value is AtlasLevel {
  return (
    value === "country" ||
    value === "region" ||
    value === "province" ||
    value === "municipality" ||
    value === "barangay"
  );
}

export function levelLabel(level: AtlasLevel): string {
  switch (level) {
    case "country":
      return "National";
    case "region":
      return "Region";
    case "province":
      return "Province";
    case "municipality":
      return "City / municipality";
    case "barangay":
      return "Barangay";
  }
}

export function childLevel(level: AtlasLevel): Exclude<AtlasLevel, "country"> | null {
  if (level === "country") return "region";
  if (level === "region") return "province";
  if (level === "province") return "municipality";
  if (level === "municipality") return "barangay";
  return null;
}

export function childListLabel(level: AtlasLevel): string {
  switch (level) {
    case "country":
      return "Regions";
    case "region":
      return "Provinces & districts";
    case "province":
      return "Cities & municipalities";
    case "municipality":
    case "barangay":
      return "Barangays";
  }
}

export function childrenOf(index: AtlasIndex, level: AtlasLevel, areaId?: string): AtlasArea[] {
  if (level === "country") return index.regions;
  if (level === "region") return index.provinces.filter((item) => item.parent === areaId);
  if (level === "province") return index.municipalities.filter((item) => item.parent === areaId);
  return [];
}

export function findArea(
  index: AtlasIndex,
  level: Exclude<AtlasLevel, "country">,
  id: string,
): AtlasArea | undefined {
  if (level === "region") return index.regions.find((item) => item.id === id);
  if (level === "province") return index.provinces.find((item) => item.id === id);
  return index.municipalities.find((item) => item.id === id);
}

export function areaBbox(area: AtlasArea | null): [number, number, number, number] {
  return area?.b ?? [116.4, 4.4, 126.7, 21.3];
}

export function areaFilter(
  level: AtlasLevel,
  ids: {
    region?: string | null;
    province?: string | null;
    municipality?: string | null;
    barangay?: string | null;
  },
): AtlasAreaFilter {
  if (level === "barangay" && ids.barangay) {
    return { barangay_code: toPsgc10(ids.barangay) };
  }
  if (level === "municipality" && ids.municipality) {
    return { municipality_code: toPsgc10(ids.municipality) };
  }
  if (level === "province" && ids.province) {
    return { province_code: toPsgc10(ids.province) };
  }
  if (level === "region" && ids.region) {
    return { region_code: toPsgc10(ids.region) };
  }
  return {};
}

export function zoomForLevel(level: AtlasLevel): number {
  switch (level) {
    case "country":
      return 5;
    case "region":
      return 7;
    case "province":
      return 9;
    case "municipality":
      return 11;
    case "barangay":
      return 13;
  }
}

export function shortAreaName(name: string): string {
  return name
    .replace(/\s*\(Not a Province\)/i, "")
    .replace(/^Region\s+[IVXLC-]+[AB]?\s*\((.+)\)$/i, "$1")
    .replace(/^.+\(([A-Z]{2,6})\)$/i, "$1")
    .replace(/^NCR, City of Manila, First District/i, "Manila")
    .replace(/^NCR, (\w+) District/i, "NCR $1")
    .replace(/^City of /i, "")
    .replace(/\s+Region$/i, "");
}

export function featureBbox(feature: AtlasFeature): [number, number, number, number] {
  const [[west, south], [east, north]] = geoBounds(
    feature as unknown as GeoPermissibleObjects,
  );
  return [west, south, east, north];
}

export function collectionBbox(
  collection: AtlasFeatureCollection,
): [number, number, number, number] {
  const [[west, south], [east, north]] = geoBounds(
    collection as unknown as GeoPermissibleObjects,
  );
  return [west, south, east, north];
}

export function featureCentroid(feature: AtlasFeature): [number, number] {
  const [longitude, latitude] = geoCentroid(
    feature as unknown as GeoPermissibleObjects,
  );
  return [longitude, latitude];
}

function ringContains(
  ring: number[][],
  longitude: number,
  latitude: number,
): boolean {
  let inside = false;
  for (let index = 0, previous = ring.length - 1; index < ring.length; previous = index++) {
    const [currentLng, currentLat] = ring[index];
    const [previousLng, previousLat] = ring[previous];
    const crosses =
      currentLat > latitude !== previousLat > latitude &&
      longitude <
        ((previousLng - currentLng) * (latitude - currentLat)) /
          (previousLat - currentLat) +
          currentLng;
    if (crosses) inside = !inside;
  }
  return inside;
}

/** Test a facility coordinate against a boundary, including polygon holes. */
export function featureContainsPoint(
  feature: AtlasFeature,
  longitude: number,
  latitude: number,
): boolean {
  const polygons =
    feature.geometry.type === "Polygon"
      ? [feature.geometry.coordinates as number[][][]]
      : feature.geometry.type === "MultiPolygon"
        ? (feature.geometry.coordinates as number[][][][])
        : [];
  for (const polygon of polygons) {
    const [outer, ...holes] = polygon;
    if (!outer || !ringContains(outer, longitude, latitude)) continue;
    if (holes.some((hole) => ringContains(hole, longitude, latitude))) continue;
    return true;
  }
  return false;
}

function pointSegmentDistanceSquared(
  longitude: number,
  latitude: number,
  startLng: number,
  startLat: number,
  endLng: number,
  endLat: number,
): number {
  const dx = endLng - startLng;
  const dy = endLat - startLat;
  const lengthSquared = dx * dx + dy * dy;
  const t =
    lengthSquared === 0
      ? 0
      : Math.max(
          0,
          Math.min(
            1,
            ((longitude - startLng) * dx + (latitude - startLat) * dy) /
              lengthSquared,
          ),
        );
  const closestLng = startLng + t * dx;
  const closestLat = startLat + t * dy;
  const offsetLng = longitude - closestLng;
  const offsetLat = latitude - closestLat;
  return offsetLng * offsetLng + offsetLat * offsetLat;
}

function featureDistanceSquared(
  feature: AtlasFeature,
  longitude: number,
  latitude: number,
): number {
  const polygons =
    feature.geometry.type === "Polygon"
      ? [feature.geometry.coordinates as number[][][]]
      : feature.geometry.type === "MultiPolygon"
        ? (feature.geometry.coordinates as number[][][][])
        : [];
  let best = Infinity;
  for (const polygon of polygons) {
    for (const ring of polygon) {
      for (let index = 1; index < ring.length; index += 1) {
        const [startLng, startLat] = ring[index - 1];
        const [endLng, endLat] = ring[index];
        const distance = pointSegmentDistanceSquared(
          longitude,
          latitude,
          startLng,
          startLat,
          endLng,
          endLat,
        );
        if (distance < best) best = distance;
      }
    }
  }
  return best;
}

/**
 * Find the boundary under a coordinate, or the nearest coastal boundary when a
 * grid-cell cluster centre lands just offshore. Distance is in degrees, which
 * is precise enough at Philippine latitudes for a click target.
 */
export function nearestFeature(
  features: AtlasFeature[],
  longitude: number,
  latitude: number,
  maxDistance = 0.75,
): AtlasFeature | null {
  let nearest: AtlasFeature | null = null;
  let best = maxDistance * maxDistance;
  for (const feature of features) {
    if (featureContainsPoint(feature, longitude, latitude)) return feature;
    const distance = featureDistanceSquared(feature, longitude, latitude);
    if (distance < best) {
      best = distance;
      nearest = feature;
    }
  }
  return nearest;
}

/** Turn a selected boundary feature into the same shape as an index area. */
export function featureArea(feature: AtlasFeature): AtlasArea {
  const bounds = featureBbox(feature);
  return {
    id: feature.properties.id,
    name: feature.properties.name,
    parent: feature.properties.parent ?? null,
    c: [(bounds[0] + bounds[2]) / 2, (bounds[1] + bounds[3]) / 2],
    b: bounds,
    level: "barangay",
    area: feature.properties.area,
  };
}

export function makeProjection(collection: AtlasFeatureCollection): GeoProjection {
  return geoMercator().fitExtent(
    [
      [20, 20],
      [780, 980],
    ],
    collection as unknown as GeoPermissibleObjects,
  );
}

export function makePath(projection: GeoProjection) {
  const generator = geoPath(projection);
  return (feature: AtlasFeature): string => generator(feature as unknown as GeoPermissibleObjects) ?? "";
}
