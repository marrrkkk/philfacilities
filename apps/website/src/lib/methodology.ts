// Copy for /methodology. The rules live in docs/; when they change, these words
// need to change with them.

export type MethodologySection = {
  id: string;
  label: string;
  short: string;
};

export const methodologySections: MethodologySection[] = [
  { id: "pipeline", label: "The steps", short: "Nine stages" },
  { id: "discovery", label: "Finding sources", short: "What counts as evidence" },
  { id: "acquisition", label: "Getting the file", short: "Downloads and blocks" },
  { id: "preservation", label: "Keeping the file", short: "Bytes and checksums" },
  { id: "parsing", label: "Reading and checking", short: "Stop before writing" },
  { id: "identity", label: "Matching records", short: "One facility, many sources" },
  { id: "rights", label: "Rights and privacy", short: "Deciding what to publish" },
  { id: "geography", label: "Location", short: "Places and precision" },
  { id: "delivery", label: "Delivery", short: "API, web, exports, MCP" },
  { id: "reliability", label: "Reruns and failures", short: "Safe to repeat" },
  { id: "techniques", label: "Code map", short: "Where to look" },
  { id: "limits", label: "Limits", short: "What we don't claim" },
  { id: "audit", label: "Check a record", short: "Follow one back" },
];

export type PipelineStage = {
  number: string;
  title: string;
  summary: string;
  detail: string;
  guardrail: string;
};

export const pipelineStages: PipelineStage[] = [
  {
    number: "01",
    title: "Discover",
    summary: "Work out who holds the data and which file to use.",
    detail:
      "We index a possible source with its custodian, links, evidence grade, access reality and coverage. Then we test it a step at a time: endpoint tested, records seen, file acquired, schema checked, quality checked, rights checked. Blockers get their own label. A login wall, an FOI request, an agreement and a 403 are different problems, and we keep them apart.",
    guardrail: "A link to a source is not proof that we have seen its data.",
  },
  {
    number: "02",
    title: "Acquire",
    summary: "Fetch the exact file the source published.",
    detail:
      "Connectors handle the shape of the download: a single file, a PDF index, results page by page, OSM extracts, or a geography and population feed. Requests are bounded, use conditional headers and back off when they fail. Each attempt adds a row to the source-check ledger with the final URL, HTTP status, checksum and the next check date.",
    guardrail: "When access needs a login or a person at a keyboard, record that instead of working around it.",
  },
  {
    number: "03",
    title: "Preserve",
    summary: "Keep the original bytes before reading them.",
    detail:
      "The file lands at var/raw/<agency>/<dataset>/<release>/<sha256-prefix>-<filename> with a SHA-256 and a manifest. Writes go to a temporary file, are synced, then renamed. Reads check the manifest. The same interface works with S3-compatible storage. Original column names and values stay on the source record.",
    guardrail: "A stored file never changes. A failed checksum is an error, not something to repair quietly.",
  },
  {
    number: "04",
    title: "Parse",
    summary: "Read that stored file with a source adapter.",
    detail:
      "An adapter does parse, validate, normalize. It checks the headings during parse and stops if a column is missing or renamed. Each row keeps a stable key and a row or page number, so a published value points back to a line in the original file.",
    guardrail: "Adapters do not download files or fill in blank fields.",
  },
  {
    number: "05",
    title: "Validate",
    summary: "Stop bad releases before they reach the registry.",
    detail:
      "Shared helpers check the Philippine coordinate box, PSGC shape and leading zeros, required fields and duplicate keys. Adapters add their own checks. A release needs 90% of its rows accepted and at least 20 rows; an empty file fails outright. A coordinate outside the expected box stays in the record with a quality warning.",
    guardrail: "A failed release is set aside. The last good public release keeps serving.",
  },
  {
    number: "06",
    title: "Normalize",
    summary: "Turn rows into typed facility candidates.",
    detail:
      "This is where a source field becomes a service, an owner or a point with a stated precision. Blank fields stay blank. Some releases only add evidence to a facility we already have. Link-only snapshots never create new records.",
    guardrail: "A blank stays blank. An address on its own does not become a map point.",
  },
  {
    number: "07",
    title: "Resolve",
    summary: "Decide which rows describe the same facility.",
    detail:
      "A stable ID from the agency wins. So does an official crosswalk. After that we compare normalized names with the PSGC unit and facility type, and treat name plus place plus coordinates as a suggestion only. A merge needs a strong link: a shared ID, barangay, address token, or points within 250 m.",
    guardrail: "A similar name is a hint, not a merge. Merges can be undone.",
  },
  {
    number: "08",
    title: "Gate",
    summary: "Apply rights and privacy before anything goes public.",
    detail:
      "Fusion picks a derived value from the latest cleared releases. It ranks an authority over a crowd and independent agreement over repetition, and keeps competing claims on file. Publication then needs two things: a public rights state and an approved gate. Personal contacts, staff names, beneficiary data and security details are left out.",
    guardrail: "A public URL is not permission, and the Apache licence on our code says nothing about the data.",
  },
  {
    number: "09",
    title: "Report",
    summary: "Leave enough behind to explain the run later.",
    detail:
      "Each run records the URL, retrieval time, checksum, source and reference dates, parser version, row counts, null rates, PSGC match rate, precision mix, issues and the publication result. Reports go to var/reports/. Replay uses the stored file and the current parser.",
    guardrail: "If you cannot explain a run afterwards, the run is not finished.",
  },
];

export type CardCopy = { title: string; body: string };

export const layerFlow = [
  "Official release",
  "Raw store",
  "Staging",
  "Canonical",
  "Publication gate",
  "Read API",
  "Web & MCP",
];

export const connectorCards: CardCopy[] = [
  { title: "Single file connector", body: "A bounded public download with conditional headers, retries and a size ceiling. Most agency files, PDFs and CSVs use this shape." },
  { title: "PDF index connector", body: "A provider-category index, such as PhilHealth accreditation files, where each category is its own release and parser." },
  { title: "Paging connector", body: "Server-rendered result sets, such as EBEIS region groups, where every region is a separate release with its own row count." },
  { title: "Spatial and bulk connector", body: "OSM Parquet/PBF layers and Geofabrik extracts for named public-service points and reference boundaries." },
  { title: "Geography and population", body: "BetterGov PSGC releases and PSA population observations ingested separately from facility records." },
  { title: "Unavailable connector", body: "No automated public route exists; the source is registered as skipped with a reason and alternate route." },
];

export const preservationCards: CardCopy[] = [
  { title: "Checksum and manifest", body: "A SHA-256 is recorded with URL, retrieval time, HTTP metadata, source/reference dates, parser version and release label. Reads verify the manifest." },
  { title: "Atomic writes", body: "Files are written to a temporary path, fsynced, then renamed. A killed run cannot leave a half-written artifact." },
  { title: "Original payloads", body: "Source column names and values survive in source.records.raw_payload, including rows that were rejected or excluded." },
  { title: "Replayable releases", body: "A release is keyed by (dataset, sha256). Replay verifies the stored bytes and passes them through current parsers without re-downloading." },
];

export const geographyCards: CardCopy[] = [
  { title: "Versioned PSGC", body: "Administrative units belong to a release with its own checksum and reference date. Crosswalks carry codes from one release to the next; a code from last year is not assumed to still apply." },
  { title: "OSM reference boundaries", body: "A saved Geofabrik PBF gives us administrative polygons and their raw ref values. We resolve a PSGC code where we can and leave it blank where we cannot." },
  { title: "Point-in-polygon fill", body: "If a source gives us a point but no PSGC code, a reference polygon can supply one. A code in the official file always wins." },
  { title: "Population is separate", body: "PSA population figures live in a statistics table with their own indicator, unit, period and URL. They are not a field on a facility." },
];

export const deliveryCards: CardCopy[] = [
  { title: "Public read API", body: "OpenAPI is the contract. Pagination, error shapes, source evidence, quality warnings, map bounds and ETags are defined once and checked for drift." },
  { title: "Directory and map", body: "The site reads the API. Anything on the map also appears as text, and a rough point is labelled as rough." },
  { title: "Downloads", body: "CSV and Parquet contain cleared records only, with provenance fields next to the data." },
  { title: "MCP adapter", body: "AI clients get a small set of read-only tools over the same API. Blanks stay blank and errors are cleaned up before they are returned." },
  { title: "Hosted public projection", body: "The hosted database is a copy of public rows. Assertions, raw payloads, internal evidence and history stay in the main database." },
  { title: "Statistics and monitoring", body: "Counts and freshness come from the published rows, with caveats attached so a number is not mistaken for a complete census." },
];

export type KeyValue = { term: string; value: string };

export const evidenceLabels: KeyValue[] = [
  { term: "FILE/DOCUMENT VERIFIED", value: "We opened the official file and looked at its fields." },
  { term: "DIRECTORY CONTENT VERIFIED", value: "An official page lists named facilities. That does not mean it has a bulk API." },
  { term: "OFFICIAL PORTAL VERIFIED", value: "An official portal or map shows relevant records. Bulk download may still be missing." },
  { term: "FOI ACCESS CONFIRMED", value: "An FOI response identifies data or an access route. It does not grant republication rights." },
  { term: "FOI LIMITATION CONFIRMED", value: "The agency does not hold a consolidated file, points elsewhere, or limits the scope." },
  { term: "CATALOGUE CANDIDATE", value: "A government GIS catalogue lists a layer; its records, download and rights still need checking." },
  { term: "DISCOVERY ONLY", value: "We found a likely custodian but no usable facility records." },
];

export const sourceStages = [
  "DISCOVERED",
  "ENDPOINT_TESTED",
  "RECORDS_OBSERVED",
  "ACQUIRED",
  "SCHEMA_VERIFIED",
  "QUALITY_REVIEWED",
  "RIGHTS_REVIEWED",
  "PUBLISHABLE",
  "PUBLISHED",
];

export const skipReasonGroups = [
  { title: "Access blocked", codes: "HTTP_403 · HTTP_404 · HTTP_429 · HTTP_5XX · WAF_CHALLENGE · TLS_FAILURE · DNS_FAILURE · TRANSFER_FAILED" },
  { title: "Human step required", codes: "LOGIN_REQUIRED · AGREEMENT_REQUIRED · FOI_REQUIRED · CAPTCHA_REQUIRED · HUMAN_ACCESS_REQUIRED" },
  { title: "Policy limits", codes: "EXPLICIT_RESTRICTION · PRIVACY_RESTRICTION · NO_PUBLIC_RELEASE · UNVERIFIED_PUBLISHER" },
];

export const validationChecks: KeyValue[] = [
  { term: "File and schema shape", value: "Missing or renamed columns stop the parse. We do not work around a changed shape." },
  { term: "Required IDs and names", value: "A row without a stable key or a name is rejected, with its row or page noted." },
  { term: "Duplicate rows", value: "Repeated keys are caught within a release instead of creating extra facilities." },
  { term: "PSGC shape", value: "Codes are strings. Leading zeros and the hierarchy survive ingestion." },
  { term: "Coordinates", value: "We check the Philippine plausibility box and keep the precision and method with the point." },
  { term: "Null versus zero", value: "An unknown value stays unknown. A source value of 0 stays 0." },
  { term: "Domain constraints", value: "School, health, utility and population records follow their own typed rules." },
  { term: "Acceptance floor", value: "An empty file fails. Otherwise 90% acceptance and a 20-row floor apply by default." },
];

export const identityEvidence: KeyValue[] = [
  { term: "1 · Stable source ID", value: "The agency's own identifier, when it is exact and from the same system." },
  { term: "2 · Official crosswalk", value: "A published crosswalk or shared identifier from the source." },
  { term: "3 · Name and place", value: "Exact normalized name, same PSGC unit, compatible type, plus address evidence." },
  { term: "4 · Agreement", value: "Name, place and coordinates that agree independently. This only makes a candidate." },
  { term: "5 · Conflict", value: "Conflicting IDs or distant coordinates. We leave these for a person to look at." },
];

export const precisionLevels: KeyValue[] = [
  { term: "gps_verified", value: "A GPS position checked in the field." },
  { term: "field_verified", value: "A location someone checked on site." },
  { term: "source_gps", value: "Coordinates published by the agency." },
  { term: "map_geocoded", value: "A mapped point such as an OSM bbox centre. Not a building." },
  { term: "barangay_centroid", value: "A barangay reference point, deliberately coarse." },
  { term: "unknown", value: "No point asserted. The facility still appears in the directory." },
];

export const rightsStates: KeyValue[] = [
  { term: "publicly_available_verified", value: "Verified public release, no explicit ban, reviewed fields. Publishable with an approved gate." },
  { term: "approved_public_redistribution", value: "A licence or terms permit the use we recorded." },
  { term: "approved_with_attribution", value: "Permission or a public-interest basis permits publication with attribution or conditions." },
  { term: "unknown / review_required", value: "No review finished, or a reuse question is still open. Not published." },
  { term: "restricted_non_redistributable", value: "Redistribution is barred or tied to an agreement. Not published." },
  { term: "denied / expired", value: "Refused, or an earlier permission has lapsed. Not published." },
];

export const publicationChecklist = [
  "We saw the file or response ourselves. A link to a page is not enough.",
  "Anyone can get it without logging in, paying, filing an FOI request or accepting an agreement.",
  "Nothing in the licence, terms or notices rules out the use we plan.",
  "Personal and sensitive fields have been removed or reviewed.",
  "The publisher, release, dates, attribution and a route for takedown requests are recorded.",
  "The dataset rights state is public and its publication gate is approved.",
];

export const publicationDocumentation =
  "Dataset pages list the agency, release, URL, retrieval date, reference period, licence finding, attribution, known gaps and a takedown route. A person signs off on manual publication decisions. The tool does not decide rights on its own.";

export const idempotencyRows: KeyValue[] = [
  { term: "Same checksum, same parser", value: "skipped_duplicate. Nothing new is written." },
  { term: "Same checksum, new parser", value: "The stored file is reprocessed and derived rows are updated." },
  { term: "Changed file", value: "A new immutable release is created. The old one stays." },
  { term: "Empty, below floor or invalid parse", value: "The release is quarantined. The public one keeps serving." },
  { term: "Unexpected error during apply", value: "The release fails. Internal evidence may be quarantined; public data is unchanged." },
  { term: "Second worker for one dataset", value: "An advisory lock stops the second writer." },
  { term: "Killed run", value: "A retry picks up the same release instead of making a duplicate." },
  { term: "source replay", value: "Stored bytes are checked against SHA-256 and run through the current parser." },
];

export const techniques: { name: string; where: string; what: string }[] = [
  { name: "Content-addressed raw storage", where: "storage.py, var/raw/", what: "Stored bytes keep their checksum; reads detect a changed file." },
  { name: "Source-check ledger", where: "acquisition.py, source.source_checks", what: "A dated record of each reachability check and the next one due." },
  { name: "Conditional HTTP and backoff", where: "acquisition.py", what: "Polite, bounded probes that respect access controls." },
  { name: "Single acquisition catalogue", where: "sources/catalog.py", what: "One place to register a source for the CLI, runner and checks." },
  { name: "Adapter contract", where: "contracts.py, sources/<source>.py", what: "parse, validate, normalize, with versions on the parser and schema." },
  { name: "Schema-drift detection", where: "require_columns(), sources/common.py", what: "A renamed column stops the release instead of producing guesses." },
  { name: "Release acceptance floor", where: "registry_data.py, pipeline/", what: "Weak or empty releases do not publish." },
  { name: "Quarantine and last-good serving", where: "pipeline/release.py", what: "A bad release cannot displace the public one." },
  { name: "Per-dataset advisory lock", where: "pipeline/locking.py", what: "One writer at a time for each dataset." },
  { name: "Staging before canonical", where: "pipeline/staging.py", what: "Row and page references survive into the canonical link." },
  { name: "Immutable raw payload", where: "source.records.raw_payload", what: "Original values stay attached, including rows we rejected." },
  { name: "PSGC shape validation", where: "lgu_inventory.py, psgc_fill.py", what: "Leading zeros and hierarchy survive ingestion." },
  { name: "Coordinate plausibility", where: "coordinate_in_philippines()", what: "An odd point is kept with a warning, not deleted." },
  { name: "Deterministic identity keys", where: "identity.py, matching.py", what: "Stable IDs and crosswalks come before name comparison." },
  { name: "Evidence-backed clustering", where: "aggregation.py", what: "Merges need a strong link; cross-type matches wait for a person." },
  { name: "Reversible merge tombstones", where: "release_rollback.py, history/", what: "Evidence moves to the survivor and the merge can be undone." },
  { name: "Authority-first fusion", where: "fusion.py", what: "Latest cleared claims decide the value; conflicts and alternatives stay." },
  { name: "Rights and publication gate", where: "rights.py, quality.publication_gates", what: "The same gate covers the API, map, search, stats and downloads." },
  { name: "Field-level minimization", where: "adapters, registry_data.py", what: "Personal and sensitive fields are left out before publication." },
  { name: "PostGIS point-in-polygon", where: "osm_boundaries.py, psgc_spatial_fill.py", what: "A missing PSGC code can be filled from labelled reference geometry." },
  { name: "Precision-labelled locations", where: "core.facility_locations", what: "Each point says how it was found. A centroid is drawn as a centroid." },
  { name: "Temporal separation", where: "source.releases, core", what: "Publication, reference, retrieval, processing and update dates stay distinct." },
  { name: "OpenAPI as contract", where: "apps/api, packages/api-client", what: "The generated client and drift tests keep the web app read-only." },
  { name: "Reproducible replay", where: "replay.py", what: "Derived rows can be rebuilt from the stored file." },
  { name: "Public-only projection", where: "scripts/build_public_projection.py", what: "The hosted copy carries no internal evidence." },
  { name: "Nonce-based CSP", where: "src/proxy.ts", what: "A fresh nonce per page and a short list of allowed origins." },
  { name: "Labelled synthetic data", where: "fixtures, tests", what: "is_synthetic=true marks test records so they cannot pass for real ones." },
];

export const limits = [
  "We do not have a list of every facility in the country. Our counts cover the releases we could verify and clear.",
  "A listing, a licence or an accreditation does not tell you whether a place is open today.",
  "Mapped points from OSM or a barangay centroid are rough locations, not surveyed buildings.",
  "Two agencies using the same name does not make them the same site without other evidence.",
  "A public page or API response is not a licence to republish the data.",
  "A field in a source is the source's claim. We report it as that, and no further.",
];

export const auditSteps: { title: string; detail: string }[] = [
  {
    title: "Find the record",
    detail: "Search the directory or map and copy the source ID from the facility's evidence panel.",
  },
  {
    title: "Open the dataset",
    detail: "The source link takes you to /data/[dataset] for the agency, release, reference period and attribution.",
  },
  {
    title: "Match the release",
    detail: "Compare the release date and checksum in the release history with the artifact described in the run report.",
  },
  {
    title: "Read the precision",
    detail: "Check the method and precision next to the map point before you trust its position.",
  },
  {
    title: "Ask the API",
    detail: "/v1/facilities/{id}/sources and /v1/facilities/{id}/history show the same evidence the site uses.",
  },
];
