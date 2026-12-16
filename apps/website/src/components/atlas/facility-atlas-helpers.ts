import type { FacilityMapPointsResponse } from "@/lib/api";
import {
  ATLAS_FILTER_KEYS,
  isAtlasView,
  shortAreaName,
  type AtlasFacilityFilters,
  type AtlasFeatureCollection,
  type AtlasArea,
  type AtlasIndex,
  type AtlasLevel,
  type AtlasMarker,
  type AtlasSelection,
  type AtlasView,
} from "@/lib/atlas";
import { markerColor } from "@/lib/atlas-colors";
import { PRECISION_LABELS, titleCase } from "@/lib/format";
import type { TermLabels } from "@/lib/taxonomy";

export type Selection = AtlasSelection;

export type AtlasFacility = {
  id: string;
  slug?: string | null;
  name?: string;
  display_name?: string;
  facility_type: string;
  location?: {
    latitude?: number | null;
    longitude?: number | null;
    precision?: string;
    address_text?: string | null;
  };
  geography?: {
    municipality_name?: string | null;
    province_name?: string | null;
    region_name?: string | null;
  };
  source_count?: number;
};

export type SelectedFacility = {
  id: string;
  name: string;
  slug?: string | null;
  facilityType: string;
  precision?: string;
  place?: string | null;
};

export type CategoryCount = {
  type: string;
  count: number;
};

export type CompactList = {
  items: AtlasFacility[];
  total: number;
};

// The atlas queries a fixed set of categories in this order. Labels and marker
// colours come from the taxonomy response and the map palette, not from here.
export const CATEGORY_ORDER = [
  "school",
  "health_facility",
  "government_office",
  "emergency_facility",
  "library",
  "public_market",
  "public_space",
  "transport_facility",
  "social_welfare_facility",
];

export const LEVEL_NUMBER: Record<AtlasLevel, number> = {
  country: 1,
  region: 2,
  province: 3,
  municipality: 4,
  barangay: 5,
};

const EMPTY_SELECTION: Selection = {
  region: null,
  province: null,
  municipality: null,
  barangay: null,
};

const URL_STATE_KEYS = [
  "r",
  "p",
  "m",
  "b",
  "view",
  "region_code",
  "province_code",
  "municipality_code",
  "barangay_code",
];

function cleanName(name: string): string {
  return name.replace(/\s*\(Not a Province\)/i, "");
}

export function markersFromMapData(mapData: FacilityMapPointsResponse | null): AtlasMarker[] {
  if (!mapData) return [];
  if (mapData.mode === "points") {
    return (mapData.points ?? []).map((point) => ({
      kind: "point",
      id: point.id,
      slug: point.slug ?? null,
      name: point.name,
      facilityType: point.facility_type,
      precision: point.precision,
      latitude: point.latitude,
      longitude: point.longitude,
    }));
  }
  return (mapData.clusters ?? []).map((cluster, position) => ({
    kind: "cluster",
    id: `cluster-${position}`,
    count: cluster.count,
    label: cluster.label,
    latitude: cluster.latitude,
    longitude: cluster.longitude,
  }));
}

export function parseSelection(): Selection {
  if (typeof window === "undefined") return { ...EMPTY_SELECTION };
  const params = new URLSearchParams(window.location.search);
  return {
    region: params.get("r"),
    province: params.get("p"),
    municipality: params.get("m"),
    barangay: params.get("b"),
  };
}

export function parseView(): AtlasView {
  if (typeof window === "undefined") return "2d";
  const value = new URLSearchParams(window.location.search).get("view");
  return isAtlasView(value) ? value : "2d";
}

export function parseFilters(): AtlasFacilityFilters {
  if (typeof window === "undefined") return {};
  const params = new URLSearchParams(window.location.search);
  const next: AtlasFacilityFilters = {};
  for (const key of ATLAS_FILTER_KEYS) {
    const value = params.get(key);
    if (value) next[key] = value;
  }
  return next;
}

export function urlFor(selection: Selection, view: AtlasView): string {
  const params = new URLSearchParams(window.location.search);
  // Atlas ids (`r`/`p`/`m`/`b`) are authoritative. Drop the directory's
  // 10-digit aliases so moving up a level cannot leave a stale province behind.
  for (const key of URL_STATE_KEYS) params.delete(key);
  if (selection.region) params.set("r", selection.region);
  if (selection.province) params.set("p", selection.province);
  if (selection.municipality) params.set("m", selection.municipality);
  if (selection.barangay) params.set("b", selection.barangay);
  if (view === "satellite") params.set("view", view);
  const search = params.toString();
  return `${window.location.pathname}${search ? `?${search}` : ""}`;
}

export function categoryLabel(labels: TermLabels, type: string): string {
  return labels[type] ?? titleCase(type);
}

export function categoryColor(type: string): string {
  return markerColor(type);
}

export function facilityName(item: AtlasFacility): string {
  return item.name ?? item.display_name ?? "Unnamed facility";
}

export function facilityPlace(item: AtlasFacility): string | null {
  return (
    item.geography?.municipality_name ??
    item.geography?.province_name ??
    item.geography?.region_name ??
    item.location?.address_text ??
    null
  );
}

export function filterLabels(filters: AtlasFacilityFilters, labels: TermLabels): string[] {
  const result: string[] = [];
  if (filters.q) result.push(`Search: ${filters.q}`);
  if (filters.type) result.push(categoryLabel(labels, filters.type));
  if (filters.subtype) result.push(`Subtype: ${titleCase(filters.subtype)}`);
  if (filters.capability) result.push(`Capability: ${titleCase(filters.capability)}`);
  if (filters.location_precision) {
    result.push(
      `Location: ${
        PRECISION_LABELS[filters.location_precision] ?? titleCase(filters.location_precision)
      }`,
    );
  }
  if (filters.updated_since) result.push(`Updated since ${filters.updated_since}`);
  if (filters.source) result.push(`Source: ${filters.source}`);
  if (filters.inclusion_class) result.push(titleCase(filters.inclusion_class));
  if (filters.ownership_type) result.push(titleCase(filters.ownership_type));
  if (filters.facility_kind) result.push(titleCase(filters.facility_kind));
  if (filters.reference_period_start) result.push(`From ${filters.reference_period_start}`);
  if (filters.reference_period_end) result.push(`To ${filters.reference_period_end}`);
  return result;
}

export function breadcrumbTrail(
  level: AtlasLevel,
  selection: Selection,
  regionArea: AtlasArea | null,
  provinceArea: AtlasArea | null,
  municipalityArea: AtlasArea | null,
  selectedArea: AtlasArea | null,
): { label: string; selection: Selection }[] {
  const items: { label: string; selection: Selection }[] = [
    {
      label: "Philippines",
      selection: { region: null, province: null, municipality: null, barangay: null },
    },
  ];
  if (regionArea) {
    items.push({
      label: shortAreaName(regionArea.name),
      selection: { region: regionArea.id, province: null, municipality: null, barangay: null },
    });
  }
  if (provinceArea) {
    items.push({
      label: shortAreaName(provinceArea.name),
      selection: {
        region: selection.region,
        province: provinceArea.id,
        municipality: null,
        barangay: null,
      },
    });
  }
  if (municipalityArea && (level === "municipality" || level === "barangay")) {
    items.push({
      label: shortAreaName(municipalityArea.name),
      selection: {
        region: selection.region,
        province: selection.province,
        municipality: municipalityArea.id,
        barangay: null,
      },
    });
  }
  if (level === "barangay" && selectedArea) {
    items.push({ label: selectedArea.name, selection: { ...selection } });
  }
  return items;
}

type AreaOption = { id: string; name: string };

export function areaOptions(
  index: AtlasIndex | null,
  features: AtlasFeatureCollection | null,
  level: AtlasLevel,
  selection: Selection,
): AreaOption[] {
  // The index updates as soon as the breadcrumb changes, while the map may still
  // show the previous collection during a drill transition. Barangays are not
  // in the index, so those levels keep using the loaded municipality collection.
  let areas: AreaOption[] = [];
  if (index && level == "country") {
    areas = index.regions.map((area) => ({ id: area.id, name: cleanName(area.name) }));
  } else if (index && level == "region" && selection.region) {
    areas = index.provinces
      .filter((area) => area.parent == selection.region)
      .map((area) => ({ id: area.id, name: cleanName(area.name) }));
  } else if (index && level == "province" && selection.province) {
    areas = index.municipalities
      .filter((area) => area.parent == selection.province)
      .map((area) => ({ id: area.id, name: cleanName(area.name) }));
  } else if (features) {
    areas = features.features.map((feature) => ({
      id: feature.properties.id,
      name: cleanName(feature.properties.name),
    }));
  }
  return areas.sort((left, right) => left.name.localeCompare(right.name));
}

export function filterAreaOptions(areas: AreaOption[], query: string): AreaOption[] {
  const needle = query.trim().toLowerCase();
  if (!needle) return areas;
  return areas.filter((area) => area.name.toLowerCase().includes(needle));
}
