import { Section } from "@/components/facility/facility-doc";
import type { ChangeListResponse } from "@/lib/api";
import { formatDateTime, titleCase } from "@/lib/format";

type ChangeEvent = ChangeListResponse["items"][number];

export function RecordHistory({ changes }: { changes: ChangeListResponse | null }) {
  const events = changes?.items ?? [];
  return (
    <Section
      id="history"
      title="Canonical record history"
      description="Only measured changes to the PhilFacilities record are shown. Source agency updates are represented by new releases, not this timeline."
    >
      {events.length > 0 ? (
        <ol className="m-0 list-none p-0">
          {events.map((event: ChangeEvent) => (
            <li key={event.id} className="border-b border-[#cecece] py-[15px] last:border-b-0">
              <p className="mb-0 font-sans text-[19px] font-bold leading-[25px]">{titleCase(event.change_type)}</p>
              <p className="mb-0 mt-[5px] font-sans text-base leading-[20px] text-[#484949]">
                {formatDateTime(event.changed_at)} · {event.changed_by}
              </p>
              {event.attribute_name ? (
                <p className="mb-0 mt-[5px] font-sans text-[19px] leading-[25px]">
                  {event.attribute_name}: {JSON.stringify(event.old_value)} →{" "}
                  {JSON.stringify(event.new_value)}
                </p>
              ) : (
                <pre className="mb-0 mt-[10px] overflow-x-auto border-l-[10px] border-[#cecece] bg-[#f3f3f3] p-[15px] font-mono text-base leading-[25px]" tabIndex={0} aria-label="Change event value">
                  {JSON.stringify(event.new_value, null, 2)}
                </pre>
              )}
            </li>
          ))}
        </ol>
      ) : (
        <p className="mb-0 font-sans text-[19px] leading-[25px] text-[#484949]">No history events are available for this record.</p>
      )}
    </Section>
  );
}
