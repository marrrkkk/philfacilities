"use client";

import Link from "next/link";

import { DataRow, Section } from "@/components/facility/facility-doc";
import { CompareToggle } from "@/components/facility/compare-toggle";
import { SaveFacilityButton } from "@/components/facility/save-facility-button";
import type { FacilityDetail, HealthDetailResponse } from "@/lib/api";
import {
  accreditationSummary,
  bedCapacitySource,
  directionsUrl,
  publishedPhones,
  telHref,
} from "@/lib/before-you-go";
import { formatDate, formatNumber, PRECISION_LABELS } from "@/lib/format";
import { t } from "@/lib/i18n";
import { useLocale } from "@/lib/use-locale";

/**
 * Action summary at the top of a health profile: what a visitor needs
 * before travelling. Every value is a published source value labelled
 * with its source; nothing here confirms the facility is open today.
 */
export function BeforeYouGo({
  facility,
  health,
}: {
  facility: FacilityDetail;
  health: HealthDetailResponse;
}) {
  const locale = useLocale();
  const geography = facility.geography;
  const place = [geography.barangay_name, geography.municipality_name, geography.province_name, geography.region_name]
    .filter(Boolean)
    .join(", ");
  const phones = publishedPhones(health.accreditations);
  const beds = bedCapacitySource(
    facility.health?.bed_capacity,
    health.accreditations.find((row) => row.bed_count != null)?.bed_count,
  );
  const directionHref = directionsUrl(
    facility.location.latitude,
    facility.location.longitude,
    facility.location.precision,
  );
  const precisionLabel =
    PRECISION_LABELS[facility.location.precision] ?? facility.location.precision;
  const coverage = accreditationSummary(health.accreditations);
  const accreditationAsOf = coverage
    .map((entry) => entry.sourceAsOf)
    .filter((v): v is string => Boolean(v))
    .sort()
    .at(-1);

  return (
    <Section
      title={t(locale, "before_you_go")}
      description="This is a registry record linked to published sources. It does not confirm the facility is open or that a service is available today — call ahead."
    >
      <div className="mb-[20px] flex flex-wrap gap-[10px]">
        <SaveFacilityButton facility={facility} />
        <CompareToggle facilityId={facility.id} displayName={facility.display_name} />
        <Link href="/saved" className="px-[4px] py-[6px] font-sans text-[19px] leading-[25px]">
          View saved facilities
        </Link>
      </div>
      <dl className="grid gap-x-[60px] lg:grid-cols-2">
        <DataRow label="Address (source text)">
          {facility.location.address_text ?? "Not supplied"}
          {place ? <span className="block text-[#484949]">{place}</span> : null}
        </DataRow>
        <DataRow label="Phone">
          {phones.length ? (
            <ul className="m-0 list-none p-0">
              {phones.map((phone) => (
                <li key={phone.phone}>
                  <a href={telHref(phone.phone) ?? undefined} className="font-bold">
                    {phone.phone}
                  </a>{" "}
                  <span className="text-[#484949]">
                    (PhilHealth accreditation record{phone.sourceAsOf ? `, as of ${formatDate(phone.sourceAsOf)}` : ""})
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            "No phone published in the linked accreditation records"
          )}
        </DataRow>
        <DataRow label="Bed capacity">
          {beds
            ? `${formatNumber(beds.value)} (${beds.source}${
                beds.source === "PhilHealth accreditation" && accreditationAsOf
                  ? `, as of ${formatDate(accreditationAsOf)}`
                  : ""
              })`
            : "Not recorded"}
        </DataRow>
        <DataRow label="Accreditation">
          {coverage.length ? (
            <ul className="m-0 list-none p-0">
              {coverage.map((entry) => (
                <li key={entry.authority}>
                  {entry.authority}
                  <span className="text-[#484949]">
                    {" "}
                    (record as of {entry.sourceAsOf ? formatDate(entry.sourceAsOf) : "unknown date"}
                    {entry.validUntil ? `; valid to ${formatDate(entry.validUntil)}` : "; no end date recorded"})
                  </span>
                </li>
              ))}
            </ul>
          ) : (
            "No accreditation record linked to this facility"
          )}
        </DataRow>
        <DataRow label="Recorded location">
          {facility.location.latitude != null && facility.location.longitude != null ? (
            <>
              {precisionLabel} ({facility.location.latitude}, {facility.location.longitude})
            </>
          ) : (
            "Coordinates not recorded"
          )}
        </DataRow>
        <DataRow label="Directions">
          {directionHref ? (
            <a href={directionHref} target="_blank" rel="noreferrer" className="font-bold">
              Get directions to the recorded point
            </a>
          ) : (
            "No directions: this record has no point with known precision"
          )}
          <span className="block text-[#484949]">
            Directions lead to the recorded point, whose precision is shown above — not
            necessarily a building entrance.
          </span>
        </DataRow>
      </dl>
    </Section>
  );
}
