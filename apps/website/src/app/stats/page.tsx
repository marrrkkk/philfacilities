import type { ReactNode } from "react";
import type { Metadata } from "next";
import Link from "next/link";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { getStatistics, type StatisticsOut } from "@/lib/api";
import { markerColor } from "@/lib/atlas-colors";
import { INCLUSION_CLASS_LABELS, PRECISION_LABELS, formatDateTime, formatNumber, titleCase } from "@/lib/format";
import { FALLBACK_CATEGORY_LABELS, FALLBACK_OWNERSHIP_TYPE_LABELS } from "@/lib/taxonomy";

export const dynamic = "force-dynamic";

export const metadata: Metadata = {
  title: "Statistics",
  description:
    "Measured counts for the published PhilFacilities registry: by facility type, region, location precision, ownership, and inclusion class.",
};

/** Brand-blue tint sequence for stacked bars (globals.css palette). */
const STACK_COLORS: Record<string, string> = {
  map_geocoded: "#1d70b8",
  source_gps: "#8eb8dc",
  gps_verified: "#0f385c",
  field_verified: "#1a65a6",
  barangay_centroid: "#d2e2f1",
  unknown: "#cecece",
};

const PRECISION_ORDER = ["gps_verified", "field_verified", "source_gps", "map_geocoded", "barangay_centroid", "unknown"];

function pct(value: number, total: number): string {
  if (!total) return "—";
  return `${((value / total) * 100).toFixed(1)}%`;
}

function sortedEntries(record: Record<string, number> | undefined): [string, number][] {
  return Object.entries(record ?? {}).sort((a, b) => b[1] - a[1]);
}

type RegionRow = { name: string; prefix: string | null; count: number };

function regionRows(stats: StatisticsOut): RegionRow[] {
  const rows: RegionRow[] = [];
  for (const item of stats.by_region ?? []) {
    const count = typeof item.facility_count === "number" ? item.facility_count : 0;
    const name = typeof item.region_name === "string" && item.region_name ? item.region_name : "Unknown region";
    const prefix = typeof item.region_code_prefix === "string" ? item.region_code_prefix : null;
    rows.push({ name, prefix, count });
  }
  // Unknown-region records go last regardless of count.
  return rows.sort((a, b) => {
    if (a.prefix === null) return 1;
    if (b.prefix === null) return -1;
    return b.count - a.count;
  });
}

function BarRow({
  label,
  href,
  value,
  max,
  total,
  color,
}: {
  label: string;
  href?: string;
  value: number;
  max: number;
  total: number;
  color: string;
}) {
  const width = max > 0 ? Math.max(1.5, (value / max) * 100) : 0;
  const labelEl = href ? (
    <Link href={href} className="font-sans text-base leading-[20px]">
      {label}
    </Link>
  ) : (
    <span className="font-sans text-base leading-[20px]">{label}</span>
  );
  return (
    <li className="grid items-center gap-x-[15px] gap-y-[5px] border-b border-[#cecece] py-[10px] last:border-b-0 sm:grid-cols-[16rem_1fr_11rem]">
      <div className="min-w-0">{labelEl}</div>
      <div aria-hidden="true" className="h-[18px] bg-[#f3f3f3]">
        <div className="h-full" style={{ width: `${width}%`, backgroundColor: color }} />
      </div>
      <span className="font-sans text-base leading-[20px] text-[#484949] sm:text-right">
        {formatNumber(value)} ({pct(value, total)})
      </span>
    </li>
  );
}

function Section({
  id,
  title,
  intro,
  children,
}: {
  id: string;
  title: string;
  intro: string;
  children: ReactNode;
}) {
  return (
    <section aria-labelledby={id} className="mt-[40px] border-t border-[#cecece] pt-[30px]">
      <h2 id={id} className="font-display text-[24px] font-bold leading-[30px]">
        {title}
      </h2>
      <p className="mb-0 mt-[10px] max-w-3xl font-sans text-[19px] leading-[25px] text-[#484949]">{intro}</p>
      <div className="mt-[20px]">{children}</div>
    </section>
  );
}

export default async function StatisticsPage() {
  let stats: StatisticsOut | null = null;
  let error: string | null = null;
  try {
    stats = await getStatistics();
  } catch (caught) {
    error = caught instanceof Error ? caught.message : "Statistics are unavailable.";
  }

  const total = stats?.published_facilities ?? stats?.facilities_total ?? 0;
  const categories = sortedEntries(stats?.by_category);
  const categoryMax = categories[0]?.[1] ?? 0;
  const regions = stats ? regionRows(stats) : [];
  const regionMax = Math.max(0, ...regions.map((r) => r.count));
  const ownership = sortedEntries(stats?.by_ownership_type);
  const ownershipTop = ownership.slice(0, 6);
  const ownershipOther = ownership.slice(6).reduce((sum, [, v]) => sum + v, 0);
  const ownershipMax = ownership[0]?.[1] ?? 0;
  const precisionTotal = Object.values(stats?.by_precision ?? {}).reduce((s, v) => s + v, 0);
  const precisionRows = PRECISION_ORDER.map((code) => ({
    code,
    value: stats?.by_precision?.[code] ?? 0,
  })).filter((r) => r.value > 0);
  const inclusion = sortedEntries(stats?.by_inclusion_class);
  const inclusionMax = inclusion[0]?.[1] ?? 0;
  const inclusionColors = ["#1d70b8", "#8eb8dc", "#1a65a6", "#cecece"];

  return (
    <div className="container-page py-10">
      <Breadcrumbs items={[{ label: "Statistics" }]} />
      <p className="eyebrow">Registry statistics</p>
      <h1 className="mt-4 max-w-3xl font-display text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl">
        What the published registry contains, in numbers.
      </h1>
      <p className="mt-4 max-w-3xl font-sans text-base leading-relaxed text-muted-foreground">
        Counts are measured from published records only, with caveats attached — a count here is
        coverage of the registry, not a census of facilities in the country.
        {stats ? ` As of ${formatDateTime(stats.as_of)}.` : ""}
      </p>

      {error ? (
        <Alert tone="danger" className="mt-6">
          <AlertTitle>Statistics could not be loaded</AlertTitle>
          <AlertDescription>{error}</AlertDescription>
        </Alert>
      ) : null}

      {stats ? (
        <>
          <dl className="mt-[30px] grid grid-cols-2 gap-x-[30px] gap-y-[20px] border-y border-[#cecece] py-[20px] lg:grid-cols-5">
            {[
              { value: formatNumber(total), label: "Published facilities" },
              {
                value: formatNumber(stats.with_coordinates),
                label: `With coordinates (${pct(stats.with_coordinates, total)})`,
              },
              { value: formatNumber(stats.schools), label: "Schools" },
              { value: formatNumber(stats.health_facilities), label: "Health facilities" },
              { value: formatNumber(stats.source_releases), label: "Source releases" },
            ].map((item) => (
              <div key={item.label}>
                <dd className="m-0 font-sans text-[36px] font-bold leading-[40px]">{item.value}</dd>
                <dt className="mt-[5px] font-sans text-base leading-[20px] text-[#484949]">{item.label}</dt>
              </div>
            ))}
          </dl>

          <Section
            id="stats-by-type"
            title="By facility type"
            intro="Published records per category. Select a category to open the directory filtered to it. Bar colours match the map markers."
          >
            <ul className="m-0 list-none p-0">
              {categories.map(([code, value]) => (
                <BarRow
                  key={code}
                  label={FALLBACK_CATEGORY_LABELS[code] ?? titleCase(code)}
                  href={`/directory?type=${code}`}
                  value={value}
                  max={categoryMax}
                  total={total}
                  color={markerColor(code)}
                />
              ))}
            </ul>
          </Section>

          <Section
            id="stats-by-region"
            title="By region"
            intro="Published records per region, from each record's PSGC geography. Records without a resolved region are listed last. Select a region to open the directory filtered to it."
          >
            <ul className="m-0 list-none p-0">
              {regions.map((row) => (
                <BarRow
                  key={row.prefix ?? row.name}
                  label={row.name}
                  href={row.prefix ? `/directory?region_code=${row.prefix}` : undefined}
                  value={row.count}
                  max={regionMax}
                  total={total}
                  color="#1d70b8"
                />
              ))}
            </ul>
          </Section>

          <Section
            id="stats-by-precision"
            title="Location precision"
            intro="How each record's coordinates were obtained. Map-geocoded and centroid points are area references, not surveyed building locations — precision travels with every point on the profile and map."
          >
            <div aria-hidden="true" className="flex h-[26px] w-full overflow-hidden border border-[#cecece]">
              {precisionRows.map((row) => (
                <div
                  key={row.code}
                  style={{
                    width: precisionTotal ? `${(row.value / precisionTotal) * 100}%` : "0%",
                    backgroundColor: STACK_COLORS[row.code] ?? "#cecece",
                  }}
                />
              ))}
            </div>
            <ul className="m-0 mt-[15px] list-none p-0">
              {precisionRows.map((row) => (
                <li
                  key={row.code}
                  className="flex flex-wrap items-baseline gap-x-[10px] gap-y-[5px] border-b border-[#cecece] py-[8px] last:border-b-0"
                >
                  <span
                    aria-hidden="true"
                    className="inline-block h-[14px] w-[14px] shrink-0 self-center border border-[#0b0c0c]"
                    style={{ backgroundColor: STACK_COLORS[row.code] ?? "#cecece" }}
                  />
                  <span className="font-sans text-base leading-[20px]">{PRECISION_LABELS[row.code] ?? titleCase(row.code)}</span>
                  <span className="font-sans text-base leading-[20px] text-[#484949]">
                    {formatNumber(row.value)} ({pct(row.value, precisionTotal)})
                  </span>
                </li>
              ))}
            </ul>
          </Section>

          <Section
            id="stats-by-ownership"
            title="By ownership type"
            intro="The ownership classification carried by each published record. “Unknown” means the source did not establish an owner type — it is not a claim about who runs the facility today."
          >
            <ul className="m-0 list-none p-0">
              {ownershipTop.map(([code, value]) => (
                <BarRow
                  key={code}
                  label={FALLBACK_OWNERSHIP_TYPE_LABELS[code] ?? titleCase(code)}
                  value={value}
                  max={ownershipMax}
                  total={total}
                  color="#1d70b8"
                />
              ))}
              {ownershipOther > 0 ? (
                <BarRow label="Other ownership types" value={ownershipOther} max={ownershipMax} total={total} color="#8eb8dc" />
              ) : null}
            </ul>
          </Section>

          <Section
            id="stats-by-inclusion"
            title="By inclusion class"
            intro="Why each record is in the registry. Unclassified records are mostly crowd-sourced map features awaiting a stronger source link — inclusion here is not a quality ranking."
          >
            <ul className="m-0 list-none p-0">
              {inclusion.map(([code, value], i) => (
                <BarRow
                  key={code}
                  label={INCLUSION_CLASS_LABELS[code] ?? titleCase(code)}
                  value={value}
                  max={inclusionMax}
                  total={total}
                  color={inclusionColors[i % inclusionColors.length]}
                />
              ))}
            </ul>
          </Section>

          {stats.caveats?.length ? (
            <div className="mt-[40px] border-t border-[#cecece] pt-[20px]">
              <h2 className="font-display text-[19px] font-bold leading-[25px]">Caveats</h2>
              <ul className="mb-0 mt-[10px] list-disc space-y-[5px] pl-[20px] font-sans text-base leading-[20px] text-[#484949]">
                {stats.caveats.map((caveat) => (
                  <li key={caveat}>{caveat}</li>
                ))}
              </ul>
            </div>
          ) : null}
        </>
      ) : null}
    </div>
  );
}
