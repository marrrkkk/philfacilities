import { env } from "@/lib/env";
import type { Metadata } from "next";
import { notFound } from "next/navigation";

import { CorrectionForm } from "@/components/facility/correction-form";
import { isCorrectionIntakeEnabled } from "@/lib/intake";

export const metadata: Metadata = {
  title: "Correction intake preview",
  robots: { index: false, follow: false },
};

/**
 * Local component preview for the intake E2E checks. The real form lives on
 * the facility profile, whose server render needs the API; this page lets the
 * form be exercised without it. It never ships in a production build.
 */
export default function IntakePreviewPage() {
  if (env.isProduction || !isCorrectionIntakeEnabled()) notFound();

  return (
    <div className="container-page py-10">
      <h1 className="font-display text-3xl font-extrabold">Correction intake preview</h1>
      <div className="mt-8 max-w-xl border border-[#d1d8e6] p-5">
        <CorrectionForm
          facilityId="11111111-1111-4111-8111-111111111111"
          currentValues={{
            facility_subtype: "community_center",
            ownership: "government",
            record_status: "active_in_registry",
          }}
        />
      </div>
    </div>
  );
}
