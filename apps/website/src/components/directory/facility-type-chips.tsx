import Link from "next/link";

import { facilityTypeChips } from "@/lib/facility-types";
import { FALLBACK_CATEGORY_LABELS } from "@/lib/taxonomy";

/**
 * "Browse by facility type" shortcuts: taxonomy categories with published
 * records (home passes its measured, count-sorted categories) linking into
 * the directory's existing `type` filter. Server-safe (no hooks); results
 * stay shareable/reloadable through the URL like every other directory
 * filter. Falls back to the taxonomy label list when the API is unreachable.
 */
export function FacilityTypeChips({
  categories,
  regionCode,
}: {
  categories?: readonly { code: string; label: string }[] | null;
  regionCode?: string;
}) {
  const terms = categories?.length
    ? categories
    : Object.entries(FALLBACK_CATEGORY_LABELS).map(([code, label]) => ({ code, label }));
  const current = regionCode ? new URLSearchParams({ region_code: regionCode }) : undefined;
  const chips = facilityTypeChips(terms, current);
  return (
    <div>
      <h2 className="mb-[10px] font-sans text-[24px] font-bold leading-[30px]">
        Browse by facility type
      </h2>
      <p className="mb-[15px] max-w-2xl font-sans text-[19px] leading-[25px] text-[#484949]">
        Looking for a particular kind of facility — schools, hospitals and health facilities,
        government offices, libraries, or transport? These shortcuts open the directory filtered
        to that type.
      </p>
      <ul className="m-0 flex list-none flex-wrap gap-[10px] p-0">
        {chips.map((chip) => (
          <li key={chip.code}>
            <Link
              href={chip.href}
              className="inline-block border border-[#505a5f] bg-white px-[12px] py-[6px] font-sans text-[19px] leading-[25px] text-[#0b0c0c] no-underline visited:text-[#0b0c0c] hover:bg-[#f3f2f1] hover:underline"
            >
              {chip.label}
            </Link>
          </li>
        ))}
      </ul>
    </div>
  );
}
