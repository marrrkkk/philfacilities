/**
 * Plain-word facility types for the "Browse by facility type" shortcuts.
 * Codes are taxonomy categories (owned by `taxonomy.py` via /v1/taxonomy);
 * this map only shortens their abstract labels ("Education") into the
 * visitor-facing type names ("Schools"). Unlisted codes keep the taxonomy
 * label, so a new category appears without a code change here.
 */
export const FACILITY_TYPE_LABELS: Record<string, string> = {
  school: "Schools",
  health_facility: "Health facilities",
  government_office: "Government offices",
  community_facility: "Community facilities",
  emergency_facility: "Emergency facilities",
  library: "Libraries",
  museum: "Museums",
  social_welfare_facility: "Social welfare facilities",
  public_market: "Public markets",
  transport_facility: "Transport facilities",
  utility_facility: "Utilities & sanitation",
  environmental_monitoring: "Environmental monitoring",
  public_space: "Public spaces",
  cultural_facility: "Cultural facilities",
  agricultural_facility: "Agricultural facilities",
  justice_facility: "Justice facilities",
  housing_service: "Housing services",
  other_qualifying_facility: "Other facilities",
};

export interface FacilityTypeChip {
  code: string;
  label: string;
  href: string;
}

export function facilityTypeLabel(code: string, taxonomyLabel?: string): string {
  return FACILITY_TYPE_LABELS[code] ?? taxonomyLabel ?? code;
}

/**
 * Directory href for a facility type. Preserves an active region filter from
 * the current URL; always resets pagination (no cursor) and subtype filters.
 */
export function facilityTypeHref(code: string, current?: URLSearchParams): string {
  const params = new URLSearchParams({ type: code });
  const region = current?.get("region_code");
  if (region) params.set("region_code", region);
  return `/directory?${params.toString()}`;
}

export function facilityTypeChips(
  categories: readonly { code: string; label: string }[],
  current?: URLSearchParams,
): FacilityTypeChip[] {
  return categories.map((category) => ({
    code: category.code,
    label: facilityTypeLabel(category.code, category.label),
    href: facilityTypeHref(category.code, current),
  }));
}
