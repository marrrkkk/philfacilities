import { Section } from "@/components/facility/facility-doc";
import type { AttributeAssertionOut } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

export const ASSERTION_PREVIEW_LIMIT = 50;

export function SourceClaims({ assertions }: { assertions: AttributeAssertionOut[] }) {
  return (
    <Section
      id="provenance"
      title="Field-level source claims"
      description="Each row is a claim one source record made about one canonical field. Claims can disagree; the registry does not silently merge them. This table is limited to the most recent claims."
    >
      {assertions.length > 0 ? (
        <>
          <div className="table-scroll border border-border" role="region" aria-label="Field-level source claims" tabIndex={0}>
            <table className="w-full min-w-[52rem] border-collapse text-left font-sans text-sm">
              <thead className="bg-secondary font-ui text-xs uppercase tracking-wide text-muted-foreground">
                <tr>
                  <th className="border-b border-border p-3">Field</th>
                  <th className="border-b border-border p-3">Claimed value</th>
                  <th className="border-b border-border p-3">Source</th>
                  <th className="border-b border-border p-3">Record / release</th>
                  <th className="border-b border-border p-3">Asserted</th>
                </tr>
              </thead>
              <tbody>
                {assertions.slice(0, ASSERTION_PREVIEW_LIMIT).map((claim) => (
                  <tr key={claim.id}>
                    <td className="border-b border-border p-3 font-mono text-xs">
                      {claim.attribute}
                      {claim.source_field && claim.source_field !== claim.attribute ? (
                        <span className="mt-1 block text-muted-foreground">source field: {claim.source_field}</span>
                      ) : null}
                    </td>
                    <td className="border-b border-border p-3">{claim.normalized_value ?? claim.raw_value ?? "Unknown"}</td>
                    <td className="border-b border-border p-3">
                      <span className="font-ui text-sm font-bold">{claim.source.agency}</span>
                      <span className="mt-1 block text-xs text-muted-foreground">{claim.source.dataset}</span>
                    </td>
                    <td className="border-b border-border p-3 text-xs">
                      <code>{claim.source.source_record_id}</code>
                      <span className="mt-1 block text-muted-foreground">{claim.source.release_label}</span>
                    </td>
                    <td className="border-b border-border p-3 text-xs">{formatDateTime(claim.asserted_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {assertions.length > ASSERTION_PREVIEW_LIMIT ? (
            <p className="mt-3 font-sans text-xs text-muted-foreground">
              Showing {ASSERTION_PREVIEW_LIMIT} of {assertions.length} loaded claims. Use the API assertions
              endpoint with an attribute filter for the full set.
            </p>
          ) : null}
        </>
      ) : (
        <p className="font-sans text-sm text-muted-foreground">
          No field-level claims are published for this record. The source table below still
          lists the linked source records.
        </p>
      )}
    </Section>
  );
}
