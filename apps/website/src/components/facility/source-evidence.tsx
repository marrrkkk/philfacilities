import Link from "next/link";

import { Section } from "@/components/facility/facility-doc";
import type { SourceEvidence } from "@/lib/api";
import { formatDate, formatDateTime, titleCase } from "@/lib/format";

export function SourceEvidenceTable({ sources }: { sources: SourceEvidence[] }) {
  return (
    <Section
      id="sources"
      title="Where this information comes from"
      description="Source publication time, reference period, retrieval time, and processing time are distinct. The canonical record's updated time is not an agency update."
    >
      <div className="table-scroll border border-border" role="region" aria-label="Source evidence" tabIndex={0}>
        <table className="w-full min-w-[56rem] border-collapse text-left font-sans text-sm">
          <thead className="bg-secondary font-ui text-xs uppercase tracking-wide text-muted-foreground">
            <tr>
              <th className="border-b border-border p-3">Agency / dataset</th>
              <th className="border-b border-border p-3">Source record</th>
              <th className="border-b border-border p-3">Release</th>
              <th className="border-b border-border p-3">Reference period</th>
              <th className="border-b border-border p-3">Published</th>
              <th className="border-b border-border p-3">Retrieved</th>
              <th className="border-b border-border p-3">Rights</th>
              <th className="border-b border-border p-3">Match</th>
            </tr>
          </thead>
          <tbody>
            {sources.map((source) => (
              <tr key={source.id}>
                <td className="border-b border-border p-3">
                  <span className="font-ui text-sm font-bold">{source.agency}</span>
                  <span className="mt-1 block text-xs text-muted-foreground">
                    <Link href={`/data/${source.dataset_slug}`} className="underline">{source.dataset}</Link>
                    {source.is_synthetic ? " · Synthetic fixture" : ""}
                  </span>
                </td>
                <td className="border-b border-border p-3">
                  <code className="text-xs">{source.source_record_id}</code>
                  <span className="mt-1 block text-xs text-muted-foreground">{source.row_reference}</span>
                </td>
                <td className="border-b border-border p-3 text-xs">{source.release_label}</td>
                <td className="border-b border-border p-3 text-xs">
                  {formatDate(source.reference_period_start)} – {formatDate(source.reference_period_end)}
                </td>
                <td className="border-b border-border p-3 text-xs">{formatDateTime(source.source_published_at)}</td>
                <td className="border-b border-border p-3 text-xs">{formatDateTime(source.retrieved_at)}</td>
                <td className="border-b border-border p-3 text-xs">
                  {titleCase(source.rights_status)}
                  <span className="mt-1 block text-muted-foreground">Publication: {titleCase(source.publication_status)}</span>
                  {source.attribution_text ? (
                    <span className="mt-1 block text-muted-foreground">{source.attribution_text}</span>
                  ) : null}
                </td>
                <td className="border-b border-border p-3 text-xs">
                  {titleCase(source.match_status)}
                  <span className="mt-1 block text-muted-foreground">
                    {source.match_method} · {Math.round(source.match_confidence * 100)}%
                  </span>
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      </div>
    </Section>
  );
}
