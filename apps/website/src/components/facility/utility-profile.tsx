import { DataRow, Section } from "@/components/facility/facility-doc";
import type { FacilityDetail } from "@/lib/api";
import { formatNumber } from "@/lib/format";

type Utility = NonNullable<FacilityDetail["utility"]>;

function capacity(value: number | null | undefined): string {
  return value !== null && value !== undefined ? `${formatNumber(value)} MW` : "Unknown";
}

function count(value: number | null | undefined): string {
  return value !== null && value !== undefined ? formatNumber(value) : "Unknown";
}

export function UtilityProfile({ utility }: { utility: Utility }) {
  return (
    <Section
      title="Power plant profile"
      description="DOE registry values. Capacity is the source's reported rating, not verified current output. Registry presence does not imply that the plant is operating."
    >
      <dl className="grid gap-x-[60px] lg:grid-cols-2">
        <DataRow label="DOE facility code">{utility.doe_facility_code ?? "Not supplied"}</DataRow>
        <DataRow label="Resource type">{utility.resource_type ?? "Unknown"}</DataRow>
        <DataRow label="Technology">{utility.technology_type ?? "Unknown"}</DataRow>
        <DataRow label="Connection type">{utility.connection_type ?? "Unknown"}</DataRow>
        <DataRow label="Grid">{utility.grid ?? "Unknown"}</DataRow>
        <DataRow label="Owner type">{utility.owner_type ?? "Unknown"}</DataRow>
        <DataRow label="Installed capacity">{capacity(utility.installed_mw)}</DataRow>
        <DataRow label="Dependable capacity">{capacity(utility.dependable_mw)}</DataRow>
        <DataRow label="Units">{count(utility.number_of_units)}</DataRow>
        <DataRow label="Commissioned">{utility.date_commissioned ?? "Unknown"}</DataRow>
      </dl>
    </Section>
  );
}
