/**
 * Plain-word health services mapped to filters the public API already
 * supports (`type=health_facility&subtype=<code>`). Labels here are
 * presentation only: subtype codes remain owned by the API taxonomy
 * (`taxonomy.py` via /v1/taxonomy), and no capability is inferred beyond
 * the subtype the source record already carries. See ADR 0017 for the
 * audited capability codes layered on top of this in the directory.
 */
export interface HealthService {
  /** Stable slug used in links and tests. */
  code: string;
  /** Plain-word label shown to visitors. */
  label: string;
  /** One plain sentence explaining what this finds. */
  description: string;
  /** Taxonomy health subtype code sent as the `subtype` filter. */
  subtype: string;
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
    description: "Facilities the source classifies as dialysis centers.",
    subtype: "DIALYSIS_CENTER",
  },
  {
    code: "birthing-homes",
    label: "Birthing homes",
    description: "Facilities the source classifies as birthing homes.",
    subtype: "BIRTHING_HOME",
  },
  {
    code: "blood-centers",
    label: "Blood centers",
    description: "Facilities the source classifies as blood centers.",
    subtype: "BLOOD_CENTER",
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
  params.set("subtype", service.subtype);
  const region = current?.get("region_code");
  if (region) params.set("region_code", region);
  return `/directory?${params.toString()}`;
}
