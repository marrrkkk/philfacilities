/**
 * Plain-word health services mapped to directory filters. Subtype chips
 * use the API's existing `subtype` filter; capability chips use the
 * audited `capability` codes from ADR 0017 (owned by `taxonomy.py` via
 * /v1/taxonomy — the detail-value mirror below exists only so the profile
 * panel can render states, following the fallback-label precedent in
 * `lib/taxonomy.ts`). No capability is inferred beyond what the published
 * source record states.
 */
export interface HealthService {
  /** Stable slug used in links and tests. */
  code: string;
  /** Plain-word label shown to visitors. */
  label: string;
  /** One plain sentence explaining what this finds. */
  description: string;
  /** Taxonomy health subtype filter; null for capability-only chips. */
  subtype: string | null;
  /** ADR 0017 capability code; when set, the chip filters by capability. */
  capability?: string;
}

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

export const HEALTH_SERVICES: readonly HealthService[] = [
  {
    code: "hospitals",
    label: "Hospitals",
    description: "Facilities the source classifies as hospitals.",
    subtype: "HOSPITAL",
  },
  {
    code: "dialysis",
    label: "Dialysis centers",
    description: "Facilities whose published record states dialysis.",
    subtype: null,
    capability: "dialysis_center",
  },
  {
    code: "birthing-homes",
    label: "Birthing homes",
    description: "Facilities whose published record states birthing home.",
    subtype: null,
    capability: "birthing_home",
  },
  {
    code: "blood-centers",
    label: "Blood service facilities",
    description: "Facilities whose published record states blood service.",
    subtype: null,
    capability: "blood_service",
  },
  {
    code: "laboratories",
    label: "Laboratories",
    description: "Clinical and other laboratory facilities.",
    subtype: "LABORATORY",
  },
  {
    code: "clinics",
    label: "Clinics",
    description: "Outpatient clinics of all kinds in the registry.",
    subtype: "CLINIC",
  },
  {
    code: "animal-bite",
    label: "Animal bite centers",
    description: "Facilities whose published record states animal-bite treatment.",
    subtype: null,
    capability: "animal_bite_center",
  },
];

export function healthServiceBySubtype(subtype: string | null | undefined): HealthService | undefined {
  if (!subtype) return undefined;
  return HEALTH_SERVICES.find((service) => service.subtype === subtype);
}

/**
 * Directory href for a service. Preserves an active region filter from the
 * current URL; always resets pagination (no cursor) and category.
 */
export function healthServiceHref(service: HealthService, current?: URLSearchParams): string {
  const params = new URLSearchParams();
  params.set("type", "health_facility");
  if (service.capability) {
    params.set("capability", service.capability);
  } else if (service.subtype) {
    params.set("subtype", service.subtype);
  }
  const region = current?.get("region_code");
  if (region) params.set("region_code", region);
  return `/directory?${params.toString()}`;
}
