"use client";

import { usePathname } from "next/navigation";
import type { ReactNode } from "react";

import { ServiceWorkerRegister } from "@/components/layout/service-worker-register";
import { SiteHeader } from "@/components/layout/site-header";

/**
 * Route-aware page chrome. The map is a full-viewport application screen:
 * on /map the phase banner and footer are omitted and the main region is
 * clipped to the space below the header, so the page itself never scrolls
 * (the atlas manages its own internal scrolling). Every other route keeps
 * the standard banner → content → footer flow. Client-side because soft
 * navigations do not re-render the server layout.
 */
export function Chrome({
  phaseBanner,
  footer,
  children,
}: {
  phaseBanner: ReactNode;
  footer: ReactNode;
  children: ReactNode;
}) {
  const pathname = usePathname();
  const isMap = pathname?.endsWith("/map") ?? false;
  // The API docs page is a standalone app with its own header and layout.
  const isDocs = pathname?.endsWith("/api/docs") ?? false;
  const isAppScreen = isMap || isDocs;

  return (
    <>
      <ServiceWorkerRegister />
      {isDocs ? null : <SiteHeader />}
      {isAppScreen ? null : phaseBanner}
      <main
        id="main-content"
        tabIndex={-1}
        className={
          isAppScreen
            ? "min-h-0 flex-1 overflow-hidden outline-none [&:focus:not(:focus-visible)]:bg-transparent"
            : "flex-1 outline-none [&:focus:not(:focus-visible)]:bg-transparent"
        }
      >
        {children}
      </main>
      {isAppScreen ? null : footer}
    </>
  );
}
