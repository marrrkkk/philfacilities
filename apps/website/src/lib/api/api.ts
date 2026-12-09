import type { components } from "@philfacilities/api-client/schema";

import { env } from "@/lib/env";
import { queryString, type QueryValue } from "@/lib/api/query";

export type FacilitySummary = components["schemas"]["FacilitySummary"];
export type FacilityDetail = components["schemas"]["FacilityDetail"];
export type FacilityListResponse = components["schemas"]["FacilityListResponse"];
export type SearchIntentOut = components["schemas"]["SearchIntentOut"];
export type SearchSuggestResponse = components["schemas"]["SearchSuggestResponse"];
export type SearchSuggestion = components["schemas"]["SearchSuggestion"];
export type FacilityMapPoint = components["schemas"]["FacilityMapPoint"];
export type FacilityMapCluster = components["schemas"]["FacilityMapCluster"];
export type FacilityMapPointsResponse = components["schemas"]["FacilityMapPointsResponse"];
export type DatasetOut = components["schemas"]["DatasetOut"];
export type QualitySummary = components["schemas"]["QualitySummary"];
export type StatisticsOut = components["schemas"]["StatisticsOut"];
export type AdministrativeUnitOut = components["schemas"]["AdministrativeUnitOut"];
export type ChangeListResponse = components["schemas"]["ChangeListResponse"];
export type FacilityQuality = components["schemas"]["FacilityQuality"];
export type SourceEvidence = components["schemas"]["SourceEvidence"];
export type AttributeAssertionOut = components["schemas"]["AttributeAssertionOut"];
export type SchoolProfileOut = components["schemas"]["SchoolProfileOut"];
export type HealthProfileOut = components["schemas"]["HealthProfileOut"];
export type AccreditationOut = components["schemas"]["AccreditationOut"];
export type LicenseOut = components["schemas"]["LicenseOut"];
export type SchoolDetailResponse = components["schemas"]["SchoolDetailResponse"];
export type HealthDetailResponse = components["schemas"]["HealthDetailResponse"];
export type ReleaseOut = components["schemas"]["ReleaseOut"];
export type QualityIssueOut = components["schemas"]["QualityIssueOut"];
export type SourceCheckOut = components["schemas"]["SourceCheckOut"];
export type SourceMonitoringOut = components["schemas"]["SourceMonitoringOut"];
export type TaxonomyResponse = components["schemas"]["TaxonomyResponse"];
export type TaxonomyTermOut = components["schemas"]["TaxonomyTermOut"];

const SERVER_API_BASE = env.apiBaseUrl ?? env.publicApiUrl ?? "http://127.0.0.1:8010";
const BASE_PATH = env.basePath;
const BROWSER_API_BASE = env.browserApiBase || `${BASE_PATH}/api`;

// Server components reach the API directly. Browser components use the
// same-origin proxy from next.config.ts unless a deployment sets a direct
// public API origin, so a LAN client never calls its own loopback address.
const API_BASE = typeof window === "undefined" ? SERVER_API_BASE : BROWSER_API_BASE;

export class ApiError extends Error {
  constructor(
    readonly status: number,
    readonly code: string,
    message: string,
  ) {
    super(message);
    this.name = "ApiError";
  }
}

type Query = Record<string, QueryValue>;

type BrowserCacheEntry = { expires: number; value: Promise<unknown> };
const browserCache = new Map<string, BrowserCacheEntry>();

/**
 * Keep reference data (taxonomy, statistics) warm across client-side
 * navigations. Facility data never goes through this helper: only endpoints
 * that already publish a server-side revalidation window use it.
 */
function cachedInBrowser<T>(
  key: string,
  ttlMs: number,
  load: () => Promise<T>,
): Promise<T> {
  if (typeof window === "undefined") return load();
  const now = Date.now();
  const entry = browserCache.get(key);
  if (entry && entry.expires > now) return entry.value as Promise<T>;
  const value = load().catch((error: unknown) => {
    browserCache.delete(key);
    throw error;
  });
  browserCache.set(key, { expires: now + ttlMs, value });
  return value;
}

export async function apiGet<T>(
  path: string,
  query?: Query,
  init?: { revalidate?: number; signal?: AbortSignal },
): Promise<T> {
  const response = await fetch(`${API_BASE}${path}${queryString(query ?? {})}`, {
    headers: { Accept: "application/json" },
    next: init?.revalidate === undefined ? undefined : { revalidate: init.revalidate },
    cache: init?.revalidate === undefined ? "no-store" : undefined,
    signal: init?.signal,
  });
  if (!response.ok) {
    let code = "request_failed";
    let message = `The API returned ${response.status}.`;
    try {
      const body = (await response.json()) as { code?: string; message?: string };
      code = body.code ?? code;
      message = body.message ?? message;
    } catch {
      // Keep the generic message when the body is not JSON.
    }
    throw new ApiError(response.status, code, message);
  }
  return (await response.json()) as T;
}

export function listFacilities(
  query: Query,
  init?: { revalidate?: number; signal?: AbortSignal },
) {
  return apiGet<FacilityListResponse>("/v1/facilities", query, init);
}

export function suggestSearch(
  q: string,
  limit = 6,
  init?: { signal?: AbortSignal },
) {
  return apiGet<SearchSuggestResponse>("/v1/search/suggest", { q, limit }, init);
}

export function getFacility(idOrSlug: string, init?: { revalidate?: number }) {
  return apiGet<FacilityDetail>(`/v1/facilities/${encodeURIComponent(idOrSlug)}`, undefined, init);
}

export function getFacilityChanges(idOrSlug: string, limit = 20) {
  return apiGet<ChangeListResponse>(
    `/v1/facilities/${encodeURIComponent(idOrSlug)}/history`,
    { limit },
  );
}

export function getFacilityAssertions(idOrSlug: string, limit = 100) {
  return apiGet<AttributeAssertionOut[]>(
    `/v1/facilities/${encodeURIComponent(idOrSlug)}/assertions`,
    { limit },
  );
}

export function getSchoolDetail(idOrSlug: string) {
  return apiGet<SchoolDetailResponse>(
    `/v1/schools/${encodeURIComponent(idOrSlug)}`,
    undefined,
    { revalidate: 30 },
  );
}

export function getHealthDetail(idOrSlug: string) {
  return apiGet<HealthDetailResponse>(
    `/v1/health-facilities/${encodeURIComponent(idOrSlug)}`,
    undefined,
    { revalidate: 30 },
  );
}

export function listSources() {
  return apiGet<DatasetOut[]>("/v1/sources", undefined, { revalidate: 60 });
}

export function getSource(slug: string) {
  return apiGet<DatasetOut>(`/v1/sources/${encodeURIComponent(slug)}`, undefined, {
    revalidate: 60,
  });
}

export function listSourceReleases(dataset: string, limit = 50) {
  return apiGet<ReleaseOut[]>(
    "/v1/source-releases",
    { dataset, limit },
    { revalidate: 60 },
  );
}

export function listMonitoring() {
  // Monitoring is append-only operational evidence; stale cached rows would
  // misreport the latest run on the status and source-register pages.
  return apiGet<SourceMonitoringOut[]>("/v1/monitoring");
}

export function getHealth() {
  return apiGet<{
    status: string;
    service: string;
    version: string;
    database: string;
    environment: string;
  }>("/healthz");
}

export function getQualitySummary() {
  return apiGet<QualitySummary>("/v1/quality/summary", undefined, { revalidate: 60 });
}

export function getStatistics() {
  return cachedInBrowser("statistics", 60_000, () =>
    apiGet<StatisticsOut>("/v1/statistics", undefined, { revalidate: 60 }),
  );
}

export function listGeographies(query: Query) {
  return apiGet<AdministrativeUnitOut[]>("/v1/geographies", query, { revalidate: 300 });
}

export function getGeography(psgcCode: string) {
  return apiGet<AdministrativeUnitOut>(
    `/v1/geographies/${encodeURIComponent(psgcCode)}`,
    undefined,
    { revalidate: 300 },
  );
}

export function getFacilityMap(
  query: Query,
  init?: { signal?: AbortSignal },
) {
  return apiGet<FacilityMapPointsResponse>("/v1/facilities/map", query, {
    signal: init?.signal,
  });
}

export function getTaxonomy() {
  return cachedInBrowser("taxonomy", 86_400_000, () =>
    apiGet<TaxonomyResponse>("/v1/taxonomy", undefined, { revalidate: 86400 }),
  );
}

export function apiBaseUrl() {
  return API_BASE;
}
