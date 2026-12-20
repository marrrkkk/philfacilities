/**
 * The only runtime module that reads process.env.
 *
 * NEXT_PUBLIC_* keys are referenced statically so Next.js inlines them into the
 * browser bundle at build time. Server-only values (API_BASE_URL, NODE_ENV) are
 * exported here too, but must never be used in client components. next.config.ts
 * and the Playwright/scripts tooling are the other allowed env readers.
 */

function trimmed(value: string | undefined): string | undefined {
  const valueTrimmed = value?.trim();
  return valueTrimmed ? valueTrimmed : undefined;
}

const publicApiUrl = process.env.NEXT_PUBLIC_API_URL;

export const env = {
  /** Server-side API origin; browser code must use the proxy or publicApiUrl. */
  apiBaseUrl: process.env.API_BASE_URL,
  publicApiUrl,
  /** Normalized public API origin for browser code (trailing slashes removed). */
  browserApiBase: publicApiUrl?.trim().replace(/\/+$/, "") || undefined,
  /** Public Uppies uptime status page URL; unset hides every Status link. */
  statusUrl: trimmed(process.env.NEXT_PUBLIC_STATUS_URL),
  basePath: process.env.NEXT_PUBLIC_BASE_PATH ?? "/facilities",

  mapTileUrl: process.env.NEXT_PUBLIC_MAP_TILE_URL,
  mapTileAttribution: process.env.NEXT_PUBLIC_MAP_TILE_ATTRIBUTION,
  mapTileMaxZoom: process.env.NEXT_PUBLIC_MAP_TILE_MAXZOOM,
  satelliteTileUrl: process.env.NEXT_PUBLIC_SATELLITE_TILE_URL,
  satelliteTileAttribution: process.env.NEXT_PUBLIC_SATELLITE_TILE_ATTRIBUTION,

  correctionIntakeEnabled: process.env.NEXT_PUBLIC_CORRECTION_INTAKE_ENABLED === "true",
  /** Offline shell (service worker). Off unless exactly "true"; see public/sw.js. */
  pwaEnabled: process.env.NEXT_PUBLIC_PWA_ENABLED === "true",
  correctionTurnstileSiteKey: trimmed(process.env.NEXT_PUBLIC_CORRECTION_TURNSTILE_SITEKEY),

  nodeEnv: process.env.NODE_ENV,
  isDevelopment: process.env.NODE_ENV === "development",
  isProduction: process.env.NODE_ENV === "production",
} as const;
