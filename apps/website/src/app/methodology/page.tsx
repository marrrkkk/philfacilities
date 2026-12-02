import type { Metadata } from "next";
import Link from "next/link";
import {
  ArrowRight,
  BarChart3,
  BookOpen,
  Database,
  Download,
  FileCheck2,
  Fingerprint,
  GitBranch,
  Layers,
  LockKeyhole,
  MapPinned,
  Radio,
  RefreshCw,
  Scale,
  Search,
  ShieldCheck,
  Workflow,
} from "lucide-react";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { MethodologyNav } from "@/components/methodology/methodology-nav";
import { Alert, AlertDescription, AlertTitle } from "@/components/ui/alert";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import {
  getStatistics,
  listSources,
  type DatasetOut,
  type StatisticsOut,
} from "@/lib/api";
import { formatDateTime, formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";
import {
  auditSteps,
  evidenceLabels,
  idempotencyRows,
  identityEvidence,
  limits,
  methodologySections,
  pipelineStages,
  precisionLevels,
  publicationChecklist,
  publicationDocumentation,
  rightsStates,
  skipReasonGroups,
  sourceStages,
  techniques,
  validationChecks,
  type KeyValue,
} from "@/lib/methodology";

export const metadata: Metadata = {
  title: "Methodology",
  description:
    "Exactly how PhilFacilities discovers, acquires, preserves, validates, links, rights-reviews and publishes facility data — and how to audit any record.",
};

export const dynamic = "force-dynamic";

const stageIcons = [
  Search,
  Download,
  Database,
  FileCheck2,
  ShieldCheck,
  Layers,
  GitBranch,
  LockKeyhole,
  BarChart3,
];

const layerFlow = [
  "Official release",
  "Raw store",
  "Staging",
  "Canonical",
  "Publication gate",
  "Read API",
  "Web & MCP",
];

async function loadSnapshot(): Promise<{
  stats: StatisticsOut | null;
  sources: DatasetOut[];
  error: string | null;
}> {
  try {
    const [stats, sources] = await Promise.all([getStatistics(), listSources()]);
    return { stats, sources, error: null };
  } catch (error) {
    return {
      stats: null,
      sources: [],
      error: error instanceof Error ? error.message : "The API is unavailable.",
    };
  }
}

function DocSection({
  id,
  number,
  title,
  lede,
  children,
}: {
  id: string;
  number: number;
  title: string;
  lede: string;
  children: React.ReactNode;
}) {
  return (
    <section
      id={id}
      aria-labelledby={`${id}-heading`}
      className="scroll-mt-24 border-t border-[#d1d8e6] pt-10"
    >
      <div className="flex items-start gap-4">
        <span
          aria-hidden="true"
          className="mt-1 flex size-9 shrink-0 items-center justify-center border border-[#0038a8] font-ui text-xs font-bold text-[#0038a8]"
        >
          {String(number).padStart(2, "0")}
        </span>
        <div>
          <h2 id={`${id}-heading`} className="font-display text-3xl font-extrabold leading-tight">
            {title}
          </h2>
          <p className="mt-2 max-w-3xl font-sans text-base leading-relaxed text-[#5a5a58]">{lede}</p>
        </div>
      </div>
      <div className="mt-6 space-y-6">{children}</div>
    </section>
  );
}

function DataTable({
  label,
  columns,
  rows,
}: {
  label: string;
  columns: [string, string];
  rows: KeyValue[];
}) {
  return (
    <div
      role="region"
      aria-label={label}
      tabIndex={0}
      className="table-scroll border border-[#d1d8e6] bg-white"
    >
      <table className="w-full min-w-[36rem] border-collapse text-left font-sans text-sm">
        <caption className="sr-only">{label}</caption>
        <thead className="bg-[#f4f7fc]">
          <tr>
            <th scope="col" className="w-2/5 p-3 font-ui text-xs font-bold uppercase tracking-wide">
              {columns[0]}
            </th>
            <th scope="col" className="p-3 font-ui text-xs font-bold uppercase tracking-wide">
              {columns[1]}
            </th>
          </tr>
        </thead>
        <tbody>
          {rows.map((row) => (
            <tr key={row.term} className="border-t border-[#d1d8e6] align-top">
              <th scope="row" className="p-3 font-ui text-[13px] font-bold text-[#0a0a0a]">
                {row.term}
              </th>
              <td className="p-3 text-[13px] leading-relaxed text-[#5a5a58]">{row.value}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

function Note({ title, children, tone = "info" }: { title: string; children: React.ReactNode; tone?: "info" | "warning" }) {
  return (
    <Alert tone={tone}>
      <AlertTitle>{title}</AlertTitle>
      <AlertDescription>{children}</AlertDescription>
    </Alert>
  );
}

export default async function MethodologyPage() {
  const { stats, sources, error } = await loadSnapshot();
  const snapshot = stats
    ? [
        ["Published records", formatNumber(stats.published_facilities)],
        ["Source releases", formatNumber(stats.source_releases)],
        ["Datasets with a release", formatNumber(sources.filter((source) => source.latest_release).length)],
        ["Records with a point", formatNumber(stats.with_coordinates)],
      ]
    : [];

  return (
    <div className="container-page py-10">
      <Breadcrumbs items={[{ label: "Methodology" }]} />

      <header className="max-w-4xl">
        <p className="eyebrow rule-label text-[#0038a8]">How the registry is built</p>
        <h1 className="mt-5 font-display text-4xl font-extrabold leading-[1.02] tracking-tight sm:text-5xl">
          From an agency file to a public record.
        </h1>
        <p className="mt-5 max-w-3xl font-sans text-lg leading-relaxed text-[#3f434a]">
          It starts with something a publisher actually released: a PDF of accredited providers, a
          school directory, a map layer. We keep that file, read it, check it, and link it to a
          facility. Each step leaves a trail, so you can see what we knew and when we knew it. If a
          release turns out to be wrong, the old one stays up while we sort it out.
        </p>
        <div className="mt-6 flex flex-wrap gap-2">
          <Badge tone="default">{pipelineStages.length} stages</Badge>
          <Badge tone="muted">A checksum on every file</Badge>
          <Badge tone="warning">One publication gate</Badge>
          <Badge tone="success">Merges can be undone</Badge>
        </div>
        <div className="mt-7 flex flex-wrap gap-3">
          <Link href="#pipeline" className={cn(buttonVariants({ variant: "blue" }), "no-underline")}>
            See the steps <ArrowRight aria-hidden="true" className="size-4" />
          </Link>
          <Link href="/data" className={cn(buttonVariants({ variant: "outline" }), "no-underline")}>
            Browse the datasets
          </Link>
          <Link href="/api" className={cn(buttonVariants({ variant: "outline" }), "no-underline")}>
            API docs
          </Link>
        </div>
      </header>

      <section aria-labelledby="snapshot-heading" className="mt-10 border border-[#d1d8e6] bg-white">
        <div className="border-b border-[#d1d8e6] p-4">
          <h2 id="snapshot-heading" className="font-ui text-sm font-bold uppercase tracking-wide">
            In the registry now
          </h2>
          <p className="mt-1 font-sans text-xs text-[#5a5a58]">
            These numbers come from the public API.
          </p>
        </div>
        {error ? (
          <div className="p-4">
            <Note title="Live figures are unavailable">
              {error} The steps below still describe what the pipeline does.
            </Note>
          </div>
        ) : (
          <>
            <dl className="grid gap-px bg-[#d1d8e6] sm:grid-cols-2 lg:grid-cols-4">
              {snapshot.map(([label, value]) => (
                <div key={label} className="bg-[#f4f7fc] p-4">
                  <dt className="font-ui text-[11px] font-bold uppercase tracking-wide text-[#5a5a58]">
                    {label}
                  </dt>
                  <dd className="mt-1 font-display text-2xl font-bold">{value}</dd>
                </div>
              ))}
            </dl>
            <p className="border-t border-[#d1d8e6] p-3 font-sans text-xs text-[#5a5a58]">
              As of {formatDateTime(stats?.as_of)}. Counts describe publication-cleared records
              only. Published coverage is not national completeness.
            </p>
          </>
        )}
      </section>

      <div className="mt-12 grid gap-10 lg:grid-cols-[13rem_minmax(0,1fr)]">
        <aside>
          <MethodologyNav sections={methodologySections} />
        </aside>

        <div className="min-w-0 space-y-14">
          <DocSection
            id="pipeline"
            number={1}
            title="The steps, in order"
            lede="A file goes through nine stages before it reaches the directory. Each one has a specific check, and none of them decides on its own that a record may be published."
          >
            <div className="border border-[#d1d8e6] bg-[#f4f7fc] p-4">
              <p className="eyebrow text-[#5a5a58]">Where the data goes</p>
              <ol className="mt-3 flex flex-wrap items-center gap-2">
                {layerFlow.map((layer, index) => (
                  <li key={layer} className="flex items-center gap-2">
                    <span className="border border-[#0038a8] bg-white px-2 py-1 font-ui text-[11px] font-bold uppercase tracking-wide text-[#0038a8]">
                      {layer}
                    </span>
                    {index < layerFlow.length - 1 ? (
                      <ArrowRight aria-hidden="true" className="size-3 text-[#5a5a58]" />
                    ) : null}
                  </li>
                ))}
              </ol>
              <p className="mt-3 font-sans text-xs leading-relaxed text-[#5a5a58]">
                The site, the map, the downloads and the MCP server all read from that API. None of
                them writes to the database behind it.
              </p>
            </div>

            <ol className="space-y-4">
              {pipelineStages.map((stage, index) => {
                const Icon = stageIcons[index];
                return (
                  <li key={stage.number}>
                    <Card>
                      <CardHeader className="flex flex-row items-start gap-4">
                        <span
                          aria-hidden="true"
                          className="flex size-9 shrink-0 items-center justify-center border border-[#0038a8] font-ui text-xs font-bold text-[#0038a8]"
                        >
                          {stage.number}
                        </span>
                        <div className="min-w-0 flex-1">
                          <CardTitle className="text-xl">{stage.title}</CardTitle>
                          <p className="mt-1 font-sans text-sm text-[#5a5a58]">{stage.summary}</p>
                        </div>
                        <Icon aria-hidden="true" className="size-5 shrink-0 text-[#0038a8]" />
                      </CardHeader>
                      <CardContent>
                        <p className="font-sans text-sm leading-relaxed text-[#3f434a]">
                          {stage.detail}
                        </p>
                        <p className="mt-3 border-l-2 border-[#fcd116] pl-3 font-ui text-xs font-bold leading-relaxed text-[#0a0a0a]">
                          Guardrail: {stage.guardrail}
                        </p>
                      </CardContent>
                    </Card>
                  </li>
                );
              })}
            </ol>
          </DocSection>

          <DocSection
            id="discovery"
            number={2}
            title="Finding sources"
            lede="We write down what we actually saw: the file, the page, the access barrier, the rights finding. Keeping those separate makes it clear later why we used a dataset, trimmed it or left it alone."
          >
            <div className="grid gap-4 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Evidence grades</CardTitle>
                </CardHeader>
                <CardContent className="space-y-2 font-sans text-xs leading-relaxed text-[#5a5a58]">
                  {evidenceLabels.map((item) => (
                    <p key={item.term}>
                      <strong className="font-ui text-[#0a0a0a]">{item.term}:</strong> {item.value}
                    </p>
                  ))}
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>One step at a time</CardTitle>
                </CardHeader>
                <CardContent>
                  <ol className="flex flex-wrap gap-1.5">
                    {sourceStages.map((stage, index) => (
                      <li
                        key={stage}
                        className="border border-[#d1d8e6] bg-[#f4f7fc] px-2 py-1 font-mono text-[10px] font-bold text-[#0038a8]"
                      >
                        {String(index + 1).padStart(2, "0")} {stage}
                      </li>
                    ))}
                  </ol>
                  <p className="mt-4 font-sans text-sm leading-relaxed text-[#5a5a58]">
                    Blockers are tracked separately: ACCESS_BLOCKED, HUMAN_DOWNLOAD_REQUIRED,
                    FOI_REQUIRED, AGREEMENT_REQUIRED, RIGHTS_UNKNOWN, PARTIAL_COVERAGE and
                    STALE_SOURCE. A homepage that loads says nothing about whether its data
                    endpoint works.
                  </p>
                  <div className="mt-4 border-t border-[#d1d8e6] pt-3">
                    <p className="font-ui text-xs font-bold uppercase tracking-wide">Source roles</p>
                    <p className="mt-2 font-sans text-sm leading-relaxed text-[#5a5a58]">
                      Facility of record, official directory, project or inventory, GIS layer,
                      enrichment source, or a custodian we have not checked yet. If an agency lists
                      a private clinic, it stays private. The publisher is not the owner unless the
                      source says so.
                    </p>
                  </div>
                </CardContent>
              </Card>
            </div>
            <Note title="Blocked sources stay on the list">
              If a source is skipped, we keep it in the register with the reason and the official
              route someone else can use. We check it again on a schedule. We do not pretend a
              login wall or a CAPTCHA is an open download.
            </Note>
          </DocSection>

          <DocSection
            id="acquisition"
            number={3}
            title="Getting the file"
            lede="We fetch one specific artifact: the dated file, result set or map layer we inspected. Connectors do the fetching. They do not decide what the rows mean."
          >
            <div className="grid gap-4 sm:grid-cols-2">
              {[
                ["Single file connector", "A bounded public download with conditional headers, retries and a size ceiling. Most agency files, PDFs and CSVs use this shape."],
                ["PDF index connector", "A provider-category index, such as PhilHealth accreditation files, where each category is its own release and parser."],
                ["Paging connector", "Server-rendered result sets, such as EBEIS region groups, where every region is a separate release with its own row count."],
                ["Spatial and bulk connector", "OSM Parquet/PBF layers and Geofabrik extracts for named public-service points and reference boundaries."],
                ["Geography and population", "BetterGov PSGC releases and PSA population observations ingested separately from facility records."],
                ["Unavailable connector", "No automated public route exists; the source is registered as skipped with a reason and alternate route."],
              ].map(([title, body]) => (
                <Card key={title}>
                  <CardContent>
                    <p className="font-ui text-sm font-bold">{title}</p>
                    <p className="mt-2 font-sans text-sm leading-relaxed text-[#5a5a58]">{body}</p>
                  </CardContent>
                </Card>
              ))}
            </div>
            <div className="grid gap-4 lg:grid-cols-3">
              {skipReasonGroups.map((group) => (
                <Card key={group.title}>
                  <CardHeader>
                    <CardTitle className="text-base">{group.title}</CardTitle>
                  </CardHeader>
                  <CardContent>
                    <p className="font-mono text-[11px] leading-relaxed text-[#5a5a58]">
                      {group.codes}
                    </p>
                  </CardContent>
                </Card>
              ))}
            </div>
            <p className="font-sans text-sm leading-relaxed text-[#5a5a58]">
              Each attempt adds a source check with the final URL, HTTP status, ETag,
              Last-Modified, content length, checksum, how long it took and when to check again. A
              check that succeeds only tells us the source is reachable. It publishes nothing.
            </p>
          </DocSection>

          <DocSection
            id="preservation"
            number={4}
            title="Keeping the original file"
            lede="Before we read a single field, we store the bytes exactly as they arrived. That file is what a published value points back to, and what a replay starts from."
          >
            <div
              role="region"
              aria-label="Raw storage path pattern"
              tabIndex={0}
              className="overflow-x-auto border border-[#d1d8e6] bg-[#0a0a0a] p-4 font-mono text-xs leading-relaxed text-white/90"
            >
              <code>var/raw/&lt;agency&gt;/&lt;dataset&gt;/&lt;release&gt;/&lt;sha256-prefix&gt;-&lt;filename&gt;</code>
            </div>
            <div className="grid gap-4 sm:grid-cols-2">
              {[
                ["Checksum and manifest", "A SHA-256 is recorded with URL, retrieval time, HTTP metadata, source/reference dates, parser version and release label. Reads verify the manifest."],
                ["Atomic writes", "Files are written to a temporary path, fsynced, then renamed. A killed run cannot leave a half-written artifact."],
                ["Original payloads", "Source column names and values survive in source.records.raw_payload, including rows that were rejected or excluded."],
                ["Replayable releases", "A release is keyed by (dataset, sha256). Replay verifies the stored bytes and passes them through current parsers without re-downloading."],
              ].map(([title, body]) => (
                <Card key={title}>
                  <CardContent>
                    <p className="font-ui text-sm font-bold">{title}</p>
                    <p className="mt-2 font-sans text-sm leading-relaxed text-[#5a5a58]">{body}</p>
                  </CardContent>
                </Card>
              ))}
            </div>
            <Note title="We publish fields, not the source file">
              Raw objects stay private. We publish the derived fields and their metadata. Putting a
              publisher&apos;s file back online needs that publisher&apos;s permission.
            </Note>
          </DocSection>

          <DocSection
            id="parsing"
            number={5}
            title="Reading and checking"
            lede="An adapter reads the stored file, does parse → validate → normalize, and checks the headings itself. Each value keeps its row or page number. If the shape or quality is wrong, there is no release."
          >
            <DataTable
              label="Validation checks applied before canonical writes"
              columns={["Check", "What it enforces"]}
              rows={validationChecks}
            />
            <div className="grid gap-4 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Enrichment-only releases</CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="font-sans text-sm leading-relaxed text-[#5a5a58]">
                    Rows add evidence to an existing facility by stable agency ID. They fill only
                    null or placeholder fields, never rename or reclassify an established record,
                    and may create a typed profile when one is missing. Official masterlists and
                    national health registries use this mode.
                  </p>
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>Link-only releases</CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="font-sans text-sm leading-relaxed text-[#5a5a58]">
                    Historical or community-compiled snapshots link by exact entity ID and are
                    stored as evidence only. They never create a facility; an unmatched ID becomes
                    a quality issue rather than a new record.
                  </p>
                </CardContent>
              </Card>
            </div>
            <Note title="Odd coordinates stay, with a warning">
              We do not quietly delete or adjust a point that looks wrong. A row with an address but
              no coordinate is kept with no geometry. It still appears in the directory; the map
              just has nothing to draw for it.
            </Note>
          </DocSection>

          <DocSection
            id="identity"
            number={6}
            title="Matching records"
            lede="Two agencies can describe the same school or clinic. We keep both rows as evidence and match on identifiers and place before we look at how alike the names are."
          >
            <DataTable
              label="Identity evidence order"
              columns={["Evidence", "Rule"]}
              rows={identityEvidence}
            />
            <div className="grid gap-4 lg:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>When a merge is allowed</CardTitle>
                </CardHeader>
                <CardContent className="space-y-2 font-sans text-sm leading-relaxed text-[#5a5a58]">
                  <p>
                    We fold names only to compare them: case, punctuation, connector words, legal
                    forms and school-type abbreviations. The original value on the source row is
                    untouched.
                  </p>
                  <p>
                    A group merges when every pair qualifies and one strong link joins them: a
                    shared official ID, the same barangay, an address in common, or points within
                    250 m. The same name in the same city usually is not enough.
                  </p>
                  <p>
                    A school matched to a clinic waits for a person. When we merge, the old record
                    stays inside the system as a tombstone, its old URL still works, and the merge
                    can be undone.
                  </p>
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>Field-level fusion</CardTitle>
                </CardHeader>
                <CardContent className="space-y-2 font-sans text-sm leading-relaxed text-[#5a5a58]">
                  <p>
                    Only the latest published, cleared release from each dataset takes part. A
                    blank claim is skipped; it does not become zero or false.
                  </p>
                  <p>
                    An authority beats a crowd, two agencies agreeing beat one, and newer beats
                    older. That order matters more than how often a value appears. Two agencies
                    agreeing give <code>agreed</code>; one publisher gives{" "}
                    <code>single_source</code>.
                  </p>
                  <p>
                    When sources disagree we mark <code>conflict</code> and keep the other values.
                    Only a short allowlist is applied: subtype, ownership, access, record status.
                    Names stay as the source wrote them.
                  </p>
                </CardContent>
              </Card>
            </div>
            <p className="font-sans text-sm leading-relaxed text-[#5a5a58]">
              <strong className="font-ui text-[#0a0a0a]">Pending pairs wait for better evidence.</strong>{" "}
              They are generated the same way every time, from the method, algorithm version and
              source rows. A later pass checks them again against what we now know, merges the ones
              that still hold up and closes the rest with a reason.
            </p>
          </DocSection>

          <DocSection
            id="rights"
            number={7}
            title="Rights and privacy"
            lede="Getting a file and publishing it are two different decisions. A record goes public only after the rights state, the publication gates and a field-by-field privacy check all say yes."
          >
            <Card>
              <CardHeader>
                <CardTitle>The eligibility checklist</CardTitle>
              </CardHeader>
              <CardContent>
                <ol className="grid gap-3 md:grid-cols-2">
                  {publicationChecklist.map((item, index) => (
                    <li key={item} className="flex gap-3 border-l-2 border-[#fcd116] pl-3">
                      <span aria-hidden="true" className="font-ui text-xs font-bold text-[#0038a8]">
                        {String(index + 1).padStart(2, "0")}
                      </span>
                      <span className="font-sans text-sm leading-relaxed text-[#5a5a58]">{item}</span>
                    </li>
                  ))}
                </ol>
              </CardContent>
            </Card>
            <DataTable
              label="Publication rights states"
              columns={["Rights state", "Meaning and public effect"]}
              rows={rightsStates}
            />
            <Note tone="warning" title="When a source says no, we stop">
              A missing licence tells us nothing either way. We look at what the source actually
              says. Login walls, agreements, FOI conditions, personal data and security concerns
              keep records out of the public API. Our Apache-2.0 licence covers the code, not the
              data behind it.
            </Note>
            <p className="font-sans text-sm leading-relaxed text-[#5a5a58]">
              {publicationDocumentation}
            </p>
          </DocSection>

          <DocSection
            id="geography"
            number={8}
            title="Location"
            lede="Geography has its own releases, separate from facility files. PSGC codes stay strings, map boundaries are reference geometry, and each point records how it was found."
          >
            <div className="grid gap-4 sm:grid-cols-2">
              {[
                ["Versioned PSGC", "Administrative units belong to a release with its own checksum and reference date. Crosswalks carry codes from one release to the next; a code from last year is not assumed to still apply."],
                ["OSM reference boundaries", "A saved Geofabrik PBF gives us administrative polygons and their raw ref values. We resolve a PSGC code where we can and leave it blank where we cannot."],
                ["Point-in-polygon fill", "If a source gives us a point but no PSGC code, a reference polygon can supply one. A code in the official file always wins."],
                ["Population is separate", "PSA population figures live in a statistics table with their own indicator, unit, period and URL. They are not a field on a facility."],
              ].map(([title, body]) => (
                <Card key={title}>
                  <CardContent>
                    <p className="font-ui text-sm font-bold">{title}</p>
                    <p className="mt-2 font-sans text-sm leading-relaxed text-[#5a5a58]">{body}</p>
                  </CardContent>
                </Card>
              ))}
            </div>
            <DataTable
              label="Location precision vocabulary"
              columns={["Precision", "What it means"]}
              rows={precisionLevels}
            />
            <p className="font-sans text-sm leading-relaxed text-[#5a5a58]">
              Five dates mean five different things: when the agency published the file, the period
              it describes, when we fetched it, when we finished processing it, and when the
              canonical record last changed. They are not interchangeable. A map marker also shows
              the precision it was given, nothing more.
            </p>
          </DocSection>

          <DocSection
            id="delivery"
            number={9}
            title="Delivery"
            lede="The API, the directory, the map, the downloads and the MCP adapter read the same published records. They share one publication gate and none of them has a side door."
          >
            <div className="grid gap-4 sm:grid-cols-2">
              {[
                ["Public read API", "OpenAPI is the contract. Pagination, error shapes, source evidence, quality warnings, map bounds and ETags are defined once and checked for drift."],
                ["Directory and map", "The site reads the API. Anything on the map also appears as text, and a rough point is labelled as rough."],
                ["Downloads", "CSV and Parquet contain cleared records only, with provenance fields next to the data."],
                ["MCP adapter", "AI clients get a small set of read-only tools over the same API. Blanks stay blank and errors are cleaned up before they are returned."],
                ["Hosted public projection", "The hosted database is a copy of public rows. Assertions, raw payloads, internal evidence and history stay in the main database."],
                ["Statistics and monitoring", "Counts and freshness come from the published rows, with caveats attached so a number is not mistaken for a complete census."],
              ].map(([title, body]) => (
                <Card key={title}>
                  <CardContent>
                    <p className="font-ui text-sm font-bold">{title}</p>
                    <p className="mt-2 font-sans text-sm leading-relaxed text-[#5a5a58]">{body}</p>
                  </CardContent>
                </Card>
              ))}
            </div>
            <Note title="Public reads need no key">
              Read endpoints are open but rate-limited. The code is Apache-2.0; each dataset still
              carries its own reuse decision.
            </Note>
          </DocSection>

          <DocSection
            id="reliability"
            number={10}
            title="Reruns and failures"
            lede="Running the same ingest twice does not create two copies. A second worker cannot write at the same time, and a bad release is set aside instead of replacing the good one."
          >
            <DataTable
              label="Idempotency and failure behaviour"
              columns={["Situation", "Result"]}
              rows={idempotencyRows}
            />
            <div className="grid gap-4 sm:grid-cols-2">
              <Card>
                <CardHeader>
                  <CardTitle>Observability</CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="font-sans text-sm leading-relaxed text-[#5a5a58]">
                    Reports in var/reports/ hold the counts, issues, checksum, parser and schema
                    versions, acceptance and rejection rates, PSGC match rate, precision mix and
                    the publication result. Source checks log reachability and set the next probe.
                  </p>
                </CardContent>
              </Card>
              <Card>
                <CardHeader>
                  <CardTitle>Rollback and replay</CardTitle>
                </CardHeader>
                <CardContent>
                  <p className="font-sans text-sm leading-relaxed text-[#5a5a58]">
                    A snapshot taken before a release lets us roll back carefully. When a parser
                    or key scheme changes, we rebuild from the file we saved. Test records carry
                    is_synthetic=true so they cannot pass for official data.
                  </p>
                </CardContent>
              </Card>
            </div>
          </DocSection>

          <DocSection
            id="techniques"
            number={11}
            title="Code map"
            lede="If you want to check any of this in the repository, start here. The middle column is the file; the last column says what that code is for."
          >
            <div
              role="region"
              aria-label="Technique index with implementation modules"
              tabIndex={0}
              className="table-scroll border border-[#d1d8e6] bg-white"
            >
              <table className="w-full min-w-[44rem] border-collapse text-left font-sans text-sm">
                <caption className="sr-only">
                  Techniques used to gather, validate and publish facility data
                </caption>
                <thead className="bg-[#f4f7fc]">
                  <tr>
                    <th scope="col" className="p-3 font-ui text-xs font-bold uppercase tracking-wide">Technique</th>
                    <th scope="col" className="p-3 font-ui text-xs font-bold uppercase tracking-wide">Code</th>
                    <th scope="col" className="p-3 font-ui text-xs font-bold uppercase tracking-wide">Guarantee</th>
                  </tr>
                </thead>
                <tbody>
                  {techniques.map((technique) => (
                    <tr key={technique.name} className="border-t border-[#d1d8e6] align-top">
                      <th scope="row" className="p-3 font-ui text-[13px] font-bold">{technique.name}</th>
                      <td className="p-3 font-mono text-[11px] leading-relaxed text-[#0038a8]">
                        {technique.where}
                      </td>
                      <td className="p-3 text-[13px] leading-relaxed text-[#5a5a58]">
                        {technique.what}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </DocSection>

          <DocSection
            id="limits"
            number={12}
            title="Limits"
            lede="Here is what the registry does not tell you. We keep these caveats next to the numbers so the two do not get separated."
          >
            <ul className="grid gap-3 sm:grid-cols-2">
              {limits.map((limit) => (
                <li key={limit} className="flex gap-3 border border-[#d1d8e6] bg-white p-4">
                  <ShieldCheck aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-[#1f6b3a]" />
                  <span className="font-sans text-sm leading-relaxed text-[#5a5a58]">{limit}</span>
                </li>
              ))}
            </ul>
            <Note title="Corrections and takedowns">
              If a publisher or someone authorized to speak for them says a field should come down,
              we block it from the API first, then remove or restrict the affected pages, record
              the decision and publish a correction or notice if one is needed. We change the
              smallest slice that fixes the problem.
            </Note>
          </DocSection>

          <DocSection
            id="audit"
            number={13}
            title="Check a record yourself"
            lede="You can follow a published value back to the file it came from. Here is the path, using only the public site and API."
          >
            <ol className="space-y-3">
              {auditSteps.map((step, index) => (
                <li key={step.title} className="flex gap-4 border border-[#d1d8e6] bg-white p-4">
                  <span
                    aria-hidden="true"
                    className="flex size-8 shrink-0 items-center justify-center border border-[#0038a8] font-ui text-xs font-bold text-[#0038a8]"
                  >
                    {String(index + 1).padStart(2, "0")}
                  </span>
                  <div>
                    <p className="font-ui text-sm font-bold">{step.title}</p>
                    <p className="mt-1 font-sans text-sm leading-relaxed text-[#5a5a58]">
                      {step.detail}
                    </p>
                  </div>
                </li>
              ))}
            </ol>
            <div className="flex flex-wrap gap-3">
              <Link href="/directory" className={cn(buttonVariants({ variant: "blue" }), "no-underline")}>
                Search the directory <ArrowRight aria-hidden="true" className="size-4" />
              </Link>
              <Link href="/api" className={cn(buttonVariants({ variant: "outline" }), "no-underline")}>
                API docs
              </Link>
              <Link href="/about" className={cn(buttonVariants({ variant: "outline" }), "no-underline")}>
                About and corrections
              </Link>
            </div>
          </DocSection>
        </div>
      </div>

      <section className="mt-14 bg-[#0a0a0a] text-white">
        <div className="container-page grid gap-8 py-12 md:grid-cols-[1fr_auto] md:items-center">
          <div className="min-w-0">
            <p className="eyebrow rule-label text-[#fcd116]">Go to the source</p>
            <h2 className="mt-3 font-display text-3xl font-extrabold leading-tight">
              Check the data yourself.
            </h2>
            <p className="mt-3 max-w-2xl font-sans text-sm leading-relaxed text-white/70">
              This page can change. The source register and the API are where the evidence lives.
              Pick a dataset, then follow one value back to its release.
            </p>
          </div>
          <div className="flex flex-wrap gap-3">
            <Link href="/data" className={cn(buttonVariants({ variant: "primary" }), "no-underline")}>
              <Database aria-hidden="true" className="size-4" /> Datasets
            </Link>
            <Link href="/sources" className={cn(buttonVariants({ variant: "headerGhost" }), "no-underline")}>
              <Radio aria-hidden="true" className="size-4" /> Sources
            </Link>
            <Link href="/status" className={cn(buttonVariants({ variant: "headerGhost" }), "no-underline")}>
              <Workflow aria-hidden="true" className="size-4" /> Status
            </Link>
          </div>
        </div>
      </section>

      <div className="mt-8 flex flex-wrap gap-4 font-sans text-xs text-[#5a5a58]">
        <span className="inline-flex items-center gap-1">
          <BookOpen aria-hidden="true" className="size-3" /> Source: docs/ingestion.md
        </span>
        <span className="inline-flex items-center gap-1">
          <Scale aria-hidden="true" className="size-3" /> Source: docs/data-policy.md
        </span>
        <span className="inline-flex items-center gap-1">
          <Fingerprint aria-hidden="true" className="size-3" /> Source: docs/data-model.md
        </span>
        <span className="inline-flex items-center gap-1">
          <RefreshCw aria-hidden="true" className="size-3" /> Source: docs/adding-a-source.md
        </span>
        <span className="inline-flex items-center gap-1">
          <MapPinned aria-hidden="true" className="size-3" /> Source: docs/sources.md
        </span>
      </div>
    </div>
  );
}
