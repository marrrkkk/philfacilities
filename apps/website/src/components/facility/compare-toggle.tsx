"use client";

import Link from "next/link";
import { useSyncExternalStore } from "react";

import {
  COMPARE_CHANGED_EVENT,
  COMPARE_MAX,
  loadCompareIds,
  notifyCompareChanged,
  toggleCompareId,
} from "@/lib/compare-facilities";
import { t } from "@/lib/i18n";
import { useLocale } from "@/lib/use-locale";

function subscribe(onChange: () => void): () => void {
  window.addEventListener("storage", onChange);
  window.addEventListener(COMPARE_CHANGED_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(COMPARE_CHANGED_EVENT, onChange);
  };
}

/** Client island: add/remove this facility from the compare selection (max 3 ids). */
export function CompareToggle({ facilityId, displayName }: { facilityId: string; displayName: string }) {
  const locale = useLocale();
  const joined = useSyncExternalStore(
    subscribe,
    () => loadCompareIds().join(","),
    () => "",
  );
  const ids = joined ? joined.split(",") : [];
  const selected = ids.includes(facilityId);
  const full = !selected && ids.length >= COMPARE_MAX;

  return (
    <span className="inline-flex flex-wrap items-center gap-[10px]">
      <button
        type="button"
        aria-pressed={selected}
        disabled={full}
        aria-label={selected ? `Remove ${displayName} from comparison` : `Add ${displayName} to comparison`}
        className="border border-[#505a5f] bg-white px-[12px] py-[6px] font-sans text-[19px] leading-[25px] text-[#0b0c0c] hover:bg-[#f3f2f1] disabled:opacity-50"
        onClick={() => {
          toggleCompareId(facilityId);
          notifyCompareChanged();
        }}
      >
        {selected ? "In comparison" : t(locale, "compare")}
      </button>
      {ids.length >= 2 ? (
        <Link
          href={`/compare?ids=${ids.map(encodeURIComponent).join(",")}`}
          aria-label="Compare selected facilities"
          className="font-sans text-[19px] leading-[25px]"
        >
          Compare selected ({ids.length})
        </Link>
      ) : null}
    </span>
  );
}
