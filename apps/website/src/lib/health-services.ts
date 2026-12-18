/**
 * Audited health capability codes from ADR 0017 (owned by `taxonomy.py` via
 * /v1/taxonomy — the detail-value mirror below exists only so the profile
 * panel can render states, following the fallback-label precedent in
 * `lib/taxonomy.ts`). No capability is inferred beyond what the published
 * source record states.
 */

/** ADR 0017 capability codes, in taxonomy order. */
export const HEALTH_CAPABILITY_CODES = [
  "animal_bite_center",
  "blood_service",
  "dialysis_center",
  "birthing_home",
] as const;

export type HealthCapabilityCode = (typeof HEALTH_CAPABILITY_CODES)[number];

export const HEALTH_CAPABILITY_LABELS: Record<HealthCapabilityCode, string> = {
  animal_bite_center: "Animal bite center",
  blood_service: "Blood service facility",
  dialysis_center: "Dialysis center",
  birthing_home: "Birthing home",
};

/** Exact published `facility_type_detail` values per ADR 0017 (mirror of taxonomy.py). */
export const HEALTH_CAPABILITY_DETAIL_VALUES: Record<HealthCapabilityCode, readonly string[]> = {
  animal_bite_center: ["Animal Bite Treatment Center", "Animal Bite Center"],
  blood_service: ["Blood Service Facility"],
  dialysis_center: ["Dialysis Clinic"],
  birthing_home: ["Birthing Home"],
};

export type CapabilityState = "available" | "not_recorded";

export interface CapabilityStateEntry {
  code: HealthCapabilityCode;
  label: string;
  state: CapabilityState;
}

/**
 * Per-capability state for one published facility type detail. Absence is
 * never asserted: unstated capabilities are "not_recorded" (ADR 0017 §4).
 */
export function capabilityStates(
  facilityTypeDetail: string | null | undefined,
): CapabilityStateEntry[] {
  const detail = facilityTypeDetail?.trim() ?? "";
  return HEALTH_CAPABILITY_CODES.map((code) => ({
    code,
    label: HEALTH_CAPABILITY_LABELS[code],
    state: HEALTH_CAPABILITY_DETAIL_VALUES[code].includes(detail)
      ? ("available" as const)
      : ("not_recorded" as const),
  }));
}

