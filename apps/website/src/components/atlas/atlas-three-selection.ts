import * as THREE from "three";

import { shortAreaName, type AtlasFeatureCollection } from "@/lib/atlas";

import {
  disposeObject,
  lineGeometry,
  outlinePositions,
  projectLngLat,
  SELECTED_OUTLINE,
  type AtlasRange,
} from "./atlas-three-geometry";

export function updateTooltip(
  tooltip: HTMLDivElement,
  ranges: AtlasRange[],
  index: number,
  depth: number,
): THREE.Vector3 | null {
  const range = ranges[index];
  if (index < 0 || !range) {
    tooltip.style.opacity = "0";
    return null;
  }
  tooltip.textContent = shortAreaName(range.name);
  const point = projectLngLat(range.center[0], range.center[1]);
  tooltip.style.opacity = "1";
  return new THREE.Vector3(point.x, point.y, depth + 0.02);
}

export function buildSelectedOutline(
  features: AtlasFeatureCollection | null,
  selectedId: string | null,
  depth: number,
  group: THREE.Group,
): THREE.Group | null {
  if (!selectedId) return null;
  const feature = features?.features.find((item) => item.properties.id === selectedId);
  if (!feature) return null;
  const outline = new THREE.Group();
  outline.add(
    new THREE.LineSegments(
      lineGeometry(outlinePositions(feature, depth + 0.002)),
      new THREE.LineBasicMaterial({ color: SELECTED_OUTLINE, transparent: true, opacity: 1 }),
    ),
  );
  group.add(outline);
  return outline;
}

export function clearSelectedOutline(
  outline: THREE.Object3D | null,
): null {
  if (outline) disposeObject(outline);
  return null;
}
