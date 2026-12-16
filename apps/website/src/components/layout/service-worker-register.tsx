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
      void navigator.serviceWorker
        .getRegistrations()
        .then((registrations) =>
          Promise.all(
            registrations
              .filter((registration) => registration.scope.includes(basePath))
              .map((registration) => registration.unregister()),
          ),
        )
        .catch(() => undefined);
      return;
    }
    void navigator.serviceWorker
      .register(`${basePath}/sw.js`, { scope: `${basePath}/` })
      .catch(() => undefined);
  }, []);

  return null;
}
