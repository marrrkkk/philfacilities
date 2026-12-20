"use client";

import type { ReactNode } from "react";

import { useDirectorySearch } from "@/components/directory/directory-search";

/**
 * Landing state mirrors the open-data portal pattern: headline, search, and a
 * measured coverage strip. Once a search is submitted the strip is replaced by
 * the browse heading, so the result list owns the page. Typing alone does not
 * change the view.
 */
export function DirectoryIntro({
  filtered,
  coverage,
}: {
  filtered: boolean;
  /** Coverage strip, streamed by the page. */
  coverage?: ReactNode;
}) {
  const { query } = useDirectorySearch();
  // `query` is only set on submit; the controlled `input` is not, so coverage
  // stays visible while the user is still typing.
  const browsing = filtered || Boolean(query);

  if (browsing) {
    return (
      <header className="max-w-3xl">
        <p className="eyebrow mb-[5px]">Facility directory</p>
        <h1 className="mt-2 font-display text-4xl font-extrabold tracking-tight sm:text-5xl">
          Browse facilities
        </h1>
        <p className="mb-0 mt-[10px] max-w-2xl font-sans text-[19px] leading-[25px]">
          Search by name, place, or agency identifier, then narrow the results with the filters
          below. Coverage figures are hidden while you search.
        </p>
      </header>
    );
  }

  return (
    <section aria-labelledby="directory-title">
      <p className="eyebrow mb-[5px]">Open facility registry</p>
      <h1
        id="directory-title"
        className="mt-2 font-display text-4xl font-extrabold tracking-tight sm:text-5xl"
      >
        Public facility data you can search, verify and reuse
      </h1>
      <p className="mb-0 mt-[10px] max-w-2xl font-sans text-[19px] leading-[25px]">
        Canonical, source-linked records for Philippine schools, health facilities, government
        offices, and community venues. Every record keeps its agency identifier and publication
        decision.
      </p>
      <p className="mb-0 mt-[15px] max-w-2xl font-sans text-[19px] leading-[25px]">
        Spot an error in a record? Open its profile and use “Report a correction” — it opens a
        GitHub issue for maintainer review and never edits the record directly.
      </p>
      {coverage}
    </section>
  );
}
