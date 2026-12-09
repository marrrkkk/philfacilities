import Link from "next/link";
import { ExternalLink } from "lucide-react";

import { DataRow } from "@/components/facility/facility-doc";
import { CorrectionForm } from "@/components/facility/correction-form";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import type { FacilityDetail } from "@/lib/api";
import { isPreciseLocation, PRECISION_LABELS, titleCase } from "@/lib/format";
import { publishedCorrectionValues } from "@/lib/intake";

export function ProfileSidebar({ facility }: { facility: FacilityDetail }) {
  const geography = facility.geography;
  return (
    <aside className="min-w-0 space-y-5 lg:sticky lg:top-[calc(var(--header-height)+1.5rem)] lg:self-start">
      <Card>
        <CardHeader>
          <CardTitle>At a glance</CardTitle>
        </CardHeader>
        <CardContent>
          <dl>
            <DataRow label="Source-reported status" stacked>
              {titleCase(facility.record_status)}
              <p className="mt-1 text-xs text-muted-foreground">
                Registry presence does not establish operational availability.
              </p>
            </DataRow>
            <DataRow label="Ownership" stacked>{titleCase(facility.ownership)}</DataRow>
            <DataRow label="Location precision" stacked>
              {PRECISION_LABELS[facility.location.precision] ?? facility.location.precision}
            </DataRow>
            <DataRow label="Linked sources" stacked>{facility.source_count}</DataRow>
            <DataRow label="PSGC release" stacked>{geography.psgc_release ?? "Not linked"}</DataRow>
          </dl>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Use this record carefully</CardTitle>
        </CardHeader>
        <CardContent className="space-y-3 font-sans text-sm text-muted-foreground">
          {isPreciseLocation(facility.location.precision) ? (
            <p>The point is source-supplied. It is not an independently surveyed building footprint.</p>
          ) : (
            <p>This record does not support a building-level location claim.</p>
          )}
          <p>Capacity and licensing values are dated source observations, not live status.</p>
          <CorrectionForm facilityId={facility.id} currentValues={publishedCorrectionValues(facility)} />
          <Link
            href="/about#corrections"
            className="inline-flex items-center gap-1 font-ui text-sm font-bold text-primary"
          >
            How corrections are reviewed <ExternalLink aria-hidden="true" className="size-3.5" />
          </Link>
        </CardContent>
      </Card>
    </aside>
  );
}
