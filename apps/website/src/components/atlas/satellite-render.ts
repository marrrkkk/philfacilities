import type { AtlasFeatureCollection, AtlasMarker } from "@/lib/atlas";
import { markerColor, SATELLITE_COLORS } from "@/lib/atlas-colors";

export { SATELLITE_COLORS };

import {
  addFeaturePath,
  clusterFontSize,
  clusterRadius,
  featureVisible,
  formatCount,
  isSoftPoint,
  pointRadius,
  screenPoint,
  type MapData,
  type Size,
  type View,
} from "./satellite-geometry";

export function drawBoundaries(
  view: View,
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

export function drawMarkers(
  view: View,
  hoveredMarker: AtlasMarker | null,
    context2d: CanvasRenderingContext2D,
    data: MapData,
    size: Size,
  ) {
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
        const hovered = hoveredMarker === marker;
        context2d.beginPath();
        context2d.arc(point.x, point.y, radius, 0, Math.PI * 2);
        context2d.globalAlpha = 0.92;
        context2d.fillStyle = SATELLITE_COLORS.cluster;
        context2d.fill();
        context2d.globalAlpha = 1;
        context2d.lineWidth = hovered ? 3 : 2;
        context2d.strokeStyle = hovered ? SATELLITE_COLORS.sun : SATELLITE_COLORS.white;
        context2d.stroke();
        context2d.fillStyle = SATELLITE_COLORS.white;
        context2d.font = `700 ${clusterFontSize(marker.count)}px Arial, sans-serif`;
        context2d.textAlign = "center";
        context2d.textBaseline = "middle";
        context2d.fillText(formatCount(marker.count), point.x, point.y + 0.5);
        continue;
      }

      const selected = marker.id === data.selectedFacilityId;
      const soft = isSoftPoint(marker);
      const color = markerColor(marker.facilityType);
      const radius = pointRadius(marker, selected);
      context2d.globalAlpha = soft && !selected ? 0.68 : 1;
      context2d.beginPath();
      context2d.arc(point.x, point.y, radius, 0, Math.PI * 2);
      context2d.fillStyle = color;
      context2d.fill();
      context2d.globalAlpha = 1;
      context2d.lineWidth = selected ? 2.6 : 2;
      context2d.strokeStyle = selected ? SATELLITE_COLORS.sun : SATELLITE_COLORS.white;
      context2d.stroke();
    }
  }

