import type { NextConfig } from "next";

const apiBaseUrl = (
  process.env.API_BASE_URL ??
  process.env.NEXT_PUBLIC_API_URL ??
  "http://127.0.0.1:8010"
).replace(/\/+$/, "");

const securityHeaders = [
  { key: "X-Content-Type-Options", value: "nosniff" },
  { key: "X-Frame-Options", value: "DENY" },
  { key: "Referrer-Policy", value: "strict-origin-when-cross-origin" },
  // Geolocation is allowed for our own origin (Near me); camera/microphone stay off.
  { key: "Permissions-Policy", value: "camera=(), microphone=(), geolocation=(self)" },
  { key: "Cross-Origin-Opener-Policy", value: "same-origin" },
  // The Content Security Policy is generated per request with a nonce in
  // `src/proxy.ts`. Do not add a second CSP header here: multiple policies
  // combine and would block the nonce-bearing scripts.
];

const nextConfig: NextConfig = {
  // The web client is one dataset of philapi.tech. Keep every route under
  // /facilities so sibling datasets can be added at their own paths later.
  basePath: "/facilities",
  poweredByHeader: false,
  reactStrictMode: true,
  transpilePackages: ["@philfacilities/api-client"],
  allowedDevOrigins: ["127.0.0.1", "localhost"],
  experimental: {
    optimizePackageImports: ["lucide-react"],
  },
  async redirects() {
    return [
      {
        // The app is mounted at /facilities, but a developer or LAN visitor
        // naturally opens the bare origin. Keep the documented root redirect
        // working locally without letting basePath double-prefix the target.
        source: "/",
        destination: "/facilities",
        basePath: false,
        permanent: false,
      },
      {
        source: "/explore",
        destination: "/facilities/explore",
        basePath: false,
        permanent: false,
      },
      {
        // Facility details used to live at app/facilities/[id], rendering as
        // /facilities/facilities/<slug> under the basePath. They now live at
        // app/[id]; keep old shared links working.
        source: "/facilities/facilities/:id",
        destination: "/facilities/:id",
        basePath: false,
        permanent: true,
      },
      {
        // Same bare-origin rescue for the directory: hand-typed or stale
        // /directory?sort=relevance&q=... links (e.g. from the pre-fix
        // landing search form) land on the real route instead of a 404.
        // Next passes the query string through to the destination.
        source: "/directory",
        destination: "/facilities/directory",
        basePath: false,
        permanent: false,
      },
    ];
  },
  async rewrites() {
    return [
      {
        // Browser components call the API through the web origin. A LAN client
        // then never needs to reach the API's loopback address, and no CORS
        // entry is needed for every address the dev server is reached on.
        // The source includes basePath explicitly because the destination is
        // an external URL.
        source: "/facilities/api/:path*",
        destination: `${apiBaseUrl}/:path*`,
        basePath: false,
      },
    ];
  },
  async headers() {
    return [{ source: "/:path*", headers: securityHeaders }];
  },
};

export default nextConfig;
