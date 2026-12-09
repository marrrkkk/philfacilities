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
        <ol className="border-l-2 border-border pl-5">
          {events.map((event: ChangeEvent) => (
            <li key={event.id} className="relative pb-6 last:pb-0">
              <span aria-hidden="true" className="absolute -left-[1.7rem] top-1.5 size-3 border-2 border-white bg-primary" />
              <p className="font-ui text-sm font-bold">{titleCase(event.change_type)}</p>
              <p className="mt-1 font-sans text-xs text-muted-foreground">
                {formatDateTime(event.changed_at)} · {event.changed_by}
              </p>
              {event.attribute_name ? (
                <p className="mt-1 font-sans text-sm">
                  {event.attribute_name}: {JSON.stringify(event.old_value)} →{" "}
                  {JSON.stringify(event.new_value)}
                </p>
              ) : (
                <pre className="mt-2 overflow-x-auto border border-border bg-secondary p-2 font-mono text-xs" tabIndex={0} aria-label="Change event value">
                  {JSON.stringify(event.new_value, null, 2)}
                </pre>
              )}
            </li>
          ))}
        </ol>
      ) : (
        <p className="font-sans text-sm text-muted-foreground">No history events are available for this record.</p>
      )}
    </Section>
  );
}
