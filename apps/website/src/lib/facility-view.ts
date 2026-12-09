import type { FacilityDetail } from "@/lib/api";
import { registryCode } from "@/lib/format";

export type RegistryContext = {
  sourceRefs: NonNullable<FacilityDetail["source_refs"]>;
  chedCodes: string[];
  ownDepedId: string | null;
  parentChedCodes: string[];
  parentDepedIds: string[];
  parentDohIds: string[];
  parentDoeCodes: string[];
  hasInheritedRegistryIds: boolean;
  hasInheritedSchoolIds: boolean;
};

export function registryContext(facility: FacilityDetail): RegistryContext {
  const sourceRefs = facility.source_refs ?? [];
  const parentSourceRefs = facility.parent?.source_refs ?? [];
  const codesFor = (agency: string, refs: typeof sourceRefs): string[] =>
    [...new Set(refs.filter((ref) => ref.agency_code === agency).map(registryCode))];

  const chedCodes = codesFor("ched", sourceRefs);
  const depedRef = sourceRefs.find((ref) => ref.agency_code === "deped");
  // The canonical detail already carries the typed school profile; do not ask
  // the school endpoint for a second copy of it.
  const ownDepedId =
    facility.school?.deped_school_id ?? (depedRef ? registryCode(depedRef) : null);
  // A linked child inherits the parent's registry identity as context, not as
  // its own source claim. The parent's public refs carry these codes.
  const parentChedCodes = codesFor("ched", parentSourceRefs);
  const parentDepedIds = codesFor("deped", parentSourceRefs);
  const parentDohIds = codesFor("doh", parentSourceRefs);
  const parentDoeCodes = codesFor("doe", parentSourceRefs);
  const hasInheritedRegistryIds =
    parentChedCodes.length > 0 ||
    parentDepedIds.length > 0 ||
    parentDohIds.length > 0 ||
    parentDoeCodes.length > 0;
  const hasInheritedSchoolIds =
    (chedCodes.length === 0 && parentChedCodes.length > 0) ||
    (!ownDepedId && parentDepedIds.length > 0);

  return {
    sourceRefs,
    chedCodes,
    ownDepedId,
    parentChedCodes,
    parentDepedIds,
    parentDohIds,
    parentDoeCodes,
    hasInheritedRegistryIds,
    hasInheritedSchoolIds,
  };
}
