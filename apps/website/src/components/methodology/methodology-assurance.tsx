import Link from "next/link";
import { ArrowRight, BookOpen, Database, Fingerprint, MapPinned, Radio, RefreshCw, Scale, ShieldCheck, Workflow } from "lucide-react";

import { DataTable, DocSection, Note } from "@/components/methodology/methodology-doc";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { auditSteps, idempotencyRows, limits, techniques } from "@/lib/methodology";
import { cn } from "@/lib/utils";

export function ReliabilitySection() {
  return (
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
          <CardHeader><CardTitle>Observability</CardTitle></CardHeader>
          <CardContent>
            <p className="font-sans text-sm leading-relaxed text-muted-foreground">
              Reports in var/reports/ hold the counts, issues, checksum, parser and schema
              versions, acceptance and rejection rates, PSGC match rate, precision mix and
              the publication result. Source checks log reachability and set the next probe.
            </p>
          </CardContent>
        </Card>
        <Card>
          <CardHeader><CardTitle>Rollback and replay</CardTitle></CardHeader>
          <CardContent>
            <p className="font-sans text-sm leading-relaxed text-muted-foreground">
              A snapshot taken before a release lets us roll back carefully. When a parser
              or key scheme changes, we rebuild from the file we saved. Test records carry
              is_synthetic=true so they cannot pass for official data.
            </p>
          </CardContent>
        </Card>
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
      lede="If you want to check any of this in the repository, start here. The middle column is the file; the last column says what that code is for."
    >
      <div
        role="region"
        aria-label="Technique index with implementation modules"
        tabIndex={0}
        className="table-scroll border border-border bg-white"
      >
        <table className="w-full min-w-[44rem] border-collapse text-left font-sans text-sm">
          <caption className="sr-only">Techniques used to gather, validate and publish facility data</caption>
          <thead className="bg-secondary">
            <tr>
              <th scope="col" className="p-3 font-ui text-xs font-bold uppercase tracking-wide">Technique</th>
              <th scope="col" className="p-3 font-ui text-xs font-bold uppercase tracking-wide">Code</th>
              <th scope="col" className="p-3 font-ui text-xs font-bold uppercase tracking-wide">Guarantee</th>
            </tr>
          </thead>
          <tbody>
            {techniques.map((technique) => (
              <tr key={technique.name} className="border-t border-border align-top">
                <th scope="row" className="p-3 font-ui text-[13px] font-bold">{technique.name}</th>
                <td className="p-3 font-mono text-[11px] leading-relaxed text-primary">{technique.where}</td>
                <td className="p-3 text-[13px] leading-relaxed text-muted-foreground">{technique.what}</td>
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
      lede="Here is what the registry does not tell you. We keep these caveats next to the numbers so the two do not get separated."
    >
      <ul className="grid gap-3 sm:grid-cols-2">
        {limits.map((limit) => (
          <li key={limit} className="flex gap-3 border border-border bg-white p-4">
            <ShieldCheck aria-hidden="true" className="mt-0.5 size-4 shrink-0 text-success" />
            <span className="font-sans text-sm leading-relaxed text-muted-foreground">{limit}</span>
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
  );
}

export function AuditSection() {
  return (
    <DocSection
      id="audit"
      number={13}
      title="Check a record yourself"
      lede="You can follow a published value back to the file it came from. Here is the path, using only the public site and API."
    >
      <ol className="space-y-3">
        {auditSteps.map((step, index) => (
          <li key={step.title} className="flex gap-4 border border-border bg-white p-4">
            <span aria-hidden="true" className="flex size-8 shrink-0 items-center justify-center border border-primary font-ui text-xs font-bold text-primary">
              {String(index + 1).padStart(2, "0")}
            </span>
            <div>
              <p className="font-ui text-sm font-bold">{step.title}</p>
              <p className="mt-1 font-sans text-sm leading-relaxed text-muted-foreground">{step.detail}</p>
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
  );
}

export function MethodologyFooter() {
  const sources = [
    { icon: BookOpen, label: "docs/ingestion.md" },
    { icon: Scale, label: "docs/data-policy.md" },
    { icon: Fingerprint, label: "docs/data-model.md" },
    { icon: RefreshCw, label: "docs/adding-a-source.md" },
    { icon: MapPinned, label: "docs/sources.md" },
  ];
  return (
    <>
      <section className="mt-14 bg-foreground text-white">
        <div className="container-page grid gap-8 py-12 md:grid-cols-[1fr_auto] md:items-center">
          <div className="min-w-0">
            <p className="eyebrow rule-label text-accent">Go to the source</p>
            <h2 className="mt-3 font-display text-3xl font-extrabold leading-tight">Check the data yourself.</h2>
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

      <div className="mt-8 flex flex-wrap gap-4 font-sans text-xs text-muted-foreground">
        {sources.map((source) => {
          const Icon = source.icon;
          return (
            <span key={source.label} className="inline-flex items-center gap-1">
              <Icon aria-hidden="true" className="size-3" /> Source: {source.label}
            </span>
          );
        })}
      </div>
    </>
  );
}
