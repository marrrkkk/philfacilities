import { NextResponse, type NextRequest } from "next/server";

import { env } from "@/lib/env";
import { satellitePreviewTileUrl } from "@/lib/map-style";

/**
 * Content Security Policy for the web application.
 *
 * A fresh nonce is generated for every document request and stored on the
 * request headers so Next.js can attach it to framework, page, and inline
 * scripts. The same policy is set on the response. Pages that rely on the
 * nonce must be dynamically rendered; the root layout awaits `connection()`
 * for that reason.
 *
 * The API, profile basemap, satellite imagery, and development HMR endpoints
 * are the only external origins allowed. Production keeps the demo's
 * OpenStreetMap and Esri defaults unless the deployment sets licensed tile
 * providers.
 */
function originOf(value: string | undefined, fallback: string): string {
  const candidate = value?.trim() || fallback;
  try {
    return new URL(candidate).origin;
  } catch {
    return new URL(fallback).origin;
  }
}

const API_ORIGIN = originOf(
  env.publicApiUrl ?? env.apiBaseUrl,
  "http://127.0.0.1:8010",
);

const TILE_ORIGIN = originOf(
  env.mapTileUrl,
  "https://tile.openstreetmap.org",
);

const SATELLITE_ORIGIN = originOf(
  env.satelliteTileUrl,
  "https://server.arcgisonline.com",
);

// The widget only renders when intake is enabled and a site key is configured.
// Keep the extra origins behind that same gate so every other deployment keeps
// its current strict policy (including frame-src 'none').
const TURNSTILE_ORIGIN = "https://challenges.cloudflare.com";
const TURNSTILE_ENABLED =
  env.correctionIntakeEnabled &&
  Boolean(env.correctionTurnstileSiteKey);

function buildPolicy(nonce: string, request: NextRequest): string {
  const isDev = env.isDevelopment;
  const isHttps =
    request.nextUrl.protocol === "https:" ||
    request.headers.get("x-forwarded-proto")?.split(",")[0]?.trim() === "https";
  const httpOrigin = request.nextUrl.origin;
  const wsOrigin = httpOrigin.replace(/^http/, "ws");

  const scriptSources = ["'self'", `'nonce-${nonce}'`, "'strict-dynamic'"];
  if (isDev) scriptSources.push("'unsafe-eval'");
  if (TURNSTILE_ENABLED) scriptSources.push(TURNSTILE_ORIGIN);

  const connectSources = ["'self'", API_ORIGIN, TILE_ORIGIN, SATELLITE_ORIGIN];
  if (TURNSTILE_ENABLED) connectSources.push(TURNSTILE_ORIGIN);
  if (isDev) connectSources.push(wsOrigin);

  const directives = [
    "default-src 'self'",
    `script-src ${scriptSources.join(" ")}`,
    `style-src 'self' 'nonce-${nonce}'`,
    // MapLibre positions its canvas and controls with inline style mutations.
    "style-src-attr 'unsafe-inline'",
    `img-src 'self' data: blob: ${TILE_ORIGIN} ${SATELLITE_ORIGIN}`,
    "font-src 'self'",
    "worker-src 'self' blob:",
    `connect-src ${connectSources.join(" ")}`,
    "media-src 'none'",
    "object-src 'none'",
    `frame-src ${TURNSTILE_ENABLED ? `'self' ${TURNSTILE_ORIGIN}` : "'none'"}`,
    "frame-ancestors 'none'",
    "base-uri 'self'",
    "form-action 'self'",
    "manifest-src 'self'",
    // Only upgrade subresources when the document itself is HTTPS. Local
    // LAN access over HTTP has no TLS listener, so an unconditional upgrade
    // would block every script and stylesheet.
    ...(isHttps ? ["upgrade-insecure-requests"] : []),
  ];

  return directives.join("; ");
}

function addMapHints(response: NextResponse, request: NextRequest) {
  if (!request.nextUrl.pathname.endsWith("/map")) return;
  // Start the connection and the country underlay with the response headers,
  // before the browser parses the atlas bundle and mounts the canvas. The
  // zoom-4 tile covers the whole archipelago, so it is the first thing the
  // satellite canvas draws even when the user switches modes client-side.
  response.headers.append("Link", `<${SATELLITE_ORIGIN}>; rel=preconnect`);
  response.headers.append("Link", `<${SATELLITE_ORIGIN}>; rel=dns-prefetch`);
  response.headers.append(
    "Link",
    `<${satellitePreviewTileUrl(4)}>; rel=preload; as=image`,
  );
  if (request.nextUrl.searchParams.get("view") !== "satellite") return;
  // A satellite deep link also preloads the first sharp level that the initial
  // fit requests, so the blur has a head start on a single connection.
  response.headers.append(
    "Link",
    `<${satellitePreviewTileUrl(6)}>; rel=preload; as=image; media="(min-width: 768px)"`,
  );
  response.headers.append(
    "Link",
    `<${satellitePreviewTileUrl(5)}>; rel=preload; as=image; media="(max-width: 767px)"`,
  );
}

export function proxy(request: NextRequest) {
  const nonce = btoa(crypto.randomUUID());
  const policy = buildPolicy(nonce, request);

  const requestHeaders = new Headers(request.headers);
  requestHeaders.set("x-nonce", nonce);
  requestHeaders.set("Content-Security-Policy", policy);

  const response = NextResponse.next({ request: { headers: requestHeaders } });
  response.headers.set("Content-Security-Policy", policy);
  addMapHints(response, request);
  return response;
}

export const config = {
  matcher: [
    // Next prefixes every matcher with basePath. The negative matcher below
    // therefore covers /facilities/<route> but not /facilities itself, so the
    // landing page needs its own root matcher.
    "/",
    {
      // With basePath="/facilities" the prefix is part of the incoming path.
      source:
        "/((?!_next/static|_next/image|facilities/_next/static|facilities/_next/image|favicon.ico|vendor/).*)",
      missing: [
        { type: "header", key: "next-router-prefetch" },
        { type: "header", key: "purpose", value: "prefetch" },
      ],
    },
  ],
};
