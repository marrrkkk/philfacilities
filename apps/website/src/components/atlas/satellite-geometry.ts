import {
  featureBbox,
  type AtlasFeature,
  type AtlasFeatureCollection,
  type AtlasMarker,
} from "@/lib/atlas";

export const TILE_SIZE = 256;
export const MIN_ZOOM = 4;
export const MAX_ZOOM = 18;
export const PHILIPPINES: [number, number, number, number] = [116.4, 4.4, 126.7, 21.3];
export const DEFAULT_CENTER: [number, number] = [122, 12.5];
// Keep several zoom levels so the parent-tile preview and the tiles you just
// left stay warm while panning or stepping through zoom levels. 384 256px
// images bound decoded memory at roughly 100 MB while still covering multiple
// viewports at a time.
export const MAX_CACHED_TILES = 384;
export const MAX_CONCURRENT_TILE_LOADS = 6;
export const TILE_RETRY_MS = 20_000;
export const VIEWPORT_REPORT_DELAY = 180;

export type View = { x: number; y: number; zoom: number };
export type Size = { width: number; height: number; dpr: number };
export type Pointers = Map<number, { x: number; y: number }>;
export type SatelliteViewport = { bbox: string; zoom: number };

export type Gesture =
  | {
      mode: "pan";
      startX: number;
      startY: number;
      viewX: number;
      viewY: number;
      moved: boolean;
    }
  | {
      mode: "pinch";
      startDistance: number;
      startZoom: number;
      anchorX: number;
      anchorY: number;
    };

export type MapData = {
  features: AtlasFeatureCollection | null;
  context: AtlasFeatureCollection | null;
  selectedId: string | null;
  selectedFacilityId: string | null;
  markers: AtlasMarker[];
  showMarkers: boolean;
};

export function clamp(value: number, minimum: number, maximum: number): number {
  return Math.min(maximum, Math.max(minimum, value));
}

export function normX(longitude: number): number {
  return (longitude + 180) / 360;
}

export function normY(latitude: number): number {
  const clamped = clamp(latitude, -85.05112878, 85.05112878);
  const radians = (clamped * Math.PI) / 180;
  return (
    (1 - Math.log(Math.tan(Math.PI / 4 + radians / 2)) / Math.PI) / 2
  );
}

export function longitudeAt(x: number): number {
  return x * 360 - 180;
}

export function latitudeAt(y: number): number {
  const n = Math.PI - 2 * Math.PI * y;
  return (180 / Math.PI) * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
}

export function worldSize(zoom: number): number {
  return TILE_SIZE * 2 ** zoom;
}

export function screenPoint(
  longitude: number,
  latitude: number,
  view: View,
  size: Size,
): { x: number; y: number } {
  const world = worldSize(view.zoom);
  return {
    x: (normX(longitude) - view.x) * world + size.width / 2,
    y: (normY(latitude) - view.y) * world + size.height / 2,
  };
}

export function coordinateAt(
  x: number,
  y: number,
  view: View,
  size: Size,
): { longitude: number; latitude: number } {
  const world = worldSize(view.zoom);
  return {
    longitude: longitudeAt(view.x + (x - size.width / 2) / world),
    latitude: latitudeAt(view.y + (y - size.height / 2) / world),
  };
}

/**
 * Match the retired map's count circles: large blue discs, white rims, and
 * full counts. They split into smaller circles as the viewport zooms in
 * because the API returns a fresh grid for the new viewport and zoom.
 */
export function clusterRadius(count: number): number {
  if (count >= 10000) return 40;
  if (count >= 1000) return 34;
  if (count >= 100) return 28;
  if (count >= 10) return 23;
  return 18;
}

export function clusterFontSize(count: number): number {
  if (count >= 10000) return 12;
  if (count >= 1000) return 11;
  return 10;
}

export function formatCount(count: number): string {
  return count.toLocaleString("en-US");
}

export function isSoftPoint(marker: Extract<AtlasMarker, { kind: "point" }>): boolean {
  return marker.precision === "barangay_centroid" || marker.precision === "unknown";
}

export function pointRadius(marker: Extract<AtlasMarker, { kind: "point" }>, selected: boolean): number {
  const base = isSoftPoint(marker) ? 8.5 : 6;
  return selected ? base + 2 : base;
}

export function markerHitRadius(marker: AtlasMarker): number {
  if (marker.kind === "cluster") return clusterRadius(marker.count) + 4;
  return pointRadius(marker, false) + 6;
}

export function markerLabel(marker: AtlasMarker): string {
  if (marker.kind === "cluster") return `${marker.label} · click to zoom in`;
  return marker.name;
}

export function geometryPolygons(
  feature: AtlasFeature,
): number[][][][] {
  if (feature.geometry.type === "Polygon") {
    return [feature.geometry.coordinates as number[][][]];
  }
  if (feature.geometry.type === "MultiPolygon") {
    return feature.geometry.coordinates as number[][][][];
  }
  return [];
}

export function addFeaturePath(
  context: CanvasRenderingContext2D,
  feature: AtlasFeature,
  view: View,
  size: Size,
): void {
  for (const polygon of geometryPolygons(feature)) {
    for (const ring of polygon) {
      ring.forEach(([longitude, latitude], index) => {
        const point = screenPoint(longitude, latitude, view, size);
        if (index === 0) context.moveTo(point.x, point.y);
        else context.lineTo(point.x, point.y);
      });
      context.closePath();
    }
  }
}

// Boundary collections are stable objects for the life of a view. Computing
// spherical bounds for every feature on every canvas frame is the most
// expensive part of panning a dense municipality, so memoise it.
const boundsCache = new WeakMap<AtlasFeature, [number, number, number, number]>();

function cachedBbox(feature: AtlasFeature): [number, number, number, number] {
  const cached = boundsCache.get(feature);
  if (cached) return cached;
  const bounds = featureBbox(feature);
  boundsCache.set(feature, bounds);
  return bounds;
}

export function featureVisible(feature: AtlasFeature, view: View, size: Size): boolean {
  const [west, south, east, north] = cachedBbox(feature);
  const topLeft = screenPoint(west, north, view, size);
  const bottomRight = screenPoint(east, south, view, size);
  return !(
    bottomRight.x < -80 ||
    topLeft.x > size.width + 80 ||
    bottomRight.y < -80 ||
    topLeft.y > size.height + 80
  );
}
