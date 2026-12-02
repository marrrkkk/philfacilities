import type * as MapLibre from "maplibre-gl";

/**
 * MapLibre v6 normally discovers its worker relative to the imported module.
 * Next.js/Turbopack does not preserve that relationship, so the worker must be
 * served from a known same-origin URL. The predev/prebuild scripts copy the
 * matching worker version into `public/vendor/maplibre-gl/`.
 */
const BASE_PATH = process.env.NEXT_PUBLIC_BASE_PATH ?? "/facilities";

export const MAPLIBRE_WORKER_ROOT = `${BASE_PATH}/vendor/maplibre-gl`;

export function configureMapLibreWorker(maplibregl: typeof MapLibre): void {
  maplibregl.setWorkerUrl(
    `${MAPLIBRE_WORKER_ROOT}/${maplibregl.getVersion()}/maplibre-gl-worker.mjs`,
  );
}
