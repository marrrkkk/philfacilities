import { ATLAS_SHADES } from "@/lib/atlas-colors";

import type {
  AtlasArea,
  AtlasAreaFilter,
  AtlasIndex,
  AtlasLevel,
  AtlasSelection,
  AtlasView,
} from "./types";

export function isAtlasView(value: string | null | undefined): value is AtlasView {
  return value === "3d" || value === "2d" || value === "satellite";
}

export function atlasSelectionLevel(selection: AtlasSelection): AtlasLevel {
  if (selection.barangay) return "barangay";
  if (selection.municipality) return "municipality";
  if (selection.province) return "province";
  if (selection.region) return "region";
  return "country";
}

/**
 * A hand-written URL may omit a parent code or carry a code from another
 * geography release. Repair it so the map never points at an absent boundary.
 */
export function repairAtlasSelection(
  input: AtlasSelection,
  index: AtlasIndex | null,
): AtlasSelection {
  if (!index) return input;
  let { region, province, municipality, barangay } = input;

  if (region && !index.regions.some((item) => item.id === region)) {
    region = null;
    province = null;
    municipality = null;
    barangay = null;
  }
  if (province && !index.provinces.some((item) => item.id === province)) {
    province = null;
    municipality = null;
    barangay = null;
  }
  if (municipality && !index.municipalities.some((item) => item.id === municipality)) {
    municipality = null;
    barangay = null;
  }
  if (!municipality) {
    barangay = null;
  }
  if (municipality) {
    const area = index.municipalities.find((item) => item.id === municipality);
    province = area?.parent ?? province;
  }
  if (province) {
    const area = index.provinces.find((item) => item.id === province);
    region = area?.parent ?? region;
  }
  return { region, province, municipality, barangay };
}

export function toPsgc10(id: string): string {
  return id.length === 9 ? `0${id}` : id;
}

/** The API uses 10-digit PSGC codes; the atlas boundary files use 9 digits. */
export function atlasIdFromPsgc(code: string | null | undefined): string | null {
  const value = code?.trim();
  if (!value) return null;
  return value.length === 10 && value.startsWith("0") ? value.slice(1) : value;
}

export function psgcFromAtlasId(id: string | null | undefined): string | null {
  return id ? toPsgc10(id) : null;
}

export function isAtlasLevel(value: string | null | undefined): value is AtlasLevel {
  return (
    value === "country" ||
    value === "region" ||
    value === "province" ||
    value === "municipality" ||
    value === "barangay"
  );
}

export function levelLabel(level: AtlasLevel): string {
  switch (level) {
    case "country":
      return "National";
    case "region":
      return "Region";
    case "province":
      return "Province";
    case "municipality":
      return "City / municipality";
    case "barangay":
      return "Barangay";
  }
}

export function childLevel(level: AtlasLevel): Exclude<AtlasLevel, "country"> | null {
  if (level === "country") return "region";
  if (level === "region") return "province";
  if (level === "province") return "municipality";
  if (level === "municipality") return "barangay";
  return null;
}

export function childListLabel(level: AtlasLevel): string {
  switch (level) {
    case "country":
      return "Regions";
    case "region":
      return "Provinces & districts";
    case "province":
      return "Cities & municipalities";
    case "municipality":
    case "barangay":
      return "Barangays";
  }
}

export function childrenOf(index: AtlasIndex, level: AtlasLevel, areaId?: string): AtlasArea[] {
  if (level === "country") return index.regions;
  if (level === "region") return index.provinces.filter((item) => item.parent === areaId);
  if (level === "province") return index.municipalities.filter((item) => item.parent === areaId);
  return [];
}

export function findArea(
  index: AtlasIndex,
  level: Exclude<AtlasLevel, "country">,
  id: string,
): AtlasArea | undefined {
  if (level === "region") return index.regions.find((item) => item.id === id);
  if (level === "province") return index.provinces.find((item) => item.id === id);
  return index.municipalities.find((item) => item.id === id);
}

export function areaBbox(area: AtlasArea | null): [number, number, number, number] {
  return area?.b ?? [116.4, 4.4, 126.7, 21.3];
}

export function areaFilter(
  level: AtlasLevel,
  ids: {
    region?: string | null;
    province?: string | null;
    municipality?: string | null;
    barangay?: string | null;
  },
): AtlasAreaFilter {
  if (level === "barangay" && ids.barangay) {
    return { barangay_code: toPsgc10(ids.barangay) };
  }
  if (level === "municipality" && ids.municipality) {
    return { municipality_code: toPsgc10(ids.municipality) };
  }
  if (level === "province" && ids.province) {
    return { province_code: toPsgc10(ids.province) };
  }
  if (level === "region" && ids.region) {
    return { region_code: toPsgc10(ids.region) };
  }
  return {};
}

export function zoomForLevel(level: AtlasLevel): number {
  switch (level) {
    case "country":
      return 5;
    case "region":
      return 7;
    case "province":
      return 9;
    case "municipality":
      return 11;
    case "barangay":
      return 13;
  }
}

export function shortAreaName(name: string): string {
  return name
    .replace(/\s*\(Not a Province\)/i, "")
    .replace(/^Region\s+[IVXLC-]+[AB]?\s*\((.+)\)$/i, "$1")
    .replace(/^.+\(([A-Z]{2,6})\)$/i, "$1")
    .replace(/^NCR, City of Manila, First District/i, "Manila")
    .replace(/^NCR, (\w+) District/i, "NCR $1")
    .replace(/^City of /i, "")
    .replace(/\s+Region$/i, "");
}

/** Reference atlas tint for a boundary, keyed by position and id length. */
export function atlasShade(id: string, index: number): string {
  return ATLAS_SHADES[(7 * index + id.length) % ATLAS_SHADES.length];
}
