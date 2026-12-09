import Link from "next/link";
import { ArrowRight } from "lucide-react";

import { Breadcrumbs } from "@/components/layout/breadcrumbs";
import { Note } from "@/components/methodology/methodology-doc";
import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import type { DatasetOut, StatisticsOut } from "@/lib/api";
import { formatDateTime, formatNumber } from "@/lib/format";
import { pipelineStages } from "@/lib/methodology";
import { cn } from "@/lib/utils";

export function MethodologyHeader({
  stats,
  sources,
  error,
}: {
  stats: StatisticsOut | null;
  sources: DatasetOut[];
  error: string | null;
}) {
  const snapshot = stats
    ? [
        ["Published records", formatNumber(stats.published_facilities)],
        ["Source releases", formatNumber(stats.source_releases)],
        ["Datasets with a release", formatNumber(sources.filter((source) => source.latest_release).length)],
        ["Records with a point", formatNumber(stats.with_coordinates)],
      ]
    : [];

  return (
    <>
      <Breadcrumbs items={[{ label: "Methodology" }]} />

      <header className="max-w-4xl">
        <p className="eyebrow rule-label text-primary">How the registry is built</p>
        <h1 className="mt-5 font-display text-4xl font-extrabold leading-[1.02] tracking-tight sm:text-5xl">
          From an agency file to a public record.
        </h1>
        <p className="mt-5 max-w-3xl font-sans text-lg leading-relaxed text-slate-alt">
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

      <section aria-labelledby="snapshot-heading" className="mt-10 border border-border bg-white">
        <div className="border-b border-border p-4">
          <h2 id="snapshot-heading" className="font-ui text-sm font-bold uppercase tracking-wide">
            In the registry now
          </h2>
          <p className="mt-1 font-sans text-xs text-muted-foreground">These numbers come from the public API.</p>
        </div>
        {error ? (
          <div className="p-4">
            <Note title="Live figures are unavailable">
              {error} The steps below still describe what the pipeline does.
            </Note>
          </div>
        ) : (
          <>
            <dl className="grid gap-px bg-border sm:grid-cols-2 lg:grid-cols-4">
              {snapshot.map(([label, value]) => (
                <div key={label} className="bg-secondary p-4">
                  <dt className="font-ui text-[11px] font-bold uppercase tracking-wide text-muted-foreground">{label}</dt>
                  <dd className="mt-1 font-display text-2xl font-bold">{value}</dd>
                </div>
              ))}
            </dl>
            <p className="border-t border-border p-3 font-sans text-xs text-muted-foreground">
              As of {formatDateTime(stats?.as_of)}. Counts describe publication-cleared records
              only. Published coverage is not national completeness.
            </p>
          </>
        )}
      </section>
    </>
  );
}
