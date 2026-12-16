"use client";

import Link from "next/link";
import { useEffect, useState } from "react";

import { FacilityCard } from "@/components/directory/facility-card";
import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import {
  ApiError,
  getFacility,
  getTaxonomy,
  type FacilityDetail,
} from "@/lib/api";
import {
  loadSavedFacilities,
  notifySavedChanged,
  removeSavedFacility,
  type SavedFacilityRef,
} from "@/lib/saved-facilities";
import { categoryLabels, subtypeOptions } from "@/lib/taxonomy";

interface SavedEntry {
  ref: SavedFacilityRef;
  facility: FacilityDetail | null;
  unavailable: boolean;
}

/**
 * Saved facilities are identifier references only: each entry is re-fetched
 * on load so merges/redirects resolve to the canonical record and nothing
 * stale is rendered from storage.
 */
export default function SavedPage() {
  const [entries, setEntries] = useState<SavedEntry[] | null>(null);
  const [categoryLabelMap, setCategoryLabelMap] = useState<Record<string, string>>({});
  const [subtypeLabelMap, setSubtypeLabelMap] = useState<Record<string, string>>({});

  useEffect(() => {
    let cancelled = false;
    const refs = loadSavedFacilities();
    void getTaxonomy()
      .then((taxonomy) => {
        if (cancelled) return;
        setCategoryLabelMap(categoryLabels(taxonomy));
        setSubtypeLabelMap(
          Object.fromEntries(subtypeOptions(taxonomy).map((o) => [o.code, o.label])),
        );
      })
      .catch(() => undefined);
    void Promise.allSettled(refs.map((ref) => getFacility(ref.slug ?? ref.id))).then((results) => {
      if (cancelled) return;
      setEntries(
        refs.map((ref, index) => {
          const result = results[index];
          if (result.status === "fulfilled") {
            return { ref, facility: result.value, unavailable: false };
          }
          const unavailable =
            result.reason instanceof ApiError && result.reason.status === 404;
          return { ref, facility: null, unavailable };
        }),
      );
    });
    return () => {
      cancelled = true;
    };
  }, []);

  const remove = (id: string) => {
    removeSavedFacility(id);
    notifySavedChanged();
    setEntries((current) => (current ?? []).filter((entry) => entry.ref.id !== id));
  };

  return (
    <div className="container-page py-10">
      <Breadcrumbs items={[{ href: "/directory", label: "Directory" }, { label: "Saved facilities" }]} />
      <header className="mb-[30px] max-w-3xl">
        <p className="eyebrow mb-[5px]">Saved on this device</p>
        <h1 className="font-display text-4xl font-extrabold tracking-tight sm:text-5xl">
          Saved facilities
        </h1>
        <p className="mb-0 mt-[10px] font-sans text-[19px] leading-[25px]">
          Your saved list lives only in this browser. Entries are re-checked against the
          registry each visit, so merged or unpublished facilities are flagged instead of
          shown stale.
        </p>
      </header>

      {entries === null ? (
        <p className="font-sans text-[19px] leading-[25px]">Loading saved facilities…</p>
      ) : entries.length === 0 ? (
        <div className="max-w-2xl">
          <p className="font-sans text-[19px] leading-[25px]">
            No saved facilities yet. Use the Save button on a facility card or profile to
            keep it here for a future visit.
          </p>
          <p className="mt-[15px] font-sans text-[19px] leading-[25px]">
            <Link href="/directory">Browse the directory</Link>
          </p>
        </div>
      ) : (
        <div>
          {entries.map((entry) =>
            entry.facility ? (
              <FacilityCard
                key={entry.ref.id}
                facility={entry.facility}
                categoryLabel={categoryLabelMap[entry.facility.facility_type]}
                subtypeLabel={
                  entry.facility.facility_subtype
                    ? subtypeLabelMap[entry.facility.facility_subtype]
                    : undefined
                }
              />
            ) : (
              <div key={entry.ref.id} className="border-b border-[#cecece] py-[20px]">
                <p className="m-0 font-sans text-[19px] leading-[25px]">
                  <strong>{entry.ref.displayName}</strong> —{" "}
                  {entry.unavailable
                    ? "this saved facility is no longer published."
                    : "could not be loaded right now."}{" "}
                  <button
                    type="button"
                    className="underline underline-offset-4"
                    onClick={() => remove(entry.ref.id)}
                  >
                    Remove from saved list
                  </button>
                </p>
              </div>
            ),
          )}
        </div>
      )}
    </div>
  );
}
