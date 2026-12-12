"use client";

import { useEffect, useRef } from "react";

import {
  collectionBbox,
  featureBbox,
  type AtlasFeature,
  type AtlasFeatureCollection,
  type AtlasMarker,
} from "@/lib/atlas";
import { SATELLITE_ATTRIBUTION, satelliteTileUrl } from "@/lib/map-style";

import {
  areaAt as areaAtPoint,
  focusMarkerView,
  markerAt as markerAtPoint,
  updateTooltip as updateTooltipAt,
} from "./satellite-interaction";

export type { SatelliteViewport } from "./satellite-geometry";

import { useSatelliteTiles } from "./use-satellite-tiles";
import { fitBoundsView, viewportSnapshot } from "./satellite-view";

import { SATELLITE_COLORS, drawBoundaries, drawMarkers } from "./satellite-render";

import {
  MIN_ZOOM,
  MAX_ZOOM,
  PHILIPPINES,
  DEFAULT_CENTER,
  VIEWPORT_REPORT_DELAY,
  type View,
  type Size,
  type Pointers,
  type Gesture,
  type MapData,
  type SatelliteViewport,
  clamp,
  normX,
  normY,
  worldSize,
  coordinateAt,
} from "./satellite-geometry";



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
  const pinchRef = useRef(false);
  const hoverAreaRef = useRef<string | null>(null);
  const hoverMarkerRef = useRef<AtlasMarker | null>(null);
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
  const drawRef = useRef<() => void>(() => undefined);
  const {
    tileError,
    drawTiles,
    setDisposed,
    dispose: disposeTiles,
  } = useSatelliteTiles(() => drawRef.current());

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
    const snapshot = viewportSnapshot(viewRef.current, sizeRef.current);
    if (!snapshot || snapshot.signature === lastViewportRef.current) return;
    lastViewportRef.current = snapshot.signature;
    callbacksRef.current.onViewportChange?.({ bbox: snapshot.bbox, zoom: snapshot.zoom });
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

  function fitBounds(bounds: [number, number, number, number], animate = true) {
    const target = fitBoundsView(bounds, sizeRef.current);
    if (target) animateTo(target, animate ? 680 : 0);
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


  function draw() {
    const canvas = canvasRef.current;
    if (!canvas) return;
    const context2d = canvas.getContext("2d");
    if (!context2d) return;
    const size = sizeRef.current;
    if (size.width <= 0 || size.height <= 0) return;

    context2d.setTransform(size.dpr, 0, 0, size.dpr, 0, 0);
    context2d.clearRect(0, 0, size.width, size.height);
    context2d.fillStyle = SATELLITE_COLORS.ocean;
    context2d.fillRect(0, 0, size.width, size.height);

    drawTiles(context2d, size, viewRef.current);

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
          viewRef.current,
          cacheContext,
          data.context,
          {
            fill: SATELLITE_COLORS.contextFill,
            stroke: SATELLITE_COLORS.contextStroke,
            width: 1,
          },
          size,
        );
        drawBoundaries(
          viewRef.current,
          cacheContext,
          data.features,
          {
            fill: SATELLITE_COLORS.areaFill,
            stroke: SATELLITE_COLORS.areaStroke,
            width: 1.25,
            selectedId: data.selectedId,
            hoverId: hoverAreaRef.current,
            selectedFill: SATELLITE_COLORS.selectedFill,
            selectedStroke: SATELLITE_COLORS.selectedStroke,
            hoverFill: SATELLITE_COLORS.hoverFill,
            hoverStroke: SATELLITE_COLORS.hoverStroke,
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
        viewRef.current,
        context2d,
        data.context,
        {
          fill: SATELLITE_COLORS.contextFill,
          stroke: SATELLITE_COLORS.contextStroke,
          width: 1,
        },
        size,
      );
      drawBoundaries(
        viewRef.current,
        context2d,
        data.features,
        {
          fill: SATELLITE_COLORS.areaFill,
          stroke: SATELLITE_COLORS.areaStroke,
          width: 1.25,
          selectedId: data.selectedId,
          hoverId: hoverAreaRef.current,
          selectedFill: SATELLITE_COLORS.selectedFill,
          selectedStroke: SATELLITE_COLORS.selectedStroke,
          hoverFill: SATELLITE_COLORS.hoverFill,
          hoverStroke: SATELLITE_COLORS.hoverStroke,
        },
        size,
      );
    }
    if (data.showMarkers) drawMarkers(viewRef.current, hoverMarkerRef.current, context2d, data, size);
  }

  useEffect(() => {
    drawRef.current = draw;
  });

  function markerAt(x: number, y: number): AtlasMarker | null {
    return markerAtPoint(x, y, dataRef.current, viewRef.current, sizeRef.current);
  }

  function areaAt(x: number, y: number): AtlasFeature | null {
    return areaAtPoint(x, y, dataRef.current, viewRef.current, sizeRef.current);
  }

  function updateTooltip(
    x: number,
    y: number,
    marker: AtlasMarker | null,
    feature: AtlasFeature | null,
  ) {
    updateTooltipAt(x, y, marker, feature, tooltipRef.current, sizeRef.current);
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
    const target = focusMarkerView(marker, viewRef.current, sizeRef.current);
    if (target) animateTo(target, 520);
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
    setDisposed(false);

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
        pinchRef.current = true;
        gestureRef.current = {
          mode: "pinch",
          // Floor the start distance so fingers landing close together do
          // not make the first pinch movement hypersensitive.
          startDistance: Math.max(48, Math.hypot(second.x - first.x, second.y - first.y)),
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
      try {
        surface.setPointerCapture(event.pointerId);
      } catch {
        // Synthetic events have no active pointer; capture is best-effort.
      }
      startGesture();
      if (tooltipRef.current) tooltipRef.current.style.display = "none";
    }

    function onPointerMove(event: PointerEvent) {
      const point = localPoint(event);
      if (!pointersRef.current.has(event.pointerId)) {
        // Hover/tooltips are mouse-only; touch has no hover state.
        if (event.pointerType === "mouse") updateHover(point.x, point.y);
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
        if (Math.hypot(dx, dy) > 10) gesture.moved = true;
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
      if (wasSingle && gesture?.mode === "pan" && !gesture.moved && !pinchRef.current) {
        handleClick(point.x, point.y);
      }
      if (pointersRef.current.size > 0) {
        const wasPinch = gesture?.mode === "pinch";
        startGesture();
        // A pinch that loses a finger becomes a pan for the remaining
        // finger; it must not re-arm the tap that fires on lift.
        if (wasPinch && gestureRef.current?.mode === "pan") {
          gestureRef.current.moved = true;
        }
      } else {
        gestureRef.current = null;
        pinchRef.current = false;
        if (event.pointerType === "mouse") {
          updateHover(point.x, point.y);
        } else {
          clearHover();
        }
      }
      scheduleViewportReport();
    }

    function onPointerCancel(event: PointerEvent) {
      pointersRef.current.delete(event.pointerId);
      if (surface.hasPointerCapture(event.pointerId)) {
        surface.releasePointerCapture(event.pointerId);
      }
      gestureRef.current = null;
      pinchRef.current = false;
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
      disposeTiles();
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
      className="absolute inset-0 select-none overflow-hidden bg-map-ocean"
      data-satellite-map="true"
    >
      <canvas
        ref={canvasRef}
        className="absolute inset-0 h-full w-full touch-none outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-accent"
        role="img"
        tabIndex={0}
        aria-label={`Satellite map of ${areaName}. Drag to pan, scroll or pinch to zoom, and click a boundary to drill down. The area list provides the same controls by keyboard.`}
      />
      <div
        ref={tooltipRef}
        aria-hidden="true"
        className="pointer-events-none absolute left-0 top-0 z-20 hidden max-w-[16rem] border border-border bg-white/95 px-2 py-1 font-ui text-xs font-semibold text-blue-dark shadow-hard-sm backdrop-blur"
      />
      <p className="pointer-events-none absolute left-1/2 top-40 z-10 w-max max-w-[calc(100%-2rem)] -translate-x-1/2 border border-white/20 bg-map-ocean-deep/80 px-2 py-1 text-center font-ui text-[10px] leading-snug text-white/85 backdrop-blur md:top-3">
        {SATELLITE_ATTRIBUTION}
      </p>
      {tileError ? (
        <p className="pointer-events-none absolute left-1/2 top-52 z-10 w-max max-w-[calc(100%-2rem)] -translate-x-1/2 border border-warning bg-warning-bg px-2 py-1 text-center font-ui text-[11px] text-warning-ink shadow md:top-40">
          Satellite imagery could not load. Boundaries and facilities are still shown.
        </p>
      ) : null}
    </div>
  );
}
