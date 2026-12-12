import type { Metadata } from "next";
import Link from "next/link";
import { ExternalLink } from "lucide-react";

import { ApiReference, CopyButton } from "@/components/data/api-reference";
import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { buttonVariants } from "@/components/ui/button";
import { apiBaseUrl } from "@/lib/api";
import { API_ENDPOINTS } from "@/lib/api/api-endpoints";

export const metadata: Metadata = {
  title: "API",
  description:
    "Public read API for source-linked Philippine facility records, provenance, geography, quality, and bulk exports.",
};

const contractFacts = [
  [
    "Pagination",
    "Facility, school, health, and change lists use an opaque cursor with next_cursor and has_more. Ordering is updated_at DESC, id DESC.",
  ],
  [
    "Errors",
    "All errors use a flat body with code, message, details, and request_id. SQL, paths, credentials, and stack traces are not returned.",
  ],
  [
    "Limits",
    "Page size defaults to 20 and is capped at 100. Bounding boxes are capped at 25 deg² and nearby searches at 50 km.",
  ],
  [
    "Headers",
    "Responses carry X-Request-ID and X-Response-Time-Ms. Cacheable responses expose ETag; rate-limited responses expose Retry-After.",
  ],
];

const responseFacts = [
  [
    "null",
    "Unknown or not supplied. It is not zero, false, inactive, or closed; an empty array means no publication-cleared rows.",
  ],
  [
    "source_refs[]",
    "Agency code, dataset slug, and source record key on each summary. Full provenance is on /sources.",
  ],
  [
    "location.precision",
    "Read it before showing a point. A barangay centroid or map-geocoded point is not a building location.",
  ],
  [
    "Timestamps",
    "source_published_at, reference period, retrieved_at, processed_at, and updated_at record different events.",
  ],
];

export default function ApiPage() {
  const base = apiBaseUrl();
  const quickStart = `curl "${base}/v1/facilities?type=school&limit=5"`;

  return (
    <div className="container-page py-10">
      <Breadcrumbs items={[{ label: "API" }]} />
      <p className="eyebrow">API reference</p>
      <h1 className="mt-4 max-w-3xl font-display text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl">
        Public read API
      </h1>
      <p className="mb-0 mt-[20px] max-w-3xl font-sans text-[19px] leading-[25px]">
        The OpenAPI document defines the endpoints and response shapes. The directory, map, profiles,
        and MCP adapter use the same read API. Responses include source evidence and quality signals.
      </p>

      <div className="mt-[20px] flex flex-wrap items-center gap-[15px]">
        <Link href="/api/docs" className={buttonVariants({ variant: "primary" })}>
          Interactive docs
        </Link>
        <a
          href={`${base}/openapi.json`}
          target="_blank"
          rel="noreferrer"
          id="openapi"
          className={buttonVariants({ variant: "outline" })}
        >
          OpenAPI JSON <ExternalLink aria-hidden="true" className="size-4" />
        </a>
        <Link
          href="/data/dictionary"
          className={buttonVariants({ variant: "outline" })}
        >
          Data dictionary
        </Link>
      </div>

      <Alert tone="info" className="mt-6">
        <AlertTitle>Public reads need no key</AlertTitle>
        <AlertDescription>
          The /v1 endpoints are read-only and rate-limited. A submission to the opt-in correction
          intake is a separate route and never edits public data. Published records trace to a
          rights-cleared source release.
        </AlertDescription>
      </Alert>

      <section className="mt-[40px] grid gap-x-[30px] gap-y-[30px] lg:grid-cols-2">
        <div className="min-w-0">
          <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Base URL</h2>
          <div className="flex flex-wrap items-start gap-[15px]">
            <code className="min-w-0 flex-1 break-all border-l-[10px] border-[#cecece] bg-[#f3f3f3] p-[15px] font-mono text-base leading-[25px]">
              {base}/v1
            </code>
            <CopyButton value={`${base}/v1`} label="Copy base URL" />
          </div>
          <p className="mb-0 mt-[15px] font-sans text-base leading-[20px] text-[#484949]">
            All resource paths on this page are relative to this URL. No authentication header is
            required for public reads.
          </p>
        </div>

        <div id="examples" className="min-w-0">
          <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Quick start</h2>
          <div className="flex flex-wrap items-start gap-[15px]">
            <pre
              className="m-0 min-w-0 flex-1 overflow-x-auto border-l-[10px] border-[#cecece] bg-[#f3f3f3] p-[15px] font-mono text-base leading-[25px] text-[#0b0c0c]"
              role="region"
              aria-label="Quick start request"
              tabIndex={0}
            >
              <code>{quickStart}</code>
            </pre>
            <CopyButton value={quickStart} label="Copy curl" />
          </div>
          <p className="mb-0 mt-[15px] font-sans text-base leading-[20px] text-[#484949]">
            Use /v1/taxonomy for category codes and /v1/fields to see which fields are populated.
          </p>
        </div>
      </section>

      <section className="mt-[40px]">
        <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Contract details</h2>
        <dl className="m-0 grid gap-x-[30px] sm:grid-cols-2">
          {contractFacts.map(([term, detail]) => (
            <div key={term} className="border-b border-[#cecece] py-[10px]">
              <dt className="font-sans text-[19px] font-bold leading-[25px]">{term}</dt>
              <dd className="m-0 mt-[5px] font-sans text-[19px] leading-[25px]">{detail}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="mt-[40px]">
        <h2 className="mb-[10px] font-sans text-[24px] font-bold leading-[30px]">Endpoint reference</h2>
        <p className="mb-0 max-w-2xl font-sans text-[19px] leading-[25px]">
          Search by path or description, select a family, then open a request or copy its curl
          command.
        </p>
        <ApiReference base={base} endpoints={API_ENDPOINTS} />
      </section>

      <section className="mt-[40px] grid gap-x-[30px] gap-y-[20px] lg:grid-cols-[0.9fr_1.1fr]">
        <div>
          <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Reading responses</h2>
          <p className="mb-0 font-sans text-[19px] leading-[25px]">
            The same rules apply to every public endpoint and download.
          </p>
        </div>
        <dl className="m-0 border-t border-[#cecece]">
          {responseFacts.map(([term, detail]) => (
            <div
              key={term}
              className="grid gap-x-[20px] gap-y-[5px] border-b border-[#cecece] py-[10px] sm:grid-cols-[12rem_1fr]"
            >
              <dt className="break-all font-mono text-base font-bold leading-[20px]">{term}</dt>
              <dd className="m-0 font-sans text-[19px] leading-[25px]">{detail}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="mt-[40px] border-t border-[#cecece] pt-[30px]">
        <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">
          Data rights are separate from code rights
        </h2>
        <p className="mb-0 max-w-3xl font-sans text-[19px] leading-[25px]">
          The API code and schema are Apache-2.0 licensed. That licence does not grant rights to
          republish agency data. Downloads expose only publication-approved records, and each dataset
          page records its redistribution status.
        </p>
      </section>
    </div>
  );
}
