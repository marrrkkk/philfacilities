import * as THREE from "three";

import type { AtlasFeatureCollection } from "@/lib/atlas";

import { disposeMaterial, type AtlasGeometryEntry } from "./atlas-three-geometry";

export function disposeSceneResources(
  scene: THREE.Scene,
  geometryCache: Map<AtlasFeatureCollection, AtlasGeometryEntry>,
  tooltip: HTMLElement,
): void {
  scene.traverse((object) => {
    const mesh = object as THREE.Mesh;
    mesh.geometry?.dispose();
    disposeMaterial(mesh.material);
  });
  geometryCache.forEach((entry) => {
    entry.merged.dispose();
    entry.outline?.dispose();
  });
  geometryCache.clear();
  tooltip.remove();
}
