import Link from "next/link";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { Note } from "@/components/methodology/methodology-doc";
import { buttonVariants } from "@/components/ui/button";
import type { DatasetOut, StatisticsOut } from "@/lib/api";
import { formatDateTime, formatNumber } from "@/lib/format";
import { pipelineStages } from "@/lib/methodology";
import { cn } from "@/lib/utils";

export function MethodologyHeader({
  stats,
  sources,
  error,
}: {
  stats: StatisticsOut | null;
  sources: DatasetOut[];
  error: string | null;
}) {
  const snapshot = stats
    ? [
        ["Published records", formatNumber(stats.published_facilities)],
        ["Source releases", formatNumber(stats.source_releases)],
        ["Datasets with a release", formatNumber(sources.filter((source) => source.latest_release).length)],
        ["Records with a point", formatNumber(stats.with_coordinates)],
      ]
    : [];

  return (
    <>
      <Breadcrumbs items={[{ label: "Methodology" }]} />

      <header>
        <p className="eyebrow mb-[5px]">How the registry is built</p>
        <h1 className="mb-[20px] max-w-4xl">
          From an agency file to a public record.
        </h1>
        <p className="mb-[20px] max-w-3xl font-sans text-[24px] leading-[30px]">
          A publisher releases a file: a PDF, a spreadsheet, a map layer. We store the file as
          received, read it with a named parser, check the rows, match them to facilities, and
          publish only what the rights review clears. Every published value links back to its
          source row.
        </p>
        <p className="mb-[20px] max-w-3xl font-sans text-[19px] leading-[25px] text-[#484949]">
          {pipelineStages.length} stages. Every file gets a SHA-256 checksum. Nothing publishes
          without a public rights state and an approved gate. Merges can be undone.
        </p>
        <div className="flex flex-wrap items-center gap-[15px]">
          <Link href="#pipeline" className={cn(buttonVariants({ variant: "primary" }))}>
            See the steps
          </Link>
          <Link href="/data" className={cn(buttonVariants({ variant: "outline" }))}>
            Browse the datasets
          </Link>
          <Link href="/api" className="font-sans text-[19px] leading-[25px]">
            API docs
          </Link>
        </div>
      </header>

      <section aria-labelledby="snapshot-heading" className="mt-[40px]">
        <h2 id="snapshot-heading" className="mb-[5px] font-sans text-[24px] font-bold leading-[30px]">
          In the registry now
        </h2>
        <p className="m-0 font-sans text-base leading-[20px] text-[#484949]">These numbers come from the public API.</p>
        {error ? (
          <div className="mt-[15px]">
            <Note title="Live figures are unavailable">
              {error} The steps below still describe what the pipeline does.
            </Note>
          </div>
        ) : (
          <>
            <dl className="mt-[20px] grid gap-x-[30px] gap-y-[20px] border-y border-[#cecece] py-[20px] sm:grid-cols-2 lg:grid-cols-4">
              {snapshot.map(([label, value]) => (
                <div key={label}>
                  <dd className="m-0 font-sans text-[36px] font-bold leading-[40px]">{value}</dd>
                  <dt className="mt-[5px] font-sans text-base leading-[20px] text-[#484949]">{label}</dt>
                </div>
              ))}
            </dl>
            <p className="mb-0 mt-[15px] font-sans text-base leading-[20px] text-[#484949]">
              As of {formatDateTime(stats?.as_of)}. Counts describe publication-cleared records
              only. Published coverage is not national completeness.
            </p>
          </>
        )}
      </section>
    </>
  );
}
