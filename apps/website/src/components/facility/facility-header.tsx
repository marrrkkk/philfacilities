import { MapPin } from "lucide-react";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import type { FacilityDetail } from "@/lib/api";
import { formatDateTime, INCLUSION_CLASS_LABELS, titleCase } from "@/lib/format";

export function FacilityHeader({ facility }: { facility: FacilityDetail }) {
  const geography = facility.geography;
  const place = [geography.barangay_name, geography.municipality_name, geography.province_name, geography.region_name]
    .filter(Boolean)
    .join(", ");

  return (
    <>
      <Breadcrumbs
        items={[
          { href: "/directory", label: "Directory" },
          { label: facility.display_name },
        ]}
      />

      <header className="border-b border-border pb-8">
        <div className="flex flex-wrap gap-1.5">
          <Badge tone={facility.facility_type === "school" ? "default" : "outline"}>
            {titleCase(facility.facility_type)}
          </Badge>
          {facility.facility_subtype ? <Badge tone="muted">{facility.facility_subtype}</Badge> : null}
          <Badge tone={facility.inclusion_class === "GOVERNMENT_FACILITY" ? "default" : "outline"}>
            {INCLUSION_CLASS_LABELS[facility.inclusion_class] ?? titleCase(facility.inclusion_class)}
          </Badge>
          <Badge tone="muted">{titleCase(facility.ownership_type)}</Badge>
          {facility.is_synthetic ? <Badge tone="sun">Synthetic demo record</Badge> : null}
        </div>
        <h1 className="mt-3 max-w-4xl font-display text-4xl font-extrabold leading-[1.02] tracking-tight sm:text-5xl">
          {facility.display_name}
        </h1>
        <p className="mt-3 flex items-start gap-2 font-sans text-base text-muted-foreground">
          <MapPin aria-hidden="true" className="mt-1 size-4 shrink-0 text-primary" />
          <span>
            {facility.location.address_text ?? "Address not supplied"} ·{" "}
            {place || "Administrative geography not linked"}
          </span>
        </p>
        <div className="mt-4 flex flex-wrap gap-x-6 gap-y-1 font-ui text-xs text-muted-foreground">
          <span>Canonical ID: <code>{facility.id}</code></span>
          <span>Record created {formatDateTime(facility.created_at)}</span>
          <span>Canonical record updated {formatDateTime(facility.updated_at)}</span>
        </div>
      </header>

      {facility.is_synthetic ? (
        <Alert tone="warning" className="mt-6">
          <AlertTitle>Synthetic demonstration record</AlertTitle>
          <AlertDescription>
            This facility, its identifiers, coordinates, dates, and observations were generated for
            product testing. It is not an official government record and must not be cited as one.
          </AlertDescription>
        </Alert>
      ) : null}
    </>
  );
}
