import * as THREE from "three";

import type { AtlasFeature } from "@/lib/atlas";
import { THREE_COLORS } from "@/lib/atlas-colors";

/**
 * The reference atlas renders its 3D view with an equirectangular projection
 * centred on the Philippines. `cos(12°)` keeps the archipelago from stretching
 * east to west at this latitude; it is deliberately not a Mercator projection.
 */
export const PROJECTION_SCALE = Math.cos((12 * Math.PI) / 180);

export function projectLngLat(longitude: number, latitude: number): THREE.Vector3 {
  return new THREE.Vector3((longitude - 122) * PROJECTION_SCALE, latitude - 12, 0);
}

export const COUNTRY_BOX: [number, number, number, number] = [116.9, 4.6, 126.6, 21.1];

export const HOVER_COLOR = new THREE.Color(THREE_COLORS.hover);
export const SELECTED_FROM = new THREE.Color(THREE_COLORS.selectedFrom);
export const SELECTED_TO = new THREE.Color(THREE_COLORS.selectedTo);
export const SELECTED_OUTLINE = THREE_COLORS.selectedOutline;
export const OUTLINE_COLOR = THREE_COLORS.outline;
export const CONTEXT_FILL = THREE_COLORS.contextFill;
export const CONTEXT_LINE = THREE_COLORS.contextLine;

export type AtlasSceneMarker = {
  id: string;
  longitude: number;
  latitude: number;
  color: string;
  /** Relative size multiplier, used for facility clusters. */
  weight?: number;
};

export type AtlasSceneCallbacks = {
  onSelect?: (id: string) => void;
  onMarker?: (id: string) => void;
  onHover?: (id: string | null) => void;
  onError?: () => void;
};

export type AtlasRange = {
  id: string;
  name: string;
  /** First triangle index in the merged, non-indexed geometry. */
  start: number;
  /** Number of triangles. */
  count: number;
  /** First vertex index. */
  vStart: number;
  /** Number of vertices. */
  vCount: number;
  base: THREE.Color;
  center: [number, number];
  area: number;
};

export type AtlasGeometryEntry = {
  merged: THREE.BufferGeometry;
  outline: THREE.BufferGeometry | null;
  ranges: AtlasRange[];
  depth: number;
  colorFor: (id: string, index: number) => string;
};

export type PolygonCoordinates = number[][][][];

export function polygonsOf(feature: AtlasFeature): PolygonCoordinates {
  const geometry = feature.geometry;
  if (geometry.type === "Polygon") {
    return [geometry.coordinates as number[][][]];
  }
  if (geometry.type === "MultiPolygon") {
    return geometry.coordinates as PolygonCoordinates;
  }
  return [];
}

export function shapesOf(feature: AtlasFeature): THREE.Shape[] {
  const shapes: THREE.Shape[] = [];
  for (const polygon of polygonsOf(feature)) {
    const [outer, ...holes] = polygon;
    if (!outer || outer.length < 4) continue;
    const points = outer.map(([longitude, latitude]) => {
      const point = projectLngLat(longitude, latitude);
      return new THREE.Vector2(point.x, point.y);
    });
    const shape = new THREE.Shape(points);
    for (const hole of holes) {
      if (hole.length < 4) continue;
      const path = new THREE.Path(
        hole.map(([longitude, latitude]) => {
          const point = projectLngLat(longitude, latitude);
          return new THREE.Vector2(point.x, point.y);
        }),
      );
      shape.holes.push(path);
    }
    shapes.push(shape);
  }
  return shapes;
}

export function outlinePositions(feature: AtlasFeature, z: number): number[] {
  const positions: number[] = [];
  for (const polygon of polygonsOf(feature)) {
    for (const ring of polygon) {
      for (let index = 0; index < ring.length - 1; index += 1) {
        const [longitude, latitude] = ring[index];
        const [nextLongitude, nextLatitude] = ring[index + 1];
        const start = projectLngLat(longitude, latitude);
        const end = projectLngLat(nextLongitude, nextLatitude);
        positions.push(start.x, start.y, z, end.x, end.y, z);
      }
    }
  }
  return positions;
}

export function lineGeometry(positions: number[]): THREE.BufferGeometry {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  return geometry;
}

export function disposeObject(object: THREE.Object3D): void {
  object.traverse((child) => {
    const mesh = child as THREE.Mesh;
    mesh.geometry?.dispose();
    disposeMaterial(mesh.material);
  });
  object.parent?.remove(object);
}

export function disposeMaterial(material: THREE.Material | THREE.Material[] | undefined): void {
  if (Array.isArray(material)) {
    material.forEach((entry) => entry.dispose());
  } else {
    material?.dispose();
  }
}

export function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

