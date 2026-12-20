import Link from "next/link";
import { ExternalLink } from "lucide-react";

import { Section } from "@/components/facility/facility-doc";
import { buttonVariants } from "@/components/ui/button";
import type { FacilityDetail } from "@/lib/api";
import { correctionIssueUrl } from "@/lib/correction";
import { isPreciseLocation } from "@/lib/format";
import { cn } from "@/lib/utils";

/**
 * Closing section of the profile: how to treat the record, and the opt-in
 * correction route. (The former sticky "At a glance" sidebar was removed —
 * its facts duplicate the classification and location sections below it.)
 */
export function RecordCareSection({ facility }: { facility: FacilityDetail }) {
  return (
    <Section
      title="Use this record carefully"
      description="Dates, precision and licensing claims on this page are source observations from their release dates. None of them is live status."
    >
      <div className="space-y-[10px] font-sans text-[19px] leading-[25px]">
        {isPreciseLocation(facility.location.precision) ? (
          <p className="m-0">
            The map point is source-supplied. It is not an independently surveyed building footprint.
          </p>
        ) : (
          <p className="m-0">This record does not support a building-level location claim.</p>
        )}
        <p className="m-0">
          Capacity and licensing values are dated source observations, not live status.
        </p>
      </div>
      <div className="mt-[20px]">
        <a
          href={correctionIssueUrl(facility)}
          target="_blank"
          rel="noreferrer"
          className={cn(buttonVariants({ variant: "outline" }))}
        >
          Report a correction
          <ExternalLink aria-hidden="true" className="size-4" />
        </a>
      </div>
      <p className="mb-0 mt-[15px] font-sans text-[19px] leading-[25px]">
        <Link href="/about#corrections" className="inline-flex items-center gap-1">
          How corrections are reviewed <ExternalLink aria-hidden="true" className="size-4" />
        </Link>
      </p>
    </Section>
  );
}
