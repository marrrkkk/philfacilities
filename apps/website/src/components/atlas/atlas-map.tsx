"use client";

import dynamic from "next/dynamic";
import { useEffect, useId, useMemo, useState } from "react";

import {
  atlasShade,
  collectionBbox,
  featureBbox,
  makePath,
  makeProjection,
  type AtlasFeatureCollection,
  type AtlasMarker,
} from "@/lib/atlas";
import { cn } from "@/lib/utils";

const AtlasScene = dynamic(
  () => import("@/components/atlas/atlas-scene").then((module) => module.AtlasScene),
  {
    ssr: false,
    // The atlas shell and the previous collection stay on screen while the
    // Three.js chunk loads. A text overlay here would flash on every first 3D
    // visit; the map itself is the progress indicator.
    loading: () => null,
  },
);

const MAP_WIDTH = 800;
const MAP_HEIGHT = 1000;

export const MARKER_COLORS: Record<string, string> = {
  school: "#0038a8",
  health_facility: "#c2410c",
  government_office: "#6d28d9",
  emergency_facility: "#b91c1c",
  library: "#0f766e",
  museum: "#a16207",
  public_market: "#b45309",
  public_space: "#15803d",
  transport_facility: "#475569",
  utility_facility: "#7c3aed",
  environmental_monitoring: "#0891b2",
  cultural_facility: "#be185d",
  social_welfare_facility: "#db2777",
  community_facility: "#1c64f2",
};

function supports3d(): boolean {
  if (typeof navigator !== "undefined" && "gpu" in navigator) return true;
  try {
    const canvas = document.createElement("canvas");
    return Boolean(canvas.getContext("webgl2") ?? canvas.getContext("webgl"));
  } catch {
    return false;
  }
}

export function AtlasMap({
  features,
  context,
  selectedId,
  focusId,
  selectedFacilityId,
  highlightId,
  markers = [],
  mode,
  keepScene = false,
  resetSignal,
  showMarkers,
  areaName,
  onSelect,
  onMarker,
  onHover,
}: {
  features: AtlasFeatureCollection | null;
  context?: AtlasFeatureCollection | null;
  selectedId?: string | null;
  focusId?: string | null;
  selectedFacilityId?: string | null;
  highlightId?: string | null;
  markers?: AtlasMarker[];
  mode: "2d" | "3d";
  keepScene?: boolean;
  resetSignal: number;
  showMarkers: boolean;
  areaName: string;
  onSelect?: (id: string) => void;
  onMarker?: (marker: AtlasMarker) => void;
  onHover?: (id: string | null) => void;
}) {
  const [canRender3d, setCanRender3d] = useState<boolean | null>(null);
  const [sceneFailed, setSceneFailed] = useState(false);

  useEffect(() => {
    // Defer the state update out of the effect body so React can commit the
    // accessible SVG view first and swap in WebGPU without a hydration mismatch.
    queueMicrotask(() => setCanRender3d(supports3d()));
  }, []);

  const focusBox = useMemo<[number, number, number, number] | null>(() => {
    if (!features || features.features.length === 0) return null;
    const focus = focusId
      ? features.features.find((feature) => feature.properties.id === focusId)
      : null;
    if (focus) {
      const [west, south, east, north] = featureBbox(focus);
      const padding = 1.2 * Math.max(east - west, north - south) + 0.004;
      return [west - padding, south - padding, east + padding, north + padding];
    }
    return collectionBbox(features);
  }, [features, focusId]);

  const sceneMarkers = useMemo(
    () =>
      markers.map((marker) => {
        if (marker.kind === "cluster") {
          return {
            id: marker.id,
            longitude: marker.longitude,
            latitude: marker.latitude,
            color: "#0038a8",
            weight: 1 + Math.min(1.2, Math.log10(marker.count + 1) * 0.35),
          };
        }
        return {
          id: marker.id,
          longitude: marker.longitude,
          latitude: marker.latitude,
          color: MARKER_COLORS[marker.facilityType] ?? "#1c64f2",
          weight: 1,
        };
      }),
    [markers],
  );

  const sceneActive = mode === "3d" && canRender3d === true && !sceneFailed;
  const sceneMounted =
    (mode === "3d" || keepScene) && canRender3d === true && !sceneFailed;

  return (
    <>
      {sceneMounted ? (
        <div className={sceneActive ? "absolute inset-0" : "hidden"} aria-hidden="true">
          <AtlasScene
            features={features}
            context={context}
            selectedId={selectedId}
            focusBox={focusBox}
            resetSignal={resetSignal}
            markers={sceneMarkers}
            showMarkers={showMarkers}
            selectedFacilityId={selectedFacilityId}
            highlightId={highlightId}
            onSelect={onSelect}
            onMarker={(id: string) => {
              const marker = markers.find((item) => item.id === id);
              if (marker) onMarker?.(marker);
            }}
            onHover={onHover}
            onError={() => setSceneFailed(true)}
          />
        </div>
      ) : null}

      {sceneActive ? null : (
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
      )}
    </>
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
            <stop offset="0" stopColor="#0038a8" />
            <stop offset="1" stopColor="#00226e" />
          </linearGradient>
          <filter id={`${gradientId}-glow`} x="-40%" y="-40%" width="180%" height="180%">
            <feGaussianBlur stdDeviation="5" result="blur" />
            <feMerge>
              <feMergeNode in="blur" />
              <feMergeNode in="SourceGraphic" />
            </feMerge>
          </filter>
        </defs>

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
                fill={selected ? `url(#${gradientId})` : active ? "#8fb4fb" : atlasShade(item.id, index)}
                stroke="#0038a8"
                strokeOpacity={0.55}
                strokeWidth={0.7}
                className={cn(
                  "atlas-shape outline-none transition-colors duration-200",
                  interactive && "cursor-pointer focus-visible:fill-[#8fb4fb]",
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
                <circle r={radius + 3} fill="#0038a8" opacity={0.14} />
                <circle r={radius} fill="#0038a8" stroke="#ffffff" strokeWidth={1.6} />
                <text
                  y={0.5}
                  textAnchor="middle"
                  dominantBaseline="middle"
                  fill="#ffffff"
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
          const color = MARKER_COLORS[marker.facilityType] ?? "#1c64f2";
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
                stroke="#ffffff"
                strokeWidth={marker.id === selectedFacilityId ? 2 : 1.5}
              />
              <title>{marker.name}</title>
            </g>
          );
        })}
      </svg>

      {hoveredName ? (
        <div className="pointer-events-none absolute left-1/2 top-4 z-30 -translate-x-1/2 border border-[#0038a8]/30 bg-white/95 px-4 py-1.5 font-ui text-sm font-semibold text-[#00226e] shadow-[4px_4px_0_0_rgba(0,56,168,0.18)] backdrop-blur">
          {hoveredName.replace(/\s*\(Not a Province\)/i, "")}
          <span className="ml-2 font-ui text-xs font-normal text-[#5a5a58]">click to open</span>
        </div>
      ) : null}
    </div>
  );
}
