import { DataRow, Section } from "@/components/facility/facility-doc";
import type { FacilityDetail } from "@/lib/api";
import { INCLUSION_CLASS_LABELS, titleCase } from "@/lib/format";

export function RegistryClassification({ facility }: { facility: FacilityDetail }) {
  return (
    <Section
      title="Registry classification"
      description="Inclusion class, ownership and access are separate facts. A licence, accreditation or public funding does not make a private provider government-owned."
    >
      <dl>
        <DataRow label="Category">{titleCase(facility.facility_type)}</DataRow>
        <DataRow label="Subtype">
          {facility.facility_subtype ? titleCase(facility.facility_subtype) : "Not supplied"}
        </DataRow>
        <DataRow label="Facility kind">{titleCase(facility.facility_kind)}</DataRow>
        <DataRow label="Inclusion class">
          {INCLUSION_CLASS_LABELS[facility.inclusion_class] ?? titleCase(facility.inclusion_class)}
        </DataRow>
        <DataRow label="Ownership">
          {titleCase(facility.ownership)}
          <span className="ml-2 text-muted-foreground">({titleCase(facility.ownership_type)})</span>
        </DataRow>
        <DataRow label="Operator type">{titleCase(facility.operator_type)}</DataRow>
        {facility.access_conditions ? (
          <DataRow label="Access conditions">{facility.access_conditions}</DataRow>
        ) : null}
        <DataRow label="Functions">
          {(facility.functions ?? []).length > 0
            ? (facility.functions ?? []).map((value) => titleCase(value)).join(", ")
            : "No function recorded"}
        </DataRow>
        <DataRow label="Registry status">
          {titleCase(facility.record_status)} · {titleCase(facility.publication_status)}
        </DataRow>
      </dl>
    </Section>
  );
}
