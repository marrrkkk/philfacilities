import type * as THREE from "three";

import type { AtlasRange } from "./atlas-three-geometry";
import type { MarkerPosition } from "./atlas-three-markers";

export function rangeIndexForFace(ranges: AtlasRange[], faceIndex: number): number {
  let low = 0;
  let high = ranges.length - 1;
  while (low <= high) {
    const middle = (low + high) >> 1;
    const range = ranges[middle];
    if (faceIndex < range.start) {
      high = middle - 1;
    } else if (faceIndex >= range.start + range.count) {
      low = middle + 1;
    } else {
      return middle;
    }
  }
  return -1;
}

export function markerAtPointer(
  event: PointerEvent,
  rect: DOMRect,
  camera: THREE.Camera,
  projected: THREE.Vector3,
  markers: MarkerPosition[],
  radius = 14,
): MarkerPosition | null {
  const x = event.clientX - rect.left;
  const y = event.clientY - rect.top;
  let nearest: MarkerPosition | null = null;
  let best = radius;
  for (const marker of markers) {
    projected.copy(marker.position).project(camera);
    if (projected.z > 1) continue;
    const screenX = (0.5 * projected.x + 0.5) * rect.width;
    const screenY = (-0.5 * projected.y + 0.5) * rect.height;
    const distance = Math.hypot(screenX - x, screenY - y);
    if (distance < best) {
      best = distance;
      nearest = marker;
    }
  }
  return nearest;
}
