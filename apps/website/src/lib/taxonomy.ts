import type { TaxonomyResponse, TaxonomyTermOut } from "@/lib/api";

export type TermLabels = Record<string, string>;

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
