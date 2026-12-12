import { AlertTriangle } from "lucide-react";

import { DataRow, Section } from "@/components/facility/facility-doc";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import type { FacilityDetail } from "@/lib/api";
import { PRECISION_LABELS, titleCase } from "@/lib/format";

type QualityWarning = NonNullable<FacilityDetail["quality"]["warnings"]>[number];

export function QualityWarnings({
  facility,
  warnings,
}: {
  facility: FacilityDetail;
  warnings: QualityWarning[];
}) {
  return (
    <Section
      id="quality"
      title="Data quality and unresolved caveats"
      description="Warnings are generated from measured record properties, not editorial confidence."
    >
      {warnings.length > 0 ? (
        <ul className="space-y-2">
          {warnings.map((warning) => (
            <li key={`${warning.code}-${warning.message}`}>
              <Alert tone={warning.severity === "info" ? "info" : "warning"}>
                <AlertTitle className="flex items-center gap-2">
                  <AlertTriangle aria-hidden="true" className="size-4" />
                  {titleCase(warning.code)}
                </AlertTitle>
                <AlertDescription>{warning.message}</AlertDescription>
              </Alert>
            </li>
          ))}
        </ul>
      ) : (
        <p className="mb-0 font-sans text-[19px] leading-[25px] text-[#484949]">
          No record-level quality warnings are open for this facility. This does not prove the
          source is complete.
        </p>
      )}
      <dl className="mt-[20px]">
        <DataRow label="Identity status">{titleCase(facility.quality.identity_status)}</DataRow>
        <DataRow label="Location precision">
          {PRECISION_LABELS[facility.quality.location_precision] ?? facility.quality.location_precision}
        </DataRow>
        <DataRow label="Linked source records">{facility.quality.source_count}</DataRow>
      </dl>
    </Section>
  );
}
