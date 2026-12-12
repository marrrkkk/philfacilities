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
        <div className="table-scroll" role="region" aria-label="Licenses" tabIndex={0}>
          <table className="w-full min-w-[38rem]">
            <thead>
              <tr>
                <th scope="col">Authority</th>
                <th scope="col">License number</th>
                <th scope="col">Source status</th>
                <th scope="col">Valid until</th>
              </tr>
            </thead>
            <tbody>
              {licenses.map((license) => (
                <tr key={license.id}>
                  <td >{license.issuing_authority}</td>
                  <td >{license.license_number ?? "Unknown"}</td>
                  <td >{license.source_status ?? "Unknown"}</td>
                  <td >{formatDate(license.valid_until)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="mb-0 font-sans text-[19px] leading-[25px] text-[#484949]">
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
        <div className="table-scroll" role="region" aria-label="PhilHealth accreditation" tabIndex={0}>
          <table className="w-full min-w-[44rem]">
            <thead>
              <tr>
                <th scope="col">Authority</th>
                <th scope="col">Category</th>
                <th scope="col">Beds</th>
                <th scope="col">Source as of</th>
                <th scope="col">Valid until</th>
                <th scope="col">PDF reference</th>
              </tr>
            </thead>
            <tbody>
              {accreditations.map((row) => (
                <tr key={row.id}>
                  <td >{row.authority}</td>
                  <td >{row.accreditation_category ?? row.provider_category}</td>
                  <td >
                    {row.bed_count !== null ? formatNumber(row.bed_count) : "Unknown"}
                  </td>
                  <td >{formatDate(row.source_as_of)}</td>
                  <td >{formatDate(row.valid_until)}</td>
                  <td><code>{row.page_reference ?? "—"}</code></td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      ) : (
        <p className="mb-0 font-sans text-[19px] leading-[25px] text-[#484949]">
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
        <dl className="grid gap-x-[60px] lg:grid-cols-2">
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
