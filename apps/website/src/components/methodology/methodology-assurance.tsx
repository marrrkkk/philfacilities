import Link from "next/link";

import { DataTable, DocSection, Note } from "@/components/methodology/methodology-doc";
import { buttonVariants } from "@/components/ui/button";
import { env } from "@/lib/env";
import { auditSteps, idempotencyRows, limits, techniques } from "@/lib/methodology";
import { cn } from "@/lib/utils";

export function ReliabilitySection() {
  return (
    <DocSection
      id="reliability"
      number={10}
      title="Reruns and failures"
      lede="Running the same ingest twice does not create two copies. A second worker cannot write at the same time. A bad release is set aside instead of replacing the good one."
    >
      <DataTable
        label="Idempotency and failure behaviour"
        columns={["Situation", "Result"]}
        rows={idempotencyRows}
      />
      <div className="grid gap-x-[30px] gap-y-[20px] sm:grid-cols-2">
        <div>
          <h3 className="mb-[10px] font-sans text-[24px] font-bold leading-[30px]">Observability</h3>
          <p className="mb-0 font-sans text-[19px] leading-[25px]">
            Reports in <code>var/reports/</code> hold the counts, issues, checksum, parser and schema
            versions, acceptance and rejection rates, PSGC match rate, precision mix and the
            publication result. Source checks log reachability and set the next probe date.
          </p>
        </div>
        <div>
          <h3 className="mb-[10px] font-sans text-[24px] font-bold leading-[30px]">Rollback and replay</h3>
          <p className="mb-0 font-sans text-[19px] leading-[25px]">
            A snapshot taken before a release allows a careful rollback. When a parser or key scheme
            changes, derived rows are rebuilt from the stored file. Test records carry{" "}
            <code>is_synthetic=true</code> so they cannot pass for official data.
          </p>
        </div>
      </div>
    </DocSection>
  );
}

export function CodeMapSection() {
  return (
    <DocSection
      id="techniques"
      number={11}
      title="Code map"
      lede="To check any of this in the repository, start here. The middle column is the file. The last column says what that code is for."
    >
      <div
        role="region"
        aria-label="Technique index with implementation modules"
        tabIndex={0}
        className="table-scroll"
      >
        <table className="w-full min-w-[44rem] border-collapse text-left font-sans">
          <caption className="sr-only">Techniques used to gather, validate and publish facility data</caption>
          <thead>
            <tr>
              <th scope="col">Technique</th>
              <th scope="col">Code</th>
              <th scope="col">Guarantee</th>
            </tr>
          </thead>
          <tbody>
            {techniques.map((technique) => (
              <tr key={technique.name} className="align-top">
                <th scope="row">{technique.name}</th>
                <td className="font-mono text-base leading-[20px] text-[#1a65a6]">{technique.where}</td>
                <td>{technique.what}</td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </DocSection>
  );
}

export function LimitsSection() {
  return (
    <DocSection
      id="limits"
      number={12}
      title="Limits"
      lede="What the registry does not tell you. These caveats stay next to the numbers so the two do not get separated."
    >
      <ul className="m-0 ml-5 list-disc space-y-[10px] font-sans text-[19px] leading-[25px]">
        {limits.map((limit) => (
          <li key={limit}>{limit}</li>
        ))}
      </ul>
      <Note title="Corrections and takedowns">
        If a publisher, or someone authorised to speak for them, says a field should come down, the
        field is blocked from the API first. The affected pages are then removed or restricted, the
        decision is recorded, and a correction or notice is published if one is needed. The smallest
        slice that fixes the problem is changed.
      </Note>
    </DocSection>
  );
}

export function AuditSection() {
  return (
    <DocSection
      id="audit"
      number={13}
      title="Check a record yourself"
      lede="A published value can be followed back to the file it came from, using only the public site and API."
    >
      <ol className="m-0 ml-5 list-decimal space-y-[15px] font-sans text-[19px] leading-[25px]">
        {auditSteps.map((step) => (
          <li key={step.title}>
            <strong>{step.title}.</strong> {step.detail}
          </li>
        ))}
      </ol>
      <div className="mt-[20px] flex flex-wrap items-center gap-[15px]">
        <Link href="/directory" className={cn(buttonVariants({ variant: "primary" }))}>
          Search the directory
        </Link>
        <Link href="/api" className={cn(buttonVariants({ variant: "outline" }))}>
          API docs
        </Link>
        <Link href="/about" className="font-sans text-[19px] leading-[25px]">
          About and corrections
        </Link>
      </div>
    </DocSection>
  );
}

export function MethodologyFooter() {
  const sources = ["docs/ingestion.md", "docs/data-policy.md", "docs/data-model.md", "docs/adding-a-source.md", "docs/sources.md"];
  return (
    <>
      <section className="mt-[40px] border-t border-[#cecece] bg-white">
        <div className="container-page grid gap-8 py-[40px] md:grid-cols-[1fr_auto] md:items-center">
          <div className="min-w-0">
            <p className="eyebrow mb-[5px]">Go to the source</p>
            <h2 className="mb-[15px] font-sans text-[36px] font-bold leading-[40px]">Check the data yourself.</h2>
            <p className="mb-0 max-w-2xl font-sans text-[19px] leading-[25px]">
              This page can change. The source register and the API hold the evidence. Pick a dataset,
              then follow one value back to its release.
            </p>
          </div>
          <div className="flex flex-wrap gap-[15px]">
            <Link href="/data" className={cn(buttonVariants({ variant: "primary" }))}>
              Datasets
            </Link>
            <Link href="/sources" className={cn(buttonVariants({ variant: "outline" }))}>
              Sources
            </Link>
            {env.statusUrl ? (
              <a href={env.statusUrl} className={cn(buttonVariants({ variant: "outline" }))}>
                Status
              </a>
            ) : null}
          </div>
        </div>
      </section>

      <p className="mb-0 mt-[30px] font-sans text-base leading-[20px] text-[#484949]">
        Source: {sources.join(" · ")}
      </p>
    </>
  );
}
