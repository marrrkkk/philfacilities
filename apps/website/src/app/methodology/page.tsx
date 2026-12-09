import type { Metadata } from "next";

import { MethodologyNav } from "@/components/methodology/methodology-nav";
import {
  AuditSection,
  CodeMapSection,
  LimitsSection,
  MethodologyFooter,
  ReliabilitySection,
} from "@/components/methodology/methodology-assurance";
import { MethodologyHeader } from "@/components/methodology/methodology-header";
import { DeliverySection, GeographySection, RightsSection } from "@/components/methodology/methodology-publication";
import { AcquisitionSection, DiscoverySection, PipelineSection } from "@/components/methodology/methodology-pipeline";
import { IdentitySection, ParsingSection, PreservationSection } from "@/components/methodology/methodology-records";
import { getStatistics, listSources, type DatasetOut, type StatisticsOut } from "@/lib/api";
import { methodologySections } from "@/lib/methodology";

export const metadata: Metadata = {
  title: "Methodology",
  description:
    "Exactly how PhilFacilities discovers, acquires, preserves, validates, links, rights-reviews and publishes facility data — and how to audit any record.",
};

export const dynamic = "force-dynamic";

async function loadSnapshot(): Promise<{
  stats: StatisticsOut | null;
  sources: DatasetOut[];
  error: string | null;
}> {
  try {
    const [stats, sources] = await Promise.all([getStatistics(), listSources()]);
    return { stats, sources, error: null };
  } catch (error) {
    return {
      stats: null,
      sources: [],
      error: error instanceof Error ? error.message : "The API is unavailable.",
    };
  }
}

export default async function MethodologyPage() {
  const { stats, sources, error } = await loadSnapshot();

  return (
    <div className="container-page py-10">
      <MethodologyHeader stats={stats} sources={sources} error={error} />

      <div className="mt-12 grid gap-10 lg:grid-cols-[13rem_minmax(0,1fr)]">
        <aside>
          <MethodologyNav sections={methodologySections} />
        </aside>

        <div className="min-w-0 space-y-14">
          <PipelineSection />
          <DiscoverySection />
          <AcquisitionSection />
          <PreservationSection />
          <ParsingSection />
          <IdentitySection />
          <RightsSection />
          <GeographySection />
          <DeliverySection />
          <ReliabilitySection />
          <CodeMapSection />
          <LimitsSection />
          <AuditSection />
        </div>
      </div>

      <MethodologyFooter />
    </div>
  );
}
