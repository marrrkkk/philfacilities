"use client";

import { useEffect, useRef, useState } from "react";

import { MARKER_COLORS } from "@/components/atlas/atlas-map";
import {
  collectionBbox,
  featureBbox,
  featureContainsPoint,
  type AtlasFeature,
  type AtlasFeatureCollection,
  type AtlasMarker,
} from "@/lib/atlas";
import { SATELLITE_ATTRIBUTION, satelliteTileUrl } from "@/lib/map-style";

const TILE_SIZE = 256;
const MIN_ZOOM = 4;
const MAX_ZOOM = 18;
const PHILIPPINES: [number, number, number, number] = [116.4, 4.4, 126.7, 21.3];
const DEFAULT_CENTER: [number, number] = [122, 12.5];
// Keep several zoom levels so the parent-tile preview and the tiles you just
// left stay warm while panning or stepping through zoom levels.
const MAX_CACHED_TILES = 512;
const MAX_CONCURRENT_TILE_LOADS = 6;
const TILE_RETRY_MS = 20_000;
const VIEWPORT_REPORT_DELAY = 180;

type View = { x: number; y: number; zoom: number };
type Size = { width: number; height: number; dpr: number };
type Pointers = Map<number, { x: number; y: number }>;
export type SatelliteViewport = { bbox: string; zoom: number };

type Gesture =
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

type MapData = {
  features: AtlasFeatureCollection | null;
  context: AtlasFeatureCollection | null;
  selectedId: string | null;
  selectedFacilityId: string | null;
  markers: AtlasMarker[];
  showMarkers: boolean;
};

function clamp(value: number, minimum: number, maximum: number): number {
  return Math.min(maximum, Math.max(minimum, value));
}

function normX(longitude: number): number {
  return (longitude + 180) / 360;
}

function normY(latitude: number): number {
  const clamped = clamp(latitude, -85.05112878, 85.05112878);
  const radians = (clamped * Math.PI) / 180;
  return (
    (1 - Math.log(Math.tan(Math.PI / 4 + radians / 2)) / Math.PI) / 2
  );
}

function longitudeAt(x: number): number {
  return x * 360 - 180;
}

function latitudeAt(y: number): number {
  const n = Math.PI - 2 * Math.PI * y;
  return (180 / Math.PI) * Math.atan(0.5 * (Math.exp(n) - Math.exp(-n)));
}

function worldSize(zoom: number): number {
  return TILE_SIZE * 2 ** zoom;
}

function screenPoint(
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

function coordinateAt(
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
function clusterRadius(count: number): number {
  if (count >= 10000) return 40;
  if (count >= 1000) return 34;
  if (count >= 100) return 28;
  if (count >= 10) return 23;
  return 18;
}

function clusterFontSize(count: number): number {
  if (count >= 10000) return 12;
  if (count >= 1000) return 11;
  return 10;
}

function formatCount(count: number): string {
  return count.toLocaleString("en-US");
}

function isSoftPoint(marker: Extract<AtlasMarker, { kind: "point" }>): boolean {
  return marker.precision === "barangay_centroid" || marker.precision === "unknown";
}

function pointRadius(marker: Extract<AtlasMarker, { kind: "point" }>, selected: boolean): number {
  const base = isSoftPoint(marker) ? 8.5 : 6;
  return selected ? base + 2 : base;
}

function markerHitRadius(marker: AtlasMarker): number {
  if (marker.kind === "cluster") return clusterRadius(marker.count) + 4;
  return pointRadius(marker, false) + 6;
}

function markerLabel(marker: AtlasMarker): string {
  if (marker.kind === "cluster") return `${marker.label} · click to zoom in`;
  return marker.name;
}

function geometryPolygons(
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

function addFeaturePath(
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

function featureVisible(feature: AtlasFeature, view: View, size: Size): boolean {
  const [west, south, east, north] = featureBbox(feature);
  const topLeft = screenPoint(west, north, view, size);
  const bottomRight = screenPoint(east, south, view, size);
  return !(
    bottomRight.x < -80 ||
    topLeft.x > size.width + 80 ||
    bottomRight.y < -80 ||
    topLeft.y > size.height + 80
  );
}

export function SatelliteMap({
  features,
  context,
  selectedId,
  selectedFacilityId,
  markers,
  showMarkers,
  resetSignal,
  areaName,
  bounds,
  onSelect,
  onMarker,
  onViewportChange,
}: {
  features: AtlasFeatureCollection | null;
  context?: AtlasFeatureCollection | null;
  selectedId?: string | null;
  selectedFacilityId?: string | null;
  markers?: AtlasMarker[];
  showMarkers: boolean;
  resetSignal: number;
  areaName: string;
  bounds?: [number, number, number, number];
  onSelect?: (id: string) => void;
  onMarker?: (marker: AtlasMarker) => void;
  onViewportChange?: (viewport: SatelliteViewport) => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const canvasRef = useRef<HTMLCanvasElement>(null);
  const tooltipRef = useRef<HTMLDivElement>(null);
  const viewRef = useRef<View>({
    x: normX(DEFAULT_CENTER[0]),
    y: normY(DEFAULT_CENTER[1]),
    zoom: 5.2,
  });
  const boundsRef = useRef<[number, number, number, number] | null>(bounds ?? null);
  const sizeRef = useRef<Size>({ width: 0, height: 0, dpr: 1 });
  const dataRef = useRef<MapData>({
    features,
    context: context ?? null,
    selectedId: selectedId ?? null,
    selectedFacilityId: selectedFacilityId ?? null,
    markers: markers ?? [],
    showMarkers,
  });
  const callbacksRef = useRef({ onSelect, onMarker, onViewportChange });
  const pointersRef = useRef<Pointers>(new Map());
  const gestureRef = useRef<Gesture | null>(null);
  const hoverAreaRef = useRef<string | null>(null);
  const hoverMarkerRef = useRef<AtlasMarker | null>(null);
  const tilesRef = useRef(new Map<string, HTMLImageElement>());
  const loadingTilesRef = useRef(new Set<string>());
  const failedTilesRef = useRef(new Map<string, number>());
  const tileQueueRef = useRef<
    { z: number; x: number; y: number; key: string; priority: number }[]
  >([]);
  const activeTileLoadsRef = useRef(0);
  const disposedRef = useRef(false);
  const boundaryVersionRef = useRef(0);
  const boundaryDataRef = useRef<{
    features: AtlasFeatureCollection | null;
    context: AtlasFeatureCollection | null;
  }>({ features: null, context: null });
  const boundaryCacheRef = useRef<{
    key: string;
    canvas: HTMLCanvasElement;
  } | null>(null);
  const animationRef = useRef<number | null>(null);
  const drawFrameRef = useRef<number | null>(null);
  const viewportTimerRef = useRef<number | null>(null);
  const lastViewportRef = useRef<string | null>(null);
  const fittedRef = useRef(false);
  const fitKeyRef = useRef<string | null>(null);
  const tileErrorRef = useRef(false);
  const drawRef = useRef<() => void>(() => undefined);
  const [tileError, setTileError] = useState(false);

  useEffect(() => {
    if (
      boundaryDataRef.current.features !== features ||
      boundaryDataRef.current.context !== (context ?? null)
    ) {
      boundaryDataRef.current = { features, context: context ?? null };
      boundaryVersionRef.current += 1;
    }
    dataRef.current = {
      features,
      context: context ?? null,
      selectedId: selectedId ?? null,
      selectedFacilityId: selectedFacilityId ?? null,
      markers: markers ?? [],
      showMarkers,
    };
    callbacksRef.current = { onSelect, onMarker, onViewportChange };
  }, [
    features,
    context,
    selectedId,
    selectedFacilityId,
    markers,
    showMarkers,
    onSelect,
    onMarker,
    onViewportChange,
  ]);

  useEffect(() => {
    boundsRef.current = bounds ?? null;
  }, [bounds]);

  function requestDraw() {
    if (drawFrameRef.current != null) return;
    drawFrameRef.current = window.requestAnimationFrame(() => {
      drawFrameRef.current = null;
      drawRef.current();
    });
  }

  function cancelAnimation() {
    if (animationRef.current != null) {
      window.cancelAnimationFrame(animationRef.current);
      animationRef.current = null;
    }
  }

  function reportViewport() {
    const size = sizeRef.current;
    if (size.width <= 0 || size.height <= 0) return;
    const view = viewRef.current;
    const topLeft = coordinateAt(0, 0, view, size);
    const bottomRight = coordinateAt(size.width, size.height, view, size);
    const bbox: [number, number, number, number] = [
      topLeft.longitude,
      bottomRight.latitude,
      bottomRight.longitude,
      topLeft.latitude,
    ];
    if (
      !bbox.every(Number.isFinite) ||
      bbox[0] >= bbox[2] ||
      bbox[1] >= bbox[3]
    ) {
      return;
    }
    const zoom = clamp(Math.round(view.zoom), 0, 22);
    const signature = `${bbox.map((value) => value.toFixed(3)).join(",")}|${zoom}`;
    if (signature === lastViewportRef.current) return;
    lastViewportRef.current = signature;
    callbacksRef.current.onViewportChange?.({
      bbox: bbox.map((value) => value.toFixed(5)).join(","),
      zoom,
    });
  }

  function scheduleViewportReport(delay = VIEWPORT_REPORT_DELAY) {
    if (viewportTimerRef.current != null) {
      window.clearTimeout(viewportTimerRef.current);
    }
    viewportTimerRef.current = window.setTimeout(() => {
      viewportTimerRef.current = null;
      reportViewport();
    }, delay);
  }

  function setTileErrorState(next: boolean) {
    if (tileErrorRef.current === next) return;
    tileErrorRef.current = next;
    setTileError(next);
  }

  function animateTo(target: View, duration = 620) {
    cancelAnimation();
    const reduced =
      typeof window !== "undefined" &&
      window.matchMedia("(prefers-reduced-motion: reduce)").matches;
    if (duration <= 0 || reduced) {
      viewRef.current = target;
      requestDraw();
      scheduleViewportReport(0);
      return;
    }
    const start = { ...viewRef.current };
    const startedAt = performance.now();
    const step = (now: number) => {
      const progress = clamp((now - startedAt) / duration, 0, 1);
      const eased = 1 - (1 - progress) ** 3;
      viewRef.current = {
        x: start.x + (target.x - start.x) * eased,
        y: start.y + (target.y - start.y) * eased,
        zoom: start.zoom + (target.zoom - start.zoom) * eased,
      };
      drawRef.current();
      if (progress < 1) {
        animationRef.current = window.requestAnimationFrame(step);
      } else {
        animationRef.current = null;
        viewRef.current = target;
        requestDraw();
        scheduleViewportReport(60);
      }
    };
    animationRef.current = window.requestAnimationFrame(step);
  }

  function fitBounds(
    bounds: [number, number, number, number],
    animate = true,
  ) {
    const size = sizeRef.current;
    if (size.width <= 0 || size.height <= 0) return;
    const [west, south, east, north] = bounds;
    const desktop = size.width >= 768;
    const left = desktop ? 300 : 18;
    const right = desktop ? 440 : 18;
    const top = desktop ? 88 : 142;
    const bottom = desktop ? 54 : 74;
    const availableWidth = Math.max(120, size.width - left - right);
    const availableHeight = Math.max(120, size.height - top - bottom);

    const x1 = normX(west);
    const x2 = normX(east);
    const y1 = normY(north);
    const y2 = normY(south);
    const spanX = Math.max(1e-9, x2 - x1);
    const spanY = Math.max(1e-9, y2 - y1);
    const zoomX = Math.log2(availableWidth / (spanX * TILE_SIZE));
    const zoomY = Math.log2(availableHeight / (spanY * TILE_SIZE));
    const zoom = clamp(Math.min(zoomX, zoomY) - 0.06, MIN_ZOOM, MAX_ZOOM);

    const centerX = (x1 + x2) / 2;
    const centerY = (y1 + y2) / 2;
    const targetX = left + availableWidth / 2;
    const targetY = top + availableHeight / 2;
    const world = worldSize(zoom);
    animateTo(
      {
        x: centerX - (targetX - size.width / 2) / world,
        y: centerY - (targetY - size.height / 2) / world,
        zoom,
      },
      animate ? 680 : 0,
    );
  }

  function fitToData(data: MapData, animate = true, force = false) {
    if (!data.features || data.features.features.length === 0) {
      const target = boundsRef.current ?? PHILIPPINES;
      const key = `${data.selectedId ?? ""}|${target.join(",")}`;
      if (!force && fitKeyRef.current === key) return;
      fitKeyRef.current = key;
      fitBounds(target, animate);
      return;
    }
    const focus = data.selectedId
      ? data.features.features.find((item) => item.properties.id === data.selectedId)
      : null;
    const target = focus
      ? featureBbox(focus)
      : (boundsRef.current ?? collectionBbox(data.features));
    const key = `${data.selectedId ?? ""}|${target.join(",")}`;
    // The initial resize already framed this collection. Do not animate a
    // second fit (and fetch a second set of tiles) for the same target.
    if (!force && fitKeyRef.current === key) return;
    fitKeyRef.current = key;
    fitBounds(target, animate);
  }

  function touchTile(key: string, image: HTMLImageElement) {
    // Re-insert so Map insertion order acts as an LRU. Visible tiles stay warm
    // while older levels fall out of the cache.
    tilesRef.current.delete(key);
    tilesRef.current.set(key, image);
    while (tilesRef.current.size > MAX_CACHED_TILES) {
      const oldest = tilesRef.current.keys().next().value;
      if (oldest == null) break;
      tilesRef.current.delete(oldest);
    }
  }

  function pumpTileQueue() {
    if (disposedRef.current) return;
    while (
      activeTileLoadsRef.current < MAX_CONCURRENT_TILE_LOADS &&
      tileQueueRef.current.length > 0
    ) {
      tileQueueRef.current.sort((left, right) => left.priority - right.priority);
      const next = tileQueueRef.current.shift();
      if (!next) break;
      if (!loadingTilesRef.current.has(next.key)) continue;
      activeTileLoadsRef.current += 1;
      const image = new Image();
      image.decoding = "async";
      image.fetchPriority = "high";
      image.onload = () => {
        activeTileLoadsRef.current = Math.max(0, activeTileLoadsRef.current - 1);
        loadingTilesRef.current.delete(next.key);
        failedTilesRef.current.delete(next.key);
        if (image.naturalWidth > 0) {
          touchTile(next.key, image);
          setTileErrorState(false);
        }
        if (disposedRef.current) return;
        requestDraw();
        pumpTileQueue();
      };
      image.onerror = () => {
        activeTileLoadsRef.current = Math.max(0, activeTileLoadsRef.current - 1);
        loadingTilesRef.current.delete(next.key);
        failedTilesRef.current.set(next.key, Date.now());
        if (tilesRef.current.size === 0) setTileErrorState(true);
        if (disposedRef.current) return;
        requestDraw();
        pumpTileQueue();
      };
      image.src = satelliteTileUrl(next.z, next.x, next.y);
    }
  }

  function loadTile(z: number, x: number, y: number, priority = 0) {
    const key = `${z}/${x}/${y}`;
    if (tilesRef.current.has(key) || loadingTilesRef.current.has(key)) return;
    const failedAt = failedTilesRef.current.get(key);
    if (failedAt != null) {
      // A transient tile failure should not leave a permanent hole.
      if (Date.now() - failedAt < TILE_RETRY_MS) return;
      failedTilesRef.current.delete(key);
    }
    loadingTilesRef.current.add(key);
    tileQueueRef.current.push({ z, x, y, key, priority });
    pumpTileQueue();
  }

  function ancestorTile(z: number, x: number, y: number) {
    for (let delta = 1; delta <= 5 && z - delta >= 0; delta += 1) {
      const factor = 2 ** delta;
      const key = `${z - delta}/${Math.floor(x / factor)}/${Math.floor(y / factor)}`;
      const image = tilesRef.current.get(key);
      if (image) {
        touchTile(key, image);
        const sourceSize = TILE_SIZE / factor;
        return {
          image,
          sourceSize,
          sx: (x % factor) * sourceSize,
          sy: (y % factor) * sourceSize,
        };
      }
    }
    return null;
  }

  function ensurePreviewTile(z: number, x: number, y: number, priority = 0) {
    // Load a two-level ancestor first so the first paint is blurry imagery
    // rather than empty squares while the full-resolution tiles arrive.
    const delta = Math.min(2, z);
    if (delta <= 0) return;
    const factor = 2 ** delta;
    loadTile(
      z - delta,
      Math.floor(x / factor),
      Math.floor(y / factor),
      priority - 1,
    );
  }

  function drawTiles(
    context2d: CanvasRenderingContext2D,
    size: Size,
  ) {
    const view = viewRef.current;
    const z = clamp(Math.round(view.zoom), 0, MAX_ZOOM);
    const scale = 2 ** (view.zoom - z);
    const tileScreen = TILE_SIZE * scale;
    const tilesPerAxis = 2 ** z;
    const centerX = view.x * tilesPerAxis;
    const centerY = view.y * tilesPerAxis;
    const minX = Math.floor(centerX - size.width / 2 / tileScreen) - 1;
    const maxX = Math.floor(centerX + size.width / 2 / tileScreen) + 1;
    const minY = Math.max(0, Math.floor(centerY - size.height / 2 / tileScreen) - 1);
    const maxY = Math.min(
      tilesPerAxis - 1,
      Math.floor(centerY + size.height / 2 / tileScreen) + 1,
    );

    const visible: {
      x: number;
      y: number;
      left: number;
      top: number;
      key: string;
      distance: number;
    }[] = [];
    for (let x = minX; x <= maxX; x += 1) {
      const wrapped = ((x % tilesPerAxis) + tilesPerAxis) % tilesPerAxis;
      const left = (x - centerX) * tileScreen + size.width / 2;
      for (let y = minY; y <= maxY; y += 1) {
        visible.push({
          x: wrapped,
          y,
          left,
          top: (y - centerY) * tileScreen + size.height / 2,
          key: `${z}/${wrapped}/${y}`,
          distance: (x + 0.5 - centerX) ** 2 + (y + 0.5 - centerY) ** 2,
        });
      }
    }
    // Fill the middle of the viewport first. On a slow connection this puts
    // recognizable imagery where the user is looking instead of only at the
    // edges of the canvas.
    visible.sort((left, right) => left.distance - right.distance);

    for (const tile of visible) {
      const image = tilesRef.current.get(tile.key);
      if (image) {
        touchTile(tile.key, image);
        context2d.drawImage(
          image,
          tile.left,
          tile.top,
          tileScreen + 1,
          tileScreen + 1,
        );
        continue;
      }

      const ancestor = ancestorTile(z, tile.x, tile.y);
      if (ancestor) {
        context2d.drawImage(
          ancestor.image,
          ancestor.sx,
          ancestor.sy,
          ancestor.sourceSize,
          ancestor.sourceSize,
          tile.left,
          tile.top,
          tileScreen + 1,
          tileScreen + 1,
        );
      } else {
        context2d.fillStyle = "#0b1c2c";
        context2d.fillRect(tile.left, tile.top, tileScreen + 1, tileScreen + 1);
        ensurePreviewTile(z, tile.x, tile.y, tile.distance);
      }
      loadTile(z, tile.x, tile.y, tile.distance);
    }
  }

  function drawBoundaries(
    context2d: CanvasRenderingContext2D,
    collection: AtlasFeatureCollection | null,
    style: {
      fill: string;
      stroke: string;
      width: number;
      selectedId?: string | null;
      hoverId?: string | null;
      selectedFill?: string;
      selectedStroke?: string;
      hoverFill?: string;
      hoverStroke?: string;
    },
    size: Size,
  ) {
    if (!collection) return;
    const view = viewRef.current;
    for (const feature of collection.features) {
      if (!featureVisible(feature, view, size)) continue;
      const selected =
        style.selectedId != null && feature.properties.id === style.selectedId;
      const hovered = style.hoverId != null && feature.properties.id === style.hoverId;
      context2d.beginPath();
      addFeaturePath(context2d, feature, view, size);
      context2d.fillStyle = selected
        ? (style.selectedFill ?? style.fill)
        : hovered
          ? (style.hoverFill ?? style.fill)
          : style.fill;
      context2d.fill("evenodd");
      context2d.strokeStyle = selected
        ? (style.selectedStroke ?? style.stroke)
        : hovered
          ? (style.hoverStroke ?? style.stroke)
          : style.stroke;
      context2d.lineWidth = selected ? 2.6 : hovered ? 1.9 : style.width;
      context2d.stroke();
    }
  }

  function drawMarkers(
    context2d: CanvasRenderingContext2D,
    data: MapData,
    size: Size,
  ) {
    const view = viewRef.current;
    for (const marker of data.markers) {
      const point = screenPoint(marker.longitude, marker.latitude, view, size);
      if (
        point.x < -40 ||
        point.x > size.width + 40 ||
        point.y < -40 ||
        point.y > size.height + 40
      ) {
        continue;
      }
      if (marker.kind === "cluster") {
        const radius = clusterRadius(marker.count);
        const hovered = hoverMarkerRef.current === marker;
        context2d.beginPath();
        context2d.arc(point.x, point.y, radius, 0, Math.PI * 2);
        context2d.globalAlpha = 0.92;
        context2d.fillStyle = "#0038a8";
        context2d.fill();
        context2d.globalAlpha = 1;
        context2d.lineWidth = hovered ? 3 : 2;
        context2d.strokeStyle = hovered ? "#fcd116" : "#ffffff";
        context2d.stroke();
        context2d.fillStyle = "#ffffff";
        context2d.font = `700 ${clusterFontSize(marker.count)}px Arial, sans-serif`;
        context2d.textAlign = "center";
        context2d.textBaseline = "middle";
        context2d.fillText(formatCount(marker.count), point.x, point.y + 0.5);
        continue;
      }

      const selected = marker.id === data.selectedFacilityId;
      const soft = isSoftPoint(marker);
      const color = MARKER_COLORS[marker.facilityType] ?? "#1c64f2";
      const radius = pointRadius(marker, selected);
      context2d.globalAlpha = soft && !selected ? 0.68 : 1;
      context2d.beginPath();
      context2d.arc(point.x, point.y, radius, 0, Math.PI * 2);
      context2d.fillStyle = color;
      context2d.fill();
      context2d.globalAlpha = 1;
      context2d.lineWidth = selected ? 2.6 : 2;
      context2d.strokeStyle = selected ? "#fcd116" : "#ffffff";
      context2d.stroke();
    }
  }

  function draw() {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const context2d = canvas.getContext("2d");
    if (!context2d) return;
    const size = sizeRef.current;
    if (size.width <= 0 || size.height <= 0) return;

    context2d.setTransform(size.dpr, 0, 0, size.dpr, 0, 0);
    context2d.clearRect(0, 0, size.width, size.height);
    context2d.fillStyle = "#0b1c2c";
    context2d.fillRect(0, 0, size.width, size.height);

    drawTiles(context2d, size);

    const data = dataRef.current;
    const boundaryKey = [
      boundaryVersionRef.current,
      viewRef.current.x.toFixed(6),
      viewRef.current.y.toFixed(6),
      viewRef.current.zoom.toFixed(6),
      size.width,
      size.height,
      size.dpr,
      data.selectedId ?? "",
      hoverAreaRef.current ?? "",
    ].join("|");

    let cache = boundaryCacheRef.current;
    if (!cache || cache.key !== boundaryKey) {
      const canvas = cache?.canvas ?? document.createElement("canvas");
      canvas.width = Math.max(1, Math.round(size.width * size.dpr));
      canvas.height = Math.max(1, Math.round(size.height * size.dpr));
      const cacheContext = canvas.getContext("2d");
      if (cacheContext) {
        cacheContext.setTransform(size.dpr, 0, 0, size.dpr, 0, 0);
        cacheContext.clearRect(0, 0, size.width, size.height);
        drawBoundaries(
          cacheContext,
          data.context,
          {
            fill: "rgba(255, 255, 255, 0.035)",
            stroke: "rgba(196, 219, 246, 0.6)",
            width: 1,
          },
          size,
        );
        drawBoundaries(
          cacheContext,
          data.features,
          {
            fill: "rgba(0, 56, 168, 0.12)",
            stroke: "rgba(143, 180, 251, 0.92)",
            width: 1.25,
            selectedId: data.selectedId,
            hoverId: hoverAreaRef.current,
            selectedFill: "rgba(252, 209, 22, 0.24)",
            selectedStroke: "#fcd116",
            hoverFill: "rgba(143, 180, 251, 0.3)",
            hoverStroke: "#ffffff",
          },
          size,
        );
        cache = { key: boundaryKey, canvas };
        boundaryCacheRef.current = cache;
      } else {
        cache = null;
      }
    }

    if (cache) {
      context2d.drawImage(cache.canvas, 0, 0, size.width, size.height);
    } else {
      drawBoundaries(
        context2d,
        data.context,
        {
          fill: "rgba(255, 255, 255, 0.035)",
          stroke: "rgba(196, 219, 246, 0.6)",
          width: 1,
        },
        size,
      );
      drawBoundaries(
        context2d,
        data.features,
        {
          fill: "rgba(0, 56, 168, 0.12)",
          stroke: "rgba(143, 180, 251, 0.92)",
          width: 1.25,
          selectedId: data.selectedId,
          hoverId: hoverAreaRef.current,
          selectedFill: "rgba(252, 209, 22, 0.24)",
          selectedStroke: "#fcd116",
          hoverFill: "rgba(143, 180, 251, 0.3)",
          hoverStroke: "#ffffff",
        },
        size,
      );
    }
    if (data.showMarkers) drawMarkers(context2d, data, size);
  }

  useEffect(() => {
    drawRef.current = draw;
  });

  function markerAt(x: number, y: number): AtlasMarker | null {
    const data = dataRef.current;
    if (!data.showMarkers) return null;
    const size = sizeRef.current;
    for (let index = data.markers.length - 1; index >= 0; index -= 1) {
      const marker = data.markers[index];
      const point = screenPoint(marker.longitude, marker.latitude, viewRef.current, size);
      const radius = markerHitRadius(marker);
      if ((point.x - x) ** 2 + (point.y - y) ** 2 <= radius ** 2) return marker;
    }
    return null;
  }

  function areaAt(x: number, y: number): AtlasFeature | null {
    const data = dataRef.current;
    if (!data.features) return null;
    const coordinate = coordinateAt(x, y, viewRef.current, sizeRef.current);
    return (
      data.features.features.find((feature) =>
        featureContainsPoint(feature, coordinate.longitude, coordinate.latitude),
      ) ?? null
    );
  }

  function updateTooltip(
    x: number,
    y: number,
    marker: AtlasMarker | null,
    feature: AtlasFeature | null,
  ) {
    const tooltip = tooltipRef.current;
    if (!tooltip) return;
    const label = marker
      ? markerLabel(marker)
      : feature
        ? `${feature.properties.name.replace(/\s*\(Not a Province\)/i, "")} · click to drill down`
        : null;
    if (!label) {
      tooltip.style.display = "none";
      return;
    }
    tooltip.textContent = label;
    tooltip.style.display = "block";
    const size = sizeRef.current;
    const bounds = tooltip.getBoundingClientRect();
    tooltip.style.transform = `translate(${clamp(x + 14, 8, Math.max(8, size.width - bounds.width - 8))}px, ${clamp(y + 14, 8, Math.max(8, size.height - bounds.height - 8))}px)`;
  }

  function updateHover(x: number, y: number) {
    const marker = markerAt(x, y);
    const feature = marker ? null : areaAt(x, y);
    const canvas = canvasRef.current;
    if (canvas) {
      canvas.style.cursor = marker || feature ? "pointer" : "grab";
    }
    const nextArea = feature?.properties.id ?? null;
    if (nextArea !== hoverAreaRef.current || marker !== hoverMarkerRef.current) {
      hoverAreaRef.current = nextArea;
      hoverMarkerRef.current = marker;
      requestDraw();
    }
    updateTooltip(x, y, marker, feature);
  }

  function clearHover() {
    hoverAreaRef.current = null;
    hoverMarkerRef.current = null;
    if (tooltipRef.current) tooltipRef.current.style.display = "none";
    if (canvasRef.current) canvasRef.current.style.cursor = "grab";
    requestDraw();
  }

  function focusMarker(marker: AtlasMarker) {
    const size = sizeRef.current;
    if (size.width <= 0 || size.height <= 0) return;
    const desktop = size.width >= 768;
    const left = desktop ? 300 : 18;
    const right = desktop ? 440 : 18;
    const top = desktop ? 88 : 142;
    const bottom = desktop ? 54 : 74;
    const availableWidth = Math.max(120, size.width - left - right);
    const availableHeight = Math.max(120, size.height - top - bottom);
    const targetX = left + availableWidth / 2;
    const targetY = top + availableHeight / 2;
    const zoom = clamp(viewRef.current.zoom + 2, MIN_ZOOM, MAX_ZOOM);
    const world = worldSize(zoom);
    animateTo(
      {
        x: normX(marker.longitude) - (targetX - size.width / 2) / world,
        y: normY(marker.latitude) - (targetY - size.height / 2) / world,
        zoom,
      },
      520,
    );
  }

  function handleClick(x: number, y: number) {
    const marker = markerAt(x, y);
    if (marker) {
      // Count circles divide into smaller circles on zoom, like the retired
      // viewport map. A facility point still opens its record summary.
      if (marker.kind === "cluster") {
        focusMarker(marker);
        return;
      }
      callbacksRef.current.onMarker?.(marker);
      return;
    }
    const feature = areaAt(x, y);
    if (feature) callbacksRef.current.onSelect?.(feature.properties.id);
  }

  useEffect(() => {
    const container = containerRef.current;
    const canvas = canvasRef.current;
    if (!container || !canvas) return;
    // Nested handlers are hoisted above this guard in the type checker's view,
    // so bind the non-null element to a separately typed name.
    const surface: HTMLCanvasElement = canvas;
    const context2d = surface.getContext("2d");
    if (!context2d) return;
    disposedRef.current = false;

    function resize() {
      if (!container) return;
      const width = container.clientWidth;
      const height = container.clientHeight;
      const dpr = Math.min(window.devicePixelRatio || 1, 2);
      sizeRef.current = { width, height, dpr };
      surface.width = Math.max(1, Math.round(width * dpr));
      surface.height = Math.max(1, Math.round(height * dpr));
      surface.style.width = `${width}px`;
      surface.style.height = `${height}px`;
      if (!fittedRef.current) {
        if (dataRef.current.features) {
          fittedRef.current = true;
          fitToData(dataRef.current, false);
        } else {
          // Frame the selected area before the boundary index arrives so the
          // first tile request is already at the right zoom and centre.
          const target = boundsRef.current ?? PHILIPPINES;
          fitKeyRef.current = `${dataRef.current.selectedId ?? ""}|${target.join(",")}`;
          fitBounds(target, false);
        }
      }
      requestDraw();
      scheduleViewportReport(0);
    }

    function localPoint(event: PointerEvent): { x: number; y: number } {
      const rect = surface.getBoundingClientRect();
      return { x: event.clientX - rect.left, y: event.clientY - rect.top };
    }

    function startGesture() {
      const pointers = [...pointersRef.current.values()];
      if (pointers.length === 1) {
        const point = pointers[0];
        gestureRef.current = {
          mode: "pan",
          startX: point.x,
          startY: point.y,
          viewX: viewRef.current.x,
          viewY: viewRef.current.y,
          moved: false,
        };
      } else if (pointers.length >= 2) {
        const [first, second] = pointers;
        const midpoint = {
          x: (first.x + second.x) / 2,
          y: (first.y + second.y) / 2,
        };
        const coordinate = coordinateAt(
          midpoint.x,
          midpoint.y,
          viewRef.current,
          sizeRef.current,
        );
        gestureRef.current = {
          mode: "pinch",
          startDistance: Math.hypot(second.x - first.x, second.y - first.y),
          startZoom: viewRef.current.zoom,
          anchorX: normX(coordinate.longitude),
          anchorY: normY(coordinate.latitude),
        };
      }
    }

    function onPointerDown(event: PointerEvent) {
      if (event.button !== 0 && event.pointerType === "mouse") return;
      event.preventDefault();
      cancelAnimation();
      const point = localPoint(event);
      pointersRef.current.set(event.pointerId, point);
      surface.setPointerCapture(event.pointerId);
      startGesture();
      if (tooltipRef.current) tooltipRef.current.style.display = "none";
    }

    function onPointerMove(event: PointerEvent) {
      const point = localPoint(event);
      if (!pointersRef.current.has(event.pointerId)) {
        updateHover(point.x, point.y);
        return;
      }
      pointersRef.current.set(event.pointerId, point);
      const gesture = gestureRef.current;
      if (!gesture) return;

      if (gesture.mode === "pinch" && pointersRef.current.size >= 2) {
        const [first, second] = [...pointersRef.current.values()];
        const distance = Math.max(1, Math.hypot(second.x - first.x, second.y - first.y));
        const midpoint = {
          x: (first.x + second.x) / 2,
          y: (first.y + second.y) / 2,
        };
        const zoom = clamp(
          gesture.startZoom + Math.log2(distance / gesture.startDistance),
          MIN_ZOOM,
          MAX_ZOOM,
        );
        const world = worldSize(zoom);
        viewRef.current = {
          x: gesture.anchorX - (midpoint.x - sizeRef.current.width / 2) / world,
          y: gesture.anchorY - (midpoint.y - sizeRef.current.height / 2) / world,
          zoom,
        };
        requestDraw();
        return;
      }

      if (gesture.mode === "pan") {
        const dx = point.x - gesture.startX;
        const dy = point.y - gesture.startY;
        if (Math.abs(dx) + Math.abs(dy) > 5) gesture.moved = true;
        const world = worldSize(viewRef.current.zoom);
        viewRef.current = {
          x: gesture.viewX - dx / world,
          y: gesture.viewY - dy / world,
          zoom: viewRef.current.zoom,
        };
        requestDraw();
      }
    }

    function onPointerUp(event: PointerEvent) {
      const point = localPoint(event);
      const gesture = gestureRef.current;
      const wasSingle = pointersRef.current.size === 1;
      pointersRef.current.delete(event.pointerId);
      if (surface.hasPointerCapture(event.pointerId)) {
        surface.releasePointerCapture(event.pointerId);
      }
      if (wasSingle && gesture?.mode === "pan" && !gesture.moved) {
        handleClick(point.x, point.y);
      }
      if (pointersRef.current.size > 0) {
        startGesture();
      } else {
        gestureRef.current = null;
        updateHover(point.x, point.y);
      }
      scheduleViewportReport();
    }

    function onPointerCancel(event: PointerEvent) {
      pointersRef.current.delete(event.pointerId);
      if (surface.hasPointerCapture(event.pointerId)) {
        surface.releasePointerCapture(event.pointerId);
      }
      gestureRef.current = null;
      clearHover();
    }

    function onPointerLeave() {
      if (pointersRef.current.size === 0) clearHover();
    }

    function onWheel(event: WheelEvent) {
      event.preventDefault();
      cancelAnimation();
      const point = localPoint(event as unknown as PointerEvent);
      const coordinate = coordinateAt(
        point.x,
        point.y,
        viewRef.current,
        sizeRef.current,
      );
      const zoom = clamp(
        viewRef.current.zoom - event.deltaY * 0.0016,
        MIN_ZOOM,
        MAX_ZOOM,
      );
      const world = worldSize(zoom);
      viewRef.current = {
        x: normX(coordinate.longitude) - (point.x - sizeRef.current.width / 2) / world,
        y: normY(coordinate.latitude) - (point.y - sizeRef.current.height / 2) / world,
        zoom,
      };
      requestDraw();
      updateHover(point.x, point.y);
      scheduleViewportReport();
    }

    function onKeyDown(event: KeyboardEvent) {
      const step = event.shiftKey ? 220 : 90;
      const world = worldSize(viewRef.current.zoom);
      if (event.key === "ArrowLeft" || event.key === "ArrowRight") {
        event.preventDefault();
        viewRef.current.x += (event.key === "ArrowLeft" ? step : -step) / world;
        requestDraw();
        scheduleViewportReport();
      } else if (event.key === "ArrowUp" || event.key === "ArrowDown") {
        event.preventDefault();
        viewRef.current.y += (event.key === "ArrowUp" ? step : -step) / world;
        requestDraw();
        scheduleViewportReport();
      } else if (event.key === "+" || event.key === "=") {
        event.preventDefault();
        viewRef.current.zoom = clamp(viewRef.current.zoom + 0.5, MIN_ZOOM, MAX_ZOOM);
        requestDraw();
        scheduleViewportReport();
      } else if (event.key === "-" || event.key === "_") {
        event.preventDefault();
        viewRef.current.zoom = clamp(viewRef.current.zoom - 0.5, MIN_ZOOM, MAX_ZOOM);
        requestDraw();
        scheduleViewportReport();
      }
    }

    const observer = new ResizeObserver(resize);
    observer.observe(container);
    resize();
    surface.addEventListener("pointerdown", onPointerDown);
    surface.addEventListener("pointermove", onPointerMove);
    surface.addEventListener("pointerup", onPointerUp);
    surface.addEventListener("pointercancel", onPointerCancel);
    surface.addEventListener("pointerleave", onPointerLeave);
    surface.addEventListener("wheel", onWheel, { passive: false });
    surface.addEventListener("keydown", onKeyDown);

    return () => {
      disposedRef.current = true;
      tileQueueRef.current = [];
      activeTileLoadsRef.current = 0;
      observer.disconnect();
      surface.removeEventListener("pointerdown", onPointerDown);
      surface.removeEventListener("pointermove", onPointerMove);
      surface.removeEventListener("pointerup", onPointerUp);
      surface.removeEventListener("pointercancel", onPointerCancel);
      surface.removeEventListener("pointerleave", onPointerLeave);
      surface.removeEventListener("wheel", onWheel);
      surface.removeEventListener("keydown", onKeyDown);
      cancelAnimation();
      if (drawFrameRef.current != null) {
        window.cancelAnimationFrame(drawFrameRef.current);
        drawFrameRef.current = null;
      }
      if (viewportTimerRef.current != null) {
        window.clearTimeout(viewportTimerRef.current);
        viewportTimerRef.current = null;
      }
    };
    // The map owns its canvas lifecycle. Data and callbacks are read from refs
    // so panning never tears down the renderer.
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  useEffect(() => {
    // Warm the connection while the first tile request is still being built.
    let origin: string | null = null;
    try {
      origin = new URL(satelliteTileUrl(0, 0, 0)).origin;
    } catch {
      origin = null;
    }
    if (!origin) return;
    const links: HTMLLinkElement[] = [];
    for (const rel of ["preconnect", "dns-prefetch"]) {
      if (document.head.querySelector(`link[rel="${rel}"][href="${origin}"]`)) {
        continue;
      }
      const link = document.createElement("link");
      link.rel = rel;
      link.href = origin;
      document.head.appendChild(link);
      links.push(link);
    }
    return () => {
      for (const link of links) link.remove();
    };
  }, []);

  useEffect(() => {
    requestDraw();
  }, [features, context, selectedId, selectedFacilityId, markers, showMarkers]);

  useEffect(() => {
    if (!features || features.features.length === 0) return;
    const size = sizeRef.current;
    if (size.width <= 0 || size.height <= 0) return;
    // The first fit is immediate so the initial viewport loads one tile level,
    // not an animated sequence of intermediate levels.
    const animate = fittedRef.current;
    fittedRef.current = true;
    fitToData(dataRef.current, animate);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [features, selectedId, bounds]);

  useEffect(() => {
    if (!fittedRef.current) return;
    fitToData(dataRef.current, true, true);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resetSignal]);

  return (
    <div
      ref={containerRef}
      className="absolute inset-0 select-none overflow-hidden bg-[#0b1c2c]"
      data-satellite-map="true"
    >
      <canvas
        ref={canvasRef}
        className="absolute inset-0 h-full w-full touch-none outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#fcd116]"
        role="img"
        tabIndex={0}
        aria-label={`Satellite map of ${areaName}. Drag to pan, scroll or pinch to zoom, and click a boundary to drill down. The area list provides the same controls by keyboard.`}
      />
      <div
        ref={tooltipRef}
        aria-hidden="true"
        className="pointer-events-none absolute left-0 top-0 z-20 hidden max-w-[16rem] border border-[#d1d8e6] bg-white/95 px-2 py-1 font-ui text-xs font-semibold text-[#00226e] shadow-[3px_3px_0_0_rgba(0,56,168,0.18)] backdrop-blur"
      />
      <p className="pointer-events-none absolute left-1/2 top-40 z-10 w-max max-w-[calc(100%-2rem)] -translate-x-1/2 border border-white/20 bg-[#0a1a2b]/80 px-2 py-1 text-center font-ui text-[10px] leading-snug text-white/85 backdrop-blur md:top-3">
        {SATELLITE_ATTRIBUTION}
      </p>
      {tileError ? (
        <p className="pointer-events-none absolute left-1/2 top-52 z-10 w-max max-w-[calc(100%-2rem)] -translate-x-1/2 border border-[#9a6700] bg-[#fff8e1] px-2 py-1 text-center font-ui text-[11px] text-[#6b4a00] shadow md:top-40">
          Satellite imagery could not load. Boundaries and facilities are still shown.
        </p>
      ) : null}
    </div>
  );
}
