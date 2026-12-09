import {
  clamp,
  coordinateAt,
  MAX_ZOOM,
  MIN_ZOOM,
  normX,
  normY,
  TILE_SIZE,
  worldSize,
  type Size,
  type View,
} from "./satellite-geometry";

export type ViewportSnapshot = { bbox: string; zoom: number; signature: string };

export function viewportSnapshot(view: View, size: Size): ViewportSnapshot | null {
  if (size.width <= 0 || size.height <= 0) return null;
  const topLeft = coordinateAt(0, 0, view, size);
  const bottomRight = coordinateAt(size.width, size.height, view, size);
  const bounds: [number, number, number, number] = [
    topLeft.longitude,
    bottomRight.latitude,
    bottomRight.longitude,
    topLeft.latitude,
  ];
  if (
    !bounds.every(Number.isFinite) ||
    bounds[0] >= bounds[2] ||
    bounds[1] >= bounds[3]
  ) {
    return null;
  }
  const zoom = clamp(Math.round(view.zoom), 0, 22);
  return {
    bbox: bounds.map((value) => value.toFixed(5)).join(","),
    zoom,
    signature: `${bounds.map((value) => value.toFixed(3)).join(",")}|${zoom}`,
  };
}

export function fitBoundsView(
  bounds: [number, number, number, number],
  size: Size,
): View | null {
  if (size.width <= 0 || size.height <= 0) return null;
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

  const world = worldSize(zoom);
  return {
    x: (x1 + x2) / 2 - (left + availableWidth / 2 - size.width / 2) / world,
    y: (y1 + y2) / 2 - (top + availableHeight / 2 - size.height / 2) / world,
    zoom,
  };
}
