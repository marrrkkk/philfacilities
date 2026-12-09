import type { Metadata } from "next";
import Link from "next/link";
import { ExternalLink } from "lucide-react";

import { ApiReference, CopyButton } from "@/components/data/api-reference";
import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { apiBaseUrl } from "@/lib/api";
import { API_ENDPOINTS } from "@/lib/api/api-endpoints";
import { cn } from "@/lib/utils";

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
      <p className="eyebrow rule-label text-primary">API reference</p>
      <h1 className="mt-4 max-w-3xl font-display text-4xl font-extrabold leading-tight tracking-tight sm:text-5xl">
        Public read API
      </h1>
      <p className="mt-4 max-w-3xl font-sans text-base leading-relaxed text-muted-foreground">
        The OpenAPI document defines the endpoints and response shapes. The directory, map, profiles,
        and MCP adapter use the same read API. Responses include source evidence and quality signals.
      </p>

      <div className="mt-6 flex flex-wrap gap-3">
        <a
          href={`${base}/docs`}
          target="_blank"
          rel="noreferrer"
          className="inline-flex h-10 items-center gap-2 border border-primary bg-primary px-4 font-ui text-[15px] font-bold text-white no-underline"
        >
          Interactive docs <ExternalLink aria-hidden="true" className="size-4" />
        </a>
        <a
          href={`${base}/openapi.json`}
          target="_blank"
          rel="noreferrer"
          id="openapi"
          className="inline-flex h-10 items-center gap-2 border border-border bg-white px-4 font-ui text-[15px] font-bold text-foreground no-underline"
        >
          OpenAPI JSON <ExternalLink aria-hidden="true" className="size-4" />
        </a>
        <Link
          href="/data/dictionary"
          className="inline-flex h-10 items-center gap-2 border border-border bg-white px-4 font-ui text-[15px] font-bold text-foreground no-underline"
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

      <section className="mt-10 grid gap-6 lg:grid-cols-2">
        <Card className="min-w-0">
          <CardHeader>
            <CardTitle>Base URL</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex flex-wrap items-start gap-3">
              <code className="min-w-0 flex-1 break-all border border-border bg-secondary p-3 font-mono text-sm">
                {base}/v1
              </code>
              <CopyButton value={`${base}/v1`} label="Copy base URL" />
            </div>
            <p className="mt-4 font-sans text-sm leading-relaxed text-muted-foreground">
              All resource paths in this page are relative to this URL. No authentication header is
              required for public reads.
            </p>
          </CardContent>
        </Card>

        <Card id="examples" className="min-w-0">
          <CardHeader>
            <CardTitle>Quick start</CardTitle>
          </CardHeader>
          <CardContent>
            <div className="flex flex-wrap items-start gap-3">
              <pre
                className="min-w-0 flex-1 overflow-x-auto border border-border bg-foreground p-4 font-mono text-xs leading-relaxed text-white/90 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
                role="region"
                aria-label="Quick start request"
                tabIndex={0}
              >
                <code>{quickStart}</code>
              </pre>
              <CopyButton value={quickStart} label="Copy curl" />
            </div>
            <p className="mt-3 font-sans text-xs leading-relaxed text-muted-foreground">
              Use /v1/taxonomy for category codes and /v1/fields to see which fields are populated.
            </p>
          </CardContent>
        </Card>
      </section>

      <section className="mt-10">
        <h2 className="font-display text-2xl font-extrabold">Contract details</h2>
        <dl className="mt-4 grid gap-px border border-border bg-border sm:grid-cols-2">
          {contractFacts.map(([term, detail]) => (
            <div key={term} className="bg-white p-4">
              <dt className="font-ui text-xs font-bold uppercase tracking-wide text-muted-foreground">
                {term}
              </dt>
              <dd className="mt-1 font-sans text-sm leading-relaxed text-foreground">{detail}</dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="mt-10">
        <h2 className="font-display text-2xl font-extrabold">Endpoint reference</h2>
        <p className="mt-2 max-w-2xl font-sans text-sm leading-relaxed text-muted-foreground">
          Search by path or description, select a family, then open a request or copy its curl
          command.
        </p>
        <ApiReference base={base} endpoints={API_ENDPOINTS} />
      </section>

      <section className="mt-10 grid gap-6 lg:grid-cols-[0.9fr_1.1fr]">
        <div>
          <h2 className="font-display text-2xl font-extrabold">Reading responses</h2>
          <p className="mt-2 font-sans text-sm leading-relaxed text-muted-foreground">
            The same rules apply to every public endpoint and download.
          </p>
        </div>
        <dl className="border border-border bg-white">
          {responseFacts.map(([term, detail]) => (
            <div
              key={term}
              className={cn(
                "grid gap-1 border-b border-border p-4 last:border-b-0 sm:grid-cols-[10rem_1fr]",
              )}
            >
              <dt className="break-all font-mono text-xs font-bold text-primary">{term}</dt>
              <dd className="font-sans text-sm leading-relaxed text-muted-foreground">
                {detail}
              </dd>
            </div>
          ))}
        </dl>
      </section>

      <section className="mt-10 border-t border-border pt-8">
        <h2 className="font-display text-2xl font-extrabold">Data rights are separate from code rights</h2>
        <p className="mt-3 max-w-3xl font-sans text-sm leading-relaxed text-muted-foreground">
          The API code and schema are Apache-2.0 licensed. That licence does not grant rights to
          republish agency data. Downloads expose only publication-approved records, and each dataset
          page records its redistribution status.
        </p>
        <div className="mt-4 flex flex-wrap gap-2">
          <Badge tone="muted">Apache-2.0 code</Badge>
          <Badge tone="warning">Source data rights vary</Badge>
          <Badge tone="success">Real sources attributed</Badge>
        </div>
      </section>
    </div>
  );
}
