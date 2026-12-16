import type { MetadataRoute } from "next";

import { env } from "@/lib/env";

/**
 * Web app manifest (served under the /facilities basePath). Icons reuse
 * the existing SVG app icon; richer PNG icon sets can be added later
 * without changing the offline behaviour in public/sw.js.
 */
export default function manifest(): MetadataRoute.Manifest {
  const basePath = env.basePath;
  return {
    name: "PhilFacilities — Philippine facility registry",
    short_name: "PhilFacilities",
    description:
      "Search published, source-linked Philippine schools, health facilities, and public-service facilities.",
    start_url: `${basePath}/`,
    scope: `${basePath}/`,
    display: "standalone",
    background_color: "#ffffff",
    theme_color: "#1d70b8",
    icons: [
      {
        src: `${basePath}/icon.svg`,
        sizes: "any",
        type: "image/svg+xml",
        purpose: "any",
      },
    ],
  };
}
