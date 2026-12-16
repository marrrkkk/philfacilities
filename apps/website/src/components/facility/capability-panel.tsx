import { capabilityStates } from "@/lib/health-services";

/**
 * ADR 0017 capability states for one health facility, derived from its
 * published `facility_type_detail`. Only "Available" and "Not recorded"
 * exist in v1: no audited source states absence, so this panel never
 * claims a service is unavailable.
 */
export function CapabilityPanel({ facilityTypeDetail }: { facilityTypeDetail: string | null | undefined }) {
  const states = capabilityStates(facilityTypeDetail);
  return (
    <section aria-labelledby="health-capabilities-title" className="scroll-mt-24 border-t border-[#cecece] pt-[30px]">
      <h2 id="health-capabilities-title" className="mb-[15px] font-sans text-[24px] font-bold leading-[30px]">
        Health capabilities
      </h2>
      <p className="mb-[15px] max-w-3xl font-sans text-[19px] leading-[25px]">
        Lists what the published sources record — including a plain “Not recorded” where no
        source states the service — so you do not waste a trip. “Not recorded” does not mean
        the facility does not offer it; call ahead to confirm.
      </p>
      <div className="mt-5">
        <ul className="m-0 max-w-3xl list-none p-0">
          {states.map((entry) => (
            <li
              key={entry.code}
              className="flex flex-wrap items-baseline justify-between gap-x-[20px] gap-y-[5px] border-b border-[#cecece] py-[10px] font-sans text-[19px] leading-[25px]"
            >
              <span>{entry.label}</span>
              {entry.state === "available" ? (
                <span>
                  <strong>Available</strong>{" "}
                  <span className="text-[#484949]">
                    (stated by the published facility type in this record: “{facilityTypeDetail}” — see
                    Source evidence below)
                  </span>
                </span>
              ) : (
                <span className="text-[#484949]">Not recorded</span>
              )}
            </li>
          ))}
        </ul>
      </div>
    </section>
  );
}
