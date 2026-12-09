import { geoBounds, geoCentroid, geoMercator, geoPath } from "d3-geo";
import type { GeoPermissibleObjects, GeoProjection } from "d3-geo";
import type { Geometry } from "geojson";

import { env } from "@/lib/env";

import type {
  AtlasArea,
  AtlasFeature,
  AtlasFeatureCollection,
  AtlasIndex,
  AtlasLevel,
} from "./types";

const GEO_ROOT = `${env.basePath}/atlas/geo`;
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
