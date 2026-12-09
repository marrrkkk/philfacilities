import * as THREE from "three";

import { projectLngLat, type AtlasSceneMarker } from "./atlas-three-geometry";

export type MarkerPosition = { id: string; position: THREE.Vector3; scale: number };

export type MarkerMeshes = {
  discs: THREE.InstancedMesh;
  rings: THREE.InstancedMesh;
  ringMaterial: THREE.MeshBasicMaterial;
  markerIds: string[];
  markerPositions: MarkerPosition[];
};

export function buildMarkerMeshes(
  markers: AtlasSceneMarker[],
  mesh: THREE.Mesh | null,
  depth: number,
  group: THREE.Group,
): MarkerMeshes | null {
  if (markers.length === 0) return null;

  let span = 10;
  if (mesh) {
    mesh.geometry.computeBoundingBox();
    const box = mesh.geometry.boundingBox;
    if (box) span = Math.max(box.max.x - box.min.x, box.max.y - box.min.y);
  }
  const baseScale = Math.max(0.0008, span * (markers.length > 400 ? 0.0012 : 0.0018));

  const discGeometry = new THREE.CylinderGeometry(1, 1, 1, 10);
  discGeometry.rotateX(Math.PI / 2);
  const ringGeometry = new THREE.RingGeometry(1.6, 2.1, 24);
  const discMaterial = new THREE.MeshBasicMaterial({ color: 0xffffff });
  const ringMaterial = new THREE.MeshBasicMaterial({
    color: 0xffffff,
    transparent: true,
    opacity: 0.4,
    side: THREE.DoubleSide,
    depthWrite: false,
  });
  const discs = new THREE.InstancedMesh(discGeometry, discMaterial, markers.length);
  const rings = new THREE.InstancedMesh(ringGeometry, ringMaterial, markers.length);
  const dummy = new THREE.Object3D();
  const markerIds: string[] = [];
  const markerPositions: MarkerPosition[] = [];

  markers.forEach((marker, index) => {
    const point = projectLngLat(marker.longitude, marker.latitude);
    const scale = baseScale * (marker.weight ?? 1);
    dummy.position.set(point.x, point.y, depth + scale);
    dummy.scale.set(scale, scale, 1.5 * scale);
    dummy.updateMatrix();
    discs.setMatrixAt(index, dummy.matrix);

    dummy.position.set(point.x, point.y, depth + 0.001);
    dummy.scale.set(scale, scale, scale);
    dummy.updateMatrix();
    rings.setMatrixAt(index, dummy.matrix);

    const color = new THREE.Color(marker.color);
    discs.setColorAt(index, color);
    rings.setColorAt(index, color);
    markerIds.push(marker.id);
    markerPositions.push({
      id: marker.id,
      position: new THREE.Vector3(point.x, point.y, depth + 0.002),
      scale,
    });
  });

  discs.instanceMatrix.needsUpdate = true;
  rings.instanceMatrix.needsUpdate = true;
  if (discs.instanceColor) discs.instanceColor.needsUpdate = true;
  if (rings.instanceColor) rings.instanceColor.needsUpdate = true;
  group.add(discs);
  group.add(rings);
  return { discs, rings, ringMaterial, markerIds, markerPositions };
}

export function createSelectedHalo(
  marker: MarkerPosition | undefined,
  group: THREE.Group,
): THREE.Mesh | null {
  if (!marker) return null;
  const halo = new THREE.Mesh(
    new THREE.RingGeometry(1.7, 2.35, 24),
    new THREE.MeshBasicMaterial({
      color: 0x0038a8,
      transparent: true,
      opacity: 0.9,
      side: THREE.DoubleSide,
      depthWrite: false,
    }),
  );
  halo.position.copy(marker.position);
  halo.scale.setScalar(marker.scale * 1.35);
  group.add(halo);
  return halo;
}
