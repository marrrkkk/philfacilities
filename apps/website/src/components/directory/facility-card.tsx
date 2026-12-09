import Link from "next/link";
import { ArrowUpRight, MapPin } from "lucide-react";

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
import { Badge } from "@/components/ui/badge";

export function FacilityCard({
  facility,
  categoryLabel: suppliedCategoryLabel,
  subtypeLabel,
  highlight = [],
}: {
  facility: FacilitySummary;
  categoryLabel?: string;
  subtypeLabel?: string;
  highlight?: string[];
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
    <article className="group border-b border-border bg-white">
      <div className="flex flex-col gap-4 p-5 sm:flex-row sm:items-start sm:justify-between">
        <div className="min-w-0">
          <div className="mb-2 flex flex-wrap gap-1.5">
            <Badge tone={facility.facility_type === "school" ? "default" : "outline"}>
              {categoryLabel}
            </Badge>
            {facility.facility_subtype ? (
              <Badge tone="muted">{subtypeLabel ?? facility.facility_subtype}</Badge>
            ) : null}
            <Badge tone={facility.inclusion_class === "GOVERNMENT_FACILITY" ? "default" : "outline"}>
              {inclusionLabel}
            </Badge>
            <Badge tone="muted">{titleCase(facility.ownership_type)}</Badge>
            {facility.is_synthetic ? <Badge tone="sun">Synthetic demo</Badge> : null}
          </div>
          {(facility.functions ?? []).length > 0 ? (
            <p className="mb-2 font-ui text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              {(facility.functions ?? []).map((value) => titleCase(value)).join(" · ")}
            </p>
          ) : null}
          <h3 className="font-display text-2xl font-bold leading-tight">
            <Link
              href={`/facilities/${facility.slug ?? facility.id}`}
              className="no-underline hover:underline hover:decoration-2 hover:underline-offset-4"
            >
              <Highlighted text={facility.display_name} terms={highlight} />
            </Link>
          </h3>
          {facility.parent ? (
            <p className="mt-1 font-sans text-sm text-muted-foreground">
              Part of{" "}
              <Link
                href={`/facilities/${facility.parent.slug ?? facility.parent.id}`}
                className="font-medium text-primary underline-offset-4 hover:underline"
              >
                {facility.parent.display_name}
              </Link>
            </p>
          ) : null}
          <div className="mt-3 grid gap-2 font-sans text-sm text-muted-foreground">
            <p className="flex items-start gap-2">
              <MapPin aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-primary" />
              <span>
                {place ? `${place} · ` : "Geography not linked · "}
                {latitude != null && longitude != null
                  ? `${PRECISION_LABELS[facility.location.precision] ?? facility.location.precision} (${latitude.toFixed(4)}, ${longitude.toFixed(4)})`
                  : "Coordinates unknown"}
              </span>
            </p>
            {registryRefs.length > 0 ? (
              <p className="font-ui text-xs">
                <span className="font-semibold uppercase tracking-wide">Registry ID:</span>{" "}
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
        <Link
          href={`/facilities/${facility.slug ?? facility.id}`}
          className="inline-flex shrink-0 items-center gap-1 font-ui text-sm font-bold text-primary no-underline hover:underline"
          aria-label={`View profile for ${facility.display_name}`}
        >
          View profile
          <ArrowUpRight aria-hidden="true" className="size-4" />
        </Link>
      </div>
    </article>
  );
}
