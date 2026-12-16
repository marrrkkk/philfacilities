"use client";

import { useEffect } from "react";

import { env } from "@/lib/env";

/**
 * Registers the offline-shell service worker only when the deployment
 * sets NEXT_PUBLIC_PWA_ENABLED=true. When the flag is off, any existing
 * registration for this scope is removed and its caches cleared, which
 * is the documented rollback path (see public/sw.js).
 */
export function ServiceWorkerRegister() {
  useEffect(() => {
    if (typeof navigator === "undefined" || !("serviceWorker" in navigator)) return;
    const basePath = env.basePath;
    if (!env.pwaEnabled) {
      // Rollback: unregister scoped workers AND delete pf-shell-* caches
      // so no cached pages survive the flag being turned off.
      void (async () => {
        const registrations = await navigator.serviceWorker.getRegistrations();
        await Promise.all(
          registrations
            .filter((registration) => registration.scope.includes(basePath))
            .map((registration) => registration.unregister()),
        );
        if ("caches" in window) {
          const keys = await caches.keys();
          await Promise.all(
            keys.filter((key) => key.startsWith("pf-shell-")).map((key) => caches.delete(key)),
          );
        }
      })().catch(() => undefined);
      return;
    }
    void navigator.serviceWorker
      .register(`${basePath}/sw.js`, { scope: `${basePath}/` })
      .catch(() => undefined);
  }, []);

  return null;
}
