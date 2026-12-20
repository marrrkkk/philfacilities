import type { FacilityDetail } from "@/lib/api";

/** GitHub repository that receives public correction reports. */
const REPO_URL = "https://github.com/marrrkkk/philfacilities";

/**
 * Deep link into the data-correction issue template
 * (`.github/ISSUE_TEMPLATE/data_correction.yml`), optionally prefilled with
 * the facility the reporter was looking at. Prefill keys are the issue
 * form's field ids.
 */
export function correctionIssueUrl(
  facility?: Pick<FacilityDetail, "display_name" | "slug">,
): string {
  const params = new URLSearchParams({ template: "data_correction.yml" });
  if (facility) {
    params.set("title", `Correction: ${facility.display_name}`);
    params.set("facility", `${facility.display_name} (${facility.slug})`);
  }
  return `${REPO_URL}/issues/new?${params}`;
}
