/* PhilFacilities offline shell.
 *
 * Scope: the /facilities app shell plus the saved-list and emergency
 * pages, so a visitor with no signal can still open their saved
 * facilities list and first-aid topics. Facility API traffic is NEVER
 * cached: facility data is no-store by policy (docs/web.md §2), and a
 * stale cached record would misrepresent merged/unpublished facilities.
 * Anything under /api/ or /v1/ goes straight to the network.
 *
 * Rollback: set NEXT_PUBLIC_PWA_ENABLED=false in the deployment; the
 * registration component then unregisters this worker and clears caches.
 */
const CACHE = "pf-shell-v1";
const PRECACHE_URLS = [
  "/facilities/saved",
  "/facilities/emergency",
  "/facilities/emergency/animal-bite-rabies",
  "/facilities/emergency/snakebite",
  "/facilities/emergency/chest-pain-stroke",
];

function isApiTraffic(url) {
  return url.pathname.includes("/api/") || url.pathname.includes("/v1/");
}

self.addEventListener("install", (event) => {
  event.waitUntil(
    (async () => {
      const cache = await caches.open(CACHE);
      // One failed precache URL must not abort the whole install.
      await Promise.allSettled(PRECACHE_URLS.map((url) => cache.add(url)));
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
    event.respondWith(
      (async () => {
        try {
          const response = await fetch(request);
          const cache = await caches.open(CACHE);
          cache.put(request, response.clone());
          return response;
        } catch {
          const cached = await caches.match(request, { ignoreSearch: true });
          if (cached) return cached;
          return caches.match("/facilities/emergency", { ignoreSearch: true });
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
