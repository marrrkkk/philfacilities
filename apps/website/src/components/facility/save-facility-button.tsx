"use client";

import { useSyncExternalStore } from "react";

import { t } from "@/lib/i18n";
import {
  SAVED_CHANGED_EVENT,
  isSavedFacility,
  notifySavedChanged,
  toggleSavedFacility,
} from "@/lib/saved-facilities";
import { useLocale } from "@/lib/use-locale";

function subscribe(onChange: () => void): () => void {
  window.addEventListener("storage", onChange);
  window.addEventListener(SAVED_CHANGED_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(SAVED_CHANGED_EVENT, onChange);
  };
}

/**
 * Client island: toggles this facility in the local saved list.
 * Only the identifier ref is stored; the list re-fetches fresh data.
 * `useSyncExternalStore` keeps every mounted button in sync without
 * effect-driven state.
 */
export function SaveFacilityButton({
  facility,
}: {
  facility: { id: string; slug?: string | null; display_name: string };
}) {
  const locale = useLocale();
  const saved = useSyncExternalStore(
    subscribe,
    () => isSavedFacility(facility.id),
    () => false,
  );

  return (
    <button
      type="button"
      aria-pressed={saved}
      aria-label={
        saved
          ? `Remove ${facility.display_name} from saved facilities`
          : `Save ${facility.display_name}`
      }
      className="border border-[#505a5f] bg-white px-[12px] py-[6px] font-sans text-[19px] leading-[25px] text-[#0b0c0c] hover:bg-[#f3f2f1]"
      onClick={() => {
        toggleSavedFacility({
          id: facility.id,
          slug: facility.slug ?? null,
          displayName: facility.display_name,
          savedAt: new Date().toISOString(),
        });
        notifySavedChanged();
      }}
    >
      {saved ? t(locale, "saved") : t(locale, "save")}
    </button>
  );
}
