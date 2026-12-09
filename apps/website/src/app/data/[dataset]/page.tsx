import type { Metadata } from "next";
import Link from "next/link";
import { notFound } from "next/navigation";
import { ArrowLeft, ExternalLink } from "lucide-react";
import type { ReactNode } from "react";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { DatasetResources, type DatasetResource } from "@/components/data/dataset-resources";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Card } from "@/components/ui/card";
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
    <div className="flex flex-wrap items-baseline gap-x-4 gap-y-1">
      <dt className="w-28 shrink-0 font-ui text-xs font-bold uppercase tracking-wide text-muted-foreground">
        {label}
      </dt>
      <dd className="min-w-0 break-words font-sans text-sm text-foreground">{children}</dd>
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
      <Link
        href="/data"
        className="inline-flex items-center gap-1 font-ui text-sm font-bold text-primary"
      >
        <ArrowLeft aria-hidden="true" className="size-4" /> Back to catalogue
      </Link>

      <Card className="mt-5 p-6 sm:p-8">
        <h1 className="font-display text-3xl font-extrabold leading-tight tracking-tight sm:text-4xl">
          {source.name}
        </h1>
        <p className="mt-4 max-w-4xl font-sans text-base leading-relaxed text-muted-foreground">
          {source.description ?? "No description is recorded for this dataset."}
        </p>

        <dl className="mt-6 space-y-3">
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
            <span className="flex flex-wrap gap-1.5">
              {tags.map((tag) => (
                <span
                  key={tag}
                  className="border border-border bg-secondary px-2 py-1 font-ui text-[11px] font-bold text-foreground"
                >
                  {tag}
                </span>
              ))}
            </span>
          </MetadataRow>
          {source.license_identifier ? (
            <MetadataRow label="License">
              <a
                href={source.terms_url ?? source.source_url ?? "#"}
                target="_blank"
                rel="noreferrer"
                className="inline-flex items-center gap-1 border border-border bg-secondary px-2 py-1 font-ui text-xs font-bold text-primary"
              >
                {source.license_identifier}
                <ExternalLink aria-hidden="true" className="size-3" />
              </a>
            </MetadataRow>
          ) : null}
        </dl>
      </Card>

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

      <Card className="mt-6 p-6 sm:p-8">
        <DatasetResources resources={resources} />
      </Card>

      <section className="mt-10 grid gap-6 lg:grid-cols-2">
        <Card className="p-6">
          <h2 className="font-display text-xl font-extrabold">Rights review</h2>
          <dl className="mt-4 space-y-3">
            <MetadataRow label="Status">{titleCase(source.redistribution_status)}</MetadataRow>
            <MetadataRow label="Gate">
              {titleCase(source.publication_gate_status ?? "unknown")}
            </MetadataRow>
            <MetadataRow label="Personal data">
              {titleCase(source.personal_data_status ?? "unknown")}
            </MetadataRow>
            <MetadataRow label="Basis">
              {source.rights_basis ?? "No documented rights basis"}
            </MetadataRow>
            <MetadataRow label="Attribution">
              {source.attribution_text ?? "Not recorded"}
            </MetadataRow>
          </dl>
        </Card>
        <Card className="p-6">
          <h2 className="font-display text-xl font-extrabold">Provenance</h2>
          <dl className="mt-4 space-y-3">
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
        </Card>
      </section>

      <section className="mt-10">
        <h2 className="font-display text-2xl font-extrabold">Known limitations</h2>
        <ul className="mt-3 list-disc space-y-2 pl-5 font-sans text-sm leading-relaxed text-muted-foreground">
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

      <section className="mt-10 border-t border-border pt-8">
        <h2 className="font-display text-xl font-extrabold">Use the data</h2>
        <p className="mt-2 font-sans text-sm text-muted-foreground">
          Public API records and bulk exports include only publication-approved facilities.
        </p>
        <div className="mt-4 flex flex-wrap gap-3">
          <Link
            href="/api"
            className="inline-flex h-10 items-center border border-primary bg-primary px-4 font-ui text-sm font-bold text-white no-underline"
          >
            API documentation
          </Link>
          <a
            href={`${apiBaseUrl()}/v1/downloads/facilities.csv`}
            className="inline-flex h-10 items-center border border-border bg-white px-4 font-ui text-sm font-bold text-foreground no-underline"
          >
            Facility CSV
          </a>
          <a
            href={`${apiBaseUrl()}/v1/downloads/facilities.parquet`}
            className="inline-flex h-10 items-center border border-border bg-white px-4 font-ui text-sm font-bold text-foreground no-underline"
          >
            Facility Parquet
          </a>
          <a
            href={`${apiBaseUrl()}/openapi.json`}
            className="inline-flex h-10 items-center gap-1 font-ui text-sm font-bold text-primary"
          >
            OpenAPI contract <ExternalLink aria-hidden="true" className="size-3" />
          </a>
        </div>
      </section>
    </div>
  );
}
