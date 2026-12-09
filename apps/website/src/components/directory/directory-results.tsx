"use client";

import Link from "next/link";

import { EmptyState, Pagination } from "@/components/layout/breadcrumbs";
import {
  DirectorySearchExtras,
  useDirectorySearch,
  type DirectoryFilterParams,
} from "@/components/directory/directory-search";
import { FacilityCard } from "@/components/directory/facility-card";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Skeleton } from "@/components/ui/skeleton";
import type { FacilitySummary } from "@/lib/api";
import {
  formatDate,
  formatNumber,
  formatSourceRef,
  INCLUSION_CLASS_LABELS,
  titleCase,
} from "@/lib/format";
import { queryString } from "@/lib/api/query";
import { cn } from "@/lib/utils";

/** Compact, dataset-portal-style row for the unfiltered landing state. */
function RecentFacilityRow({ facility }: { facility: FacilitySummary }) {
  const place =
    facility.geography.barangay_name ??
    facility.geography.municipality_name ??
    facility.geography.province_name ??
    facility.geography.region_name;
  const agency = facility.source_refs?.[0]?.agency_code;
  const inclusion =
    INCLUSION_CLASS_LABELS[facility.inclusion_class] ?? titleCase(facility.inclusion_class);

  return (
    <article className="border-b border-border py-5">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-start sm:justify-between sm:gap-8">
        <div className="min-w-0">
          <h3 className="font-display text-xl font-bold leading-tight">
            <Link
              href={`/facilities/${facility.slug ?? facility.id}`}
              className="no-underline hover:underline hover:decoration-2 hover:underline-offset-4"
            >
              {facility.display_name}
            </Link>
          </h3>
          {facility.parent ? (
            <p className="mt-1 font-sans text-sm text-muted-foreground">
              Part of{" "}
              <Link
                href={`/facilities/${facility.parent.slug ?? facility.parent.id}`}
                className="font-medium text-primary underline-offset-4 hover:underline"
              >
                {facility.parent.display_name}
              </Link>
            </p>
          ) : null}
          <p className="mt-1 font-sans text-sm leading-relaxed text-muted-foreground">
            {titleCase(facility.facility_type)} · {inclusion}
            {place ? ` · ${place}` : " · Geography not linked"}
            {facility.source_refs?.length ? ` · ${formatSourceRef(facility.source_refs[0])}` : ""}
          </p>
          <p className="mt-1 font-ui text-xs text-muted-foreground">
            {agency ? titleCase(agency) : "Unattributed source"} /{" "}
            {titleCase(facility.facility_type)}
          </p>
        </div>
        <div className="shrink-0 font-ui text-xs text-muted-foreground sm:text-right">
          <p>Updated {formatDate(facility.updated_at)}</p>
          <p className="mt-1">{formatNumber(facility.source_count)} source records</p>
        </div>
      </div>
    </article>
  );
}

export function DirectoryResults({
  filterParams,
  activeFilters,
  recentItems,
  filtered,
}: {
  filterParams: DirectoryFilterParams;
  activeFilters: string[];
  recentItems: FacilitySummary[];
  filtered: boolean;
}) {
  const { query, result, error, isSearching } = useDirectorySearch();
  const browsing = filtered || Boolean(query);
  // A client-side search never re-renders the server component, so filterParams
  // still holds the landing sort ("updated"). Use the live response's sort for
  // links: a relevance cursor must never be paired with sort=updated.
  const currentParams = {
    ...filterParams,
    sort: result?.sort ?? filterParams.sort,
    q: query || undefined,
  };
  const mapParams = {
    ...currentParams,
    // The filterable map presentation is the satellite mode; 3D remains the
    // default when someone opens /map directly.
    view: "satellite",
    // The map only shows records with coordinates, so a "no coordinates"
    // directory result cannot produce a useful mapped subset.
    has_coordinates: filterParams.has_coordinates === "true" ? "true" : undefined,
  };
  const filters = query ? [`Search: ${query}`, ...activeFilters] : activeFilters;
  const highlightTerms = query
    ? query.split(/[^\p{L}\p{N}]+/u).filter((term) => term.length >= 3)
    : [];

  if (!browsing) {
    return (
      <section aria-labelledby="recent-heading" className="mt-6">
        <div className="flex flex-col gap-3 border-b border-foreground pb-4 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <p className="eyebrow text-primary">Latest published records</p>
            <h2 id="recent-heading" className="mt-1 font-display text-3xl font-extrabold tracking-tight">
              Recently updated
            </h2>
            <p className="mt-1 font-sans text-sm text-muted-foreground">
              The newest published records in the canonical registry.
            </p>
          </div>
          <Link href="/data" className="inline-flex items-center gap-1 font-ui text-sm font-bold text-primary no-underline hover:underline">
            Browse all datasets <span aria-hidden="true">→</span>
          </Link>
        </div>
        {error ? (
          <div className="mt-5">
            <Alert tone="danger">
              <AlertTitle>The directory could not be loaded</AlertTitle>
              <AlertDescription>{error}</AlertDescription>
            </Alert>
          </div>
        ) : recentItems.length > 0 ? (
          <div>
            {recentItems.slice(0, 6).map((facility) => (
              <RecentFacilityRow key={facility.id} facility={facility} />
            ))}
            <p className="mt-4 font-sans text-xs text-muted-foreground">
              An empty search result is not evidence that a facility does not exist; it means no
              matching source record is published here.
            </p>
          </div>
        ) : (
          <div className="mt-5">
            <EmptyState title="No published records are available yet">
              Check the dataset catalogue for the latest ingestion state.
            </EmptyState>
          </div>
        )}
      </section>
    );
  }

  const total = result?.total ?? 0;
  const range = isSearching
    ? "Searching facilities…"
    : result && total > 0
      ? `Showing ${formatNumber(1)}${result.items.length > 1 ? `–${formatNumber(result.items.length)}` : ""} of ${formatNumber(total)} facilities`
      : result
        ? "Showing 0 of 0 facilities"
        : "Loading facilities";

  return (
    <>
      {isSearching ? null : <DirectorySearchExtras />}

      <div className="mt-6 border-b border-foreground pb-4">
        <div className="flex flex-col gap-3 sm:flex-row sm:items-end sm:justify-between">
          <div>
            <h2 className="font-display text-2xl font-extrabold tracking-tight">{range}</h2>
            <p className="mt-1 font-sans text-sm text-muted-foreground">
              Search across canonical names, localities, and agency source identifiers. Every
              result is also available as a text profile.
            </p>
          </div>
          {isSearching ? null : (
            <Link
              href={`/map${queryString(mapParams)}`}
              className={cn(buttonVariants({ variant: "outline" }))}
            >
              View on map
            </Link>
          )}
        </div>

        {filters.length > 0 ? (
          <div className="mt-4 flex flex-wrap items-center gap-2" aria-label="Active filters">
            <span className="font-ui text-xs font-bold uppercase tracking-wide text-muted-foreground">
              Active:
            </span>
            {filters.map((label) => (
              <Badge key={label} tone="muted" className="normal-case tracking-normal">
                {label}
              </Badge>
            ))}
          </div>
        ) : null}
      </div>

      <p role="status" aria-live="polite" className="sr-only">
        {isSearching
          ? "Updating directory results."
          : result
            ? `Directory updated: ${formatNumber(result.total)} records.`
            : ""}
      </p>

      <div className="mt-5" aria-busy={isSearching}>
        {isSearching ? (
          <div role="status" aria-label="Loading results" aria-live="polite">
            <p className="font-ui text-sm font-semibold text-primary">Loading facilities…</p>
            <div className="mt-4 space-y-3">
              {[0, 1, 2].map((index) => (
                <Skeleton key={index} className="h-28 w-full" />
              ))}
            </div>
          </div>
        ) : error ? (
          <Alert tone="danger">
            <AlertTitle>The directory could not be loaded</AlertTitle>
            <AlertDescription>
              {error}. Check that the API is running at the configured API base URL, then try
              again.
            </AlertDescription>
          </Alert>
        ) : result && result.items.length > 0 ? (
          <>
            <div className="border-t border-border">
              {result.items.map((facility) => (
                <FacilityCard key={facility.id} facility={facility} highlight={highlightTerms} />
              ))}
            </div>
            <div className="mt-4 flex flex-col gap-2 sm:flex-row sm:items-center sm:justify-between">
              <p className="font-sans text-xs text-muted-foreground">
                Showing {formatNumber(result.items.length)} of {formatNumber(result.total)}
                {result.has_more ? " · more pages available" : " · end of results"}
              </p>
              <Badge tone="muted">{result.limit} per page · cursor pagination</Badge>
            </div>
            <Pagination
              nextCursor={result.next_cursor}
              basePath="/directory"
              params={currentParams}
            />
          </>
        ) : (
          <EmptyState title="No published records match these filters">
            Try a broader search, clear the ownership or precision filter, or{" "}
            <Link href="/directory" className="text-primary underline">
              reset the directory
            </Link>
            . A missing result is not evidence that a facility does not exist.
          </EmptyState>
        )}
      </div>
    </>
  );
}
