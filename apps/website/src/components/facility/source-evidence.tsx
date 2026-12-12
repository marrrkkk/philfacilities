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
      <div className="table-scroll" role="region" aria-label="Source evidence" tabIndex={0}>
        <table className="w-full min-w-[56rem]">
          <thead>
            <tr>
              <th scope="col">Agency / dataset</th>
              <th scope="col">Source record</th>
              <th scope="col">Release</th>
              <th scope="col">Reference period</th>
              <th scope="col">Published</th>
              <th scope="col">Retrieved</th>
              <th scope="col">Rights</th>
              <th scope="col">Match</th>
            </tr>
          </thead>
          <tbody>
            {sources.map((source) => (
              <tr key={source.id}>
                <td >
                  <span className="font-sans font-bold">{source.agency}</span>
                  <span className="mt-[5px] block font-sans text-base leading-[20px] text-[#484949]">
                    <Link href={`/data/${source.dataset_slug}`} className="underline">{source.dataset}</Link>
                    {source.is_synthetic ? " · Synthetic fixture" : ""}
                  </span>
                </td>
                <td >
                  <code>{source.source_record_id}</code>
                  <span className="mt-[5px] block font-sans text-base leading-[20px] text-[#484949]">{source.row_reference}</span>
                </td>
                <td >{source.release_label}</td>
                <td >
                  {formatDate(source.reference_period_start)} – {formatDate(source.reference_period_end)}
                </td>
                <td >{formatDateTime(source.source_published_at)}</td>
                <td >{formatDateTime(source.retrieved_at)}</td>
                <td >
                  {titleCase(source.rights_status)}
                  <span className="mt-[5px] block font-sans text-base leading-[20px] text-[#484949]">Publication: {titleCase(source.publication_status)}</span>
                  {source.attribution_text ? (
                    <span className="mt-[5px] block font-sans text-base leading-[20px] text-[#484949]">{source.attribution_text}</span>
                  ) : null}
                </td>
                <td >
                  {titleCase(source.match_status)}
                  <span className="mt-[5px] block font-sans text-base leading-[20px] text-[#484949]">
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
