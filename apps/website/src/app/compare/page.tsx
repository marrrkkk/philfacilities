import Link from "next/link";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import {
  getFacility,
  getHealthDetail,
  getTaxonomy,
  type FacilityDetail,
  type HealthDetailResponse,
} from "@/lib/api";
import { firstSearchParam } from "@/lib/api/query";
import { COMPARE_MAX } from "@/lib/compare-facilities";
import { formatDateTime, formatNumber, INCLUSION_CLASS_LABELS, PRECISION_LABELS, titleCase } from "@/lib/format";
import { categoryLabels, subtypeOptions } from "@/lib/taxonomy";

export const dynamic = "force-dynamic";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

interface Column {
  key: string;
  facility: FacilityDetail | null;
  health: HealthDetailResponse | null;
}

const NOT_RECORDED = "Not recorded";

/**
 * Side-by-side comparison of up to 3 facilities named in `?ids=`.
 * Every cell is re-fetched from the API; unknown ids get an explicit
 * column, never fabricated rows.
 */
export default async function ComparePage({ searchParams }: { searchParams: SearchParams }) {
  const raw = await searchParams;
  const ids = [...new Set((firstSearchParam(raw.ids) ?? "").split(",").map((v) => v.trim()).filter(Boolean))].slice(
    0,
    COMPARE_MAX,
  );

  const taxonomy = await getTaxonomy().catch(() => null);
  const catLabels = categoryLabels(taxonomy);
  const subLabels = Object.fromEntries(subtypeOptions(taxonomy).map((o) => [o.code, o.label]));

  const columns: Column[] = await Promise.all(
    ids.map(async (id) => {
      const facility = await getFacility(id).catch(() => null);
      const health =
        facility?.facility_type === "health_facility"
          ? await getHealthDetail(facility.id).catch(() => null)
          : null;
      return { key: id, facility, health };
    }),
  );

  const place = (f: FacilityDetail) =>
    [f.geography.municipality_name, f.geography.province_name].filter(Boolean).join(", ") || NOT_RECORDED;
  const beds = (c: Column) => {
    const value = c.facility?.health?.bed_capacity ?? c.health?.accreditations.find((a) => a.bed_count != null)?.bed_count;
    return value != null ? formatNumber(value) : NOT_RECORDED;
  };
  const rows: { label: string; render: (c: Column) => string }[] = [
    { label: "Category", render: (c) => (c.facility ? (catLabels[c.facility.facility_type] ?? titleCase(c.facility.facility_type)) : NOT_RECORDED) },
    {
      label: "Type",
      render: (c) =>
        c.facility?.facility_subtype
          ? (subLabels[c.facility.facility_subtype] ?? titleCase(c.facility.facility_subtype))
          : NOT_RECORDED,
    },
    { label: "Inclusion class", render: (c) => (c.facility ? (INCLUSION_CLASS_LABELS[c.facility.inclusion_class] ?? titleCase(c.facility.inclusion_class)) : NOT_RECORDED) },
    { label: "Ownership", render: (c) => (c.facility ? titleCase(c.facility.ownership_type ?? c.facility.ownership) : NOT_RECORDED) },
    { label: "Address (source text)", render: (c) => c.facility?.location.address_text ?? NOT_RECORDED },
    { label: "Municipality / province", render: (c) => (c.facility ? place(c.facility) : NOT_RECORDED) },
    {
      label: "Location precision",
      render: (c) =>
        c.facility
          ? (PRECISION_LABELS[c.facility.location.precision] ?? c.facility.location.precision)
          : NOT_RECORDED,
    },
    { label: "Bed capacity (health only)", render: beds },
    {
      label: "Accreditation records (health only)",
      render: (c) => (c.health ? formatNumber(c.health.accreditations.length) : NOT_RECORDED),
    },
    { label: "Linked source records", render: (c) => (c.facility ? formatNumber(c.facility.source_count) : NOT_RECORDED) },
    { label: "Canonical record updated", render: (c) => (c.facility ? formatDateTime(c.facility.updated_at) : NOT_RECORDED) },
  ];

  return (
    <div className="container-page py-10">
      <Breadcrumbs items={[{ href: "/directory", label: "Directory" }, { label: "Compare facilities" }]} />
      <header className="mb-[30px] max-w-3xl">
        <p className="eyebrow mb-[5px]">Side by side</p>
        <h1 className="font-display text-4xl font-extrabold tracking-tight sm:text-5xl">Compare facilities</h1>
        <p className="mb-0 mt-[10px] font-sans text-[19px] leading-[25px]">
          Published fields only, re-fetched for this view. “Not recorded” means no published
          source states the value — it is not a zero or a “no”.
        </p>
      </header>

      {columns.length === 0 ? (
        <p className="max-w-2xl font-sans text-[19px] leading-[25px]">
          No facilities selected. Use the Compare button on a facility card or profile to add
          up to {COMPARE_MAX} facilities, then open the comparison here.{" "}
          <Link href="/directory">Browse the directory</Link>
        </p>
      ) : (
        <div className="table-scroll" role="region" aria-label="Facility comparison" tabIndex={0}>
          <table className="w-full min-w-[42rem] border-collapse">
            <thead>
              <tr>
                <th scope="col" className="border-b border-[#cecece] py-[10px] text-left font-sans text-[19px] leading-[25px]">Field</th>
                {columns.map((column) => (
                  <th key={column.key} scope="col" className="border-b border-[#cecece] py-[10px] text-left font-sans text-[19px] leading-[25px]">
                    {column.facility ? (
                      <Link href={`/facilities/${column.facility.slug ?? column.facility.id}`}>
                        {column.facility.display_name}
                      </Link>
                    ) : (
                      <>
                        {column.key}
                        <span className="block font-normal text-[#484949]">
                          Not found / no longer published
                        </span>
                      </>
                    )}
                  </th>
                ))}
              </tr>
            </thead>
            <tbody>
              {rows.map((row) => (
                <tr key={row.label}>
                  <th scope="row" className="border-b border-[#cecece] py-[10px] text-left font-sans text-[19px] font-bold leading-[25px]">
                    {row.label}
                  </th>
                  {columns.map((column) => (
                    <td key={column.key} className="border-b border-[#cecece] py-[10px] font-sans text-[19px] leading-[25px]">
                      {row.render(column)}
                    </td>
                  ))}
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </div>
  );
}
