import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import type { FacilityDetail } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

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

      <header className="pb-[30px]">
        {facility.is_synthetic ? (
          <div className="mb-[15px]">
            <Badge tone="sun" className="text-[14px] leading-[20px]">
              Synthetic demo record
            </Badge>
          </div>
        ) : null}
        <h1 className="mb-[15px] max-w-4xl">{facility.display_name}</h1>
        <p className="mb-[15px] font-sans text-[19px] leading-[25px] text-[#484949]">
          {facility.location.address_text ?? "Address not supplied"} ·{" "}
          {place || "Administrative geography not linked"}
        </p>
        <p className="mb-0 font-sans text-base leading-[20px] text-[#484949]">
          Canonical ID: <code>{facility.id}</code> · Record created {formatDateTime(facility.created_at)}{" "}
          · Canonical record updated {formatDateTime(facility.updated_at)}
        </p>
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
