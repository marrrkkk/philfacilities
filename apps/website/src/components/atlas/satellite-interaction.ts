import {
  featureContainsPoint,
  type AtlasFeature,
  type AtlasMarker,
} from "@/lib/atlas";

import {
  clamp,
  coordinateAt,
  markerHitRadius,
  markerLabel,
  normX,
  normY,
  screenPoint,
  worldSize,
  MAX_ZOOM,
  MIN_ZOOM,
  type MapData,
  type Size,
  type View,
} from "./satellite-geometry";

export function markerAt(
  x: number,
  y: number,
  data: MapData,
  view: View,
  size: Size,
): AtlasMarker | null {
  if (!data.showMarkers) return null;
  for (let index = data.markers.length - 1; index >= 0; index -= 1) {
    const marker = data.markers[index];
    const point = screenPoint(marker.longitude, marker.latitude, view, size);
    const radius = markerHitRadius(marker);
    if ((point.x - x) ** 2 + (point.y - y) ** 2 <= radius ** 2) return marker;
  }
  return null;
}

export function areaAt(
  x: number,
  y: number,
  data: MapData,
  view: View,
  size: Size,
): AtlasFeature | null {
  if (!data.features) return null;
  const coordinate = coordinateAt(x, y, view, size);
  return (
    data.features.features.find((feature) =>
      featureContainsPoint(feature, coordinate.longitude, coordinate.latitude),
    ) ?? null
  );
}

export function updateTooltip(
  x: number,
  y: number,
  marker: AtlasMarker | null,
  feature: AtlasFeature | null,
  tooltip: HTMLDivElement | null,
  size: Size,
): void {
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
  const bounds = tooltip.getBoundingClientRect();
  tooltip.style.transform = `translate(${clamp(x + 14, 8, Math.max(8, size.width - bounds.width - 8))}px, ${clamp(y + 14, 8, Math.max(8, size.height - bounds.height - 8))}px)`;
}

export function focusMarkerView(
  marker: AtlasMarker,
  view: View,
  size: Size,
): View | null {
  if (size.width <= 0 || size.height <= 0) return null;
  const desktop = size.width >= 768;
  const left = desktop ? 300 : 18;
  const right = desktop ? 440 : 18;
  const top = desktop ? 88 : 142;
  const bottom = desktop ? 54 : 74;
  const availableWidth = Math.max(120, size.width - left - right);
  const availableHeight = Math.max(120, size.height - top - bottom);
  const targetX = left + availableWidth / 2;
  const targetY = top + availableHeight / 2;
  const zoom = clamp(view.zoom + 2, MIN_ZOOM, MAX_ZOOM);
  const world = worldSize(zoom);
  return {
    x: normX(marker.longitude) - (targetX - size.width / 2) / world,
    y: normY(marker.latitude) - (targetY - size.height / 2) / world,
    zoom,
  };
}
