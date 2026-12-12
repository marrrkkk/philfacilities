import { DataRow, Section } from "@/components/facility/facility-doc";
import { LocationMap } from "@/components/map/location-map";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import type { FacilityDetail } from "@/lib/api";
import { PRECISION_DESCRIPTIONS, PRECISION_LABELS } from "@/lib/format";

export function LocationGeography({ facility }: { facility: FacilityDetail }) {
  const geography = facility.geography;
  const { latitude, longitude, precision } = facility.location;
  const showMap = latitude != null && longitude != null && precision !== "unknown";

  return (
    <Section
      title="Location and geography"
      description="Coordinates are shown only with their source precision. A barangay centroid is an area reference, not a building pin."
    >
      <dl className="grid gap-x-[60px] lg:grid-cols-2">
        <DataRow label="Address (source text)">
          {facility.location.address_text ?? "Not supplied"}
        </DataRow>
        <DataRow label="Barangay">
          {geography.barangay_name ?? "Unknown"}
          {geography.barangay_code ? (
            <span className="ml-[10px] font-sans text-base leading-[20px] text-[#484949]">PSGC <code>{geography.barangay_code}</code></span>
          ) : null}
        </DataRow>
        <DataRow label="Municipality / city">{geography.municipality_name ?? "Unknown"}</DataRow>
        <DataRow label="Province">{geography.province_name ?? "Unknown / not applicable"}</DataRow>
        <DataRow label="Region">{geography.region_name ?? "Unknown"}</DataRow>
        <DataRow label="PSGC release">{geography.psgc_release ?? "No linked release"}</DataRow>
        <DataRow label="Location precision">
          <span className="font-sans font-bold">{PRECISION_LABELS[precision] ?? precision}</span>
          <p className="mb-0 mt-[5px] font-sans text-base leading-[20px] text-[#484949]">
            {PRECISION_DESCRIPTIONS[precision] ?? PRECISION_DESCRIPTIONS.unknown}
          </p>
          {facility.location.method ? (
            <p className="mb-0 mt-[5px] font-sans text-base leading-[20px] text-[#484949]">Method: {facility.location.method}</p>
          ) : null}
        </DataRow>
        <DataRow label="Raw coordinates">
          {latitude !== null && longitude !== null ? `${latitude}, ${longitude}` : "Unknown"}
        </DataRow>
      </dl>

      <div className="mt-[20px]">
        {showMap && latitude != null && longitude != null ? (
          <LocationMap
            latitude={latitude}
            longitude={longitude}
            precision={precision}
            name={facility.display_name}
          />
        ) : (
          <Alert tone="info">
            <AlertTitle>No map is shown for this record</AlertTitle>
            <AlertDescription>
              {latitude === null
                ? "This record has no source coordinates. Missing coordinates remain unknown; no location was inferred."
                : "Coordinates exist but their precision is unknown, so they are not promoted to a building pin."}
            </AlertDescription>
          </Alert>
        )}
      </div>
    </Section>
  );
}
