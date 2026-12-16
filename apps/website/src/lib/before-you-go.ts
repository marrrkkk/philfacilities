/**
 * Pure helpers for the health-profile "Before you go" panel. Kept free of
 * React/DOM so the safety rules (no directions for unknown-precision
 * points, no invented phones/beds) are unit-testable in isolation.
 */

export function directionsUrl(
  latitude: number | null | undefined,
  longitude: number | null | undefined,
  precision: string | null | undefined,
): string | null {
  if (latitude == null || longitude == null || !precision || precision === "unknown") {
    return null;
  }
  return `https://www.openstreetmap.org/directions?to=${encodeURIComponent(`${latitude},${longitude}`)}`;
}

export function telHref(phone: string | null | undefined): string | null {
  if (!phone) return null;
  const cleaned = phone.replace(/\s+/g, "");
  const digits = cleaned.replace(/\D/g, "");
  if (digits.length < 7) return null;
  return `tel:${cleaned}`;
}

export interface PublishedPhone {
  phone: string;
  sourceAsOf: string | null;
}

interface PhoneRow {
  telephone?: string | null;
  source_as_of?: string | null;
}

/** Dedupe accreditation telephones by their tel:-normalised form, first wins. */
export function publishedPhones(rows: readonly PhoneRow[]): PublishedPhone[] {
  const seen = new Set<string>();
  const phones: PublishedPhone[] = [];
  for (const row of rows) {
    const href = telHref(row.telephone);
    if (!href || seen.has(href)) continue;
    seen.add(href);
    phones.push({ phone: row.telephone!.trim(), sourceAsOf: row.source_as_of ?? null });
  }
  return phones;
}

export interface AccreditationSummaryEntry {
  authority: string;
  sourceAsOf: string | null;
  validUntil: string | null;
}

interface AccreditationRow {
  authority?: string | null;
  source_as_of?: string | null;
  valid_until?: string | null;
}

/**
 * Group accreditation rows by authority with the latest as-of and validity
 * dates, so the panel can date-stamp accreditation claims instead of
 * presenting authorities bare. ISO dates compare lexicographically.
 */
export function accreditationSummary(rows: readonly AccreditationRow[]): AccreditationSummaryEntry[] {
  const byAuthority = new Map<string, AccreditationSummaryEntry>();
  for (const row of rows) {
    const authority = row.authority?.trim();
    if (!authority) continue;
    const current = byAuthority.get(authority) ?? {
      authority,
      sourceAsOf: null,
      validUntil: null,
    };
    if (row.source_as_of && (!current.sourceAsOf || row.source_as_of > current.sourceAsOf)) {
      current.sourceAsOf = row.source_as_of;
    }
    if (row.valid_until && (!current.validUntil || row.valid_until > current.validUntil)) {
      current.validUntil = row.valid_until;
    }
    byAuthority.set(authority, current);
  }
  return [...byAuthority.values()].sort((a, b) => a.authority.localeCompare(b.authority));
}

export function bedCapacitySource(
  healthBedCapacity: number | null | undefined,
  accreditationBedCount: number | null | undefined,
): { value: number; source: string } | null {
  if (healthBedCapacity != null) return { value: healthBedCapacity, source: "health profile" };
  if (accreditationBedCount != null) {
    return { value: accreditationBedCount, source: "PhilHealth accreditation" };
  }
  return null;
}
