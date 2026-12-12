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
  onSelect?: (id: string) => void;
  onMarker?: (marker: AtlasMarker) => void;
  onHover?: (id: string | null) => void;
}) {
  return (
    <AtlasPlanMap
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

  // Zoom transition between framings, like the old 3D camera: when the
  // projection refits (drill-down or barangay focus), animate the whole plan
  // from the previous framing to the new one over 650ms with the same ease.
  // Projected coordinates are a similarity transform of each other (both
  // projections share the Mercator centre), so a CSS transform on the group
  // reproduces the camera move without regenerating paths per frame.
  const viewportRef = useRef<SVGGElement>(null);
  const prevProjectionRef = useRef<{ scale: number; translate: [number, number] } | null>(null);
  useEffect(() => {
    const g = viewportRef.current;
    if (!g || !projection) return;
    const next = { scale: projection.scale(), translate: projection.translate() as [number, number] };
    const prev = prevProjectionRef.current;
    prevProjectionRef.current = next;
    if (!prev) return;
    if (matchMedia("(prefers-reduced-motion: reduce)").matches) {
      g.style.transform = "";
      return;
    }
    const s = prev.scale / next.scale;
    const tx = prev.translate[0] - s * next.translate[0];
    const ty = prev.translate[1] - s * next.translate[1];
    if (Math.abs(s - 1) < 0.001 && Math.abs(tx) < 0.5 && Math.abs(ty) < 0.5) return;
    g.style.transition = "none";
    g.style.transformOrigin = "0 0";
    g.style.transform = `translate(${tx}px, ${ty}px) scale(${s})`;
    void g.getBoundingClientRect();
    g.style.transition = "transform 650ms cubic-bezier(0.22, 0.61, 0.36, 1)";
    g.style.transform = "";
  }, [projection]);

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
      className="absolute inset-0 select-none overflow-hidden"
      role="region"
      aria-label={`${areaName} atlas`}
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
                onClick={interactive ? () => onSelect?.(item.id) : undefined}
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
                onClick={() => onMarker?.(marker)}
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
              onClick={() => onMarker?.(marker)}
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
