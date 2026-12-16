"use client";

import { useRouter } from "next/navigation";
import { useState } from "react";

import { env } from "@/lib/env";
import { t } from "@/lib/i18n";
import { buildNearHref, DEFAULT_RADIUS_M } from "@/lib/near-me";
import { useLocale } from "@/lib/use-locale";

/**
 * Asks the browser for the visitor's location and navigates to the
 * directory's near mode. Denied/timed-out/unavailable locations leave
 * the current results untouched with an explanatory notice — no
 * fallback location is ever invented.
 */
export function NearMeButton() {
  const locale = useLocale();
  const router = useRouter();
  const [notice, setNotice] = useState<string | null>(null);
  const [busy, setBusy] = useState(false);

  const onClick = () => {
    setNotice(null);
    if (typeof navigator === "undefined" || !("geolocation" in navigator)) {
      setNotice("Location is not available in this browser — showing current results.");
      return;
    }
    setBusy(true);
    navigator.geolocation.getCurrentPosition(
      (position) => {
        // router.push treats paths as app-relative (basePath is added for
        // us), so strip the prefix window.location already carries —
        // pushing it verbatim would double it (/facilities/facilities/…).
        const pathname = window.location.pathname;
        const appPath = pathname.startsWith(env.basePath)
          ? pathname.slice(env.basePath.length) || "/"
          : pathname;
        const href = buildNearHref(appPath, new URLSearchParams(window.location.search), {
          lat: position.coords.latitude,
          lon: position.coords.longitude,
          radiusM: DEFAULT_RADIUS_M,
        });
        router.push(href);
      },
      () => {
        setBusy(false);
        setNotice(
          "Location unavailable or permission denied — showing current results. Your location was not requested again.",
        );
      },
      { timeout: 8000, maximumAge: 60_000 },
    );
  };

  return (
    <div>
      <button
        type="button"
        onClick={onClick}
        disabled={busy}
        className="border border-[#505a5f] bg-white px-[12px] py-[6px] font-sans text-[19px] leading-[25px] text-[#0b0c0c] hover:bg-[#f3f2f1] disabled:opacity-60"
      >
        {busy ? "Finding your location…" : t(locale, "near_me")}
      </button>
      {notice ? (
        <p role="status" className="mt-[10px] max-w-2xl font-sans text-[19px] leading-[25px] text-[#484949]">
          {notice}
        </p>
      ) : null}
    </div>
  );
}
