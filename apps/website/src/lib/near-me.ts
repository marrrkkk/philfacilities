/**
 * "Near me" directory mode helpers. Coordinates live only in the URL the
 * visitor's browser builds; nothing here persists or transmits them
 * anywhere except the public nearby endpoint they asked to query.
 */

export interface NearParams {
  lat: number;
  lon: number;
  radiusM: number;
}

export const MAX_RADIUS_M = 50_000;
export const DEFAULT_RADIUS_M = 5000;

export function parseNearParams(params: URLSearchParams): NearParams | null {
  if (params.get("near") !== "1") return null;
  const latRaw = params.get("lat");
  const lonRaw = params.get("lon");
  if (latRaw === null || lonRaw === null) return null;
  const lat = Number(latRaw);
  const lon = Number(lonRaw);
  if (!Number.isFinite(lat) || !Number.isFinite(lon)) return null;
  if (lat < -90 || lat > 90 || lon < -180 || lon > 180) return null;
  const radiusRaw = params.get("radius_m");
  const radiusM = radiusRaw === null ? DEFAULT_RADIUS_M : Number(radiusRaw);
  if (!Number.isInteger(radiusM) || radiusM < 1 || radiusM > MAX_RADIUS_M) return null;
  return { lat, lon, radiusM };
}

export function formatDistanceLabel(distanceM: number, precisionLabel: string): string {
  const distance =
    distanceM < 1000 ? `${Math.round(distanceM)} m` : `${(distanceM / 1000).toFixed(1)} km`;
  return `\u2248 ${distance} straight-line \u00b7 recorded point: ${precisionLabel}`;
}

/** Directory href with near params added, current filters kept, pagination reset. */
export function buildNearHref(pathname: string, current: URLSearchParams, near: NearParams): string {
  const next = new URLSearchParams(current);
  next.delete("cursor");
  next.set("near", "1");
  next.set("lat", String(near.lat));
  next.set("lon", String(near.lon));
  next.set("radius_m", String(near.radiusM));
  return `${pathname}?${next.toString()}`;
}

/** Directory href with near params removed (all other filters preserved). */
export function buildClearNearHref(pathname: string, current: URLSearchParams): string {
  const next = new URLSearchParams(current);
  for (const key of ["near", "lat", "lon", "radius_m", "cursor"]) next.delete(key);
  const query = next.toString();
  return query ? `${pathname}?${query}` : pathname;
}
