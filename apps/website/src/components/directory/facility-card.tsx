import Link from "next/link";

import type { FacilitySummary } from "@/lib/api";

function escapeRegExp(value: string) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

/** Highlight matched terms after ranking; the API never rescans all candidates. */
function Highlighted({ text, terms }: { text: string; terms: string[] }) {
  const escaped = terms.filter((term) => term.length >= 3).map(escapeRegExp);
  if (!escaped.length) return <>{text}</>;
  const pattern = new RegExp(`(${escaped.join("|")})`, "gi");
  return (
    <>
      {text.split(pattern).map((part, index) =>
        escaped.some((term) => new RegExp(`^${term}$`, "i").test(part)) ? (
          <mark key={index} className="bg-accent px-0.5">
            {part}
          </mark>
        ) : (
          part
        ),
      )}
    </>
  );
}
import {
  formatDateTime,
  formatSourceRef,
  INCLUSION_CLASS_LABELS,
  PRECISION_LABELS,
  titleCase,
} from "@/lib/format";
import { CompareToggle } from "@/components/facility/compare-toggle";
import { SaveFacilityButton } from "@/components/facility/save-facility-button";
import { Badge } from "@/components/ui/badge";

export function FacilityCard({
  facility,
  categoryLabel: suppliedCategoryLabel,
  subtypeLabel,
  highlight = [],
  distanceLabel,
}: {
  facility: FacilitySummary;
  categoryLabel?: string;
  subtypeLabel?: string;
  highlight?: string[];
  /** Straight-line distance line for near-me results; omitted elsewhere. */
  distanceLabel?: string;
}) {
  const place =
    facility.geography.barangay_name ??
    facility.geography.municipality_name ??
    facility.geography.province_name ??
    facility.geography.region_name;

  const latitude = facility.location.latitude;
  const longitude = facility.location.longitude;
  const categoryLabel = suppliedCategoryLabel ?? titleCase(facility.facility_type);
  const inclusionLabel =
    INCLUSION_CLASS_LABELS[facility.inclusion_class] ?? titleCase(facility.inclusion_class);
  const registryRefs = (facility.source_refs ?? [])
    .map((ref) => ({ ref, label: formatSourceRef(ref) }))
    .filter((entry, index, all) => all.findIndex((item) => item.label === entry.label) === index);

  return (
    <article className="group border-b border-[#cecece]">
      <div className="flex flex-col gap-[15px] py-[20px] sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="mb-2 flex flex-wrap items-center gap-1.5">
            <Badge tone={facility.facility_type === "school" ? "default" : "outline"} className="max-w-none whitespace-nowrap text-[14px] leading-[20px]">
              {categoryLabel}
            </Badge>
            {facility.facility_subtype ? (
              <Badge tone="muted" className="max-w-none whitespace-nowrap text-[14px] leading-[20px]">{subtypeLabel ?? titleCase(facility.facility_subtype)}</Badge>
            ) : null}
            <Badge tone={facility.inclusion_class === "GOVERNMENT_FACILITY" ? "default" : "outline"} className="max-w-none whitespace-nowrap text-[14px] leading-[20px]">
              {inclusionLabel}
            </Badge>
            {facility.ownership_type && facility.ownership_type !== "UNKNOWN" ? (
              <Badge tone="muted" className="max-w-none whitespace-nowrap text-[14px] leading-[20px]">{titleCase(facility.ownership_type)}</Badge>
            ) : null}
            {facility.is_synthetic ? <Badge tone="sun" className="max-w-none whitespace-nowrap text-[14px] leading-[20px]">Synthetic demo</Badge> : null}
          </div>
          {(facility.functions ?? []).length > 0 ? (
            <p className="mb-[10px] font-sans text-base leading-[20px] text-[#484949]">
              {(facility.functions ?? []).map((value) => titleCase(value)).join(" · ")}
            </p>
          ) : null}
          <h3 className="font-sans text-[24px] font-bold leading-[30px]">
            <Link
              href={`/facilities/${facility.slug ?? facility.id}`}
              className="no-underline hover:underline hover:decoration-2 hover:underline-offset-4"
            >
              <Highlighted text={facility.display_name} terms={highlight} />
            </Link>
          </h3>
          {facility.parent ? (
            <p className="mb-0 mt-[5px] font-sans text-base leading-[20px] text-[#484949]">
              Part of{" "}
              <Link
                href={`/facilities/${facility.parent.slug ?? facility.parent.id}`}
                className="font-medium text-primary underline-offset-4 hover:underline"
              >
                {facility.parent.display_name}
              </Link>
            </p>
          ) : null}
          <div className="mt-[10px] grid gap-[10px] font-sans text-base leading-[20px] text-[#484949]">
            <p className="m-0">
              <span>
                {place ? `${place} · ` : "Geography not linked · "}
                {latitude != null && longitude != null
                  ? `${PRECISION_LABELS[facility.location.precision] ?? facility.location.precision} (${latitude.toFixed(4)}, ${longitude.toFixed(4)})`
                  : "Coordinates unknown"}
              </span>
            </p>
            {distanceLabel ? <p className="m-0 font-bold text-[#0b0c0c]">{distanceLabel}</p> : null}
            {registryRefs.length > 0 ? (
              <p className="m-0 font-sans text-base leading-[20px]">
                <span className="font-bold text-[#0b0c0c]">Registry ID:</span>{" "}
                {registryRefs.map(({ ref, label }, index) => (
                  <span key={`${ref.dataset_slug}:${ref.source_record_id}`}>
                    {index > 0 ? " · " : ""}
                    <span title={`${ref.agency_code} · ${ref.dataset_slug} · ${ref.source_record_id}`}>
                      {label}
                    </span>
                  </span>
                ))}
              </p>
            ) : null}
            <p>
              Source records: {facility.source_count} · Canonical record updated{" "}
              {formatDateTime(facility.updated_at)}
            </p>
          </div>
        </div>
        <div className="flex shrink-0 flex-col items-start gap-[10px] sm:items-end">
          <Link
            href={`/facilities/${facility.slug ?? facility.id}`}
            className="font-sans text-base leading-[20px]"
            aria-label={`View profile for ${facility.display_name}`}
          >
            View profile
          </Link>
          <SaveFacilityButton facility={facility} />
          <CompareToggle facilityId={facility.id} displayName={facility.display_name} />
        </div>
      </div>
    </article>
  );
}
