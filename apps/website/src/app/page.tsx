import Link from "next/link";

import { FacilityTypeChips } from "@/components/directory/facility-type-chips";
import { SearchForm } from "@/components/directory/search-form";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { buttonVariants } from "@/components/ui/button";
import {
  type DatasetOut,
  type QualitySummary,
  type StatisticsOut,
  type TaxonomyResponse,
  getQualitySummary,
  getStatistics,
  getTaxonomy,
  listSources,
} from "@/lib/api";
import { formatDateTime, formatNumber, titleCase } from "@/lib/format";
import { cn } from "@/lib/utils";

export const dynamic = "force-dynamic";

async function loadHomeData() {
  try {
    const [stats, quality, sources, taxonomy] = await Promise.all([
      getStatistics(),
      getQualitySummary(),
      listSources(),
      getTaxonomy().catch(() => null),
    ]);
    return {
      stats,
      quality,
      sources,
      taxonomy: taxonomy as TaxonomyResponse | null,
      error: null as string | null,
    };
  } catch (error) {
    return {
      stats: null as StatisticsOut | null,
      quality: null as QualitySummary | null,
      sources: [] as DatasetOut[],
      taxonomy: null as TaxonomyResponse | null,
      error: error instanceof Error ? error.message : "The API is unavailable.",
    };
  }
}

const entryPoints = [
  {
    href: "/directory?type=government_office",
    label: "Government offices",
    description: "Field offices, city and municipal halls, barangay halls, and post offices.",
  },
  {
    href: "/directory?type=school",
    label: "Education",
    description: "Public and private schools, universities, and training sites.",
  },
  {
    href: "/directory?type=health_facility",
    label: "Healthcare",
    description: "Hospitals, rural health units, barangay health stations, clinics, and pharmacies.",
  },
  {
    href: "/directory?type=library",
    label: "Libraries",
    description: "Public libraries, reading centres, and congressional libraries.",
  },
  {
    href: "/directory?type=transport_facility",
    label: "Transport",
    description: "Rail stations, ports, and terminals.",
  },
  {
    href: "/map",
    label: "Map",
    description: "Facilities with coordinates, shown with their recorded precision and a text list.",
  },
];

export default async function HomePage() {
  const { stats, quality, sources, taxonomy, error } = await loadHomeData();
  const asOf = stats?.as_of ?? quality?.as_of;
  const categories = (taxonomy?.categories ?? [])
    .map((category) => ({
      ...category,
      count: stats?.by_category?.[category.code] ?? 0,
    }))
    .filter((category) => category.count > 0)
    .sort((a, b) => b.count - a.count);
  const publishedCategories = categories.length;
  const categoryLink = (category: (typeof categories)[number]) => (
    <Link
      key={category.code}
      href={`/directory?type=${category.code}`}
      className="flex items-baseline justify-between gap-4 border-b border-[#cecece] py-[10px] font-sans text-[19px] leading-[25px] text-[#0b0c0c] no-underline visited:text-[#0b0c0c] hover:text-[#0b0c0c] hover:underline"
    >
      <span>{category.label}</span>
      <span className="font-bold tabular-nums">{formatNumber(category.count)}</span>
    </Link>
  );

  return (
    <>
      <section className="border-b border-[#cecece] bg-white">
        <div className="container-page grid gap-10 py-[30px] lg:grid-cols-[1.15fr_0.85fr] lg:py-10">
          <div>
            <p className="eyebrow mb-[5px]">Philippine facility registry</p>
            <h1 className="mb-[30px] max-w-3xl">Search published facility records.</h1>
            <p className="mb-[30px] max-w-2xl font-sans text-[24px] leading-[30px]">
              Search schools, health facilities, government offices, libraries, and other published
              facilities. Each record links to its agency release, source ID, reference period, and
              location precision.
            </p>
            <div className="mb-[15px] max-w-2xl">
              <SearchForm categories={taxonomy?.categories ?? []} />
            </div>
            <div className="flex flex-wrap gap-3">
              <Link href="/directory" className={cn(buttonVariants({ variant: "primary" }))}>
                Browse the directory
              </Link>
              <Link href="/data" className={cn(buttonVariants({ variant: "outline" }))}>
                View data sources
              </Link>
            </div>
          </div>

          <aside className="lg:self-start">
            <p className="eyebrow mb-[5px]">Published records</p>
            <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">
              {stats ? formatNumber(stats.published_facilities) : "Unavailable"} published records
            </h2>
            {error ? (
              <Alert tone="warning" className="mt-4">
                <AlertTitle>Live coverage is unavailable</AlertTitle>
                <AlertDescription>{error}</AlertDescription>
              </Alert>
            ) : (
              <dl className="m-0">
                {[
                  ["Education", stats?.schools],
                  ["Healthcare", stats?.health_facilities],
                  ["Published categories", publishedCategories],
                  ["With coordinates", stats?.with_coordinates],
                  ["Source releases", stats?.source_releases],
                ].map(([label, value]) => (
                  <div
                    key={String(label)}
                    className="flex items-baseline justify-between gap-4 border-b border-[#cecece] py-[10px] font-sans text-[19px] leading-[25px]"
                  >
                    <dt>{label}</dt>
                    <dd className="m-0 font-bold tabular-nums">
                      {typeof value === "number" ? formatNumber(value) : "—"}
                    </dd>
                  </div>
                ))}
              </dl>
            )}
            <p className="mb-0 mt-[15px] font-sans text-base leading-[20px] text-[#484949]">
              As of {asOf ? formatDateTime(asOf) : "an unknown time"}. Counts cover published
              records only, not every facility in the country.
            </p>
          </aside>
        </div>
      </section>

      <div className="container-page">
        {stats && stats.synthetic > 0 ? (
        <Alert tone="warning" className="mt-8">
          <AlertTitle>This environment includes labelled synthetic records</AlertTitle>
          <AlertDescription>
            {formatNumber(stats.synthetic)} generated records remain for testing, each marked{" "}
            <code className="font-bold">is_synthetic=true</code>. Do not cite them as official data.
          </AlertDescription>
        </Alert>
      ) : (
        <Alert tone="success" className="mt-8">
          <AlertTitle>Published records passed a rights review</AlertTitle>
          <AlertDescription>
            The directory and API show only facilities whose source permits publication. Coverage
            varies by source.
          </AlertDescription>
        </Alert>
      )}
      </div>

      <section className="container-page pt-[40px]" aria-label="Browse by facility type">
        <FacilityTypeChips categories={categories} />
      </section>

      <section className="container-page py-[40px]">
        <div className="grid gap-x-[30px] gap-y-[30px] md:grid-cols-3">
          {entryPoints.map((entry) => (
            <div key={entry.href}>
              <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">
                <Link href={entry.href}>{entry.label}</Link>
              </h2>
              <p className="mb-0 font-sans text-[19px] leading-[25px]">{entry.description}</p>
            </div>
          ))}
        </div>
      </section>

      <section className="border-t border-[#cecece] bg-[#f4f8fb]" aria-labelledby="coverage-heading">
        <div className="container-page py-12">
          <div className="flex flex-col gap-2 sm:flex-row sm:items-end sm:justify-between">
            <div>
              <p className="eyebrow">Coverage by category</p>
              <h2
                id="coverage-heading"
                className="mt-3 font-display text-3xl font-extrabold leading-tight"
              >
                Categories with published records
              </h2>
            </div>
            <p className="max-w-md font-sans text-sm leading-relaxed text-muted-foreground">
              Counts cover published records only. Categories without a release are omitted.
            </p>
          </div>
          <div className="mt-[30px] grid gap-x-[30px] sm:grid-cols-2">
            {categories.map(categoryLink)}
            {categories.length === 0 ? (
              <p className="border-b border-[#cecece] py-[10px] font-sans text-[19px] leading-[25px]">
                Category counts are unavailable.
              </p>
            ) : null}
          </div>
        </div>
      </section>

      <section className="border-y border-border bg-white">
        <div className="container-page grid gap-10 py-14 lg:grid-cols-[0.9fr_1.1fr]">
          <div>
            <p className="eyebrow">Record fields</p>
            <h2 className="mt-4 font-display text-3xl font-extrabold leading-tight sm:text-4xl">
              Fields kept on each record.
            </h2>
            <p className="mt-4 font-sans text-base leading-relaxed text-muted-foreground">
              Published records include their source identifiers, reference period, and location
              precision. Missing values stay null.
            </p>
            <ul className="ml-5 list-disc space-y-[10px] font-sans text-[19px] leading-[25px]">
              {[
                ["Source values are preserved", "Original identifiers and values are never overwritten."],
                ["Null means unknown", "Missing capacity or status is never zero, false, or closed."],
                ["No auto-merges", "Ambiguous matches keep their evidence and review state."],
              ].map(([title, description]) => (
                <li key={title}>
                  <strong>{title}.</strong> {description}
                </li>
              ))}
            </ul>
          </div>

          <div>
            <div className="flex items-end justify-between gap-4">
              <div>
                <p className="eyebrow text-muted-foreground">Source register</p>
                <h2 className="mt-2 font-display text-2xl font-bold">Latest source releases</h2>
              </div>
              <Link href="/data" className="font-ui text-sm font-bold text-primary">
                All datasets
              </Link>
            </div>
            <div className="mt-[15px]">
              {sources.slice(0, 4).map((source) => (
                <Link
                  key={source.id}
                  href={`/data/${source.slug}`}
                  className="flex flex-col gap-2 border-b border-[#cecece] py-[15px] text-[#0b0c0c] no-underline visited:text-[#0b0c0c] hover:text-[#0b0c0c] sm:flex-row sm:items-center sm:justify-between"
                >
                  <div>
                    <p className="m-0 font-sans text-[19px] font-bold leading-[25px]">{source.name}</p>
                    <p className="mb-0 mt-[5px] font-sans text-base leading-[20px] text-[#484949]">
                      {source.agency} ·{" "}
                      {source.latest_release?.label ??
                        source.latest_geography_release?.release_label ??
                        "No release"}{" "}
                      · {source.is_synthetic ? "Synthetic" : titleCase(source.redistribution_status)}
                    </p>
                  </div>
                  <span className="shrink-0 font-sans text-base leading-[20px] text-[#484949]">
                    {source.latest_release?.row_count_parsed
                      ? `${formatNumber(source.latest_release.row_count_parsed)} rows`
                      : "—"}
                  </span>
                </Link>
              ))}
              {sources.length === 0 ? (
                <p className="border-b border-[#cecece] py-[15px] font-sans text-[19px] leading-[25px]">
                  No source releases are available.
                </p>
              ) : null}
            </div>
          </div>
        </div>
      </section>

      <section className="border-t border-[#cecece] bg-white">
        <div className="container-page grid gap-8 py-[40px] lg:grid-cols-[1fr_auto] lg:items-center">
          <div className="min-w-0">
            <p className="eyebrow mb-[5px]">API access</p>
            <h2 className="mb-[20px] max-w-2xl font-sans text-[36px] font-bold leading-[40px]">
              Query the published records.
            </h2>
            <p className="mb-[20px] max-w-2xl font-sans text-[19px] leading-[25px]">
              The OpenAPI document defines the endpoints and response shapes. It includes cursor
              pagination, source evidence, quality warnings, and dated releases.
            </p>
            <pre
              className="m-0 max-w-2xl overflow-x-auto border-l-[10px] border-[#cecece] bg-[#f3f3f3] p-[15px] font-mono text-base leading-[25px] text-[#0b0c0c]"
              role="region"
              aria-label="API endpoint examples"
              tabIndex={0}
            >
              <code>{`GET /v1/facilities?type=school&has_coordinates=true
GET /v1/facilities/{id}
GET /v1/facilities/{id}/history
GET /v1/quality/summary`}</code>
            </pre>
          </div>
          <div className="flex min-w-0 flex-col gap-[15px]">
            <Link href="/api" className={cn(buttonVariants({ variant: "primary" }))}>
              API overview
            </Link>
            <Link href="/api#openapi" className={cn(buttonVariants({ variant: "outline" }))}>
              OpenAPI document
            </Link>
            <Link href="/data" className="font-sans text-[19px] leading-[25px]">
              Data dictionary and caveats
            </Link>
          </div>
        </div>
      </section>
    </>
  );
}
