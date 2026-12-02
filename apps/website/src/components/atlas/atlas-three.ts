import * as THREE from "three";
import { WebGPURenderer } from "three/webgpu";
import { OrbitControls } from "three/examples/jsm/controls/OrbitControls.js";
import { mergeGeometries } from "three/examples/jsm/utils/BufferGeometryUtils.js";

import {
  atlasShade,
  featureCentroid,
  shortAreaName,
  type AtlasFeature,
  type AtlasFeatureCollection,
} from "@/lib/atlas";

/**
 * The reference atlas renders its 3D view with an equirectangular projection
 * centred on the Philippines. `cos(12°)` keeps the archipelago from stretching
 * east to west at this latitude; it is deliberately not a Mercator projection.
 */
const PROJECTION_SCALE = Math.cos((12 * Math.PI) / 180);

export function projectLngLat(longitude: number, latitude: number): THREE.Vector3 {
  return new THREE.Vector3((longitude - 122) * PROJECTION_SCALE, latitude - 12, 0);
}

export const COUNTRY_BOX: [number, number, number, number] = [116.9, 4.6, 126.6, 21.1];

const HOVER_COLOR = new THREE.Color("#8fb4fb");
const SELECTED_FROM = new THREE.Color("#1C64F2");
const SELECTED_TO = new THREE.Color("#004072");
const SELECTED_OUTLINE = 0x004072;
const OUTLINE_COLOR = 0x1c64f2;
const CONTEXT_FILL = 0xeef3fb;
const CONTEXT_LINE = 0xb9d3f2;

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

type AtlasRange = {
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

type AtlasGeometryEntry = {
  merged: THREE.BufferGeometry;
  outline: THREE.BufferGeometry | null;
  ranges: AtlasRange[];
  depth: number;
  colorFor: (id: string, index: number) => string;
};

type PolygonCoordinates = number[][][][];

function polygonsOf(feature: AtlasFeature): PolygonCoordinates {
  const geometry = feature.geometry;
  if (geometry.type === "Polygon") {
    return [geometry.coordinates as number[][][]];
  }
  if (geometry.type === "MultiPolygon") {
    return geometry.coordinates as PolygonCoordinates;
  }
  return [];
}

function shapesOf(feature: AtlasFeature): THREE.Shape[] {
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

function outlinePositions(feature: AtlasFeature, z: number): number[] {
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

function lineGeometry(positions: number[]): THREE.BufferGeometry {
  const geometry = new THREE.BufferGeometry();
  geometry.setAttribute("position", new THREE.Float32BufferAttribute(positions, 3));
  return geometry;
}

function disposeObject(object: THREE.Object3D): void {
  object.traverse((child) => {
    const mesh = child as THREE.Mesh;
    mesh.geometry?.dispose();
    disposeMaterial(mesh.material);
  });
  object.parent?.remove(object);
}

function disposeMaterial(material: THREE.Material | THREE.Material[] | undefined): void {
  if (Array.isArray(material)) {
    material.forEach((entry) => entry.dispose());
  } else {
    material?.dispose();
  }
}

function prefersReducedMotion(): boolean {
  return (
    typeof window !== "undefined" &&
    window.matchMedia("(prefers-reduced-motion: reduce)").matches
  );
}

export class AtlasRenderer {
  private readonly container: HTMLElement;
  private readonly overlay: HTMLElement;
  private readonly callbacks: { current: AtlasSceneCallbacks };
  private readonly renderer: WebGPURenderer;
  private readonly scene = new THREE.Scene();
  private readonly camera: THREE.PerspectiveCamera;
  private readonly controls: OrbitControls;
  private readonly group = new THREE.Group();
  private readonly tooltip: HTMLDivElement;

  private mesh: THREE.Mesh | null = null;
  private lines: THREE.LineSegments | null = null;
  private ranges: AtlasRange[] = [];
  private selectedId: string | null = null;
  private hoverIndex = -1;
  private highlightIndex = -1;
  private selectedOutline: THREE.Object3D | null = null;

  private markerMesh: THREE.InstancedMesh | null = null;
  private markerRing: THREE.InstancedMesh | null = null;
  private markerRingMaterial: THREE.MeshBasicMaterial | null = null;
  private markerIds: string[] = [];
  private markerPositions: { id: string; position: THREE.Vector3; scale: number }[] = [];
  private selectedMarkerHalo: THREE.Mesh | null = null;
  private selectedMarkerId: string | null = null;

  private depth = 0.12;
  private goalActive = false;
  private goalStartedAt = 0;
  private readonly goalPosition = new THREE.Vector3();
  private readonly goalTarget = new THREE.Vector3();
  private readonly goalFromPosition = new THREE.Vector3();
  private readonly goalFromTarget = new THREE.Vector3();

  private readonly raycaster = new THREE.Raycaster();
  private readonly pointer = new THREE.Vector2();
  private readonly clock = new THREE.Clock();
  private readonly projected = new THREE.Vector3();
  private pointerStart: [number, number] | null = null;

  private readonly resizeObserver: ResizeObserver;
  private readonly intersectionObserver: IntersectionObserver;
  private visible = true;
  private disposed = false;
  private needsRender = true;
  private lastWidth = 0;
  private lastHeight = 0;
  private lastPulseAt = 0;
  private pulseUntil = 0;
  private readonly geometryCache = new Map<AtlasFeatureCollection, AtlasGeometryEntry>();
  private static readonly GEOMETRY_CACHE_LIMIT = 8;
  private static readonly PULSE_INTERVAL_SECONDS = 0.125;
  private static readonly GOAL_DURATION_MS = 650;
  private readonly reduceMotion = prefersReducedMotion();

  constructor(
    container: HTMLElement,
    overlay: HTMLElement,
    callbacks: { current: AtlasSceneCallbacks },
  ) {
    this.container = container;
    this.overlay = overlay;
    this.callbacks = callbacks;

    const lowPower =
      (navigator.hardwareConcurrency ?? 8) <= 4 ||
      window.matchMedia("(max-width: 640px)").matches;

    this.renderer = new WebGPURenderer({
      antialias: !lowPower,
      alpha: true,
      powerPreference: "high-performance",
    });
    // WebGPU is the primary backend; three.js transparently falls back to
    // WebGL 2 when `navigator.gpu` or the adapter is unavailable.
    this.renderer.setPixelRatio(
      Math.min(window.devicePixelRatio, lowPower ? 1 : 1.75),
    );
    this.lastWidth = container.clientWidth;
    this.lastHeight = container.clientHeight;
    this.renderer.setSize(this.lastWidth, this.lastHeight, false);
    this.renderer.setClearColor(0, 0);
    this.renderer.domElement.style.width = "100%";
    this.renderer.domElement.style.height = "100%";
    this.renderer.domElement.style.outline = "none";
    this.renderer.domElement.style.touchAction = "none";
    container.appendChild(this.renderer.domElement);

    this.scene.fog = new THREE.Fog(0xf8f8fc, 34, 80);

    this.camera = new THREE.PerspectiveCamera(
      32,
      container.clientWidth / container.clientHeight,
      0.01,
      200,
    );
    this.camera.up.set(0, 0, 1);
    this.camera.position.set(0, -14, 30);

    this.controls = new OrbitControls(this.camera, this.renderer.domElement);
    this.controls.enableDamping = true;
    this.controls.dampingFactor = 0.08;
    // A map drag should translate the map across its plane, not orbit the
    // camera through Z. Keep rotation on the right button and pan on the left.
    this.controls.screenSpacePanning = false;
    this.controls.mouseButtons = {
      LEFT: THREE.MOUSE.PAN,
      MIDDLE: THREE.MOUSE.DOLLY,
      RIGHT: THREE.MOUSE.ROTATE,
    };
    this.controls.touches = {
      ONE: THREE.TOUCH.PAN,
      TWO: THREE.TOUCH.DOLLY_PAN,
    };
    this.controls.maxPolarAngle = Math.PI / 2.6;
    this.controls.minDistance = 0.08;
    this.controls.maxDistance = 60;
    this.controls.zoomSpeed = 1.1;

    this.scene.add(new THREE.AmbientLight(0xffffff, 1.9));
    const key = new THREE.DirectionalLight(0xffffff, 1.1);
    key.position.set(-6, -10, 18);
    this.scene.add(key);
    const fill = new THREE.DirectionalLight(0x9cc0ff, 0.5);
    fill.position.set(10, 12, 6);
    this.scene.add(fill);
    this.scene.add(this.group);

    this.tooltip = document.createElement("div");
    this.tooltip.className =
      "pointer-events-none absolute left-0 top-0 z-10 whitespace-nowrap border border-[#0038a8]/30 bg-white px-3 py-1 font-ui text-[12.5px] font-semibold text-[#00226e] opacity-0 shadow-[4px_4px_0_0_rgba(0,56,168,0.18)] transition-opacity duration-150";
    overlay.appendChild(this.tooltip);

    this.renderer.domElement.addEventListener("pointermove", this.handlePointerMove);
    this.renderer.domElement.addEventListener("pointerdown", this.handlePointerDown);
    this.renderer.domElement.addEventListener("pointerup", this.handlePointerUp);
    this.renderer.domElement.addEventListener("pointerleave", this.handlePointerLeave);
    this.controls.addEventListener("start", this.handleControlStart);

    this.resizeObserver = new ResizeObserver(() => {
      const width = container.clientWidth;
      const height = container.clientHeight;
      if (width === 0 || height === 0) return;
      if (width === this.lastWidth && height === this.lastHeight) return;
      this.lastWidth = width;
      this.lastHeight = height;
      this.renderer.setSize(width, height, false);
      this.camera.aspect = width / height;
      this.camera.updateProjectionMatrix();
      this.needsRender = true;
    });
    this.resizeObserver.observe(container);

    this.intersectionObserver = new IntersectionObserver(([entry]) => {
      this.visible = entry?.isIntersecting ?? true;
      if (this.visible) this.needsRender = true;
    });
    this.intersectionObserver.observe(container);

    this.fit(COUNTRY_BOX);
    this.camera.position.copy(this.goalPosition).add(new THREE.Vector3(0, -8, 14));
    this.controls.target.copy(this.goalTarget);
    if (this.goalActive) {
      // The entrance starts from the raised camera above, not from the camera
      // position that `fit` saw.
      this.goalFromPosition.copy(this.camera.position);
      this.goalFromTarget.copy(this.controls.target);
      this.goalStartedAt = performance.now();
    }

    void this.renderer
      .init()
      .then(() => {
        if (this.disposed) return;
        const backend = this.renderer.backend as { isWebGPUBackend?: boolean };
        this.container.dataset.atlasBackend = backend.isWebGPUBackend
          ? "webgpu"
          : "webgl2";
        this.needsRender = true;
        this.renderer.setAnimationLoop(this.animate);
      })
      .catch((error: unknown) => {
        if (this.disposed) return;
        console.error("Atlas renderer initialization failed.", error);
        this.callbacks.current.onError?.();
      });
  }

  private handleControlStart = () => {
    this.goalActive = false;
  };

  private updatePointer(event: PointerEvent): void {
    const rect = this.renderer.domElement.getBoundingClientRect();
    this.pointer.set(
      ((event.clientX - rect.left) / rect.width) * 2 - 1,
      -((event.clientY - rect.top) / rect.height) * 2 + 1,
    );
    this.raycaster.setFromCamera(this.pointer, this.camera);
  }

  private rangeIndexForFace(faceIndex: number): number {
    let low = 0;
    let high = this.ranges.length - 1;
    while (low <= high) {
      const middle = (low + high) >> 1;
      const range = this.ranges[middle];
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

  private markerAtPointer(event: PointerEvent, radius = 14): { id: string } | null {
    const rect = this.renderer.domElement.getBoundingClientRect();
    const x = event.clientX - rect.left;
    const y = event.clientY - rect.top;
    let nearest: { id: string } | null = null;
    let best = radius;
    for (const marker of this.markerPositions) {
      this.projected.copy(marker.position).project(this.camera);
      if (this.projected.z > 1) continue;
      const screenX = (0.5 * this.projected.x + 0.5) * rect.width;
      const screenY = (-0.5 * this.projected.y + 0.5) * rect.height;
      const distance = Math.hypot(screenX - x, screenY - y);
      if (distance < best) {
        best = distance;
        nearest = marker;
      }
    }
    return nearest;
  }

  private handlePointerMove = (event: PointerEvent) => {
    if (!this.mesh) return;
    this.updatePointer(event);
    const hit = this.raycaster.intersectObject(this.mesh, false)[0];
    const next = hit && hit.faceIndex != null ? this.rangeIndexForFace(hit.faceIndex) : -1;
    let overMarker =
      this.markerMesh != null &&
      this.raycaster.intersectObject(this.markerMesh, false).length > 0;
    if (!overMarker && next < 0) {
      // The instanced discs are intentionally tiny; fall back to a small
      // screen-space radius so cluster dots remain easy to hit.
      overMarker = this.markerAtPointer(event) != null;
    }
    this.renderer.domElement.style.cursor = next >= 0 || overMarker ? "pointer" : "grab";
    if (next === this.hoverIndex) return;

    if (this.hoverIndex >= 0) {
      this.applyRangeColor(this.hoverIndex, this.rangeMode(this.hoverIndex));
    }
    this.hoverIndex = next;
    if (next >= 0) {
      this.applyRangeColor(next, this.rangeMode(next));
    }
    this.showTooltip(next);
    this.needsRender = true;
    this.callbacks.current.onHover?.(next >= 0 ? this.ranges[next].id : null);
  };

  private handlePointerDown = (event: PointerEvent) => {
    this.pointerStart = [event.clientX, event.clientY];
    this.goalActive = false;
  };

  private handlePointerUp = (event: PointerEvent) => {
    if (!this.pointerStart) return;
    const distance = Math.hypot(
      event.clientX - this.pointerStart[0],
      event.clientY - this.pointerStart[1],
    );
    this.pointerStart = null;
    if (distance > 5) return;

    this.updatePointer(event);
    if (this.markerMesh) {
      const hit = this.raycaster.intersectObject(this.markerMesh, false)[0];
      if (hit?.instanceId != null) {
        this.callbacks.current.onMarker?.(this.markerIds[hit.instanceId]);
        return;
      }
    }
    const nearMarker = this.markerAtPointer(event);
    if (nearMarker) {
      this.callbacks.current.onMarker?.(nearMarker.id);
      return;
    }
    if (this.hoverIndex >= 0) {
      this.callbacks.current.onSelect?.(this.ranges[this.hoverIndex].id);
    }
  };

  private handlePointerLeave = () => {
    if (this.hoverIndex >= 0) {
      this.applyRangeColor(this.hoverIndex, this.rangeMode(this.hoverIndex));
    }
    this.hoverIndex = -1;
    this.showTooltip(-1);
    this.needsRender = true;
    this.callbacks.current.onHover?.(null);
  };

  private rangeMode(index: number): "base" | "hover" | "selected" {
    const range = this.ranges[index];
    if (range.id === this.selectedId) return "selected";
    if (index === this.hoverIndex || index === this.highlightIndex) return "hover";
    return "base";
  }

  private applyRangeColor(index: number, mode: "base" | "hover" | "selected"): void {
    if (!this.mesh) return;
    const range = this.ranges[index];
    if (!range) return;
    const colors = this.mesh.geometry.getAttribute("color") as THREE.BufferAttribute;
    const normals = this.mesh.geometry.getAttribute("normal") as THREE.BufferAttribute;
    const positions = this.mesh.geometry.getAttribute("position") as THREE.BufferAttribute;

    let min = Infinity;
    let max = -Infinity;
    if (mode === "selected") {
      for (let vertex = range.vStart; vertex < range.vStart + range.vCount; vertex += 1) {
        const value = positions.getX(vertex) - positions.getY(vertex);
        if (value < min) min = value;
        if (value > max) max = value;
      }
    }

    const color = new THREE.Color();
    for (let vertex = range.vStart; vertex < range.vStart + range.vCount; vertex += 1) {
      const shade = normals.getZ(vertex) > 0.5 ? 1 : 0.8;
      let base = range.base;
      if (mode === "hover") {
        base = HOVER_COLOR;
      } else if (mode === "selected") {
        const value = positions.getX(vertex) - positions.getY(vertex);
        const t = max > min ? (value - min) / (max - min) : 0;
        base = color.copy(SELECTED_FROM).lerp(SELECTED_TO, t);
      }
      colors.setXYZ(vertex, base.r * shade, base.g * shade, base.b * shade);
    }
    colors.needsUpdate = true;
  }

  private refreshColors(): void {
    this.ranges.forEach((_, index) => {
      this.applyRangeColor(index, this.rangeMode(index));
    });
  }

  private showTooltip(index: number): void {
    if (index < 0 || !this.ranges[index]) {
      this.tooltip.style.opacity = "0";
      return;
    }
    const range = this.ranges[index];
    this.tooltip.textContent = shortAreaName(range.name);
    const point = projectLngLat(range.center[0], range.center[1]);
    this.tooltip.style.opacity = "1";
    this.tooltipPosition = new THREE.Vector3(point.x, point.y, this.depth + 0.02);
  }

  private tooltipPosition: THREE.Vector3 | null = null;

  private rebuildSelectedOutline(): void {
    if (this.selectedOutline) {
      disposeObject(this.selectedOutline);
      this.selectedOutline = null;
    }
    if (!this.selectedId) return;
    const feature = this.currentFeatures?.features.find(
      (item) => item.properties.id === this.selectedId,
    );
    if (!feature) return;
    const outline = new THREE.Group();
    const geometry = lineGeometry(outlinePositions(feature, this.depth + 0.002));
    outline.add(
      new THREE.LineSegments(
        geometry,
        new THREE.LineBasicMaterial({ color: SELECTED_OUTLINE, transparent: true, opacity: 1 }),
      ),
    );
    this.group.add(outline);
    this.selectedOutline = outline;
  }

  private currentFeatures: AtlasFeatureCollection | null = null;

  setData(
    collection: AtlasFeatureCollection | null,
    colorFor: (id: string, index: number) => string = atlasShade,
  ): void {
    this.detachMesh();
    if (this.selectedOutline) {
      disposeObject(this.selectedOutline);
      this.selectedOutline = null;
    }
    this.ranges = [];
    this.hoverIndex = -1;
    this.highlightIndex = -1;
    this.tooltip.style.opacity = "0";
    this.tooltipPosition = null;
    this.currentFeatures = collection;
    if (!collection || collection.features.length === 0) return;

    const cached = this.geometryCache.get(collection);
    if (cached && cached.colorFor === colorFor) {
      // Reuse the tessellated buffers when the same boundary collection is
      // drawn again (mode switch, back navigation, or a revisited area).
      // Selection and hover colours are rewritten below, so the cached copy
      // stays correct without rebuilding every polygon.
      this.geometryCache.delete(collection);
      this.geometryCache.set(collection, cached);
      this.depth = cached.depth;
      this.ranges = cached.ranges;
      this.attachMesh(cached.merged, cached.outline);
      this.refreshColors();
      this.rebuildSelectedOutline();
      this.needsRender = true;
      return;
    }
    if (cached) {
      this.geometryCache.delete(collection);
      cached.merged.dispose();
      cached.outline?.dispose();
    }

    let west = Infinity;
    let south = Infinity;
    let east = -Infinity;
    let north = -Infinity;
    for (const feature of collection.features) {
      for (const polygon of polygonsOf(feature)) {
        for (const [longitude, latitude] of polygon[0] ?? []) {
          if (longitude < west) west = longitude;
          if (longitude > east) east = longitude;
          if (latitude < south) south = latitude;
          if (latitude > north) north = latitude;
        }
      }
    }
    this.depth = Math.max(0.004, 0.012 * Math.max(east - west, north - south));

    const geometries: THREE.BufferGeometry[] = [];
    const ranges: AtlasRange[] = [];
    let triangleStart = 0;
    let vertexStart = 0;

    collection.features.forEach((feature, index) => {
      const shapes = shapesOf(feature);
      if (shapes.length === 0) return;
      const extruded = new THREE.ExtrudeGeometry(shapes, {
        depth: this.depth,
        bevelEnabled: false,
        curveSegments: 1,
      });
      const geometry = extruded.index ? extruded.toNonIndexed() : extruded;
      if (geometry !== extruded) extruded.dispose();
      geometry.deleteAttribute("uv");

      const count = geometry.getAttribute("position").count;
      const base = new THREE.Color(colorFor(feature.properties.id, index));
      const colors = new Float32Array(3 * count);
      const normals = geometry.getAttribute("normal");
      for (let vertex = 0; vertex < count; vertex += 1) {
        const shade = normals.getZ(vertex) > 0.5 ? 1 : 0.82;
        colors[3 * vertex] = base.r * shade;
        colors[3 * vertex + 1] = base.g * shade;
        colors[3 * vertex + 2] = base.b * shade;
      }
      geometry.setAttribute("color", new THREE.Float32BufferAttribute(colors, 3));

      geometries.push(geometry);
      ranges.push({
        id: feature.properties.id,
        name: feature.properties.name,
        start: triangleStart,
        count: count / 3,
        vStart: vertexStart,
        vCount: count,
        base,
        center: featureCentroid(feature),
        area: feature.properties.area ?? 0,
      });
      triangleStart += count / 3;
      vertexStart += count;
    });

    const merged = mergeGeometries(geometries, false);
    geometries.forEach((geometry) => geometry.dispose());
    if (!merged) return;

    const outlineGeometries = collection.features.map((feature) =>
      lineGeometry(outlinePositions(feature, this.depth + 0.0008)),
    );
    const mergedOutline = mergeGeometries(outlineGeometries, false);
    outlineGeometries.forEach((geometry) => geometry.dispose());

    this.attachMesh(merged, mergedOutline);
    this.ranges = ranges;
    this.cacheGeometry(collection, {
      merged,
      outline: mergedOutline,
      ranges,
      depth: this.depth,
      colorFor,
    });
    this.refreshColors();
    this.rebuildSelectedOutline();
    this.needsRender = true;

    if (this.reduceMotion) {
      this.mesh!.scale.z = 1;
      if (this.lines) this.lines.scale.z = 1;
      return;
    }
    this.mesh!.scale.z = 0.01;
    if (this.lines) this.lines.scale.z = 0.01;
    const started = performance.now();
    const rise = () => {
      if (this.disposed) return;
      const progress = Math.min(1, (performance.now() - started) / 700);
      const eased = 1 - Math.pow(1 - progress, 3);
      if (this.mesh) this.mesh.scale.z = eased;
      if (this.lines) this.lines.scale.z = eased;
      if (progress < 1) requestAnimationFrame(rise);
    };
    rise();
  }

  private detachMesh(): void {
    if (this.mesh) {
      disposeMaterial(this.mesh.material);
      this.group.remove(this.mesh);
      this.mesh = null;
    }
    if (this.lines) {
      disposeMaterial(this.lines.material);
      this.group.remove(this.lines);
      this.lines = null;
    }
  }

  private attachMesh(
    merged: THREE.BufferGeometry,
    outline: THREE.BufferGeometry | null,
  ): void {
    const mesh = new THREE.Mesh(
      merged,
      new THREE.MeshStandardMaterial({
        vertexColors: true,
        roughness: 0.85,
        metalness: 0,
      }),
    );
    this.group.add(mesh);
    this.mesh = mesh;

    if (outline) {
      const lines = new THREE.LineSegments(
        outline,
        new THREE.LineBasicMaterial({
          color: OUTLINE_COLOR,
          transparent: true,
          opacity: 0.55,
        }),
      );
      this.group.add(lines);
      this.lines = lines;
    }
  }

  private cacheGeometry(
    collection: AtlasFeatureCollection,
    entry: AtlasGeometryEntry,
  ): void {
    this.geometryCache.set(collection, entry);
    while (this.geometryCache.size > AtlasRenderer.GEOMETRY_CACHE_LIMIT) {
      const oldest = this.geometryCache.keys().next().value as
        | AtlasFeatureCollection
        | undefined;
      if (oldest === undefined || oldest === collection) break;
      const evicted = this.geometryCache.get(oldest);
      this.geometryCache.delete(oldest);
      evicted?.merged.dispose();
      evicted?.outline?.dispose();
    }
  }

  setContext(collection: AtlasFeatureCollection | null): void {
    if (this.contextGroup) {
      disposeObject(this.contextGroup);
      this.contextGroup = null;
    }
    if (!collection || collection.features.length === 0) return;
    const group = new THREE.Group();
    const shapes = collection.features.flatMap((feature) => shapesOf(feature));
    if (shapes.length > 0) {
      const fill = new THREE.Mesh(
        new THREE.ShapeGeometry(shapes),
        new THREE.MeshBasicMaterial({
          color: CONTEXT_FILL,
          transparent: true,
          opacity: 1,
        }),
      );
      group.add(fill);
    }
    const outlineGeometries = collection.features.map((feature) =>
      lineGeometry(outlinePositions(feature, 0.002)),
    );
    const mergedOutline = mergeGeometries(outlineGeometries, false);
    outlineGeometries.forEach((geometry) => geometry.dispose());
    if (mergedOutline) {
      group.add(
        new THREE.LineSegments(
          mergedOutline,
          new THREE.LineBasicMaterial({
            color: CONTEXT_LINE,
            transparent: true,
            opacity: 0.9,
          }),
        ),
      );
    }
    group.position.z = -0.005;
    this.group.add(group);
    this.contextGroup = group;
    this.needsRender = true;
  }

  private contextGroup: THREE.Group | null = null;

  setSelected(id: string | null): void {
    this.selectedId = id;
    this.refreshColors();
    this.rebuildSelectedOutline();
    this.needsRender = true;
  }

  setHighlight(id: string | null): void {
    const next = id ? this.ranges.findIndex((range) => range.id === id) : -1;
    if (next === this.highlightIndex) return;
    const previous = this.highlightIndex;
    this.highlightIndex = next;
    if (previous >= 0) this.applyRangeColor(previous, this.rangeMode(previous));
    if (next >= 0) this.applyRangeColor(next, this.rangeMode(next));
    this.showTooltip(next >= 0 ? next : this.hoverIndex);
    this.needsRender = true;
  }

  setMarkers(markers: AtlasSceneMarker[]): void {
    if (this.markerMesh) {
      disposeObject(this.markerMesh);
      this.markerMesh = null;
    }
    if (this.markerRing) {
      disposeObject(this.markerRing);
      this.markerRing = null;
      this.markerRingMaterial = null;
    }
    if (this.selectedMarkerHalo) {
      disposeObject(this.selectedMarkerHalo);
      this.selectedMarkerHalo = null;
    }
    this.markerIds = [];
    this.markerPositions = [];
    if (markers.length === 0) return;

    let span = 10;
    if (this.mesh) {
      this.mesh.geometry.computeBoundingBox();
      const box = this.mesh.geometry.boundingBox;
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

    markers.forEach((marker, index) => {
      const point = projectLngLat(marker.longitude, marker.latitude);
      const scale = baseScale * (marker.weight ?? 1);
      dummy.position.set(point.x, point.y, this.depth + scale);
      dummy.scale.set(scale, scale, 1.5 * scale);
      dummy.updateMatrix();
      discs.setMatrixAt(index, dummy.matrix);

      dummy.position.set(point.x, point.y, this.depth + 0.001);
      dummy.scale.set(scale, scale, scale);
      dummy.updateMatrix();
      rings.setMatrixAt(index, dummy.matrix);

      const color = new THREE.Color(marker.color);
      discs.setColorAt(index, color);
      rings.setColorAt(index, color);
      this.markerIds.push(marker.id);
      this.markerPositions.push({
        id: marker.id,
        position: new THREE.Vector3(point.x, point.y, this.depth + 0.002),
        scale,
      });
    });

    discs.instanceMatrix.needsUpdate = true;
    rings.instanceMatrix.needsUpdate = true;
    if (discs.instanceColor) discs.instanceColor.needsUpdate = true;
    if (rings.instanceColor) rings.instanceColor.needsUpdate = true;
    this.group.add(discs);
    this.group.add(rings);
    this.markerMesh = discs;
    this.markerRing = rings;
    this.markerRingMaterial = ringMaterial;
    // Pulse briefly when the marker set changes, then settle to a static ring.
    // This keeps the attention cue without a permanent animation loop.
    this.pulseUntil = performance.now() + 4000;
    this.updateSelectedMarkerHalo();
    this.needsRender = true;
  }

  setSelectedMarker(id: string | null): void {
    this.selectedMarkerId = id;
    this.updateSelectedMarkerHalo();
    this.needsRender = true;
  }

  private updateSelectedMarkerHalo(): void {
    if (this.selectedMarkerHalo) {
      disposeObject(this.selectedMarkerHalo);
      this.selectedMarkerHalo = null;
    }
    if (!this.selectedMarkerId) return;
    const marker = this.markerPositions.find((item) => item.id === this.selectedMarkerId);
    if (!marker) return;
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
    this.group.add(halo);
    this.selectedMarkerHalo = halo;
  }

  flyTo(box: [number, number, number, number]): void {
    this.fit(box);
  }

  private fit(box: [number, number, number, number]): void {
    const [west, south, east, north] = box;
    const start = projectLngLat(west, south);
    const end = projectLngLat(east, north);
    const centerX = (start.x + end.x) / 2;
    const centerY = (start.y + end.y) / 2;
    const width = Math.abs(end.x - start.x);
    const height = Math.abs(end.y - start.y);
    const aspect = this.container.clientWidth / this.container.clientHeight;
    const fov = (this.camera.fov * Math.PI) / 180;
    const distance =
      1.25 *
        Math.max(
          height / 2 / Math.tan(fov / 2),
          (width / 2 / Math.tan(fov / 2) / aspect) *
            (this.container.clientWidth > 900 ? 1.65 : 1.15),
        ) +
      0.05;
    const shift =
      this.container.clientWidth > 900
        ? // The atlas has panels on both sides. Offset by a constant fraction
          // of the visible world width so the map sits in the gap rather than
          // sliding further under the left panel as the bbox grows.
          0.11 * distance * Math.tan(fov / 2) * aspect
        : 0;
    this.goalTarget.set(centerX + shift, centerY, 0);
    this.goalPosition.set(
      centerX + shift,
      centerY - 0.40776045305957015 * distance,
      0.9130889403123083 * distance,
    );
    this.needsRender = true;
    if (this.reduceMotion) {
      this.camera.position.copy(this.goalPosition);
      this.controls.target.copy(this.goalTarget);
      this.controls.update();
      this.goalActive = false;
      return;
    }
    // Animate against wall-clock time rather than a fixed fraction per frame.
    // A low-end device drawing at 10 fps would otherwise take several seconds
    // to settle (and keep rendering the whole time); 650 ms is the same
    // duration at any frame rate.
    this.goalFromPosition.copy(this.camera.position);
    this.goalFromTarget.copy(this.controls.target);
    this.goalStartedAt = performance.now();
    this.goalActive = true;
  }

  private animate = () => {
    if (this.disposed) return;
    if (!this.visible) return;

    if (this.goalActive) {
      const progress = Math.min(
        1,
        (performance.now() - this.goalStartedAt) / AtlasRenderer.GOAL_DURATION_MS,
      );
      const eased = 1 - Math.pow(1 - progress, 3);
      this.camera.position.lerpVectors(this.goalFromPosition, this.goalPosition, eased);
      this.controls.target.lerpVectors(this.goalFromTarget, this.goalTarget, eased);
      if (progress >= 1) {
        this.camera.position.copy(this.goalPosition);
        this.controls.target.copy(this.goalTarget);
        this.goalActive = false;
      }
      this.needsRender = true;
    }
    if (this.controls.update()) this.needsRender = true;

    if (this.markerRingMaterial && !this.reduceMotion) {
      // The marker halo is decorative. Animate it briefly after the marker set
      // changes, then leave a static ring so an idle map stops rendering
      // altogether instead of running a continuous 60 fps pulse.
      const now = performance.now();
      if (now < this.pulseUntil) {
        const elapsed = this.clock.getElapsedTime();
        if (elapsed - this.lastPulseAt >= AtlasRenderer.PULSE_INTERVAL_SECONDS) {
          this.lastPulseAt = elapsed;
          this.markerRingMaterial.opacity = 0.25 + 0.25 * Math.sin(2.4 * elapsed);
          this.needsRender = true;
        }
      } else if (this.markerRingMaterial.opacity !== 0.35) {
        this.markerRingMaterial.opacity = 0.35;
        this.needsRender = true;
      }
    }

    // Reduced-motion users get a static marker ring, so skip frames when
    // neither the camera nor the data has changed.
    if (!this.needsRender) return;
    this.renderer.render(this.scene, this.camera);
    this.needsRender = false;

    if (this.tooltipPosition && this.hoverIndex >= 0) {
      this.projected.copy(this.tooltipPosition).project(this.camera);
      const x = (0.5 * this.projected.x + 0.5) * this.container.clientWidth;
      const y = (-(0.5 * this.projected.y) + 0.5) * this.container.clientHeight;
      this.tooltip.style.transform = `translate(-50%,-140%) translate(${x}px,${y}px)`;
    }
  };

  dispose(): void {
    this.disposed = true;
    this.renderer.setAnimationLoop(null);
    this.resizeObserver.disconnect();
    this.intersectionObserver.disconnect();
    this.controls.dispose();
    this.renderer.domElement.removeEventListener("pointermove", this.handlePointerMove);
    this.renderer.domElement.removeEventListener("pointerdown", this.handlePointerDown);
    this.renderer.domElement.removeEventListener("pointerup", this.handlePointerUp);
    this.renderer.domElement.removeEventListener("pointerleave", this.handlePointerLeave);
    this.controls.removeEventListener("start", this.handleControlStart);
    this.scene.traverse((object) => {
      const mesh = object as THREE.Mesh;
      mesh.geometry?.dispose();
      disposeMaterial(mesh.material);
    });
    this.geometryCache.forEach((entry) => {
      entry.merged.dispose();
      entry.outline?.dispose();
    });
    this.geometryCache.clear();
    this.tooltip.remove();
    this.renderer.dispose();
    this.renderer.domElement.remove();
  }
}
