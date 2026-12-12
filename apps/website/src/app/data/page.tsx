import type { Metadata } from "next";
import Link from "next/link";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import {
  type DatasetOut,
  type QualitySummary,
  getQualitySummary,
  listSources,
} from "@/lib/api";
import { formatDateTime, formatNumber, titleCase, coverageScopeLabel } from "@/lib/format";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Data & Sources",
  description:
    "Dataset catalogue, source agencies, release history, redistribution status, and measured data quality.",
};

export default async function DataPage() {
  let sources: DatasetOut[] = [];
  let quality: QualitySummary | null = null;
  let error: string | null = null;
  try {
    [sources, quality] = await Promise.all([listSources(), getQualitySummary()]);
  } catch (caught) {
    error = caught instanceof Error ? caught.message : "The source catalogue is unavailable.";
  }

  return (
    <div className="container-page py-10">
      <Breadcrumbs items={[{ label: "Data & Sources" }]} />
      <p className="eyebrow">Data catalogue</p>
      <h1 className="mt-4 max-w-3xl font-display text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl">
        What is in the registry, where it came from, and what may be published.
      </h1>
      <p className="mt-4 max-w-3xl font-sans text-base leading-relaxed text-muted-foreground">
        Code is open source. Source data is not automatically open data. Each dataset carries its
        own agency, release, reference period, terms review status, and redistribution decision.
      </p>
      <div className="mt-[20px]">
        <Link href="/data/dictionary" className={cn(buttonVariants({ variant: "outline" }))}>
          Read the data dictionary
        </Link>
      </div>

      {error ? (
        <Alert tone="danger" className="mt-6">
          <AlertTitle>The catalogue could not be loaded</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}

      <dl className="mt-[30px] grid gap-x-[30px] gap-y-[20px] border-y border-[#cecece] py-[20px] sm:grid-cols-3">
        <div>
          <dd className="m-0 font-sans text-[36px] font-bold leading-[40px]">
            {formatNumber(sources.length)}
          </dd>
          <dt className="mt-[5px] font-sans text-base leading-[20px] text-[#484949]">
            Datasets across registered agencies
          </dt>
        </div>
        <div>
          <dd className="m-0 font-sans text-[36px] font-bold leading-[40px]">
            {formatNumber(quality?.published_facility_count)}
          </dd>
          <dt className="mt-[5px] font-sans text-base leading-[20px] text-[#484949]">
            Published facilities from published releases
          </dt>
        </div>
        <div>
          <dd className="m-0 font-sans text-[19px] font-bold leading-[25px]">
            {quality ? formatDateTime(quality.as_of) : "Unknown"}
          </dd>
          <dt className="mt-[5px] font-sans text-base leading-[20px] text-[#484949]">
            As of — generated from measured API records, not editorial estimates
          </dt>
        </div>
      </dl>

      <div className="mt-[30px]">
        <div className="table-scroll" role="region" aria-label="Dataset catalogue" tabIndex={0}>
          <table className="w-full min-w-[80rem] border-collapse text-left font-sans">
            <colgroup>
              <col className="w-[26%]" />
              <col className="w-[12%]" />
              <col className="w-[16%]" />
              <col className="w-[12%]" />
              <col className="w-[10%]" />
              <col className="w-[6%]" />
              <col className="w-[11%]" />
              <col className="w-[9%]" />
              <col className="w-[10%]" />
            </colgroup>
            <thead>
              <tr>
                <th className="border-b border-border p-3">Dataset</th>
                <th className="border-b border-border p-3">Agency</th>
                <th className="border-b border-border p-3">Latest release</th>
                <th className="border-b border-border p-3">Coverage</th>
                <th className="border-b border-border p-3">Reference period</th>
                <th className="border-b border-border p-3">Rows parsed</th>
                <th className="border-b border-border p-3">Rights status</th>
                <th className="border-b border-border p-3">Publication</th>
                <th className="border-b border-border p-3">Labels</th>
              </tr>
            </thead>
            <tbody>
              {sources.map((source) => (
                <tr key={source.id} className="h-44 align-top">
                  <td className="border-b border-border p-3">
                    <Link
                      href={`/data/${source.slug}`}
                      title={source.name}
                      className="line-clamp-3 font-sans font-bold"
                    >
                      {source.name}
                    </Link>
                    <span
                      title={source.description ?? undefined}
                      className="mt-[5px] line-clamp-2 text-base leading-[20px] text-[#484949]"
                    >
                      {source.description ?? source.access_method ?? "No description"}
                    </span>
                  </td>
                  <td className="border-b border-border p-3">
                    <span title={source.agency} className="line-clamp-2">
                      {source.agency}
                    </span>
                    <span className="mt-[5px] block text-base leading-[20px] text-[#484949]">
                      {source.source_url ? (
                        <a href={source.source_url} className="underline" rel="noreferrer" target="_blank">
                          Official source
                        </a>
                      ) : (
                        "No public URL recorded"
                      )}
                    </span>
                  </td>
                  <td className="border-b border-border p-3">
                    <span
                      title={
                        source.latest_release?.label ??
                        source.latest_geography_release?.release_label ??
                        undefined
                      }
                      className="line-clamp-2"
                    >
                      {source.latest_release?.label ??
                        source.latest_geography_release?.release_label ??
                        "No release"}
                    </span>
                    <span className="mt-[5px] block text-base leading-[20px] text-[#484949]">
                      {source.latest_release?.ingestion_status
                        ? titleCase(source.latest_release.ingestion_status)
                        : source.latest_geography_release
                          ? "Published (geography ledger)"
                          : "Unknown status"}
                    </span>
                  </td>
                  <td className="border-b border-border p-3">
                    <span title={coverageScopeLabel(source.coverage_scope)} className="line-clamp-2">
                      {coverageScopeLabel(source.coverage_scope)}
                    </span>
                    {source.coverage_note ? (
                      <span
                        title={source.coverage_note}
                        className="mt-[5px] line-clamp-3 text-base leading-[20px] text-[#484949]"
                      >
                        {source.coverage_note}
                      </span>
                    ) : null}
                  </td>
                  <td className="border-b border-border p-3">
                    {source.latest_release?.reference_period_start ??
                      source.latest_geography_release?.reference_date ??
                      "—"}{" "}
                    – {source.latest_release?.reference_period_end ?? "—"}
                  </td>
                  <td className="border-b border-border p-3">
                    {source.latest_release?.row_count_parsed !== undefined &&
                    source.latest_release?.row_count_parsed !== null
                      ? formatNumber(source.latest_release.row_count_parsed)
                      : "Unknown"}
                  </td>
                  <td className="border-b border-border p-3">
                    <span title={titleCase(source.redistribution_status)} className="line-clamp-3 font-bold">
                      {titleCase(source.redistribution_status)}
                    </span>
                    <span
                      title={source.license_identifier ?? undefined}
                      className="mt-[5px] line-clamp-2 text-base leading-[20px] text-[#484949]"
                    >
                      {source.license_identifier ?? "No license recorded"}
                    </span>
                  </td>
                  <td className="border-b border-border p-3">
                    <Badge
                      tone={
                        source.publication_status === "published" ||
                        source.publication_status === "approved"
                          ? "success"
                          : source.publication_status === "internal_only"
                            ? "warning"
                            : "danger"
                      }
                    >
                      {titleCase(source.publication_status)}
                    </Badge>
                  </td>
                  <td className="border-b border-border p-3 text-base leading-[20px] text-[#484949]">
                    {source.is_synthetic ? "Synthetic · " : ""}
                    {titleCase(source.access_method ?? "unknown")}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
        {sources.length === 0 && !error ? (
          <p className="p-6 font-sans text-sm text-muted-foreground">No datasets are registered.</p>
        ) : null}
      </div>

      <section className="mt-[40px] grid gap-x-[30px] gap-y-[30px] lg:grid-cols-[0.85fr_1.15fr]">
        <div>
          <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Publication rules</h2>
          <ul className="m-0 ml-5 list-disc space-y-[10px] font-sans text-[19px] leading-[25px]">
            {[
              "Only releases that pass their publication gate reach the directory and API.",
              "Attribution and reuse terms stay with each dataset.",
              "Reference, publication, and retrieval dates are separate; missing values stay null.",
            ].map((rule) => (
              <li key={rule}>{rule}</li>
            ))}
          </ul>
          <p className="mb-0 mt-[20px] font-sans text-[19px] leading-[25px]">
            <Link href="/data/dictionary">Field definitions</Link>
          </p>
        </div>
        <div>
          <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Rights states</h2>
          <dl className="m-0 grid gap-x-[30px] gap-y-[15px] font-sans sm:grid-cols-2">
            {[
              ["unknown", "No rights review."],
              ["review_required", "Terms unresolved; blocked."],
              ["approved_public_redistribution", "Public redistribution allowed."],
              ["approved_with_attribution", "Allowed with recorded attribution."],
              ["publicly_available_verified", "Verified public data; reviewed fields only."],
              ["restricted_non_redistributable", "Internal use only."],
              ["denied", "Reuse denied by source."],
              ["expired", "Permission no longer current."],
            ].map(([status, description]) => (
              <div key={status}>
                <dt className="font-sans text-[19px] font-bold leading-[25px]">{titleCase(status)}</dt>
                <dd className="m-0 mt-[5px] text-base leading-[20px] text-[#484949]">{description}</dd>
              </div>
            ))}
          </dl>
        </div>
      </section>
    </div>
  );
}
