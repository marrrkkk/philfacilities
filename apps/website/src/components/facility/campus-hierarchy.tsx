import Link from "next/link";

import { DataRow, Section } from "@/components/facility/facility-doc";
import type { FacilityDetail } from "@/lib/api";
import type { RegistryContext } from "@/lib/facility-view";
import { titleCase } from "@/lib/format";

export function CampusHierarchy({
  facility,
  registry,
}: {
  facility: FacilityDetail;
  registry: RegistryContext;
}) {
  const { parentChedCodes, parentDepedIds, parentDohIds, parentDoeCodes, hasInheritedRegistryIds } = registry;
  if (!facility.parent && (facility.children ?? []).length === 0) return null;

  return (
    <Section
      title="Campus hierarchy"
      description="A parent and its children are linked facilities, not a merged record. Each child keeps its own identity, map point and directory entry."
    >
      <dl>
        {facility.parent ? (
          <DataRow label="Part of">
            <Link
              className="font-medium text-primary underline-offset-4 hover:underline"
              href={`/facilities/${facility.parent.slug ?? facility.parent.id}`}
            >
              {facility.parent.display_name}
            </Link>
            <span className="ml-2 text-muted-foreground">{titleCase(facility.parent.facility_kind)}</span>
          </DataRow>
        ) : null}
        {facility.parent && parentChedCodes.length > 0 ? (
          <DataRow label="Inherited CHED HEI code">{parentChedCodes.join(", ")}</DataRow>
        ) : null}
        {facility.parent && parentDepedIds.length > 0 ? (
          <DataRow label="Inherited DepEd school ID">{parentDepedIds.join(", ")}</DataRow>
        ) : null}
        {facility.parent && parentDohIds.length > 0 ? (
          <DataRow label="Inherited DOH facility ID">{parentDohIds.join(", ")}</DataRow>
        ) : null}
        {facility.parent && parentDoeCodes.length > 0 ? (
          <DataRow label="Inherited DOE facility code">{parentDoeCodes.join(", ")}</DataRow>
        ) : null}
        {(facility.children ?? []).length > 0 ? (
          <DataRow label="Facilities on this campus" stacked>
            <ul className="space-y-2">
              {(facility.children ?? []).map((child) => (
                <li key={child.id}>
                  <Link
                    className="font-medium text-primary underline-offset-4 hover:underline"
                    href={`/facilities/${child.slug ?? child.id}`}
                  >
                    {child.display_name}
                  </Link>
                  <span className="ml-2 text-xs text-muted-foreground">{titleCase(child.facility_kind)}</span>
                </li>
              ))}
            </ul>
          </DataRow>
        ) : null}
      </dl>
      {hasInheritedRegistryIds ? (
        <p className="mt-4 text-sm text-muted-foreground">
          Inherited registry identifiers belong to the parent facility and are shown
          for context. They are not assertions about this child.
        </p>
      ) : null}
    </Section>
  );
}
