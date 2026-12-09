import type { TaxonomyResponse, TaxonomyTermOut } from "@/lib/api";

export type TermLabels = Record<string, string>;
export type SelectOption = [value: string, label: string];

/**
 * Offline fallbacks for select options. The API taxonomy is authoritative;
 * these labels are used only when `/v1/taxonomy` cannot be reached, so a
 * bookmarked filter URL still renders a usable form. Keep them here rather
 * than in a page component so there is only one web-side vocabulary list.
 */
export const FALLBACK_CATEGORY_LABELS: TermLabels = {
  school: "Education",
  health_facility: "Healthcare",
  library: "Library and knowledge",
  museum: "Museum and heritage",
  government_office: "Government administration",
  community_facility: "Community and civic",
  emergency_facility: "Emergency and public safety",
  public_market: "Public market and commerce",
  transport_facility: "Transport",
  cultural_facility: "Culture and heritage",
  public_space: "Public space and recreation",
  social_welfare_facility: "Social welfare",
  utility_facility: "Utilities and sanitation",
  environmental_monitoring: "Environmental monitoring",
  agricultural_facility: "Agriculture and fisheries",
  justice_facility: "Justice and corrections",
  housing_service: "Housing and settlements",
  other_qualifying_facility: "Other qualifying facility",
};

export const FALLBACK_OWNERSHIP_TYPE_LABELS: TermLabels = {
  NATIONAL_GOVERNMENT: "National government",
  LOCAL_GOVERNMENT: "Local government",
  GOCC: "Government-owned or controlled corporation",
  PUBLIC_EDUCATIONAL_INSTITUTION: "Public educational institution",
  OTHER_PUBLIC_BODY: "Other public body",
  GOVERNMENT_UNSPECIFIED: "Government (unspecified)",
  PRIVATE_CORPORATE: "Private corporation",
  PRIVATE_INDIVIDUAL_OR_PARTNERSHIP: "Private individual or partnership",
  NGO_NON_PROFIT: "Non-government or non-profit organization",
  COOPERATIVE: "Cooperative",
  RELIGIOUS_FAITH_BASED: "Religious or faith-based organization",
  PUBLIC_PRIVATE_JOINT: "Public-private joint",
  PRIVATE_UNSPECIFIED: "Private (unspecified)",
  UNKNOWN: "Unknown",
};

export const FALLBACK_FACILITY_KIND_LABELS: TermLabels = {
  facility: "Facility",
  site: "Site or campus",
  building: "Building",
  facility_unit: "Facility unit or service counter",
  infrastructure_asset: "Infrastructure asset",
  project: "Project",
};

/** Build `<select>` options from taxonomy terms, falling back when offline. */
export function termOptions(
  terms: TaxonomyTermOut[] | undefined,
  allLabel: string,
  fallback: TermLabels,
): SelectOption[] {
  const options: SelectOption[] = terms?.length
    ? terms.map((term) => [term.code, term.label])
    : Object.entries(fallback);
  return [["", allLabel], ...options];
}

export function termLabels(terms: TaxonomyTermOut[] | undefined): TermLabels {
  return Object.fromEntries((terms ?? []).map((term) => [term.code, term.label]));
}

export function categoryLabels(taxonomy: TaxonomyResponse | null | undefined): TermLabels {
  return termLabels(taxonomy?.categories);
}

export type SubtypeOption = TaxonomyTermOut & {
  categoryCode: string;
  categoryLabel: string;
};

export function subtypeOptions(
  taxonomy: TaxonomyResponse | null | undefined,
): SubtypeOption[] {
  return (taxonomy?.categories ?? []).flatMap((category) =>
    (category.subtypes ?? []).map((subtype) => ({
      ...subtype,
      categoryCode: category.code,
      categoryLabel: category.label,
    })),
  );
}
