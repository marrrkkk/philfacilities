import { Section } from "@/components/facility/facility-doc";
import type { AttributeAssertionOut } from "@/lib/api";
import { formatDateTime } from "@/lib/format";

const ASSERTION_PREVIEW_LIMIT = 50;

export function SourceClaims({ assertions }: { assertions: AttributeAssertionOut[] }) {
  return (
    <Section
      id="provenance"
      title="Field-level source claims"
      description="Each row is a claim one source record made about one canonical field. Claims can disagree; the registry does not silently merge them. This table is limited to the most recent claims."
    >
      {assertions.length > 0 ? (
        <>
          <div className="table-scroll" role="region" aria-label="Field-level source claims" tabIndex={0}>
            <table className="w-full min-w-[52rem]">
              <thead>
                <tr>
                  <th scope="col">Field</th>
                  <th scope="col">Claimed value</th>
                  <th scope="col">Source</th>
                  <th scope="col">Record / release</th>
                  <th scope="col">Asserted</th>
                </tr>
              </thead>
              <tbody>
                {assertions.slice(0, ASSERTION_PREVIEW_LIMIT).map((claim) => (
                  <tr key={claim.id}>
                    <td className="font-mono">
                      {claim.attribute}
                      {claim.source_field && claim.source_field !== claim.attribute ? (
                        <span className="mt-[5px] block font-sans text-base leading-[20px] text-[#484949]">source field: {claim.source_field}</span>
                      ) : null}
                    </td>
                    <td >{claim.normalized_value ?? claim.raw_value ?? "Unknown"}</td>
                    <td >
                      <span className="font-sans font-bold">{claim.source.agency}</span>
                      <span className="mt-[5px] block font-sans text-base leading-[20px] text-[#484949]">{claim.source.dataset}</span>
                    </td>
                    <td >
                      <code>{claim.source.source_record_id}</code>
                      <span className="mt-[5px] block font-sans text-base leading-[20px] text-[#484949]">{claim.source.release_label}</span>
                    </td>
                    <td >{formatDateTime(claim.asserted_at)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
          {assertions.length > ASSERTION_PREVIEW_LIMIT ? (
            <p className="mb-0 mt-[15px] font-sans text-base leading-[20px] text-[#484949]">
              Showing {ASSERTION_PREVIEW_LIMIT} of {assertions.length} loaded claims. Use the API assertions
              endpoint with an attribute filter for the full set.
            </p>
          ) : null}
        </>
      ) : (
        <p className="mb-0 font-sans text-[19px] leading-[25px] text-[#484949]">
          No field-level claims are published for this record. The source table below still
          lists the linked source records.
        </p>
      )}
    </Section>
  );
}
