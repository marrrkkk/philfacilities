import { DataRow, Section } from "@/components/facility/facility-doc";
import type { AccreditationOut, HealthDetailResponse, LicenseOut } from "@/lib/api";
import { formatDate, formatNumber } from "@/lib/format";

function Licenses({ licenses }: { licenses: LicenseOut[] }) {
  return (
    <Section
      title="Licenses"
      description="Licensing data is separate from PhilHealth accreditation and from real-time operating status."
    >
      {licenses.length > 0 ? (
        <div className="table-scroll border border-border" role="region" aria-label="Licenses" tabIndex={0}>
          <table className="w-full min-w-[38rem] border-collapse text-left font-sans text-sm">
            <thead className="bg-secondary font-ui text-xs uppercase tracking-wide text-muted-foreground">
              <tr>
                <th className="border-b border-border p-3">Authority</th>
                <th className="border-b border-border p-3">License number</th>
                <th className="border-b border-border p-3">Source status</th>
                <th className="border-b border-border p-3">Valid until</th>
              </tr>
            </thead>
            <tbody>
              {licenses.map((license) => (
                <tr key={license.id}>
                  <td className="border-b border-border p-3">{license.issuing_authority}</td>
                  <td className="border-b border-border p-3">{license.license_number ?? "Unknown"}</td>
                  <td className="border-b border-border p-3">{license.source_status ?? "Unknown"}</td>
                  <td className="border-b border-border p-3">{formatDate(license.valid_until)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="font-sans text-sm text-muted-foreground">
          No license records are published for this facility.
        </p>
      )}
    </Section>
  );
}

function Accreditations({ accreditations }: { accreditations: AccreditationOut[] }) {
  return (
    <Section
      title="PhilHealth accreditation"
      description="Accreditation is a dated, authority-specific record. It is not the same claim as a DOH license or current operating availability."
    >
      {accreditations.length > 0 ? (
        <div className="table-scroll border border-border" role="region" aria-label="PhilHealth accreditation" tabIndex={0}>
          <table className="w-full min-w-[44rem] border-collapse text-left font-sans text-sm">
            <thead className="bg-secondary font-ui text-xs uppercase tracking-wide text-muted-foreground">
              <tr>
                <th className="border-b border-border p-3">Authority</th>
                <th className="border-b border-border p-3">Category</th>
                <th className="border-b border-border p-3">Beds</th>
                <th className="border-b border-border p-3">Source as of</th>
                <th className="border-b border-border p-3">Valid until</th>
                <th className="border-b border-border p-3">PDF reference</th>
              </tr>
            </thead>
            <tbody>
              {accreditations.map((row) => (
                <tr key={row.id}>
                  <td className="border-b border-border p-3">{row.authority}</td>
                  <td className="border-b border-border p-3">{row.accreditation_category ?? row.provider_category}</td>
                  <td className="border-b border-border p-3">
                    {row.bed_count !== null ? formatNumber(row.bed_count) : "Unknown"}
                  </td>
                  <td className="border-b border-border p-3">{formatDate(row.source_as_of)}</td>
                  <td className="border-b border-border p-3">{formatDate(row.valid_until)}</td>
                  <td className="border-b border-border p-3 font-mono text-xs">{row.page_reference ?? "—"}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="font-sans text-sm text-muted-foreground">
          No PhilHealth accreditation record is linked to this facility.
        </p>
      )}
    </Section>
  );
}

export function HealthProfile({ health }: { health: HealthDetailResponse }) {
  const details = health.facility.health;
  return (
    <>
      <Section
        title="Health facility profile"
        description="Registry category and capacity are source values. Do not infer real-time service availability from registry presence."
      >
        <dl>
          <DataRow label="DOH NHFR ID">{details?.doh_facility_id ?? "Not supplied"}</DataRow>
          <DataRow label="Facility major type">{details?.facility_major_type ?? "Unknown"}</DataRow>
          <DataRow label="Facility type">{details?.facility_type_detail ?? "Unknown"}</DataRow>
          <DataRow label="Facility category">{details?.facility_category ?? "Unknown"}</DataRow>
          <DataRow label="Ownership sub-classification">{details?.ownership_subclassification ?? "Unknown"}</DataRow>
          <DataRow label="Licensing status">{details?.licensing_status ?? "Unknown"}</DataRow>
          <DataRow label="Bed capacity">
            {details?.bed_capacity !== null && details?.bed_capacity !== undefined
              ? formatNumber(details.bed_capacity)
              : "Unknown"}
          </DataRow>
        </dl>
      </Section>
      <Licenses licenses={health.licenses} />
      <Accreditations accreditations={health.accreditations} />
    </>
  );
}
