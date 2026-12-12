"use client";

import { useEffect, useId, useMemo, useRef, useState } from "react";

import {
  atlasShade,
  makePath,
  makeProjection,
  type AtlasFeatureCollection,
  type AtlasMarker,
} from "@/lib/atlas";
import { MAP_UI_COLORS, markerColor } from "@/lib/atlas-colors";
import { cn } from "@/lib/utils";

const MAP_WIDTH = 800;
const MAP_HEIGHT = 1000;

/**
 * The accessible 2D SVG plan — now one of the two presentations (2D and
 * satellite; the Three.js scene that used to share this component is gone).
 * Switching collection or focusing a barangay zooms the plan to the new
 * framing with the same 650ms ease the 3D camera used.
 */
export function AtlasMap({
  features,
  selectedId,
  focusId,
  selectedFacilityId,
  highlightId,
  markers = [],
  showMarkers,
  areaName,
  resetSignal = 0,
  onSelect,
  onMarker,
  onHover,
}: {
  features: AtlasFeatureCollection | null;
  selectedId?: string | null;
  focusId?: string | null;
  selectedFacilityId?: string | null;
  highlightId?: string | null;
  markers?: AtlasMarker[];
  showMarkers: boolean;
  areaName: string;
  resetSignal?: number;
  onSelect?: (id: string) => void;
  onMarker?: (marker: AtlasMarker) => void;
  onHover?: (id: string | null) => void;
}) {
  return (
    <AtlasPlanMap
      resetSignal={resetSignal}
      features={features}
      selectedId={selectedId}
      focusId={focusId}
      selectedFacilityId={selectedFacilityId}
      highlightId={highlightId}
      markers={markers}
      showMarkers={showMarkers}
      areaName={areaName}
      onSelect={onSelect}
      onMarker={onMarker}
      onHover={onHover}
    />
  );
}

function AtlasPlanMap({
  features,
  selectedId,
  focusId,
  selectedFacilityId,
  highlightId,
  markers = [],
  showMarkers,
  areaName,
  resetSignal = 0,
  onSelect,
  onMarker,
  onHover,
}: {
  features: AtlasFeatureCollection | null;
  selectedId?: string | null;
  focusId?: string | null;
  selectedFacilityId?: string | null;
  highlightId?: string | null;
  markers?: AtlasMarker[];
  showMarkers: boolean;
  areaName: string;
  resetSignal?: number;
  onSelect?: (id: string) => void;
  onMarker?: (marker: AtlasMarker) => void;
  onHover?: (id: string | null) => void;
}) {
  const gradientId = `atlas-selected-${useId().replace(/[^a-zA-Z0-9_-]/g, "")}`;
  const [hoverState, setHoverState] = useState<{
    features: AtlasFeatureCollection | null;
    id: string | null;
  }>({ features: null, id: null });

  const hoverId = hoverState.features === features ? hoverState.id : null;

  function setHover(id: string | null) {
    setHoverState({ features, id });
  }

  const { paths, projection } = useMemo(() => {
    if (!features || features.features.length === 0) {
      return {
        paths: [] as { id: string; name: string; d: string }[],
        projection: null,
      };
    }
    const focus = focusId
      ? features.features.find((feature) => feature.properties.id === focusId)
      : null;
    const projection = makeProjection(
      focus ? { ...features, features: [focus] } : features,
    );
    const path = makePath(projection);
    return {
      paths: features.features.map((feature) => ({
        id: feature.properties.id,
        name: feature.properties.name,
        d: path(feature),
      })),
      projection,
    };
  }, [features, focusId]);

  // Pan/zoom like the satellite map, composed with the drill zoom
  // transition. The user view (drag/wheel/pinch/keys) is a similarity
  // transform applied to the projected plan; a drill-down or reset animates
  // a second transform from the previous framing to identity over 650ms
  // with the old 3D camera's ease. Both compose into one CSS transform on
  // the group, so paths are never regenerated per frame.
  type Affine = { s: number; tx: number; ty: number };
  const IDENTITY: Affine = { s: 1, tx: 0, ty: 0 };
  const clampScale = (s: number) => Math.min(24, Math.max(1, s));
  const clampBase = (b: Affine): Affine => ({
    s: clampScale(b.s),
    tx: Math.min(700, Math.max(-(b.s * MAP_WIDTH - 100), b.tx)),
    ty: Math.min(900, Math.max(-(b.s * MAP_HEIGHT - 100), b.ty)),
  });
  // cubic-bezier(0.22, 0.61, 0.36, 1) solved for x -> y.
  const ease650 = (t: number): number => {
    const x1 = 0.22, y1 = 0.61, x2 = 0.36, y2 = 1;
    let lo = 0, hi = 1, u = t;
    for (let i = 0; i < 8; i++) {
      const cx = 3 * (1 - u) * (1 - u) * u * x1 + 3 * (1 - u) * u * u * x2 + u * u * u;
      const dx = cx < t ? (lo = u) : (hi = u);
      void dx;
      u = (lo + hi) / 2;
    }
    return 3 * (1 - u) * (1 - u) * u * y1 + 3 * (1 - u) * u * u * y2 + u * u * u;
  };
  const viewportRef = useRef<SVGGElement>(null);
  const surfaceRef = useRef<HTMLDivElement>(null);
  const baseRef = useRef<Affine>({ ...IDENTITY });
  const animRef = useRef<{ from: Affine; start: number; raf: number } | null>(null);
  const prevProjectionRef = useRef<{ scale: number; translate: [number, number] } | null>(null);
  const pointersRef = useRef(new Map<number, { x: number; y: number }>());
  const gestureRef = useRef<
    | { mode: "pan"; startX: number; startY: number; base: Affine; moved: boolean }
    | { mode: "pinch"; startDist: number; base: Affine; anchor: { x: number; y: number } }
    | null
  >(null);
  const suppressClickRef = useRef(false);

  function currentAnim(anim: { from: Affine; start: number }): Affine {
    const t = Math.min(1, (performance.now() - anim.start) / 650);
    const e = ease650(t);
    return {
      s: anim.from.s + (1 - anim.from.s) * e,
      tx: anim.from.tx * (1 - e),
      ty: anim.from.ty * (1 - e),
    };
  }
  function applyTransform() {
    const g = viewportRef.current;
    if (!g) return;
    const base = baseRef.current;
    const anim = animRef.current ? currentAnim(animRef.current) : IDENTITY;
    const s = anim.s * base.s;
    const tx = anim.tx + anim.s * base.tx;
    const ty = anim.ty + anim.s * base.ty;
    g.style.transformOrigin = "0 0";
    g.style.transform = s === 1 && tx === 0 && ty === 0 ? "" : `translate(${tx}px, ${ty}px) scale(${s})`;
  }
  function cancelAnim(bake = true) {
    const anim = animRef.current;
    if (!anim) return;
    cancelAnimationFrame(anim.raf);
    if (bake) {
      const a = currentAnim(anim);
      const base = baseRef.current;
      baseRef.current = clampBase({
        s: a.s * base.s,
        tx: a.tx + a.s * base.tx,
        ty: a.ty + a.s * base.ty,
      });
    }
    animRef.current = null;
  }
  function startAnim(from: Affine) {
    cancelAnim(false);
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      applyTransform();
      return;
    }
    const anim = { from, start: performance.now(), raf: 0 };
    animRef.current = anim;
    const step = (now: number) => {
      if (animRef.current !== anim) return;
      if (now - anim.start >= 650) {
        animRef.current = null;
        applyTransform();
        return;
      }
      applyTransform();
      anim.raf = requestAnimationFrame(step);
    };
    anim.raf = requestAnimationFrame(step);
  }
  function svgPoint(clientX: number, clientY: number) {
    const svg = viewportRef.current?.ownerSVGElement;
    if (!svg) return null;
    const rect = svg.getBoundingClientRect();
    const scale = Math.min(rect.width / MAP_WIDTH, rect.height / MAP_HEIGHT);
    if (scale <= 0) return null;
    const ox = (rect.width - MAP_WIDTH * scale) / 2;
    const oy = (rect.height - MAP_HEIGHT * scale) / 2;
    return { x: (clientX - rect.left - ox) / scale, y: (clientY - rect.top - oy) / scale, scale };
  }
  function zoomAt(svgPt: { x: number; y: number }, factor: number) {
    cancelAnim(true);
    const base = baseRef.current;
    const px = (svgPt.x - base.tx) / base.s;
    const py = (svgPt.y - base.ty) / base.s;
    const s = clampScale(base.s * factor);
    baseRef.current = clampBase({ s, tx: svgPt.x - s * px, ty: svgPt.y - s * py });
    applyTransform();
  }

  // Drill/focus framing change: reset the user view and animate from the
  // previous projection's framing (similarity transform between the two
  // Mercator fits) to identity, like the old 3D camera move.
  useEffect(() => {
    if (!projection) return;
    const next = { scale: projection.scale(), translate: projection.translate() as [number, number] };
    const prev = prevProjectionRef.current;
    prevProjectionRef.current = next;
    cancelAnim(false);
    baseRef.current = { ...IDENTITY };
    if (!prev) {
      applyTransform();
      return;
    }
    const s = prev.scale / next.scale;
    startAnim({
      s,
      tx: prev.translate[0] - s * next.translate[0],
      ty: prev.translate[1] - s * next.translate[1],
    });
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [projection]);

  // Reset-view button: animate the user view back to the fitted framing.
  const seenResetRef = useRef(resetSignal);
  useEffect(() => {
    if (seenResetRef.current === resetSignal) return;
    seenResetRef.current = resetSignal;
    const from = { ...baseRef.current };
    baseRef.current = { ...IDENTITY };
    if (from.s !== 1 || from.tx !== 0 || from.ty !== 0) startAnim(from);
    else applyTransform();
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [resetSignal]);

  // Wheel zoom needs a non-passive listener to prevent page scroll.
  useEffect(() => {
    const el = surfaceRef.current;
    if (!el) return;
    function onWheel(event: WheelEvent) {
      event.preventDefault();
      const pt = svgPoint(event.clientX, event.clientY);
      if (!pt) return;
      zoomAt(pt, Math.exp(-event.deltaY * 0.0011));
    }
    el.addEventListener("wheel", onWheel, { passive: false });
    return () => el.removeEventListener("wheel", onWheel);
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, []);

  function onPointerDown(event: React.PointerEvent<HTMLDivElement>) {
    if (event.pointerType === "mouse" && event.button !== 0) return;
    cancelAnim(true);
    const pt = svgPoint(event.clientX, event.clientY);
    if (!pt) return;
    pointersRef.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    // Capture is taken lazily once a drag actually starts (in onPointerMove):
    // capturing on pointerdown would retarget the click away from the
    // shape/marker under the cursor and break selection.
    surfaceRef.current!.style.cursor = "grabbing";
    if (pointersRef.current.size === 1) {
      gestureRef.current = {
        mode: "pan",
        startX: event.clientX,
        startY: event.clientY,
        base: { ...baseRef.current },
        moved: false,
      };
    } else if (pointersRef.current.size >= 2) {
      suppressClickRef.current = true;
      try {
        surfaceRef.current?.setPointerCapture(event.pointerId);
      } catch {
        // Synthetic events have no active pointer; capture is best-effort.
      }
      const [first, second] = [...pointersRef.current.values()];
      const mid = svgPoint((first!.x + second!.x) / 2, (first!.y + second!.y) / 2);
      if (mid) {
        const base = baseRef.current;
        gestureRef.current = {
          mode: "pinch",
          startDist: Math.max(1, Math.hypot(second!.x - first!.x, second!.y - first!.y)),
          base: { ...base },
          anchor: { x: (mid.x - base.tx) / base.s, y: (mid.y - base.ty) / base.s },
        };
      }
    }
  }
  function onPointerMove(event: React.PointerEvent<HTMLDivElement>) {
    if (!pointersRef.current.has(event.pointerId)) return;
    pointersRef.current.set(event.pointerId, { x: event.clientX, y: event.clientY });
    const gesture = gestureRef.current;
    if (!gesture) return;
    if (gesture.mode === "pinch" && pointersRef.current.size >= 2) {
      const [first, second] = [...pointersRef.current.values()];
      const dist = Math.max(1, Math.hypot(second!.x - first!.x, second!.y - first!.y));
      const mid = svgPoint((first!.x + second!.x) / 2, (first!.y + second!.y) / 2);
      if (!mid) return;
      const s = clampScale(gesture.base.s * (dist / gesture.startDist));
      baseRef.current = clampBase({ s, tx: mid.x - s * gesture.anchor.x, ty: mid.y - s * gesture.anchor.y });
      applyTransform();
      return;
    }
    if (gesture.mode === "pan") {
      const pt = svgPoint(event.clientX, event.clientY);
      if (!pt) return;
      const dx = (event.clientX - gesture.startX) / pt.scale;
      const dy = (event.clientY - gesture.startY) / pt.scale;
      if (Math.abs(event.clientX - gesture.startX) + Math.abs(event.clientY - gesture.startY) > 5) {
        if (!gesture.moved) {
          gesture.moved = true;
          try {
            surfaceRef.current?.setPointerCapture(event.pointerId);
          } catch {
            // Synthetic events have no active pointer; capture is best-effort.
          }
        }
      }
      baseRef.current = clampBase({
        s: gesture.base.s,
        tx: gesture.base.tx + dx,
        ty: gesture.base.ty + dy,
      });
      applyTransform();
    }
  }
  function endPointer(event: React.PointerEvent<HTMLDivElement>, cancelled: boolean) {
    const gesture = gestureRef.current;
    pointersRef.current.delete(event.pointerId);
    try {
      if (surfaceRef.current?.hasPointerCapture(event.pointerId)) {
        surfaceRef.current.releasePointerCapture(event.pointerId);
      }
    } catch {
      // See above: capture is best-effort for synthetic events.
    }
    if (!cancelled && gesture?.mode === "pan" && gesture.moved) {
      suppressClickRef.current = true;
      window.setTimeout(() => {
        suppressClickRef.current = false;
      }, 0);
    }
    if (pointersRef.current.size === 1) {
      const [remaining] = [...pointersRef.current.values()];
      gestureRef.current = {
        mode: "pan",
        startX: remaining!.x,
        startY: remaining!.y,
        base: { ...baseRef.current },
        moved: true,
      };
    } else if (pointersRef.current.size === 0) {
      gestureRef.current = null;
      if (surfaceRef.current) surfaceRef.current.style.cursor = "";
    }
  }
  function onKeyDown(event: React.KeyboardEvent<HTMLDivElement>) {
    const step = event.shiftKey ? 220 : 90;
    const rectScale = viewportRef.current?.ownerSVGElement?.getBoundingClientRect();
    const pxPerUnit = rectScale ? Math.min(rectScale.width / MAP_WIDTH, rectScale.height / MAP_HEIGHT) : 1;
    const pan = step / pxPerUnit;
    if (event.key.startsWith("Arrow")) {
      event.preventDefault();
      cancelAnim(true);
      const base = baseRef.current;
      baseRef.current = clampBase({
        ...base,
        tx: base.tx + (event.key === "ArrowRight" ? -pan : event.key === "ArrowLeft" ? pan : 0),
        ty: base.ty + (event.key === "ArrowDown" ? -pan : event.key === "ArrowUp" ? pan : 0),
      });
      applyTransform();
    } else if (event.key === "+" || event.key === "=") {
      event.preventDefault();
      zoomAt({ x: MAP_WIDTH / 2, y: MAP_HEIGHT / 2 }, Math.SQRT2);
    } else if (event.key === "-" || event.key === "_") {
      event.preventDefault();
      zoomAt({ x: MAP_WIDTH / 2, y: MAP_HEIGHT / 2 }, 1 / Math.SQRT2);
    }
  }

  const projectedMarkers = useMemo(() => {
    if (!projection || !showMarkers) return [];
    return markers
      .map((marker) => {
        const point = projection([marker.longitude, marker.latitude]);
        return point ? { marker, x: point[0], y: point[1] } : null;
      })
      .filter((item): item is { marker: AtlasMarker; x: number; y: number } => item !== null);
  }, [markers, projection, showMarkers]);

  const hoveredName = useMemo(() => {
    if (!onSelect) return null;
    const active = hoverId ?? highlightId;
    if (!active) return null;
    return paths.find((item) => item.id === active)?.name ?? null;
  }, [highlightId, hoverId, onSelect, paths]);

  return (
    <div
      ref={surfaceRef}
      tabIndex={0}
      className="absolute inset-0 cursor-grab touch-none select-none overflow-hidden outline-none focus-visible:ring-2 focus-visible:ring-primary active:cursor-grabbing"
      role="region"
      aria-label={`${areaName} atlas. Drag to pan, scroll or pinch to zoom, arrow keys pan, plus and minus zoom.`}
      onPointerDown={onPointerDown}
      onPointerMove={onPointerMove}
      onPointerUp={(e) => endPointer(e, false)}
      onPointerCancel={(e) => endPointer(e, true)}
      onKeyDown={onKeyDown}
      onDoubleClick={(e) => {
        const pt = svgPoint(e.clientX, e.clientY);
        if (pt) zoomAt(pt, 1.5);
      }}
    >
      <svg
        viewBox={`0 0 ${MAP_WIDTH} ${MAP_HEIGHT}`}
        className="absolute inset-0 h-full w-full"
        role={onSelect ? "group" : "img"}
        aria-label={`Map of ${areaName}`}
      >
        <defs>
          <linearGradient id={gradientId} x1="0" y1="0" x2="1" y2="1">
            <stop offset="0" stopColor={MAP_UI_COLORS.primary} />
            <stop offset="1" stopColor={MAP_UI_COLORS.header} />
          </linearGradient>
          <filter id={`${gradientId}-glow`} x="-40%" y="-40%" width="180%" height="180%">
            <feGaussianBlur stdDeviation="5" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

        <g ref={viewportRef}>
        <g className="atlas-shapes">
          {paths.map((item, index) => {
            const selected = item.id === selectedId;
            const interactive = Boolean(onSelect);
            const active = interactive && (item.id === hoverId || item.id === highlightId);
            return (
              <path
                key={item.id}
                d={item.d}
                tabIndex={interactive ? 0 : undefined}
                role={interactive ? "button" : undefined}
                aria-label={item.name}
                aria-pressed={interactive ? selected : undefined}
                fill={selected ? `url(#${gradientId})` : active ? MAP_UI_COLORS.hover : atlasShade(item.id, index)}
                stroke={MAP_UI_COLORS.primary}
                strokeOpacity={0.55}
                strokeWidth={0.7}
                className={cn(
                  "atlas-shape outline-none transition-colors duration-200",
                  interactive && "cursor-pointer focus-visible:fill-marker-soft",
                )}
                style={{ animationDelay: `${Math.min(index * 22, 460)}ms` }}
                onMouseEnter={
                  interactive
                    ? () => {
                        setHover(item.id);
                        onHover?.(item.id);
                      }
                    : undefined
                }
                onMouseLeave={
                  interactive
                    ? () => {
                        setHover(null);
                        onHover?.(null);
                      }
                    : undefined
                }
                onFocus={
                  interactive
                    ? () => {
                        setHover(item.id);
                        onHover?.(item.id);
                      }
                    : undefined
                }
                onBlur={
                  interactive
                    ? () => {
                        setHover(null);
                        onHover?.(null);
                      }
                    : undefined
                }
                onClick={
                  interactive
                    ? () => {
                        if (!suppressClickRef.current) onSelect?.(item.id);
                      }
                    : undefined
                }
                onKeyDown={
                  interactive
                    ? (event) => {
                        if (event.key === "Enter" || event.key === " ") {
                          event.preventDefault();
                          onSelect?.(item.id);
                        }
                      }
                    : undefined
                }
              />
            );
          })}
        </g>

        {projectedMarkers.map(({ marker, x, y }) => {
          if (marker.kind === "cluster") {
            const radius = Math.min(13, 3.5 + Math.log10(marker.count + 1) * 2.1);
            return (
              <g
                key={marker.id}
                transform={`translate(${x} ${y})`}
                className="atlas-marker cursor-pointer"
                onClick={() => {
                  if (!suppressClickRef.current) onMarker?.(marker);
                }}
              >
                <circle r={radius + 3} fill={MAP_UI_COLORS.primary} opacity={0.14} />
                <circle r={radius} fill={MAP_UI_COLORS.primary} stroke={MAP_UI_COLORS.white} strokeWidth={1.6} />
                <text
                  y={0.5}
                  textAnchor="middle"
                  dominantBaseline="middle"
                  fill={MAP_UI_COLORS.white}
                  fontSize={radius > 12 ? 9.5 : 8.5}
                  fontWeight={700}
                  style={{ fontFamily: "var(--font-ui), Arial, sans-serif" }}
                >
                  {marker.count > 999 ? `${Math.round(marker.count / 100) / 10}k` : marker.count}
                </text>
                <title>{marker.label}</title>
              </g>
            );
          }
          const color = markerColor(marker.facilityType);
          const pulse = projectedMarkers.length <= 150;
          return (
            <g
              key={marker.id}
              transform={`translate(${x} ${y})`}
              className="atlas-marker cursor-pointer"
              onClick={() => {
                if (!suppressClickRef.current) onMarker?.(marker);
              }}
            >
              {pulse && (
                <circle
                  r={7}
                  fill={color}
                  opacity={0.3}
                  pointerEvents="none"
                  className="atlas-marker-pulse"
                />
              )}
              <circle
                r={marker.id === selectedFacilityId ? 6.5 : 4.5}
                fill={color}
                stroke={MAP_UI_COLORS.white}
                strokeWidth={marker.id === selectedFacilityId ? 2 : 1.5}
              />
              <title>{marker.name}</title>
            </g>
          );
        })}
        </g>
      </svg>

      {hoveredName ? (
        <div className="pointer-events-none absolute left-1/2 top-4 z-30 -translate-x-1/2 border border-primary/30 bg-white/95 px-4 py-1.5 font-ui text-sm font-semibold text-blue-dark shadow-hard backdrop-blur">
          {hoveredName.replace(/\s*\(Not a Province\)/i, "")}
          <span className="ml-2 font-ui text-xs font-normal text-muted-foreground">click to open</span>
        </div>
      ) : null}
    </div>
  );
}
