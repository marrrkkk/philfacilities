import Link from "next/link";
import { Suspense } from "react";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { DirectoryCoverage } from "@/components/directory/directory-coverage";
import {
  DirectoryFilterActions,
  DirectoryFilterForm,
  DirectoryFilterSummary,
} from "@/components/directory/directory-filter-form";
import { DirectoryIntro } from "@/components/directory/directory-intro";
import {
  DirectoryStatsStripFallback,
  type DirectoryStats,
} from "@/components/directory/directory-stats-strip";
import { FacilityCard } from "@/components/directory/facility-card";
import { FacilityTypeChips } from "@/components/directory/facility-type-chips";
import { NearMeButton } from "@/components/directory/near-me-button";
import { DirectoryResults } from "@/components/directory/directory-results";
import {
  DirectorySearchBar,
  DirectorySearchProvider,
} from "@/components/directory/directory-search";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Input, Label, Select } from "@/components/ui/input";
import {
  ApiError,
  getGeography,
  getTaxonomy,
  listFacilities,
  listNearby,
  listGeographies,
  listSources,
  type AdministrativeUnitOut,
  type DatasetOut,
} from "@/lib/api";
import { INCLUSION_CLASS_LABELS, PRECISION_LABELS, titleCase } from "@/lib/format";
import { firstSearchParam } from "@/lib/api/query";
import {
  buildClearNearHref,
  formatDistanceLabel,
  parseNearParams,
} from "@/lib/near-me";
import {
  categoryLabels,
  FALLBACK_CATEGORY_LABELS,
  FALLBACK_FACILITY_KIND_LABELS,
  FALLBACK_OWNERSHIP_TYPE_LABELS,
  subtypeOptions,
  termOptions,
} from "@/lib/taxonomy";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

const PRECISIONS: [string, string][] = [
  ["", "Any precision"],
  ...Object.entries(PRECISION_LABELS),
];

const INCLUSION_CLASSES: [string, string][] = [
  ["", "Any inclusion class"],
  ...Object.entries(INCLUSION_CLASS_LABELS),
];

// Only the four controls that most often change a search stay in the primary
// row. Everything else lives in the advanced disclosure but is always in the
// DOM, linkable through the URL, and submitted with the same GET form.
const PRIMARY_FILTER_KEYS = ["type", "region_code"];
const ADVANCED_FILTER_KEYS = [
  "subtype",
  "capability",
  "inclusion_class",
  "ownership",
  "ownership_type",
  "facility_kind",
  "source",
  "province_code",
  "municipality_code",
  "barangay_code",
  "has_coordinates",
  "location_precision",
  "reference_period_start",
  "reference_period_end",
  "updated_since",
];

export default async function DirectoryPage({ searchParams }: { searchParams: SearchParams }) {
  const raw = await searchParams;
  const q = firstSearchParam(raw.q).trim();
  const type = firstSearchParam(raw.type);
  const subtype = firstSearchParam(raw.subtype);
  const capability = firstSearchParam(raw.capability);
  const inclusion = firstSearchParam(raw.inclusion_class);
  const ownership = firstSearchParam(raw.ownership);
  const ownershipType = firstSearchParam(raw.ownership_type);
  const facilityKind = firstSearchParam(raw.facility_kind);
  const region = firstSearchParam(raw.region_code);
  const province = firstSearchParam(raw.province_code);
  const municipality = firstSearchParam(raw.municipality_code);
  const barangay = firstSearchParam(raw.barangay_code);
  const source = firstSearchParam(raw.source);
  const hasCoordinates = firstSearchParam(raw.has_coordinates);
  const precision = firstSearchParam(raw.location_precision);
  const referencePeriodStart = firstSearchParam(raw.reference_period_start);
  const referencePeriodEnd = firstSearchParam(raw.reference_period_end);
  const updatedSince = firstSearchParam(raw.updated_since);
  const cursor = firstSearchParam(raw.cursor) || undefined;
  const sort = firstSearchParam(raw.sort) || (q ? "relevance" : "updated");
  const ignoreIntent = firstSearchParam(raw.ignore_intent) || undefined;
  const currentParams = new URLSearchParams(
    Object.entries(raw).flatMap(([key, value]) => {
      const first = firstSearchParam(value);
      return first ? [[key, first]] : [];
    }),
  );
  const near = parseNearParams(currentParams);
  const nearRequested = currentParams.get("near") === "1";

  const filterParams = {
    sort,
    ignore_intent: ignoreIntent,
    type: type || undefined,
    subtype: subtype || undefined,
    capability: capability || undefined,
    inclusion_class: inclusion || undefined,
    ownership: ownership || undefined,
    ownership_type: ownershipType || undefined,
    facility_kind: facilityKind || undefined,
    region_code: region || undefined,
    province_code: province || undefined,
    municipality_code: municipality || undefined,
    barangay_code: barangay || undefined,
    source: source || undefined,
    has_coordinates: hasCoordinates || undefined,
    location_precision: precision || undefined,
    reference_period_start: referencePeriodStart || undefined,
    reference_period_end: referencePeriodEnd || undefined,
    updated_since: updatedSince || undefined,
  };

  const query = {
    ...filterParams,
    q: q || undefined,
    cursor,
    limit: 20,
  };

  let result = null;
  let units: AdministrativeUnitOut[] = [];
  let sources: DatasetOut[] = [];
  let taxonomy: Awaited<ReturnType<typeof getTaxonomy>> | null = null;
  let error: string | null = null;
  let cursorNotice = false;

  // Old or hand-edited URLs can pair a relevance cursor with the default sort.
  // Fall back to the first page instead of showing a broken directory.
  const loadFacilities = async () => {
    try {
      return { result: await listFacilities(query), staleCursor: false };
    } catch (caught) {
      if (cursor && caught instanceof ApiError && caught.code === "invalid_cursor") {
        return {
          result: await listFacilities({ ...query, cursor: undefined }),
          staleCursor: true,
        };
      }
      throw caught;
    }
  };

  try {
    const [facilityLoad, regionUnits, provinceUnits, sourceRows, taxonomyResult] =
      await Promise.all([
        loadFacilities(),
        listGeographies({ level: "region", limit: 500 }).catch(() => []),
        listGeographies({ level: "province", limit: 500 }).catch(() => []),
        listSources().catch(() => []),
        getTaxonomy().catch(() => null),
      ]);
    result = facilityLoad.result;
    cursorNotice = facilityLoad.staleCursor;
    sources = sourceRows;
    taxonomy = taxonomyResult;
    const provinceOptions = provinceUnits.filter(
      (item) => !region || item.parent_psgc_code === region,
    );
    let municipalityUnits: AdministrativeUnitOut[] = [];
    if (province) {
      municipalityUnits = await listGeographies({
        level: "municipality",
        parent: province,
        limit: 500,
      }).catch(() => []);
    } else if (region) {
      // Most regions nest municipalities under provinces, but NCR has cities
      // directly under the region. Fetch both scopes so either structure works.
      const [directMunicipalities, perProvince] = await Promise.all([
        listGeographies({
          level: "municipality",
          parent: region,
          limit: 500,
        }).catch(() => []),
        Promise.all(
          provinceOptions.map((item) =>
            listGeographies({
              level: "municipality",
              parent: item.psgc_code,
              limit: 500,
            }).catch(() => []),
          ),
        ),
      ]);
      municipalityUnits = [...directMunicipalities, ...perProvince.flat()];
    }
    let barangayUnits: AdministrativeUnitOut[] = [];
    if (municipality) {
      barangayUnits = await listGeographies({
        level: "barangay",
        parent: municipality,
        limit: 500,
      }).catch(() => []);
    }
    // Only fetch a selected unit directly when it is not already in the
    // parent-scoped option lists (for example a bookmarked municipality URL).
    const knownCodes = new Set(
      [...regionUnits, ...provinceUnits, ...municipalityUnits, ...barangayUnits].map(
        (item) => item.psgc_code,
      ),
    );
    const missingCodes = [municipality, barangay].filter(
      (code): code is string => Boolean(code) && !knownCodes.has(code),
    );
    const selectedUnits = (
      await Promise.all(
        missingCodes.map((code) => getGeography(code).catch(() => null)),
      )
    ).filter((item): item is AdministrativeUnitOut => item !== null);
    units = [
      ...regionUnits,
      ...provinceUnits,
      ...municipalityUnits,
      ...barangayUnits,
      ...selectedUnits,
    ];
  } catch (caught) {
    error = caught instanceof Error ? caught.message : "The directory could not be loaded.";
  }

  const agencies = [...new Map(sources.map((item) => [item.agency_code, item.agency])).entries()];

  const unitName = (code: string) =>
    units.find((item) => item.psgc_code === code)?.name ?? code;
  const regions = units.filter((item) => item.geographic_level === "region");
  const provinces = units.filter((item) => item.geographic_level === "province");
  const provinceOptions = provinces.filter(
    (item) => !region || item.parent_psgc_code === region,
  );
  const municipalityOptions = units.filter((item) => item.geographic_level === "municipality");
  const barangayOptions = units.filter((item) => item.geographic_level === "barangay");

  // The API taxonomy is the source of truth for labels and select options.
  // The local maps in lib/taxonomy.ts are only used when it is unavailable.
  const categoryTerms = taxonomy?.categories ?? [];
  const categoryLabelMap = categoryLabels(taxonomy);
  const categoryOptions: [string, string][] = categoryTerms.length
    ? categoryTerms.map((term) => [term.code, term.label])
    : Object.entries(FALLBACK_CATEGORY_LABELS);
  const ownershipTypeOptions = termOptions(
    taxonomy?.ownership_types,
    "Any ownership type",
    FALLBACK_OWNERSHIP_TYPE_LABELS,
  );
  const facilityKindOptions = termOptions(
    taxonomy?.facility_kinds,
    "Any facility kind",
    FALLBACK_FACILITY_KIND_LABELS,
  );
  const allSubtypes = subtypeOptions(taxonomy);
  // A subtype code can belong to more than one category (for example FISH_PORT).
  // The select posts a single subtype code, so show each code once; keep the
  // category-aware `allSubtypes` list for filtering and labels.
  const subtypeChoices: [string, string][] = Array.from(
    new Map(
      (type ? allSubtypes.filter((item) => item.categoryCode === type) : allSubtypes).map(
        (item) => [item.code, item.label] as [string, string],
      ),
    ).entries(),
  );

  const activeFilters = [
    type ? { label: categoryLabelMap[type] ?? FALLBACK_CATEGORY_LABELS[type] ?? titleCase(type) } : null,
    subtype
      ? {
          label: `Subtype: ${
            allSubtypes.find((item) => item.code === subtype)?.label ?? titleCase(subtype)
          }`,
        }
      : null,
    capability
      ? {
          label: `Capability: ${
            taxonomy?.health_capabilities?.find((item) => item.code === capability)?.label ??
            titleCase(capability)
          }`,
        }
      : null,
    inclusion
      ? {
          label: `Inclusion: ${INCLUSION_CLASS_LABELS[inclusion] ?? titleCase(inclusion)}`,
        }
      : null,
    ownership ? { label: `Ownership: ${titleCase(ownership)}` } : null,
    ownershipType ? { label: `Ownership type: ${titleCase(ownershipType)}` } : null,
    facilityKind ? { label: `Facility kind: ${titleCase(facilityKind)}` } : null,
    region ? { label: `Region: ${unitName(region)}` } : null,
    province ? { label: `Province: ${unitName(province)}` } : null,
    municipality ? { label: `City / municipality: ${unitName(municipality)}` } : null,
    barangay ? { label: `Barangay: ${unitName(barangay)}` } : null,
    source
      ? {
          label: `Agency: ${agencies.find(([code]) => code === source)?.[1] ?? source}`,
        }
      : null,
    hasCoordinates ? { label: hasCoordinates === "true" ? "Has coordinates" : "No coordinates" } : null,
    precision ? { label: `Precision: ${titleCase(precision)}` } : null,
    referencePeriodStart || referencePeriodEnd
      ? {
          label: `Reference period: ${referencePeriodStart || "any"} to ${
            referencePeriodEnd || "any"
          }`,
        }
      : null,
    updatedSince ? { label: `Updated since: ${updatedSince}` } : null,
  ].filter(Boolean) as { label: string }[];

  const activeFilterLabels = activeFilters.map((filter) => filter.label);
  const advancedCount = ADVANCED_FILTER_KEYS.filter((key) => Boolean(firstSearchParam(raw[key]))).length;
  const browsing = Boolean(
    q || cursor || near || [...PRIMARY_FILTER_KEYS, ...ADVANCED_FILTER_KEYS].some(
      (key) => Boolean(firstSearchParam(raw[key])),
    ),
  );
  // Fast figures come from requests the page already needs. The aggregate
  // geocoded count and as-of date stream in through DirectoryCoverage.
  let nearby: Awaited<ReturnType<typeof listNearby>> | null = null;
  let nearbyError: string | null = null;
  if (near) {
    try {
      nearby = await listNearby({
        lat: near.lat,
        lon: near.lon,
        radius_m: near.radiusM,
        type: type || undefined,
        subtype: subtype || undefined,
        capability: capability || undefined,
        inclusion_class: inclusion || undefined,
        ownership: ownership || undefined,
        ownership_type: ownershipType || undefined,
        facility_kind: facilityKind || undefined,
        q: q || undefined,
        region_code: region || undefined,
        province_code: province || undefined,
        municipality_code: municipality || undefined,
        barangay_code: barangay || undefined,
        source: source || undefined,
        location_precision: precision || undefined,
        reference_period_start: referencePeriodStart || undefined,
        reference_period_end: referencePeriodEnd || undefined,
        updated_since: updatedSince || undefined,
        limit: 50,
      });
    } catch (caught) {
      nearbyError =
        caught instanceof ApiError
          ? caught.message
          : "The nearby search could not be completed.";
    }
  }

  const stats: DirectoryStats = {
    published: result?.total ?? null,
    geocoded: null,
    datasets: sources.length > 0 ? sources.length : null,
    agencies: agencies.length > 0 ? agencies.length : null,
    asOf: null,
  };

  return (
    <div className="container-page py-10">
      <Breadcrumbs items={[{ label: "Directory" }]} />
      <DirectorySearchProvider
        key={JSON.stringify({ filterParams, q, cursor })}
        initialQuery={q}
        initialResult={result}
        initialError={error}
        filterParams={filterParams}
      >
        <DirectoryIntro
          filtered={browsing}
          coverage={
            browsing ? undefined : (
              <Suspense fallback={<DirectoryStatsStripFallback />}>
                <DirectoryCoverage
                  publishedFallback={stats.published}
                  datasets={stats.datasets}
                  agencies={stats.agencies}
                />
              </Suspense>
            )
          }
        />

        <div className="mt-[20px] flex flex-wrap items-center gap-x-[20px] gap-y-[10px]">
          <NearMeButton />
          {near ? (
            <Link
              href={buildClearNearHref("/directory", currentParams)}
              className="font-sans text-[19px] leading-[25px]"
            >
              Show all facilities instead
            </Link>
          ) : null}
        </div>

        <section aria-label="Search and filter facilities" className="mt-[30px] scroll-mt-[110px]">
          <DirectorySearchBar />
          {/* An empty action keeps the deployed basePath for the no-JS fallback;
              with JS the form submits through the search context instead. */}
          <DirectoryFilterForm className="mt-[20px]">
            {q ? <input type="hidden" name="q" value={q} /> : null}
            {ignoreIntent ? <input type="hidden" name="ignore_intent" value={ignoreIntent} /> : null}

            <div className="grid gap-x-[30px] gap-y-[15px] sm:grid-cols-2 lg:grid-cols-4">
              <div>
                <Label htmlFor="filter-type">Category</Label>
                <Select id="filter-type" name="type" defaultValue={type}>
                  <option value="">All categories</option>
                  {categoryOptions.map(([value, label]) => (
                    <option key={value} value={value}>
                      {label}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label htmlFor="filter-region">Location</Label>
                <Select id="filter-region" name="region_code" defaultValue={region}>
                  <option value="">All regions</option>
                  {regions.map((item) => (
                    <option key={item.psgc_code} value={item.psgc_code}>
                      {item.name}
                    </option>
                  ))}
                </Select>
              </div>
              <div>
                <Label htmlFor="directory-sort">Sort by</Label>
                <Select id="directory-sort" name="sort" defaultValue={sort}>
                  <option value="updated">Recently updated</option>
                  <option value="relevance">Best match</option>
                </Select>
              </div>
              <DirectoryFilterActions />
            </div>

            <details
              className="mt-[20px] border-t border-[#cecece] pt-[15px]"
              open={advancedCount > 0}
            >
              <summary className="cursor-pointer font-sans text-[19px] leading-[25px] text-[#1a65a6] underline">
                <DirectoryFilterSummary keys={ADVANCED_FILTER_KEYS} />
              </summary>

              <div className="mt-[15px] grid gap-x-[30px] gap-y-[15px] sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <Label htmlFor="filter-subtype">Subtype</Label>
                  <Select id="filter-subtype" name="subtype" defaultValue={subtype}>
                    <option value="">All subtypes</option>
                    {subtypeChoices.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <Label htmlFor="filter-capability">Health capability</Label>
                  <Select id="filter-capability" name="capability" defaultValue={capability}>
                    <option value="">Any recorded capability</option>
                    {(taxonomy?.health_capabilities ?? []).map((term) => (
                      <option key={term.code} value={term.code}>
                        {term.label}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <Label htmlFor="filter-inclusion">Inclusion class</Label>
                  <Select id="filter-inclusion" name="inclusion_class" defaultValue={inclusion}>
                    {INCLUSION_CLASSES.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <Label htmlFor="filter-ownership">Ownership</Label>
                  <Select id="filter-ownership" name="ownership" defaultValue={ownership}>
                    <option value="">Any ownership</option>
                    <option value="government">Government</option>
                    <option value="private">Private</option>
                    <option value="unknown">Unknown</option>
                  </Select>
                </div>
                <div>
                  <Label htmlFor="filter-ownership-type">Ownership type</Label>
                  <Select id="filter-ownership-type" name="ownership_type" defaultValue={ownershipType}>
                    {ownershipTypeOptions.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <Label htmlFor="filter-kind">Facility kind</Label>
                  <Select id="filter-kind" name="facility_kind" defaultValue={facilityKind}>
                    {facilityKindOptions.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <Label htmlFor="filter-source">Source agency</Label>
                  <Select id="filter-source" name="source" defaultValue={source}>
                    <option value="">Any agency</option>
                    {agencies.map(([code, name]) => (
                      <option key={code} value={code}>
                        {name}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <Label htmlFor="filter-coordinates">Coordinates</Label>
                  <Select id="filter-coordinates" name="has_coordinates" defaultValue={hasCoordinates}>
                    <option value="">Any location state</option>
                    <option value="true">Has coordinates</option>
                    <option value="false">No coordinates</option>
                  </Select>
                </div>
                <div>
                  <Label htmlFor="filter-precision">Location precision</Label>
                  <Select id="filter-precision" name="location_precision" defaultValue={precision}>
                    {PRECISIONS.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <Label htmlFor="filter-province">Province</Label>
                  <Select id="filter-province" name="province_code" defaultValue={province}>
                    <option value="">All provinces</option>
                    {provinceOptions.map((item) => (
                      <option key={item.psgc_code} value={item.psgc_code}>
                        {item.name}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <Label htmlFor="filter-municipality">City / municipality</Label>
                  <Select
                    id="filter-municipality"
                    name="municipality_code"
                    defaultValue={municipality}
                  >
                    <option value="">All cities and municipalities</option>
                    {municipalityOptions.map((item) => (
                      <option key={item.psgc_code} value={item.psgc_code}>
                        {item.name}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <Label htmlFor="filter-barangay">Barangay</Label>
                  <Select id="filter-barangay" name="barangay_code" defaultValue={barangay}>
                    <option value="">All barangays</option>
                    {barangayOptions.map((item) => (
                      <option key={item.psgc_code} value={item.psgc_code}>
                        {item.name}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <Label htmlFor="filter-reference-start">Reference period start</Label>
                  <Input
                    id="filter-reference-start"
                    name="reference_period_start"
                    type="date"
                    defaultValue={referencePeriodStart.slice(0, 10)}
                  />
                </div>
                <div>
                  <Label htmlFor="filter-reference-end">Reference period end</Label>
                  <Input
                    id="filter-reference-end"
                    name="reference_period_end"
                    type="date"
                    defaultValue={referencePeriodEnd.slice(0, 10)}
                  />
                </div>
                <div>
                  <Label htmlFor="filter-updated">Updated since</Label>
                  <Input
                    id="filter-updated"
                    name="updated_since"
                    type="date"
                    defaultValue={updatedSince.slice(0, 10)}
                  />
                </div>
              </div>
              <p className="mt-4 font-sans text-xs leading-relaxed text-muted-foreground">
                Filters apply to published records only. An empty result does not imply that no such
                facility exists; it means no matching source record is published here.
              </p>
            </details>
          </DirectoryFilterForm>
        </section>

        {/* Facility-type shortcuts sit below the search/filter controls so the
            search submit stays in its established position on mobile;
            an open suggestion listbox must never be able to push the
            primary search action out of reach (see E2E click failures). */}
        {!browsing ? (
          <div className="mt-[30px]">
            <FacilityTypeChips categories={taxonomy?.categories} regionCode={region || undefined} />
          </div>
        ) : null}

        {cursorNotice ? (
          <Alert tone="warning" className="mt-6">
            <AlertTitle>That page link was out of date</AlertTitle>
            <AlertDescription>
              Its cursor did not match the current sort, so the first page is shown instead.
            </AlertDescription>
          </Alert>
        ) : null}

        {near ? (
          nearbyError ? (
            <Alert tone="warning" className="mt-6">
              <AlertTitle>Nearby search unavailable</AlertTitle>
              <AlertDescription>{nearbyError}</AlertDescription>
            </Alert>
          ) : nearby ? (
            <section aria-label="Nearest facilities" className="mt-[30px]">
              <h2 className="font-sans text-[24px] font-bold leading-[30px]">
                Showing {nearby.items.length} nearest facilities
              </h2>
              <p className="mb-0 mt-[10px] max-w-3xl font-sans text-[19px] leading-[25px] text-[#484949]">
                Within {Math.round(near.radiusM / 1000)} km of your location, from published
                records only. Distances are straight-line from each facility&apos;s recorded
                point — not routes or travel times.
              </p>
              <div>
                {nearby.items.map((item) => (
                  <FacilityCard
                    key={item.id}
                    facility={item}
                    distanceLabel={formatDistanceLabel(
                      item.distance_m,
                      PRECISION_LABELS[item.location.precision] ?? item.location.precision,
                    )}
                  />
                ))}
              </div>
            </section>
          ) : null
        ) : nearRequested ? (
          <Alert tone="warning" className="mt-6">
            <AlertTitle>Location link is not usable</AlertTitle>
            <AlertDescription>
              The near-me parameters in this link are missing or out of range, so the normal
              directory results are shown instead.
            </AlertDescription>
          </Alert>
        ) : (
          <DirectoryResults
            activeFilters={activeFilterLabels}
            filterParams={filterParams}
            recentItems={result?.items ?? []}
            filtered={browsing}
          />
        )}
      </DirectorySearchProvider>
    </div>
  );
}
