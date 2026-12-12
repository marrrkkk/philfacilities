import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ExternalLink } from "lucide-react";
import type { ReactNode } from "react";

import { BackLink, Breadcrumbs } from "@/components/layout/breadcrumbs";
import { DatasetResources, type DatasetResource } from "@/components/data/dataset-resources";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { cn } from "@/lib/utils";
import {
  ApiError,
  apiBaseUrl,
  getSource,
  listSourceReleases,
  type DatasetOut,
} from "@/lib/api";
import {
  coverageScopeLabel,
  formatDate,
  formatDateTime,
  formatFileSize,
  formatNumber,
  titleCase,
} from "@/lib/format";

type Params = Promise<{ dataset: string }>;

const FILE_URL = /\.(pdf|csv|json|geojson|zip|parquet|xlsx?|kml|kmz|gpkg|pmtiles|xml|txt)$/i;

function pointsAtFile(url: string | null): boolean {
  if (!url) return false;
  try {
    return FILE_URL.test(new URL(url).pathname);
  } catch {
    return false;
  }
}

function MetadataRow({ label, children }: { label: string; children: ReactNode }) {
  return (
    <div className="flex flex-wrap gap-x-[20px] gap-y-[5px] border-b border-[#cecece] py-[10px]">
      <dt className="w-full font-sans text-[19px] leading-[25px] sm:w-1/3">{label}</dt>
      <dd className="m-0 min-w-0 flex-1 break-words font-sans text-[19px] leading-[25px]">{children}</dd>
    </div>
  );
}

export async function generateMetadata({ params }: { params: Params }): Promise<Metadata> {
  const { dataset } = await params;
  try {
    const source = await getSource(dataset);
    return { title: source.name, description: source.description ?? `Source dataset ${source.name}.` };
  } catch {
    return { title: "Dataset not found" };
  }
}

export default async function DatasetPage({ params }: { params: Params }) {
  const { dataset } = await params;
  let source: DatasetOut;
  try {
    source = await getSource(dataset);
  } catch (error) {
    if (error instanceof ApiError && error.status === 404) notFound();
    throw error;
  }
  const releases = await listSourceReleases(source.slug).catch(() => []);

  const resources: DatasetResource[] = releases.map((release) => {
    const details = [
      release.row_count_parsed === null
        ? "Row count not recorded"
        : `${formatNumber(release.row_count_parsed)} rows parsed`,
      release.reference_period_start
        ? `Reference period ${formatDate(release.reference_period_start)} – ${formatDate(release.reference_period_end)}`
        : null,
      `Retrieved ${formatDateTime(release.retrieved_at)}`,
      `Ingestion ${titleCase(release.ingestion_status)}`,
      `Terms ${titleCase(release.terms_review_status)}`,
      release.sha256 ? `SHA-256 ${release.sha256}` : null,
    ].filter((part): part is string => part !== null);

    return {
      id: release.id,
      name: release.source_release_label,
      format: release.file_format ?? titleCase(source.access_method ?? "Source release"),
      sizeBytes: release.file_size_bytes ?? null,
      description: details.join(" · "),
      sourceUrl: source.source_url ?? null,
      downloadable: pointsAtFile(source.source_url ?? null),
    };
  });

  if (source.latest_geography_release) {
    const geography = source.latest_geography_release;
    resources.unshift({
      id: geography.id,
      name: geography.release_label,
      format: titleCase(source.access_method ?? "Geography release"),
      sizeBytes: null,
      description: [
        geography.reference_date ? `Reference date ${formatDate(geography.reference_date)}` : null,
        `Retrieved ${formatDateTime(geography.retrieved_at)}`,
      ]
        .filter((part): part is string => part !== null)
        .join(" · "),
      sourceUrl: geography.source_url ?? source.source_url ?? null,
      downloadable: pointsAtFile(geography.source_url ?? source.source_url ?? null),
    });
  }

  const knownSizes = releases
    .map((release) => release.file_size_bytes)
    .filter((size): size is number => typeof size === "number");
  const totalSize = knownSizes.length > 0 ? knownSizes.reduce((sum, size) => sum + size, 0) : null;
  const lastUpdated =
    source.latest_release?.source_published_at ??
    source.latest_release?.retrieved_at ??
    source.latest_geography_release?.retrieved_at ??
    null;
  const tags = [
    source.agency_code,
    source.coverage_scope ? coverageScopeLabel(source.coverage_scope) : null,
    source.access_method ? titleCase(source.access_method) : null,
    source.publication_status ? titleCase(source.publication_status) : null,
    source.is_synthetic ? "Synthetic" : null,
  ]
    .filter((tag): tag is string => Boolean(tag))
    .slice(0, 4);

  return (
    <div className="container-page py-10">
      <Breadcrumbs
        items={[
          { href: "/data", label: "Data & Sources" },
          { label: source.name },
        ]}
      />
      <BackLink href="/data">Back to catalogue</BackLink>

      <section className="mt-[20px]">
        <h1 className="mb-[20px] max-w-4xl">{source.name}</h1>
        <p className="mb-0 max-w-3xl font-sans text-[19px] leading-[25px]">
          {source.description ?? "No description is recorded for this dataset."}
        </p>

        <dl className="m-0 mt-[20px] border-t border-[#cecece]">
          <MetadataRow label="Publisher">
            {source.source_url ? (
              <a
                href={source.source_url}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 text-primary underline"
              >
                {source.agency} <ExternalLink aria-hidden="true" className="size-3" />
              </a>
            ) : (
              source.agency
            )}
          </MetadataRow>
          <MetadataRow label="Category">{coverageScopeLabel(source.coverage_scope)}</MetadataRow>
          <MetadataRow label="Resources">{resources.length}</MetadataRow>
          {totalSize !== null ? (
            <MetadataRow label="Total Size">{formatFileSize(totalSize)}</MetadataRow>
          ) : null}
          <MetadataRow label="Last Updated">
            {lastUpdated ? formatDate(lastUpdated) : "Unknown"}
          </MetadataRow>
          <MetadataRow label="Tags">
            <span className="flex flex-wrap gap-[10px]">
              {tags.map((tag) => (
                <Badge key={tag} tone="muted" className="text-[14px] leading-[20px]">
                  {tag}
                </Badge>
              ))}
            </span>
          </MetadataRow>
          {source.license_identifier ? (
            <MetadataRow label="License">
              <a
                href={source.terms_url ?? source.source_url ?? "#"}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1"
              >
                {source.license_identifier}
                <ExternalLink aria-hidden="true" className="size-4" />
              </a>
            </MetadataRow>
          ) : null}
        </dl>
      </section>

      {source.is_synthetic ? (
        <Alert tone="warning" className="mt-6">
          <AlertTitle>Synthetic fixture — not an official release</AlertTitle>
          <AlertDescription>
            This dataset is generated to test source adapters, validation, provenance, and the
            public product. Its records, identifiers, and dates are invented. It carries no
            source-data rights and must not be represented as an agency publication.
          </AlertDescription>
        </Alert>
      ) : null}

      <section className="mt-[40px]">
        <DatasetResources resources={resources} />
      </section>

      <section className="mt-[40px] grid gap-x-[30px] gap-y-[30px] lg:grid-cols-2">
        <div>
          <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Rights review</h2>
          <dl className="m-0 border-t border-[#cecece]">
            <MetadataRow label="Status">{titleCase(source.redistribution_status)}</MetadataRow>
            <MetadataRow label="Gate">
              {titleCase(source.publication_gate_status ?? "unknown")}
            </MetadataRow>
            <MetadataRow label="Personal data">
              {titleCase(source.personal_data_status ?? "unknown")}
            </MetadataRow>
            <MetadataRow label="Attribution">
              {source.attribution_text ?? "Not recorded"}
            </MetadataRow>
            <MetadataRow label="Basis">
              {source.rights_basis ?? "No documented rights basis"}
            </MetadataRow>
          </dl>
        </div>
        <div>
          <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Provenance</h2>
          <dl className="m-0 border-t border-[#cecece]">
            <MetadataRow label="Access">{titleCase(source.access_method ?? "unknown")}</MetadataRow>
            <MetadataRow label="Coverage">{source.coverage_note ?? "Not recorded"}</MetadataRow>
            <MetadataRow label="Updates">{source.update_pattern ?? "Not recorded"}</MetadataRow>
            <MetadataRow label="Schema">{source.schema_version ?? "Not recorded"}</MetadataRow>
            <MetadataRow label="Terms">
              {source.terms_url ? (
                <a
                  href={source.terms_url}
                  target="_blank"
                  rel="noreferrer"
                  className="inline-flex items-center gap-1 break-all text-primary underline"
                >
                  {source.terms_url} <ExternalLink aria-hidden="true" className="size-3" />
                </a>
              ) : (
                "No terms URL recorded"
              )}
            </MetadataRow>
          </dl>
        </div>
      </section>

      <section className="mt-[40px]">
        <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Known limitations</h2>
        <ul className="m-0 ml-5 list-disc space-y-[10px] font-sans text-[19px] leading-[25px]">
          <li>
            The catalogue describes processed source records, not the complete real-world facility
            universe.
          </li>
          <li>
            Missing fields remain unknown. A missing count is not zero, and registry presence is not
            proof of operation.
          </li>
          <li>
            Source publication dates, reference periods, retrieval times, and processing times are
            preserved separately.
          </li>
          <li>
            This dataset may not be redistributed beyond the recorded publication gate. Check the
            rights status before reusing source values.
          </li>
        </ul>
      </section>

      <section className="mt-[40px] border-t border-[#cecece] pt-[30px]">
        <h2 className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">Use the data</h2>
        <p className="mb-[20px] font-sans text-[19px] leading-[25px]">
          Public API records and bulk exports include only publication-approved facilities.
        </p>
        <div className="flex flex-wrap items-center gap-[15px]">
          <Link href="/api" className={cn(buttonVariants({ variant: "primary" }))}>
            API documentation
          </Link>
          <a
            href={`${apiBaseUrl()}/v1/downloads/facilities.csv`}
            className={cn(buttonVariants({ variant: "outline" }))}
          >
            Facility CSV
          </a>
          <a
            href={`${apiBaseUrl()}/v1/downloads/facilities.parquet`}
            className={cn(buttonVariants({ variant: "outline" }))}
          >
            Facility Parquet
          </a>
          <a
            href={`${apiBaseUrl()}/openapi.json`}
            className="inline-flex items-center gap-1 font-sans text-[19px] leading-[25px]"
          >
            OpenAPI contract <ExternalLink aria-hidden="true" className="size-4" />
          </a>
        </div>
      </section>
    </div>
  );
}
