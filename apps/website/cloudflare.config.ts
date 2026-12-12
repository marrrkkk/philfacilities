import { bindings, defineConfig, defineWorker } from "cf/config";

export default defineConfig({
  worker: defineWorker({
    name: "philfacilities-web",
    domains: ["philapi.org"],
    entrypoint: "vinext/server/fetch-handler",
    compatibilityDate: "2026-12-12",
    assets: {
      htmlHandling: "none",
      notFoundHandling: "none",
      runWorkerFirst: ["/*", "!/_next/static/*", "!/*/_next/static/*"],
    },
    env: {
      ASSETS: bindings.assets(),
      API_BASE_URL: bindings.text(
        "https://philfacilities-api-f4c4b7a4d35d.herokuapp.com",
      ),
    },
  }),
});
