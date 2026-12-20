/* PhilFacilities offline shell.
 *
 * Scope: registration scope (the /facilities basePath in production).
 * Only directory navigations are cached, so a visitor with no signal
 * can still open the directory shell.
 * Every other navigation (facility profiles, directory results with
 * query strings, ...) is network-only and is never stored: facility
 * data is no-store by policy (docs/web.md §2), and a cached profile
 * could outlive a merge or unpublication.
 *
 * API traffic is NEVER cached either: anything under /api/ or /v1/
 * goes straight to the network.
 *
 * Rollback: set NEXT_PUBLIC_PWA_ENABLED=false in the deployment. The
 * registration component then unregisters this worker AND deletes all
 * pf-shell-* caches on the next visit.
 */
const CACHE = "pf-shell-v1";

// Pages worth having offline, relative to the registration scope.
const PRECACHE_PATHS = ["directory"];

// Navigation caching allowlist (scope-relative path segments).
const ALLOWLIST = ["directory"];

function scopeBase() {
  // self.registration.scope ends with "/" (e.g. https://host/facilities/).
  return self.registration.scope;
}

function relativePath(url) {
  return url.pathname.slice(new URL(scopeBase()).pathname.length);
}

function isAllowlistedNavigation(url) {
  const path = relativePath(url);
  return ALLOWLIST.some((segment) => path === segment || path.startsWith(`${segment}/`));
}

function isApiTraffic(url) {
  return url.pathname.includes("/api/") || url.pathname.includes("/v1/");
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE);
      const base = scopeBase();
      await Promise.allSettled(
        PRECACHE_PATHS.map((path) => cache.add(new URL(path, base).href)),
      );
      await self.skipWaiting();
    })(),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    (async () => {
      const keys = await caches.keys();
      await Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key)));
      await self.clients.claim();
    })(),
  );
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;

  let url;
  try {
    url = new URL(request.url);
  } catch {
    return;
  }
  if (url.origin !== self.location.origin) return;
  if (isApiTraffic(url)) return; // network only — never cached, never served stale

  if (request.mode === "navigate") {
    if (!isAllowlistedNavigation(url)) return; // network only, never stored
    event.respondWith(
      (async () => {
        try {
          const response = await fetch(request);
          const cache = await caches.open(CACHE);
          cache.put(request, response.clone());
          return response;
        } catch {
          const cached = await caches.match(request);
          if (cached) return cached;
          // Destination-aware fallback: only other allowlisted pages.
          return caches.match(new URL("directory", scopeBase()).href);
        }
      })(),
    );
    return;
  }

  if (url.pathname.includes("/_next/static/")) {
    event.respondWith(
      (async () => {
        const cached = await caches.match(request);
        if (cached) return cached;
        const response = await fetch(request);
        const cache = await caches.open(CACHE);
        cache.put(request, response.clone());
        return response;
      })(),
    );
  }
});
