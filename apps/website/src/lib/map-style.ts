import type { StyleSpecification } from "maplibre-gl";

import { env } from "@/lib/env";

const OSM_ATTRIBUTION =
  '© <a href="https://www.openstreetmap.org/copyright" target="_blank" rel="noreferrer">OpenStreetMap</a> contributors';

const OSM_TILE_URL = "https://tile.openstreetmap.org/{z}/{x}/{y}.png";
const DEFAULT_MAX_ZOOM = 19;

function envValue(value: string | undefined): string | undefined {
  const trimmed = value?.trim();
  return trimmed ? trimmed : undefined;
}

const configuredTileUrl = envValue(env.mapTileUrl);

/**
 * Basemap configuration.
 *
 * The defaults are OpenStreetMap's public raster tiles, which are suitable only
 * for local evaluation and the synthetic demo. A deployment must set both
 * `NEXT_PUBLIC_MAP_TILE_URL` and `NEXT_PUBLIC_MAP_TILE_ATTRIBUTION` to a licensed
 * provider; see `docs/decisions/0006-basemap-provider.md`. `NEXT_PUBLIC_*` values
 * are inlined at build time, so set them before `pnpm build`.
 *
 * When a custom tile URL is set without attribution, the attribution is left
 * empty rather than borrowing OpenStreetMap's credit. That is a configuration
 * error the deployment checklist must catch.
 */
const BASEMAP_TILE_URL = configuredTileUrl ?? OSM_TILE_URL;

const BASEMAP_ATTRIBUTION =
  envValue(env.mapTileAttribution) ??
  (configuredTileUrl ? "" : OSM_ATTRIBUTION);

const BASEMAP_MAX_ZOOM = (() => {
  const parsed = Number(envValue(env.mapTileMaxZoom));
  return Number.isInteger(parsed) && parsed > 0 && parsed <= 24 ? parsed : DEFAULT_MAX_ZOOM;
})();

export const BASEMAP_STYLE: StyleSpecification = {
  version: 8,
  sources: {
    basemap: {
      type: "raster",
      tiles: [BASEMAP_TILE_URL],
      tileSize: 256,
      attribution: BASEMAP_ATTRIBUTION,
      maxzoom: BASEMAP_MAX_ZOOM,
    },
  },
  layers: [
    {
      id: "basemap",
      type: "raster",
      source: "basemap",
    },
  ],
};

const DEFAULT_SATELLITE_TILE_URL =
  "https://tiles.maps.eox.at/wmts/1.0.0/s2cloudless-2023_3857/default/g/{z}/{y}/{x}.jpg";

/**
 * Satellite imagery for the dedicated satellite mode. The default is EOX
 * Sentinel-2 cloudless (CC BY 4.0, no key): Esri's World Imagery CDN
 * returns 403 for some Philippine networks, which left the canvas blank.
 * Set `NEXT_PUBLIC_SATELLITE_TILE_URL` to a licensed provider in production
 * and `NEXT_PUBLIC_SATELLITE_TILE_ATTRIBUTION` to its required credit.
 */
const SATELLITE_TILE_URL =
  envValue(env.satelliteTileUrl) ??
  DEFAULT_SATELLITE_TILE_URL;

export const SATELLITE_ATTRIBUTION =
  envValue(env.satelliteTileAttribution) ??
  "Sentinel-2 cloudless © EOX IT Services GmbH (CC BY 4.0), Contains modified Copernicus Sentinel data 2023";

export function satelliteTileUrl(zoom: number, x: number, y: number): string {
  const subdomain = "abc"[(x + y) % 3];
  return SATELLITE_TILE_URL.replaceAll("{z}", String(zoom))
    .replaceAll("{x}", String(x))
    .replaceAll("{y}", String(y))
    .replaceAll("{s}", subdomain);
}

const PREVIEW_CENTER = { longitude: 121.55, latitude: 12.85 };

/**
 * The tile containing the country centre at `zoom`. Zoom 4 is the whole
 * Philippine archipelago in a single tile, which the canvas uses as an
 * always-available low-resolution underlay while sharper tiles load.
 */
function satellitePreviewTile(zoom: number): {
  z: number;
  x: number;
  y: number;
  url: string;
} {
  const scale = 2 ** zoom;
  const x = Math.floor(((PREVIEW_CENTER.longitude + 180) / 360) * scale);
  const radians = (PREVIEW_CENTER.latitude * Math.PI) / 180;
  const y = Math.floor(
    ((1 - Math.log(Math.tan(radians) + 1 / Math.cos(radians)) / Math.PI) / 2) *
      scale,
  );
  return { z: zoom, x, y, url: satelliteTileUrl(zoom, x, y) };
}

/**
 * A country-level tile for the first paint. The server preloads it with a
 * `Link` header before the browser has parsed the atlas bundle.
 */
export function satellitePreviewTileUrl(zoom: number): string {
  return satellitePreviewTile(zoom).url;
}
