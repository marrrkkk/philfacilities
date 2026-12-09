import type { Metadata } from "next";

import { FacilityAtlas } from "@/components/atlas/facility-atlas";
import {
  ATLAS_FILTER_KEYS,
  atlasIdFromPsgc,
  isAtlasView,
  type AtlasFacilityFilters,
  type AtlasView,
} from "@/lib/atlas";
import { getTaxonomy } from "@/lib/api";
import { firstSearchParam } from "@/lib/api/query";
import { categoryLabels } from "@/lib/taxonomy";

export const metadata: Metadata = {
  title: "Map",
  description:
    "Explore the source-linked PhilFacilities registry in 3D, on an accessible 2D plan, or over satellite imagery. Drill from region to province, city, municipality, and barangay.",
};

type SearchParams = Promise<Record<string, string | string[] | undefined>>;

export default async function MapPage({ searchParams }: { searchParams: SearchParams }) {
  const raw = await searchParams;
  const viewValue = firstSearchParam(raw.view);
  const view: AtlasView = isAtlasView(viewValue) ? viewValue : "3d";

  // Atlas links use 9-digit boundary ids (`r`, `p`, `m`, `b`). Directory links
  // carry the API's 10-digit PSGC codes; accept either so every existing link
  // lands on the same area.
  const region =
    firstSearchParam(raw.r) || atlasIdFromPsgc(firstSearchParam(raw.region_code));
  const province =
    firstSearchParam(raw.p) || atlasIdFromPsgc(firstSearchParam(raw.province_code));
  const municipality =
    firstSearchParam(raw.m) || atlasIdFromPsgc(firstSearchParam(raw.municipality_code));
  const barangay =
    firstSearchParam(raw.b) || atlasIdFromPsgc(firstSearchParam(raw.barangay_code));

  const taxonomy = await getTaxonomy().catch(() => null);

  const filters: AtlasFacilityFilters = {};
  for (const key of ATLAS_FILTER_KEYS) {
    const value = firstSearchParam(raw[key]);
    if (value) filters[key] = value;
  }

  return (
    <FacilityAtlas
      initialView={view}
      initialRegion={region}
      initialProvince={province}
      initialMunicipality={municipality}
      initialBarangay={barangay}
      initialFilters={filters}
      categoryLabels={categoryLabels(taxonomy)}
    />
  );
}
