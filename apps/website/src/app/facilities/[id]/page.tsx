import type { Metadata } from "next";
import { notFound, permanentRedirect } from "next/navigation";

import { BeforeYouGo } from "@/components/facility/before-you-go";
import { CapabilityPanel } from "@/components/facility/capability-panel";
import { CampusHierarchy } from "@/components/facility/campus-hierarchy";
import { FacilityHeader } from "@/components/facility/facility-header";
import { HealthProfile } from "@/components/facility/health-profile";
import { LocationGeography } from "@/components/facility/location-geography";
import { RecordCareSection } from "@/components/facility/profile-sidebar";
import { QualityWarnings } from "@/components/facility/quality-warnings";
import { RecordHistory } from "@/components/facility/record-history";
import { RegistryClassification } from "@/components/facility/registry-classification";
import { SchoolProfile } from "@/components/facility/school-profile";
import { SourceClaims } from "@/components/facility/source-claims";
import { SourceEvidenceTable } from "@/components/facility/source-evidence";
import { UtilityProfile } from "@/components/facility/utility-profile";
import {
  ApiError,
  getFacility,
  getFacilityAssertions,
  getFacilityChanges,
  getHealthDetail,
  type AttributeAssertionOut,
  type FacilityDetail,
} from "@/lib/api";
import { registryContext } from "@/lib/facility-view";

type Params = Promise<{ id: string }>;

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { id } = await params;
  try {
    const facility = await getFacility(id);
    return {
      title: facility.display_name,
      description: `Source-linked profile for ${facility.display_name}, a ${facility.facility_type.replaceAll("_", " ")} in the PhilFacilities registry.`,
    };
  } catch {
    return { title: "Facility not found" };
  }
}

export default async function FacilityPage({ params }: { params: Params }) {
  const { id } = await params;

  let facility: FacilityDetail;
  try {
    facility = await getFacility(id);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) notFound();
    throw error;
  }

  // The API resolves a merged duplicate's old slug to the surviving facility.
  // Send the browser to the canonical URL so the address bar and shared links
  // match the facility that now holds the evidence.
  if (id !== facility.slug && id !== facility.id) {
    permanentRedirect(`/facilities/${facility.slug}`);
  }

  // Each optional detail degrades independently: a missing typed profile,
  // history, or assertion set must not hide the canonical record.
  const [changes, assertions, health] = await Promise.all([
    getFacilityChanges(id).catch(() => null),
    getFacilityAssertions(id).catch(() => [] as AttributeAssertionOut[]),
    // The canonical detail already embeds the school profile. Only health
    // needs a second call, because licences live on that endpoint.
    facility.facility_type === "health_facility"
      ? getHealthDetail(id).catch(() => null)
      : Promise.resolve(null),
  ]);

  const school = facility.facility_type === "school" ? facility.school : null;
  const registry = registryContext(facility);

  return (
    <div className="container-page py-10">
      <FacilityHeader facility={facility} />

      <div className="mt-[30px] space-y-10">
        {health ? <BeforeYouGo facility={facility} health={health} /> : null}
        {facility.facility_type === "health_facility" ? (
          <CapabilityPanel facilityTypeDetail={facility.health?.facility_type_detail} />
        ) : null}
        <RegistryClassification facility={facility} />
        <CampusHierarchy facility={facility} registry={registry} />
        <LocationGeography facility={facility} />
        {school ? <SchoolProfile facility={facility} school={school} registry={registry} /> : null}
        {health ? <HealthProfile health={health} /> : null}
        {facility.utility ? <UtilityProfile utility={facility.utility} /> : null}
        <SourceClaims assertions={assertions} />
        <SourceEvidenceTable sources={facility.sources ?? []} />
        <QualityWarnings facility={facility} warnings={facility.quality.warnings ?? []} />
        <RecordHistory changes={changes} />
        <RecordCareSection facility={facility} />
      </div>
    </div>
  );
}
