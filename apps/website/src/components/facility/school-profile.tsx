import Link from "next/link";

import { DataRow, Section } from "@/components/facility/facility-doc";
import type { FacilityDetail } from "@/lib/api";
import type { RegistryContext } from "@/lib/facility-view";
import { titleCase } from "@/lib/format";

const OFFER_LABELS = [
  ["offers_es", "Elementary"],
  ["offers_jhs", "Junior high school"],
  ["offers_shs", "Senior high school"],
] as const;

export function SchoolProfile({
  facility,
  school,
  registry,
}: {
  facility: FacilityDetail;
  school: NonNullable<FacilityDetail["school"]>;
  registry: RegistryContext;
}) {
  const { chedCodes, ownDepedId, parentChedCodes, parentDepedIds, hasInheritedSchoolIds } = registry;
  const details = school;

  return (
    <Section
      title="School profile"
      description="School characteristics are source observations tied to a school year. They are not a live operational status."
    >
      <dl className="grid gap-x-[60px] lg:grid-cols-2">
        <DataRow label="DepEd school ID">
          {ownDepedId ? (
            ownDepedId
          ) : parentDepedIds.length > 0 && facility.parent ? (
            <>
              <span className="text-muted-foreground">Inherited from </span>
              <Link
                href={`/facilities/${facility.parent.slug ?? facility.parent.id}`}
              >
                {facility.parent.display_name}
              </Link>
              <span>: {parentDepedIds.join(", ")}</span>
            </>
          ) : facility.parent ? (
            <>
              Unknown
              <span className="ml-[10px] font-sans text-base leading-[20px] text-[#484949]">
                No DepEd school ID is recorded for this facility or its parent.
              </span>
            </>
          ) : (
            "Unknown"
          )}
        </DataRow>
        {chedCodes.length > 0 ? (
          <DataRow label="CHED HEI code">{chedCodes.join(", ")}</DataRow>
        ) : parentChedCodes.length > 0 && facility.parent ? (
          <DataRow label="CHED HEI code">
            <span className="text-muted-foreground">Inherited from </span>
            <Link
              href={`/facilities/${facility.parent.slug ?? facility.parent.id}`}
            >
              {facility.parent.display_name}
            </Link>
            <span>: {parentChedCodes.join(", ")}</span>
          </DataRow>
        ) : null}
        <DataRow label="Sector / ownership">{details?.sector ?? titleCase(facility.ownership)}</DataRow>
        <DataRow label="School management">{details?.school_management ?? "Unknown"}</DataRow>
        <DataRow label="Division">{details?.division ?? "Unknown"}</DataRow>
        <DataRow label="District">{details?.district ?? "Unknown"}</DataRow>
        <DataRow label="Legislative district">{details?.legislative_district ?? "Unknown"}</DataRow>
        <DataRow label="Settlement type">
          {details?.settlement_type ? titleCase(details.settlement_type) : "Unknown"}
        </DataRow>
        <DataRow label="Offers">
          {OFFER_LABELS.filter(([field]) => details?.[field]).map(([, label]) => label).join(" · ") || "Unknown"}
        </DataRow>
      </dl>
      {hasInheritedSchoolIds ? (
        <p className="mb-0 mt-[15px] font-sans text-[19px] leading-[25px] text-[#484949]">
          Inherited identifiers belong to the parent facility and are shown for
          context. They are not assertions about this child.
        </p>
      ) : null}
    </Section>
  );
}
