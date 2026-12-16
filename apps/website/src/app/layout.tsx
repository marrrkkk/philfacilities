import type { Metadata } from "next";
import { connection } from "next/server";

import { Chrome } from "@/components/layout/chrome";
import { HydrationMarker } from "@/components/layout/hydration-marker";
import { PhaseBanner } from "@/components/layout/phase-banner";
import { SiteFooter } from "@/components/layout/site-footer";
import "maplibre-gl/dist/maplibre-gl.css";

import "./globals.css";

// Typefaces are Figtree, Inter and JetBrains Mono, self-hosted via @font-face
// in globals.css (Fontsource builds, SIL OFL; see docs/design-system.md).

export const metadata: Metadata = {
  title: {
    default: "PhilFacilities — Source-linked Philippine facilities data",
    template: "%s — PhilFacilities",
  },
  description:
    "An open, source-linked registry of Philippine schools and health facilities with provenance, geography, and measured data quality.",
  applicationName: "PhilFacilities",
  other: { license: "Apache-2.0 (code only; data rights vary by source)" },
  openGraph: {
    title: "PhilFacilities",
    description:
      "Search source-linked Philippine schools and health facilities, then inspect where every record came from.",
    type: "website",
  },
};

export default async function RootLayout({ children }: Readonly<{ children: React.ReactNode }>) {
  // Nonce-based CSP requires dynamic rendering so every response gets a fresh
  // nonce attached to its scripts. Root-level connection() opts all routes in.
  await connection();

  return (
    <html lang="en-PH">
      <body className="flex min-h-screen flex-col">
        <HydrationMarker />
        <a href="#main-content" className="skip-link">
          Skip to main content
        </a>
        <Chrome phaseBanner={<PhaseBanner />} footer={<SiteFooter />}>
          {children}
        </Chrome>
      </body>
    </html>
  );
}
