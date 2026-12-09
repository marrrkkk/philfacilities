import { formatDate, formatNumber } from "@/lib/format";

export type DirectoryStats = {
  published: number | null;
  geocoded: number | null;
  datasets: number | null;
  agencies: number | null;
  asOf: string | null;
};

/**
 * The measured-coverage strip. It has no client hooks, so the streamed
 * statistics response can render it on the server without shipping the markup
 * logic in the directory bundle.
 */
export function DirectoryStatsStrip({ stats }: { stats: DirectoryStats | null }) {
  if (!stats) return null;
  return (
    <>
      <dl className="mt-8 grid grid-cols-2 gap-x-6 gap-y-5 border-y border-border py-5 sm:grid-cols-4 sm:gap-x-0">
        {([
          { label: "Published facilities", value: stats.published },
          { label: "With coordinates", value: stats.geocoded },
          { label: "Source datasets", value: stats.datasets },
          { label: "Publishing agencies", value: stats.agencies },
        ] as { label: string; value: number | null }[]).map(({ label, value }, index) => (
          <div
            key={label}
            className={index > 0 ? "sm:border-l sm:border-border sm:pl-6" : undefined}
          >
            <dd className="font-display text-3xl font-extrabold leading-none sm:text-4xl">
              {value === null ? "—" : formatNumber(value)}
            </dd>
            <dt className="mt-2 font-ui text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              {label}
            </dt>
          </div>
        ))}
      </dl>
      {stats.asOf ? (
        <p className="mt-2 font-ui text-xs text-muted-foreground">
          Measured from the public API · as of {formatDate(stats.asOf)}
        </p>
      ) : null}
    </>
  );
}
