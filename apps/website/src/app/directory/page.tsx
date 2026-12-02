import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import {
  DirectoryFilterActions,
  DirectoryFilterForm,
  DirectoryFilterSummary,
} from "@/components/directory/directory-filter-form";
import { DirectoryIntro, type DirectoryStats } from "@/components/directory/directory-intro";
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
  getStatistics,
  getTaxonomy,
  listFacilities,
  listGeographies,
  listSources,
  type AdministrativeUnitOut,
  type DatasetOut,
  type StatisticsOut,
} from "@/lib/api";
import { INCLUSION_CLASS_LABELS, titleCase } from "@/lib/format";
import { firstSearchParam } from "@/lib/api/query";
import { categoryLabels, subtypeOptions } from "@/lib/taxonomy";

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

const PRECISIONS = [
  ["", "Any precision"],
  ["source_gps", "Source GPS"],
  ["gps_verified", "GPS verified"],
  ["field_verified", "Field verified"],
  ["map_geocoded", "Map geocoded"],
  ["barangay_centroid", "Barangay centroid"],
  ["unknown", "Unknown"],
];

const INCLUSION_CLASSES: [string, string][] = [
  ["", "Any inclusion class"],
  ...Object.entries(INCLUSION_CLASS_LABELS),
];

const OWNERSHIP_TYPES = [
  ["", "Any ownership type"],
  ["NATIONAL_GOVERNMENT", "National government"],
  ["LOCAL_GOVERNMENT", "Local government"],
  ["GOCC", "Government-owned or controlled corporation"],
  ["PUBLIC_EDUCATIONAL_INSTITUTION", "Public educational institution"],
  ["OTHER_PUBLIC_BODY", "Other public body"],
  ["GOVERNMENT_UNSPECIFIED", "Government, unspecified"],
  ["PRIVATE_CORPORATE", "Private corporate"],
  ["NGO_NON_PROFIT", "NGO or non-profit"],
  ["COOPERATIVE", "Cooperative"],
  ["RELIGIOUS_FAITH_BASED", "Religious or faith-based"],
  ["PRIVATE_UNSPECIFIED", "Private, unspecified"],
  ["UNKNOWN", "Unknown"],
];

const FACILITY_KINDS = [
  ["", "Any facility kind"],
  ["facility", "Facility"],
  ["site", "Site or compound"],
  ["building", "Building"],
  ["facility_unit", "Facility unit or service point"],
  ["infrastructure_asset", "Infrastructure asset"],
  ["project", "Project"],
];

const CATEGORY_LABELS: Record<string, string> = {
  school: "School",
  health_facility: "Health facility",
  library: "Library",
  museum: "Museum",
  government_office: "Government office",
  community_facility: "Community facility",
  emergency_facility: "Emergency facility",
  public_market: "Public market",
  transport_facility: "Transport facility",
  cultural_facility: "Cultural facility",
  public_space: "Public space",
  social_welfare_facility: "Social welfare facility",
  utility_facility: "Utility facility",
  other_qualifying_facility: "Other qualifying facility",
};

// Only the four controls that most often change a search stay in the primary
// row. Everything else lives in the advanced disclosure but is always in the
// DOM, linkable through the URL, and submitted with the same GET form.
const PRIMARY_FILTER_KEYS = ["type", "region_code"];
const ADVANCED_FILTER_KEYS = [
  "subtype",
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

  const filterParams = {
    sort,
    ignore_intent: ignoreIntent,
    type: type || undefined,
    subtype: subtype || undefined,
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
  let statistics: StatisticsOut | null = null;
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
    const [facilityLoad, regionUnits, provinceUnits, sourceRows, taxonomyResult, statsResult] =
      await Promise.all([
        loadFacilities(),
        listGeographies({ level: "region", limit: 500 }).catch(() => []),
        listGeographies({ level: "province", limit: 500 }).catch(() => []),
        listSources().catch(() => []),
        getTaxonomy().catch(() => null),
        getStatistics().catch(() => null),
      ]);
    result = facilityLoad.result;
    cursorNotice = facilityLoad.staleCursor;
    sources = sourceRows;
    taxonomy = taxonomyResult;
    statistics = statsResult;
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

  // The API taxonomy is the source of truth for labels and subtype options.
  // The local map is only a fallback when the taxonomy endpoint is unavailable.
  const categoryTerms = taxonomy?.categories ?? [];
  const categoryLabelMap = categoryLabels(taxonomy);
  const categoryOptions: [string, string][] = categoryTerms.length
    ? categoryTerms.map((term) => [term.code, term.label])
    : Object.entries(CATEGORY_LABELS);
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
    type ? { label: categoryLabelMap[type] ?? CATEGORY_LABELS[type] ?? titleCase(type) } : null,
    subtype
      ? {
          label: `Subtype: ${
            allSubtypes.find((item) => item.code === subtype)?.label ?? titleCase(subtype)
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
    q || cursor || [...PRIMARY_FILTER_KEYS, ...ADVANCED_FILTER_KEYS].some(
      (key) => Boolean(firstSearchParam(raw[key])),
    ),
  );
  const stats: DirectoryStats = {
    published: statistics?.published_facilities ?? result?.total ?? null,
    geocoded: statistics?.with_coordinates ?? null,
    datasets: sources.length > 0 ? sources.length : null,
    agencies: agencies.length > 0 ? agencies.length : null,
    asOf: statistics?.as_of ?? null,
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
        <DirectoryIntro stats={stats} filtered={browsing} />

        <section
          aria-label="Search and filter facilities"
          className="mt-6 border border-[#d1d8e6] bg-[#f4f7fc] p-4 sm:p-5"
        >
          <DirectorySearchBar />
          {/* An empty action keeps the deployed basePath for the no-JS fallback;
              with JS the form submits through the search context instead. */}
          <DirectoryFilterForm className="mt-4">
            {q ? <input type="hidden" name="q" value={q} /> : null}
            {ignoreIntent ? <input type="hidden" name="ignore_intent" value={ignoreIntent} /> : null}

            <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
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
              className="mt-4 border-t border-[#d1d8e6] pt-3"
              open={advancedCount > 0}
            >
              <summary className="flex cursor-pointer items-center gap-2 font-ui text-sm font-bold text-[#0038a8]">
                <DirectoryFilterSummary keys={ADVANCED_FILTER_KEYS} />
              </summary>

              <div className="mt-4 grid gap-4 sm:grid-cols-2 lg:grid-cols-4">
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
                    {OWNERSHIP_TYPES.map(([value, label]) => (
                      <option key={value} value={value}>
                        {label}
                      </option>
                    ))}
                  </Select>
                </div>
                <div>
                  <Label htmlFor="filter-kind">Facility kind</Label>
                  <Select id="filter-kind" name="facility_kind" defaultValue={facilityKind}>
                    {FACILITY_KINDS.map(([value, label]) => (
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
              <p className="mt-4 font-sans text-xs leading-relaxed text-[#5a5a58]">
                Filters apply to published records only. An empty result does not imply that no such
                facility exists; it means no matching source record is published here.
              </p>
            </details>
          </DirectoryFilterForm>
        </section>

        {cursorNotice ? (
          <Alert tone="warning" className="mt-6">
            <AlertTitle>That page link was out of date</AlertTitle>
            <AlertDescription>
              Its cursor did not match the current sort, so the first page is shown instead.
            </AlertDescription>
          </Alert>
        ) : null}

        <DirectoryResults
          activeFilters={activeFilterLabels}
          filterParams={filterParams}
          recentItems={result?.items ?? []}
          filtered={browsing}
        />
      </DirectorySearchProvider>
    </div>
  );
}
