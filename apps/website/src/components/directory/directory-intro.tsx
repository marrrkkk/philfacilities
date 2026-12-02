"use client";

import { useDirectorySearch } from "@/components/directory/directory-search";
import { formatDate, formatNumber } from "@/lib/format";

export type DirectoryStats = {
  published: number | null;
  geocoded: number | null;
  datasets: number | null;
  agencies: number | null;
  asOf: string | null;
};

/**
 * Landing state mirrors the open-data portal pattern: headline, search, and a
 * measured coverage strip. Once a search is submitted the strip is replaced by
 * the browse heading, so the result list owns the page. Typing alone does not
 * change the view.
 */
export function DirectoryIntro({
  stats,
  filtered,
}: {
  stats: DirectoryStats | null;
  filtered: boolean;
}) {
  const { query } = useDirectorySearch();
  // `query` is only set on submit; the controlled `input` is not, so coverage
  // stays visible while the user is still typing.
  const browsing = filtered || Boolean(query);

  if (browsing) {
    return (
      <header className="max-w-3xl">
        <p className="eyebrow text-[#0038a8]">Facility directory</p>
        <h1 className="mt-2 font-display text-4xl font-extrabold tracking-tight sm:text-5xl">
          Browse facilities
        </h1>
        <p className="mt-2 font-sans text-base leading-relaxed text-[#5a5a58]">
          Search by name, place, or agency identifier, then narrow the results with the filters
          below. Coverage figures are hidden while you search.
        </p>
      </header>
    );
  }

  return (
    <section aria-labelledby="directory-title" className="max-w-4xl">
      <p className="eyebrow text-[#0038a8]">Open facility registry</p>
      <h1
        id="directory-title"
        className="mt-2 font-display text-4xl font-extrabold tracking-tight sm:text-5xl"
      >
        Public facility data you can search, verify and reuse
      </h1>
      <p className="mt-3 max-w-2xl font-sans text-base leading-relaxed text-[#5a5a58]">
        Canonical, source-linked records for Philippine schools, health facilities, government
        offices, and community venues. Every record keeps its agency identifier and publication
        decision.
      </p>
      {stats ? (
        <dl className="mt-8 grid grid-cols-2 gap-x-6 gap-y-5 border-y border-[#d1d8e6] py-5 sm:grid-cols-4 sm:gap-x-0">
          {([
            { label: "Published facilities", value: stats.published },
            { label: "With coordinates", value: stats.geocoded },
            { label: "Source datasets", value: stats.datasets },
            { label: "Publishing agencies", value: stats.agencies },
          ] as { label: string; value: number | null }[]).map(({ label, value }, index) => (
            <div
              key={label}
              className={
                index > 0
                  ? "sm:border-l sm:border-[#d1d8e6] sm:pl-6"
                  : undefined
              }
            >
              <dd className="font-display text-3xl font-extrabold leading-none sm:text-4xl">
                {value === null ? "—" : formatNumber(value)}
              </dd>
              <dt className="mt-2 font-ui text-xs font-semibold uppercase tracking-wide text-[#5a5a58]">
                {label}
              </dt>
            </div>
          ))}
        </dl>
      ) : null}
      {stats?.asOf ? (
        <p className="mt-2 font-ui text-xs text-[#5a5a58]">
          Measured from the public API · as of {formatDate(stats.asOf)}
        </p>
      ) : null}
    </section>
  );
}
