"use client";

import { useRef, useState } from "react";

import { satelliteTileUrl } from "@/lib/map-style";

import {
  clamp,
  MAX_CACHED_TILES,
  MAX_CONCURRENT_TILE_LOADS,
  MAX_ZOOM,
  TILE_RETRY_MS,
  TILE_SIZE,
  type Size,
  type View,
} from "./satellite-geometry";
import { SATELLITE_COLORS } from "./satellite-render";

type TileRequest = { z: number; x: number; y: number; key: string; priority: number };

type BaseTile = {
  key: string;
  z: number;
  x: number;
  y: number;
  image: HTMLImageElement;
};

// The whole country fits in one zoom-4 tile. It is loaded before everything
// else and drawn stretched under any tile that has not arrived yet, so a pan,
// a zoom step or a slow network never leaves the canvas blank.
const BASE_TILE_ZOOM = 4;
const BASE_PRIORITY = -1_000_000_000;
const PREVIEW_PRIORITY = -1_000_000;

function keyFor(z: number, x: number, y: number): string {
  return `${z}/${x}/${y}`;
}

export function useSatelliteTiles(onDraw: () => void) {
  const tilesRef = useRef(new Map<string, HTMLImageElement>());
  const loadingTilesRef = useRef(new Set<string>());
  const activeTilesRef = useRef(new Set<string>());
  const failedTilesRef = useRef(new Map<string, number>());
  const queueRef = useRef<TileRequest[]>([]);
  const activeLoadsRef = useRef(0);
  const disposedRef = useRef(false);
  const tileErrorRef = useRef(false);
  const baseRef = useRef<BaseTile | null>(null);
  const baseTargetRef = useRef<string | null>(null);
  const [tileError, setTileError] = useState(false);

  function setTileErrorState(next: boolean) {
    if (tileErrorRef.current === next) return;
    tileErrorRef.current = next;
    setTileError(next);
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
    // Sort once per pump rather than once per dequeued tile. New requests can
    // only be added between pumps, from draw or a completed load.
    queueRef.current.sort((left, right) => left.priority - right.priority);
    while (
      activeLoadsRef.current < MAX_CONCURRENT_TILE_LOADS &&
      queueRef.current.length > 0
    ) {
      const next = queueRef.current.shift();
      if (!next) break;
      if (!loadingTilesRef.current.has(next.key)) continue;
      activeLoadsRef.current += 1;
      activeTilesRef.current.add(next.key);
      const image = new Image();
      image.decoding = "async";
      // Base and preview tiles are tiny and decide whether the screen looks
      // empty, so they jump ahead of full-resolution detail.
      image.fetchPriority = next.priority < 0 ? "high" : next.priority < 24 ? "auto" : "low";
      image.onload = () => {
        activeLoadsRef.current = Math.max(0, activeLoadsRef.current - 1);
        loadingTilesRef.current.delete(next.key);
        activeTilesRef.current.delete(next.key);
        failedTilesRef.current.delete(next.key);
        if (image.naturalWidth > 0) {
          touchTile(next.key, image);
          if (next.key === baseTargetRef.current) {
            baseRef.current = {
              key: next.key,
              z: next.z,
              x: next.x,
              y: next.y,
              image,
            };
          }
          setTileErrorState(false);
        }
        if (disposedRef.current) return;
        onDraw();
        pumpTileQueue();
      };
      image.onerror = () => {
        activeLoadsRef.current = Math.max(0, activeLoadsRef.current - 1);
        loadingTilesRef.current.delete(next.key);
        activeTilesRef.current.delete(next.key);
        failedTilesRef.current.set(next.key, Date.now());
        if (tilesRef.current.size === 0) setTileErrorState(true);
        if (disposedRef.current) return;
        onDraw();
        pumpTileQueue();
      };
      image.src = satelliteTileUrl(next.z, next.x, next.y);
    }
  }

  function loadTile(z: number, x: number, y: number, priority = 0) {
    const key = keyFor(z, x, y);
    if (tilesRef.current.has(key) || loadingTilesRef.current.has(key)) return;
    const failedAt = failedTilesRef.current.get(key);
    if (failedAt != null) {
      // A transient tile failure should not leave a permanent hole.
      if (Date.now() - failedAt < TILE_RETRY_MS) return;
      failedTilesRef.current.delete(key);
    }
    loadingTilesRef.current.add(key);
    queueRef.current.push({ z, x, y, key, priority });
    pumpTileQueue();
  }

  function ancestorTile(z: number, x: number, y: number) {
    for (let delta = 1; delta <= 5 && z - delta >= 0; delta += 1) {
      const factor = 2 ** delta;
      const key = keyFor(z - delta, Math.floor(x / factor), Math.floor(y / factor));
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

  function ensureBaseTile(view: View) {
    const scale = 2 ** BASE_TILE_ZOOM;
    const x = ((Math.floor(view.x * scale) % scale) + scale) % scale;
    const y = clamp(Math.floor(view.y * scale), 0, scale - 1);
    const key = keyFor(BASE_TILE_ZOOM, x, y);
    if (baseTargetRef.current === key) return;
    baseTargetRef.current = key;
    const cached = tilesRef.current.get(key);
    if (cached) {
      baseRef.current = { key, z: BASE_TILE_ZOOM, x, y, image: cached };
      return;
    }
    // Keep the previous base image on screen until this one arrives. Outside
    // the Philippines it simply stops covering the viewport, which falls back
    // to per-tile previews.
    loadTile(BASE_TILE_ZOOM, x, y, BASE_PRIORITY);
  }

  function previewKey(z: number, x: number, y: number): string {
    const delta = Math.min(2, z);
    if (delta <= 0) return keyFor(z, x, y);
    const factor = 2 ** delta;
    return keyFor(z - delta, Math.floor(x / factor), Math.floor(y / factor));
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
      PREVIEW_PRIORITY + priority,
    );
  }

  function pruneQueue(wanted: Set<string>) {
    if (queueRef.current.length === 0) return;
    const kept: TileRequest[] = [];
    for (const request of queueRef.current) {
      // In-flight requests cannot be cancelled cheaply; let them finish and
      // only drop work that has not started but is no longer on screen.
      if (
        wanted.has(request.key) ||
        request.priority <= BASE_PRIORITY ||
        activeTilesRef.current.has(request.key)
      ) {
        kept.push(request);
      } else {
        loadingTilesRef.current.delete(request.key);
      }
    }
    queueRef.current = kept;
  }

  function drawBase(
    context2d: CanvasRenderingContext2D,
    size: Size,
    view: View,
  ): { left: number; top: number; size: number } | null {
    const base = baseRef.current;
    if (!base) return null;
    const world = 2 ** view.zoom * TILE_SIZE;
    const tilesPerAxis = 2 ** base.z;
    const tileScreen = TILE_SIZE * 2 ** (view.zoom - base.z);
    const left = (base.x / tilesPerAxis - view.x) * world + size.width / 2;
    const top = (base.y / tilesPerAxis - view.y) * world + size.height / 2;
    const rect = { left, top, size: tileScreen };

    // Draw only the intersection with the canvas. A deep zoom would otherwise
    // ask the compositor for a million-pixel destination rectangle.
    const dx = Math.max(0, left);
    const dy = Math.max(0, top);
    const dw = Math.min(size.width, left + tileScreen) - dx;
    const dh = Math.min(size.height, top + tileScreen) - dy;
    if (dw <= 0 || dh <= 0) return rect;
    context2d.drawImage(
      base.image,
      ((dx - left) / tileScreen) * TILE_SIZE,
      ((dy - top) / tileScreen) * TILE_SIZE,
      (dw / tileScreen) * TILE_SIZE,
      (dh / tileScreen) * TILE_SIZE,
      dx,
      dy,
      dw,
      dh,
    );
    return rect;
  }

  function drawTiles(
    context2d: CanvasRenderingContext2D,
    size: Size,
    view: View,
  ) {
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

    ensureBaseTile(view);
    const baseRect = drawBase(context2d, size, view);
    const baseImage = baseRef.current?.image ?? null;

    const visible: {
      x: number;
      y: number;
      left: number;
      top: number;
      key: string;
      distance: number;
    }[] = [];
    const wanted = new Set<string>();
    for (let x = minX; x <= maxX; x += 1) {
      const wrapped = ((x % tilesPerAxis) + tilesPerAxis) % tilesPerAxis;
      const left = (x - centerX) * tileScreen + size.width / 2;
      for (let y = minY; y <= maxY; y += 1) {
        const key = keyFor(z, wrapped, y);
        visible.push({
          x: wrapped,
          y,
          left,
          top: (y - centerY) * tileScreen + size.height / 2,
          key,
          distance: (x + 0.5 - centerX) ** 2 + (y + 0.5 - centerY) ** 2,
        });
        wanted.add(key);
        if (!tilesRef.current.has(key)) wanted.add(previewKey(z, wrapped, y));
      }
    }

    // Drop downloads for the previous viewport before starting new ones. This
    // is what keeps a long pan from paying for every intermediate tile.
    pruneQueue(wanted);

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
      if (ancestor && ancestor.image !== baseImage) {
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
      } else if (
        !baseRect ||
        tile.left < baseRect.left ||
        tile.top < baseRect.top ||
        tile.left + tileScreen > baseRect.left + baseRect.size ||
        tile.top + tileScreen > baseRect.top + baseRect.size
      ) {
        // No cached ancestor and no low-resolution underlay for this square:
        // ocean is the only honest colour left until previews arrive.
        context2d.fillStyle = SATELLITE_COLORS.ocean;
        context2d.fillRect(tile.left, tile.top, tileScreen + 1, tileScreen + 1);
      }
      ensurePreviewTile(z, tile.x, tile.y, tile.distance);
      loadTile(z, tile.x, tile.y, tile.distance);
    }
  }

  function setDisposed(next: boolean) {
    disposedRef.current = next;
  }

  function dispose() {
    disposedRef.current = true;
    queueRef.current = [];
    activeLoadsRef.current = 0;
    activeTilesRef.current.clear();
    loadingTilesRef.current.clear();
  }

  return {
    tileError,
    drawTiles,
    ancestorTile,
    ensurePreviewTile,
    loadTile,
    setDisposed,
    dispose,
  };
}
