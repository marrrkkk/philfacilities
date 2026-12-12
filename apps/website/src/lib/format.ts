const dateFormatter = new Intl.DateTimeFormat("en-PH", {
  year: "numeric",
  month: "short",
  day: "numeric",
  timeZone: "Asia/Manila",
});

const dateTimeFormatter = new Intl.DateTimeFormat("en-PH", {
  year: "numeric",
  month: "short",
  day: "numeric",
  hour: "2-digit",
  minute: "2-digit",
  timeZone: "Asia/Manila",
  timeZoneName: "short",
});

export function formatDate(value: string | null | undefined): string {
  if (!value) return "Unknown";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return dateFormatter.format(date);
}

export function formatDateTime(value: string | null | undefined): string {
  if (!value) return "Unknown";
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return value;
  return dateTimeFormatter.format(date);
}

export function formatNumber(value: number | null | undefined): string {
  if (value === null || value === undefined) return "Unknown";
  return new Intl.NumberFormat("en-PH").format(value);
}

/** Human-readable size from the release's recorded byte count; never inferred. */
export function formatFileSize(bytes: number | null | undefined): string {
  if (bytes === null || bytes === undefined || !Number.isFinite(bytes)) return "Unknown";
  if (bytes < 1024) return `${bytes} B`;
  const units = ["KB", "MB", "GB", "TB"];
  let value = bytes / 1024;
  let index = 0;
  while (value >= 1024 && index < units.length - 1) {
    value /= 1024;
    index += 1;
  }
  return `${value.toFixed(value >= 100 ? 0 : 1)} ${units[index]}`;
}

export function titleCase(value: string | null | undefined): string {
  if (!value) return "Unknown";
  return value
    .replaceAll("_", " ")
    .split(" ")
    .map((word) =>
      word.length > 1 && word === word.toUpperCase()
        ? word.charAt(0).toUpperCase() + word.slice(1).toLowerCase()
        : word.replace(/\b\w/g, (character) => character.toUpperCase()),
    )
    .join(" ");
}

export const PRECISION_LABELS: Record<string, string> = {
  gps_verified: "GPS verified",
  field_verified: "Field verified",
  source_gps: "Source GPS",
  map_geocoded: "Map geocoded",
  barangay_centroid: "Barangay centroid",
  unknown: "Unknown precision",
};

const COVERAGE_SCOPE_LABELS: Record<string, string> = {
  NATIONAL_OFFICIAL_INVENTORY: "National official inventory",
  NATIONAL_PARTIAL: "National, partial",
  REGIONAL: "Regional",
  PARTICIPATING_LGUS: "Participating LGUs",
  SELECTED_LGUS: "Selected LGUs",
  SINGLE_LGU: "Single LGU",
  DIRECTORY_SUBSET: "Directory subset",
  DISCOVERY_LAYER: "Discovery layer",
  UNKNOWN_COVERAGE: "Unknown coverage",
};

export function coverageScopeLabel(value: string | null | undefined): string {
  if (!value) return "Coverage not stated";
  return COVERAGE_SCOPE_LABELS[value] ?? titleCase(value);
}

export function ingestionRunTone(
  status: string | null | undefined,
): "success" | "warning" | "danger" | "muted" {
  if (status === "published" || status === "succeeded") return "success";
  if (status === "failed") return "danger";
  if (status === "skipped_duplicate") return "muted";
  return "warning";
}

export const PRECISION_DESCRIPTIONS: Record<string, string> = {
  gps_verified: "Coordinates were verified in the field by the source agency.",
  field_verified: "Coordinates were checked on the ground during source collection.",
  source_gps: "The source supplied GPS coordinates; independent verification is not implied.",
  map_geocoded: "The source geocoded an address; this is not a building-level survey.",
  barangay_centroid: "The point represents a barangay area, not a specific building.",
  unknown: "No usable coordinate precision is known. Do not treat any point as exact.",
};

export function isPreciseLocation(precision: string | null | undefined): boolean {
  return ["gps_verified", "field_verified", "source_gps", "map_geocoded"].includes(
    precision ?? "",
  );
}

type SourceRefLike = {
  agency_code: string;
  dataset_slug: string;
  source_record_id: string;
};

/** The agency-issued identifier alone, for profile field rows. */
export function registryCode(ref: SourceRefLike): string {
  const key = ref.source_record_id;
  if (ref.agency_code === "ched") return key.split(":")[2] || key;
  if (ref.agency_code === "deped") return key.split(":")[0];
  return key;
}

/** Compact registry identity for a source record, for list results. */
export function formatSourceRef(ref: SourceRefLike): string {
  const key = ref.source_record_id;
  if (ref.agency_code === "ched") {
    const code = key.split(":")[2];
    return code ? `CHED ${code}` : "CHED";
  }
  if (ref.agency_code === "deped") return `DepEd ${key.split(":")[0]}`;
  if (/^(way|node|relation)\//.test(key)) return `OSM ${key}`;
  return `${titleCase(ref.agency_code)} ${key}`;
}

export const INCLUSION_CLASS_LABELS: Record<string, string> = {
  GOVERNMENT_FACILITY: "Government facility",
  PRIVATE_PUBLIC_SERVICE_PROVIDER: "Private public-service provider",
  PUBLIC_ACCESS_VENUE: "Public-access venue",
  DISCOVERY_CANDIDATE: "Unclassified record",
};
