"use client";

import Link from "next/link";
import {
  ArrowLeft,
  ArrowUpRight,
  ChevronRight,
  Layers,
  List,
  MapPin,
  RotateCcw,
  Search,
  X,
} from "lucide-react";
import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { AtlasMap, MARKER_COLORS } from "@/components/atlas/atlas-map";
import { SatelliteMap, type SatelliteViewport } from "@/components/atlas/satellite-map";
import { MapModeSwitch } from "@/components/map/map-mode-switch";
import { Input, Select } from "@/components/ui/input";
import {
  getFacilityMap,
  getStatistics,
  listFacilities,
  type FacilityMapPointsResponse,
} from "@/lib/api";
import {
  ATLAS_FILTER_KEYS,
  areaBbox,
  areaFilter,
  atlasSelectionLevel,
  childListLabel,
  featureArea,
  findArea,
  isAtlasView,
  levelLabel,
  loadAtlasFeatures,
  loadAtlasIndex,
  nearestFeature,
  repairAtlasSelection,
  shortAreaName,
  zoomForLevel,
  type AtlasArea,
  type AtlasFacilityFilters,
  type AtlasFeature,
  type AtlasFeatureCollection,
  type AtlasIndex,
  type AtlasLevel,
  type AtlasMarker,
  type AtlasSelection,
  type AtlasView,
} from "@/lib/atlas";
import { formatNumber, PRECISION_LABELS, titleCase } from "@/lib/format";
import { SATELLITE_ATTRIBUTION } from "@/lib/map-style";
import { cn } from "@/lib/utils";

type Selection = AtlasSelection;

type AtlasFacility = {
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

type SelectedFacility = {
  id: string;
  name: string;
  slug?: string | null;
  facilityType: string;
  precision?: string;
  place?: string | null;
};

type CategoryCount = {
  type: string;
  count: number;
};

type CompactList = {
  items: AtlasFacility[];
  total: number;
};

const CATEGORY_META: { type: string; label: string }[] = [
  { type: "school", label: "Schools" },
  { type: "health_facility", label: "Health facilities" },
  { type: "government_office", label: "Government offices" },
  { type: "emergency_facility", label: "Emergency facilities" },
  { type: "library", label: "Libraries" },
  { type: "public_market", label: "Public markets" },
  { type: "public_space", label: "Public spaces" },
  { type: "transport_facility", label: "Transport facilities" },
  { type: "social_welfare_facility", label: "Social welfare facilities" },
];

const CATEGORY_LABELS: Record<string, string> = Object.fromEntries(
  CATEGORY_META.map((item) => [item.type, item.label]),
);

const LEVEL_NUMBER: Record<AtlasLevel, number> = {
  country: 1,
  region: 2,
  province: 3,
  municipality: 4,
  barangay: 5,
};

function cleanName(name: string): string {
  return name.replace(/\s*\(Not a Province\)/i, "");
}

function markersFromMapData(
  mapData: FacilityMapPointsResponse | null,
): AtlasMarker[] {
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

function parseSelection(): Selection {
  if (typeof window === "undefined") return { ...EMPTY_SELECTION };
  const params = new URLSearchParams(window.location.search);
  return {
    region: params.get("r"),
    province: params.get("p"),
    municipality: params.get("m"),
    barangay: params.get("b"),
  };
}

function parseView(): AtlasView {
  if (typeof window === "undefined") return "3d";
  const value = new URLSearchParams(window.location.search).get("view");
  return isAtlasView(value) ? value : "3d";
}

function parseFilters(): AtlasFacilityFilters {
  if (typeof window === "undefined") return {};
  const params = new URLSearchParams(window.location.search);
  const next: AtlasFacilityFilters = {};
  for (const key of ATLAS_FILTER_KEYS) {
    const value = params.get(key);
    if (value) next[key] = value;
  }
  return next;
}

function urlFor(selection: Selection, view: AtlasView): string {
  const params = new URLSearchParams(window.location.search);
  // Atlas ids (`r`/`p`/`m`/`b`) are authoritative. Drop the directory's
  // 10-digit aliases so moving up a level cannot leave a stale province behind.
  for (const key of [
    "r",
    "p",
    "m",
    "b",
    "view",
    "region_code",
    "province_code",
    "municipality_code",
    "barangay_code",
  ]) {
    params.delete(key);
  }
  if (selection.region) params.set("r", selection.region);
  if (selection.province) params.set("p", selection.province);
  if (selection.municipality) params.set("m", selection.municipality);
  if (selection.barangay) params.set("b", selection.barangay);
  if (view !== "3d") params.set("view", view);
  const search = params.toString();
  return `${window.location.pathname}${search ? `?${search}` : ""}`;
}

const EMPTY_SELECTION: Selection = {
  region: null,
  province: null,
  municipality: null,
  barangay: null,
};

function categoryLabel(type: string): string {
  return CATEGORY_LABELS[type] ?? titleCase(type);
}

function categoryColor(type: string): string {
  return MARKER_COLORS[type] ?? "#1c64f2";
}

function facilityName(item: AtlasFacility): string {
  return item.name ?? item.display_name ?? "Unnamed facility";
}

function facilityPlace(item: AtlasFacility): string | null {
  return (
    item.geography?.municipality_name ??
    item.geography?.province_name ??
    item.geography?.region_name ??
    item.location?.address_text ??
    null
  );
}

export function FacilityAtlas({
  initialRegion,
  initialProvince,
  initialMunicipality,
  initialBarangay,
  initialView = "3d",
  initialFilters = {},
}: {
  initialRegion: string | null;
  initialProvince: string | null;
  initialMunicipality: string | null;
  initialBarangay: string | null;
  initialView?: AtlasView;
  initialFilters?: AtlasFacilityFilters;
}) {
  const [rawSelection, setRawSelection] = useState<Selection>({
    region: initialRegion,
    province: initialProvince,
    municipality: initialMunicipality,
    barangay: initialBarangay,
  });

  const [index, setIndex] = useState<AtlasIndex | null>(null);
  const [indexError, setIndexError] = useState<string | null>(null);
  const [geoResult, setGeoResult] = useState<{
    key: string;
    features: AtlasFeatureCollection | null;
    context: AtlasFeatureCollection | null;
    error: string | null;
  } | null>(null);
  const [retryKey, setRetryKey] = useState(0);

  const [mapResult, setMapResult] = useState<{
    key: string;
    data: FacilityMapPointsResponse | null;
    error: string | null;
  } | null>(null);
  const [satelliteViewport, setSatelliteViewport] = useState<SatelliteViewport | null>(null);
  const [satelliteResult, setSatelliteResult] = useState<{
    key: string;
    scope: string;
    data: FacilityMapPointsResponse | null;
  } | null>(null);
  const [facilityResult, setFacilityResult] = useState<{
    key: string;
    items: AtlasFacility[];
    total: number | null;
  } | null>(null);
  const [categoryResult, setCategoryResult] = useState<{
    key: string;
    counts: CategoryCount[];
  } | null>(null);

  const [view, setView] = useState<AtlasView>(initialView);
  // Once a visitor has opened the 3D atlas, keep its WebGL scene mounted while
  // they use the 2D plan. Recreating the renderer on every mode switch is slow
  // on low-end GPUs and loses the camera position; the hidden scene stops
  // drawing through its IntersectionObserver.
  const [hasOpened3d, setHasOpened3d] = useState(initialView === "3d");
  // Boundary loading does not depend on the presentation mode. Keep the
  // latest view in a ref for the URL repair inside the load effect, so
  // switching 3D/2D/satellite does not abort and restart boundary requests.
  const viewRef = useRef(view);
  useEffect(() => {
    viewRef.current = view;
  }, [view]);
  const [facilityFilters, setFacilityFilters] =
    useState<AtlasFacilityFilters>(initialFilters);
  const [resetSignal, setResetSignal] = useState(0);
  const [showList, setShowList] = useState(true);
  const [showPanel, setShowPanel] = useState(true);
  // Facilities are the subject of this atlas, so they start visible; at the
  // national view the API returns bounded grid clusters rather than every point.
  const [showMarkers, setShowMarkers] = useState(true);
  const [filter, setFilter] = useState("");
  const [hoveredAreaId, setHoveredAreaId] = useState<string | null>(null);
  const [selectedFacility, setSelectedFacility] = useState<SelectedFacility | null>(null);

  // A hand-written URL may omit a parent code or carry a code from another
  // geography release. Repair it in derived state so the map never points at an
  // absent boundary.
  const selection = useMemo(
    () => repairAtlasSelection(rawSelection, index),
    [index, rawSelection],
  );
  const level = atlasSelectionLevel(selection);
  // The national viewport is a constant, so its map request does not need the
  // atlas index. Starting it immediately removes the index download from the
  // critical path of the first map paint. Deeper levels need the index to
  // resolve the selected area's bounds, so they still wait for it.
  const mapCanLoad = level === "country" || Boolean(index);
  const geoCanLoad = level === "country" || Boolean(index);
  // Switching between 3D and 2D draws the same facility set; only satellite
  // uses its own viewport request. Keep the area request mounted across that
  // switch so the map data is not aborted and downloaded again.
  const mapEnabled = mapCanLoad && view !== "satellite";

  useEffect(() => {
    loadAtlasIndex()
      .then((data) => {
        setIndex(data);
        setIndexError(null);
      })
      .catch((error: unknown) => {
        setIndexError(error instanceof Error ? error.message : "The atlas index could not load.");
      });
  }, []);

  // Read the URL on back/forward so drill-down stays shareable and reversible.
  useEffect(() => {
    function handlePopState() {
      const nextView = parseView();
      setSelectedFacility(null);
      setRawSelection(parseSelection());
      setView(nextView);
      if (nextView === "3d") setHasOpened3d(true);
      else if (nextView === "satellite") setHasOpened3d(false);
      setFacilityFilters(parseFilters());
      setSatelliteViewport(null);
    }
    window.addEventListener("popstate", handlePopState);
    return () => window.removeEventListener("popstate", handlePopState);
  }, []);

  const regionArea = useMemo(
    () =>
      index && selection.region
        ? index.regions.find((item) => item.id === selection.region) ?? null
        : null,
    [index, selection.region],
  );
  const provinceArea = useMemo(
    () =>
      index && selection.province
        ? index.provinces.find((item) => item.id === selection.province) ?? null
        : null,
    [index, selection.province],
  );
  const municipalityArea = useMemo(
    () =>
      index && selection.municipality
        ? index.municipalities.find((item) => item.id === selection.municipality) ?? null
        : null,
    [index, selection.municipality],
  );

  const filters = useMemo(() => areaFilter(level, selection), [level, selection]);
  const filterKey = `${filters.region_code ?? ""}|${filters.province_code ?? ""}|${filters.municipality_code ?? ""}|${filters.barangay_code ?? ""}`;
  const facilityFilterKey = ATLAS_FILTER_KEYS.map(
    (key) => `${key}=${facilityFilters[key] ?? ""}`,
  ).join("&");
  const queryFilters = useMemo(
    () => ({ ...facilityFilters, ...filters }),
    // The string keys cover every value in the objects. Depending on object
    // identity would re-run every request when the index finishes loading and
    // recreates the same empty selection.
    // eslint-disable-next-line react-hooks/exhaustive-deps
    [filterKey, facilityFilterKey],
  );
  // A municipality and its barangay view share one boundary collection, so the
  // map does not unload or re-fetch when the user moves between them.
  const collectionLevel = level === "barangay" ? "municipality" : level;
  const geoKey = `${collectionLevel}|${selection.region ?? ""}|${selection.province ?? ""}|${selection.municipality ?? ""}|${retryKey}`;
  const facilityListKey = `list|${filterKey}|${facilityFilterKey}`;
  const categoryKey = `categories|${level}|${filterKey}|${facilityFilterKey}`;

  const geoReady = geoResult?.key === geoKey;
  // Keep the last rendered collection on screen while the next drill level
  // loads. Satellite mode keeps its imagery during the same transition; this
  // gives 3D and 2D the same uninterrupted map instead of a blank frame and a
  // "Rendering…" overlay. A failed request replaces the collection with null
  // and shows the boundary error, so stale shapes never become permanent.
  const features = geoReady ? geoResult.features : (geoResult?.features ?? null);
  const context = geoReady ? geoResult.context : (geoResult?.context ?? null);
  const geoLoading = !geoResult || !geoReady;
  const geoError = geoReady ? geoResult.error : null;

  const barangayFeature = useMemo<AtlasFeature | null>(
    () =>
      selection.barangay
        ? (features?.features.find((item) => item.properties.id === selection.barangay) ?? null)
        : null,
    [features, selection.barangay],
  );
  const barangayArea = useMemo(
    () => (barangayFeature ? featureArea(barangayFeature) : null),
    [barangayFeature],
  );
  const selectedArea = useMemo<AtlasArea | null>(() => {
    if (level === "barangay") return barangayArea ?? municipalityArea;
    if (!index || level === "country") return null;
    const id =
      level === "region"
        ? selection.region
        : level === "province"
          ? selection.province
          : selection.municipality;
    return id ? (findArea(index, level, id) ?? null) : null;
  }, [barangayArea, index, level, municipalityArea, selection]);
  const focusBounds = useMemo(() => areaBbox(selectedArea), [selectedArea]);
  const bbox = useMemo(() => focusBounds.join(","), [focusBounds]);
  const mapKey = `${level}|${bbox}|${filterKey}|${facilityFilterKey}`;
  const satelliteScope = `${filterKey}|${facilityFilterKey}`;
  const satelliteKey = satelliteViewport
    ? `satellite|${satelliteViewport.bbox}|${satelliteViewport.zoom}|${satelliteScope}`
    : null;

  const mapData = mapResult?.key === mapKey ? mapResult.data : null;
  const mapLoading = mapResult?.key !== mapKey;
  const mapError = mapResult?.key === mapKey ? mapResult.error : null;
  // The map is the primary content. In 3D/2D, wait for its response before
  // starting the list and category requests so a cold API is not asked to run
  // three national scans at once. Satellite already defers its own viewport
  // request and is excluded here.
  const secondaryCanLoad = view === "satellite" || mapResult?.key === mapKey;

  const facilities = facilityResult?.key === facilityListKey ? facilityResult.items : [];
  const facilityTotal =
    facilityResult?.key === facilityListKey ? facilityResult.total : null;
  const categoryCounts = categoryResult?.key === categoryKey ? categoryResult.counts : null;

  useEffect(() => {
    if (!geoCanLoad) return;
    const controller = new AbortController();
    const key = geoKey;

    async function load() {
      try {
        let nextFeatures: AtlasFeatureCollection | null = null;
        let nextContext: AtlasFeatureCollection | null = null;

        if (level === "country") {
          nextFeatures = await loadAtlasFeatures("country");
        } else if (level === "region" && selection.region) {
          nextFeatures = await loadAtlasFeatures("region", selection.region);
          nextContext = await loadAtlasFeatures("country");
        } else if (level === "province" && selection.province) {
          const collection = await loadAtlasFeatures("province", selection.province);
          nextFeatures = collection;
          if (selection.region) {
            nextContext = await loadAtlasFeatures("region", selection.region);
          }
        } else if (
          (level === "municipality" || level === "barangay") &&
          selection.municipality
        ) {
          nextFeatures = await loadAtlasFeatures("municipality", selection.municipality);
          if (selection.province) {
            nextContext = await loadAtlasFeatures("province", selection.province);
          }
        }

        if (controller.signal.aborted) return;
        // A hand-written `b` may not belong to this municipality. Repair it
        // only after its barangay collection has loaded, so an outage never
        // discards a valid parent link.
        if (
          level === "barangay" &&
          selection.barangay &&
          nextFeatures &&
          !nextFeatures.features.some((item) => item.properties.id === selection.barangay)
        ) {
          const next = { ...selection, barangay: null };
          setRawSelection(next);
          window.history.replaceState(null, "", urlFor(next, viewRef.current));
        }
        setGeoResult({
          key,
          features: nextFeatures,
          context: nextContext,
          error:
            !nextFeatures || nextFeatures.features.length === 0
              ? "Geographic boundary data is unavailable for this area."
              : null,
        });
      } catch (error) {
        if (controller.signal.aborted) return;
        setGeoResult({
          key,
          features: null,
          context: null,
          error:
            error instanceof Error
              ? error.message
              : "Geographic boundary data is unavailable for this area.",
        });
      }
    }

    void load();
    return () => controller.abort();
  }, [geoCanLoad, geoKey, level, selection]);

  useEffect(() => {
    // Satellite mode gets its markers from the viewport request below. Skipping
    // the area-wide request here avoids competing with the imagery for the
    // first few seconds and removes the slow "0 mapped" placeholder.
    if (!mapEnabled) return;
    const controller = new AbortController();
    const key = mapKey;
    getFacilityMap(
      {
        bbox,
        zoom: zoomForLevel(level),
        ...queryFilters,
      },
      { signal: controller.signal },
    )
      .then((data) => {
        if (controller.signal.aborted) return;
        setMapResult({ key, data, error: null });
      })
      .catch((error: unknown) => {
        if (controller.signal.aborted) return;
        setMapResult({
          key,
          data: null,
          error: error instanceof Error ? error.message : "Facility markers could not load.",
        });
      });
    return () => controller.abort();
  }, [bbox, level, mapEnabled, mapKey, queryFilters]);

  // Satellite mode asks for the markers in the viewport at the current zoom,
  // so count circles divide as the user zooms in, like the retired map.
  useEffect(() => {
    if (view !== "satellite" || !satelliteViewport || !satelliteKey) return;
    const controller = new AbortController();
    const key = satelliteKey;
    const scope = satelliteScope;
    getFacilityMap(
      {
        bbox: satelliteViewport.bbox,
        zoom: satelliteViewport.zoom,
        ...queryFilters,
      },
      { signal: controller.signal },
    )
      .then((data) => {
        if (controller.signal.aborted) return;
        setSatelliteResult({ key, scope, data });
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        // Keep the previous circles on a transient failure; the next pan or
        // zoom retries with a fresh viewport.
        setSatelliteResult((current) => ({
          key,
          scope,
          data: current?.scope === scope ? current.data : null,
        }));
      });
    return () => controller.abort();
  }, [queryFilters, satelliteKey, satelliteScope, satelliteViewport, view]);

  useEffect(() => {
    if (!index || !secondaryCanLoad) return;
    const controller = new AbortController();
    const key = facilityListKey;
    listFacilities(
      { limit: 24, view: "compact", sort: "updated", ...queryFilters },
      { signal: controller.signal },
    )
      .then((response) => {
        if (controller.signal.aborted) return;
        const compact = response as unknown as CompactList;
        setFacilityResult({
          key,
          items: compact.items ?? [],
          total: typeof compact.total === "number" ? compact.total : null,
        });
      })
      .catch(() => {
        if (controller.signal.aborted) return;
        setFacilityResult({ key, items: [], total: null });
      });
    return () => controller.abort();
  }, [facilityListKey, index, queryFilters, secondaryCanLoad]);

  useEffect(() => {
    if (!index || !secondaryCanLoad) return;
    const controller = new AbortController();
    const key = categoryKey;
    const hasFacilityFilters = Object.keys(facilityFilters).length > 0;

    if (level === "country" && !hasFacilityFilters) {
      getStatistics()
        .then((stats) => {
          if (controller.signal.aborted) return;
          const counts = Object.entries(stats.by_category ?? {})
            .map(([type, count]) => ({ type, count }))
            .sort((left, right) => right.count - left.count)
            .slice(0, 8);
          setCategoryResult({ key, counts });
        })
        .catch(() => {
          if (!controller.signal.aborted) setCategoryResult({ key, counts: [] });
        });
      return () => controller.abort();
    }

    Promise.all(
      CATEGORY_META.map((item) =>
        listFacilities(
          { limit: 1, total: true, type: item.type, ...queryFilters },
          { signal: controller.signal },
        )
          .then((response) => ({ type: item.type, count: response.total }))
          .catch(() => null),
      ),
    )
      .then((rows) => {
        if (controller.signal.aborted) return;
        setCategoryResult({
          key,
          counts: rows
            .filter(
              (row): row is CategoryCount =>
                row !== null && typeof row.count === "number" && row.count > 0,
            )
            .sort((left, right) => right.count - left.count),
        });
      })
      .catch(() => {
        if (!controller.signal.aborted) setCategoryResult({ key, counts: [] });
      });
    return () => controller.abort();
  }, [categoryKey, facilityFilters, index, level, queryFilters, secondaryCanLoad]);

  const markers = useMemo<AtlasMarker[]>(
    () => markersFromMapData(mapData),
    [mapData],
  );
  const satelliteData =
    satelliteResult?.scope === satelliteScope ? satelliteResult.data : null;
  const satelliteMarkers = useMemo<AtlasMarker[]>(
    () => markersFromMapData(satelliteData),
    [satelliteData],
  );
  // Use the viewport circles once the satellite fetch has answered; until
  // then keep the area circles visible so the map never looks empty.
  const displayMarkers =
    view === "satellite" && satelliteData ? satelliteMarkers : markers;
  const activeMapData = view === "satellite" ? (satelliteData ?? mapData) : mapData;
  const satelliteCountLoading =
    view === "satellite" &&
    !satelliteData &&
    (satelliteKey == null || satelliteResult?.key !== satelliteKey);
  const mappedLoading = view === "satellite" ? satelliteCountLoading : mapLoading;
  const facilitiesLoading = !index || facilityResult?.key !== facilityListKey;

  const listAreas = useMemo(() => {
    // Prefer the index for country/region/province lists. It updates as soon as
    // the breadcrumb changes, while the map may still be showing the previous
    // collection during a seamless drill transition. Barangays are not in the
    // index, so those levels keep using the loaded municipality collection.
    let areas: { id: string; name: string }[] = [];
    if (index && level === "country") {
      areas = index.regions.map((area) => ({
        id: area.id,
        name: cleanName(area.name),
      }));
    } else if (index && level === "region" && selection.region) {
      areas = index.provinces
        .filter((area) => area.parent === selection.region)
        .map((area) => ({ id: area.id, name: cleanName(area.name) }));
    } else if (index && level === "province" && selection.province) {
      areas = index.municipalities
        .filter((area) => area.parent === selection.province)
        .map((area) => ({ id: area.id, name: cleanName(area.name) }));
    } else if (features) {
      areas = features.features.map((feature) => ({
        id: feature.properties.id,
        name: cleanName(feature.properties.name),
      }));
    }
    return areas.sort((left, right) => left.name.localeCompare(right.name));
  }, [features, index, level, selection.province, selection.region]);

  const visibleAreas = useMemo(() => {
    const query = filter.trim().toLowerCase();
    if (!query) return listAreas;
    return listAreas.filter((area) => area.name.toLowerCase().includes(query));
  }, [filter, listAreas]);

  const totalCount = facilityTotal ?? activeMapData?.total ?? 0;
  const mappedCount = activeMapData?.total ?? 0;
  const maxCategory = categoryCounts?.reduce((max, item) => Math.max(max, item.count), 0) ?? 0;

  const breadcrumbs = useMemo(() => {
    const items: { label: string; selection: Selection }[] = [
      {
        label: "Philippines",
        selection: { region: null, province: null, municipality: null, barangay: null },
      },
    ];
    if (regionArea) {
      items.push({
        label: shortAreaName(regionArea.name),
        selection: {
          region: regionArea.id,
          province: null,
          municipality: null,
          barangay: null,
        },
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
      items.push({
        label: selectedArea.name,
        selection: { ...selection },
      });
    }
    return items;
  }, [level, municipalityArea, provinceArea, regionArea, selectedArea, selection]);

  const navigate = useCallback(
    (next: Selection) => {
      setSelectedFacility(null);
      setRawSelection(next);
      setSatelliteViewport(null);
      window.history.pushState(null, "", urlFor(next, view));
    },
    [view],
  );

  const changeView = useCallback(
    (next: AtlasView) => {
      // Satellite replaces the atlas with imagery, so its WebGL scene is
      // disposed; forget the keep-alive flag until 3D is opened again.
      if (next === "3d") setHasOpened3d(true);
      else if (next === "satellite") setHasOpened3d(false);
      setView(next);
      setSatelliteViewport(null);
      window.history.replaceState(null, "", urlFor(selection, next));
    },
    [selection],
  );

  const clearFacilityFilters = useCallback(() => {
    setFacilityFilters({});
    const params = new URLSearchParams(window.location.search);
    for (const key of ATLAS_FILTER_KEYS) params.delete(key);
    const search = params.toString();
    window.history.replaceState(
      null,
      "",
      `${window.location.pathname}${search ? `?${search}` : ""}`,
    );
  }, []);

  const selectArea = useCallback(
    (id: string) => {
      if (level === "country") {
        navigate({ region: id, province: null, municipality: null, barangay: null });
      } else if (level === "region") {
        navigate({ region: selection.region, province: id, municipality: null, barangay: null });
      } else if (level === "province") {
        navigate({ ...selection, municipality: id, barangay: null });
      } else {
        navigate({ ...selection, barangay: id });
      }
    },
    [level, navigate, selection],
  );

  function goUp() {
    if (level === "barangay") {
      navigate({ ...selection, barangay: null });
    } else if (level === "municipality") {
      navigate({ ...selection, municipality: null, barangay: null });
    } else if (level === "province") {
      navigate({
        region: selection.region,
        province: null,
        municipality: null,
        barangay: null,
      });
    } else if (level === "region") {
      navigate({ region: null, province: null, municipality: null, barangay: null });
    }
  }

  function handleFacilityMarker(marker: AtlasMarker) {
    if (marker.kind === "cluster") {
      const area = features
        ? nearestFeature(features.features, marker.longitude, marker.latitude)
        : null;
      if (area) selectArea(area.properties.id);
      return;
    }
    setSelectedFacility({
      id: marker.id,
      name: marker.name,
      slug: marker.slug,
      facilityType: marker.facilityType,
      precision: marker.precision,
    });
    setShowPanel(true);
  }

  function pickFacility(item: AtlasFacility) {
    setSelectedFacility({
      id: item.id,
      name: facilityName(item),
      slug: item.slug,
      facilityType: item.facility_type,
      precision: item.location?.precision,
      place: facilityPlace(item),
    });
    setShowPanel(true);
  }

  const areaTitle =
    level === "country"
      ? "Republic of the Philippines"
      : selectedArea
        ? shortAreaName(selectedArea.name)
        : "Philippines";
  const fullAreaTitle = level === "country" ? "Philippines" : selectedArea?.name ?? "Philippines";
  const showAreaList = true;

  const subtitle =
    level === "country"
      ? "Source-linked facilities across every region"
      : level === "region"
        ? `${listAreas.length} provinces & districts${regionArea?.area ? ` · ${formatNumber(regionArea.area)} km²` : ""}`
        : level === "province"
          ? `${listAreas.length} cities & municipalities${selectedArea?.area ? ` · ${formatNumber(selectedArea.area)} km²` : ""}`
          : level === "municipality"
            ? `${listAreas.length} barangays${selectedArea?.area ? ` · ${formatNumber(selectedArea.area)} km²` : ""}`
            : [municipalityArea?.name, provinceArea?.name, regionArea?.name]
                .filter(Boolean)
                .join(" · ");

  const activeFilterLabels = useMemo(() => {
    const labels: string[] = [];
    if (facilityFilters.q) labels.push(`Search: ${facilityFilters.q}`);
    if (facilityFilters.type) labels.push(categoryLabel(facilityFilters.type));
    if (facilityFilters.location_precision) {
      labels.push(
        `Location: ${
          PRECISION_LABELS[facilityFilters.location_precision] ??
          titleCase(facilityFilters.location_precision)
        }`,
      );
    }
    if (facilityFilters.updated_since) {
      labels.push(`Updated since ${facilityFilters.updated_since}`);
    }
    if (facilityFilters.source) labels.push(`Source: ${facilityFilters.source}`);
    if (facilityFilters.inclusion_class) {
      labels.push(titleCase(facilityFilters.inclusion_class));
    }
    if (facilityFilters.ownership_type) {
      labels.push(titleCase(facilityFilters.ownership_type));
    }
    if (facilityFilters.facility_kind) {
      labels.push(titleCase(facilityFilters.facility_kind));
    }
    if (facilityFilters.reference_period_start) {
      labels.push(`From ${facilityFilters.reference_period_start}`);
    }
    if (facilityFilters.reference_period_end) {
      labels.push(`To ${facilityFilters.reference_period_end}`);
    }
    return labels;
  }, [facilityFilters]);

  if (indexError) {
    return (
      <div className="flex min-h-[calc(100dvh-var(--header-height))] items-center justify-center border-t border-[#d1d8e6] bg-[#eef3fb] p-6">
        <div className="max-w-md border border-[#d1d8e6] bg-white p-6 shadow-[6px_6px_0_0_#fcd116]">
          <p className="eyebrow text-[#0038a8]">Atlas unavailable</p>
          <h1 className="mt-2 font-display text-2xl font-extrabold">The map index could not load</h1>
          <p className="mt-2 font-sans text-sm text-[#5a5a58]">{indexError}</p>
          <button
            type="button"
            onClick={() => window.location.reload()}
            className="mt-4 h-10 border border-[#0038a8] bg-[#0038a8] px-4 font-ui text-sm font-bold text-white"
          >
            Retry
          </button>
        </div>
      </div>
    );
  }

  return (
    <div className="relative h-[calc(100dvh-var(--header-height))] min-h-[38rem] w-full overflow-hidden border-t border-[#d1d8e6] bg-[#eef3fb]">
      <div className="pointer-events-none absolute inset-0 bg-[radial-gradient(circle_at_50%_38%,#ffffff_0%,#eef3fb_55%,#dfe9f8_100%)]" />

      {view === "satellite" ? (
        <SatelliteMap
          features={features}
          context={context}
          selectedId={selection.barangay}
          selectedFacilityId={selectedFacility?.id ?? null}
          markers={displayMarkers}
          resetSignal={resetSignal}
          showMarkers={showMarkers}
          areaName={fullAreaTitle}
          bounds={focusBounds}
          onSelect={selectArea}
          onMarker={handleFacilityMarker}
          onViewportChange={setSatelliteViewport}
        />
      ) : (
        <AtlasMap
          features={features}
          context={context}
          selectedId={selection.barangay}
          focusId={level === "barangay" ? selection.barangay : null}
          selectedFacilityId={selectedFacility?.id ?? null}
          highlightId={geoLoading ? null : hoveredAreaId}
          markers={markers}
          mode={view}
          keepScene={hasOpened3d}
          resetSignal={resetSignal}
          showMarkers={showMarkers}
          areaName={fullAreaTitle}
          // While the next collection loads, the previous shapes stay visible.
          // Disable area selection so a click cannot be interpreted against the
          // old level's ids; markers and breadcrumbs remain available.
          onSelect={geoLoading ? undefined : selectArea}
          onMarker={handleFacilityMarker}
          onHover={geoLoading ? undefined : setHoveredAreaId}
        />
      )}

      {/* Top-left navigation */}
      <div className="absolute left-4 right-4 top-4 z-30 flex flex-wrap items-center gap-2 md:right-auto md:max-w-[55%]">
        {level !== "country" && (
          <button
            type="button"
            onClick={goUp}
            aria-label="Up one level"
            className="flex h-9 w-9 shrink-0 items-center justify-center border border-[#d1d8e6] bg-white text-[#0038a8] shadow-[4px_4px_0_0_rgba(0,56,168,0.18)] transition-colors hover:bg-[#e8f1ff]"
          >
            <ArrowLeft aria-hidden="true" className="size-4" />
          </button>
        )}
        <nav
          aria-label="Breadcrumb"
          className="flex max-w-full flex-wrap items-center gap-1 border border-[#d1d8e6] bg-white px-3 py-1.5 font-ui text-xs shadow-[4px_4px_0_0_rgba(0,56,168,0.18)]"
        >
          {breadcrumbs.map((crumb, position) => (
            <span key={`${crumb.label}-${position}`} className="flex items-center gap-1">
              {position > 0 && <span className="text-[#9aa3b2]">/</span>}
              <button
                type="button"
                onClick={() => navigate(crumb.selection)}
                className={cn(
                  "max-w-[180px] truncate px-1 py-0.5 transition-colors hover:text-[#0038a8]",
                  position === breadcrumbs.length - 1
                    ? "font-bold text-[#00226e]"
                    : "text-[#5a5a58]",
                )}
              >
                {crumb.label}
              </button>
            </span>
          ))}
        </nav>

        <div className="w-full md:hidden">
          <label className="relative block">
            <span className="sr-only">Jump to an area</span>
            <Select
              value=""
              onChange={(event) => {
                if (event.target.value) selectArea(event.target.value);
              }}
              className="bg-white shadow-[4px_4px_0_0_rgba(0,56,168,0.18)]"
            >
              <option value="">
                {showAreaList ? `Jump to… (${listAreas.length})` : "Facilities in this area"}
              </option>
              {visibleAreas.map((area) => (
                <option key={area.id} value={area.id}>
                  {area.name}
                </option>
              ))}
            </Select>
          </label>
          <div className="mt-2 flex gap-1.5">
            <MapModeSwitch
              mode={view}
              onChange={changeView}
              compact
              className="min-w-0 flex-[2]"
            />
            <button
              type="button"
              onClick={() => setResetSignal((value) => value + 1)}
              className="flex h-9 min-w-0 flex-1 items-center justify-center gap-1 border border-[#d1d8e6] bg-white px-1.5 font-ui text-[12.5px] font-bold text-[#00226e] shadow-[4px_4px_0_0_rgba(0,56,168,0.18)]"
            >
              <RotateCcw aria-hidden="true" className="size-4 shrink-0" />
              Reset
            </button>
            <button
              type="button"
              onClick={() => setShowPanel((value) => !value)}
              className={cn(
                "flex h-9 min-w-0 flex-1 items-center justify-center gap-1 border border-[#d1d8e6] bg-white px-1.5 font-ui text-[12.5px] font-bold text-[#00226e] shadow-[4px_4px_0_0_rgba(0,56,168,0.18)]",
                showPanel && "text-[#0038a8]",
              )}
              aria-pressed={showPanel}
            >
              <List aria-hidden="true" className="size-4 shrink-0" />
              Details
            </button>
          </div>
        </div>
      </div>

      {/* Left column: child list + controls */}
      <div className="pointer-events-none absolute bottom-4 left-4 top-[4.5rem] z-20 hidden w-64 flex-col gap-2 md:flex [&>*]:pointer-events-auto">
        {showList && showAreaList && (
          <div className="flex min-h-0 flex-1 flex-col overflow-hidden border border-[#d1d8e6] bg-white shadow-[6px_6px_0_0_rgba(0,56,168,0.12)]">
            <div className="border-b border-[#d1d8e6] p-2.5">
              <div className="mb-2 flex items-center justify-between px-1">
                <span className="font-ui text-[12.5px] font-bold text-[#0a0a0a]">
                  {childListLabel(level)}{" "}
                  <span className="font-normal text-[#5a5a58]">({listAreas.length})</span>
                </span>
                <Layers aria-hidden="true" className="size-3.5 text-[#0038a8]" />
              </div>
              <label className="relative block">
                <Search
                  aria-hidden="true"
                  className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-[#5a5a58]"
                />
                <span className="sr-only">Filter areas</span>
                <Input
                  value={filter}
                  onChange={(event) => setFilter(event.target.value)}
                  placeholder="Filter…"
                  className="h-9 pl-8 font-ui text-[13px]"
                />
              </label>
            </div>
            <ul className="flex-1 overflow-y-auto p-1.5" onMouseLeave={() => setHoveredAreaId(null)}>
              {visibleAreas.map((area) => {
                const isHighlighted = area.id === hoveredAreaId;
                const isSelected = area.id === selection.barangay;
                return (
                  <li key={area.id}>
                    <button
                      type="button"
                      aria-current={isSelected ? "true" : undefined}
                      onMouseEnter={() => setHoveredAreaId(area.id)}
                      onFocus={() => setHoveredAreaId(area.id)}
                      onBlur={() => setHoveredAreaId(null)}
                      onClick={() => selectArea(area.id)}
                      className={cn(
                        "flex w-full items-center justify-between gap-2 px-2.5 py-1.5 text-left font-ui text-[13px] transition-colors",
                        isSelected
                          ? "bg-[#0038a8] font-semibold text-white"
                          : isHighlighted
                            ? "bg-[#e8f1ff] font-semibold text-[#0038a8]"
                            : "text-[#3f4756] hover:bg-[#eef4ff] hover:text-[#0038a8]",
                      )}
                    >
                      <span className="truncate">{area.name}</span>
                      <ChevronRight
                        aria-hidden="true"
                        className={cn(
                          "size-3.5 shrink-0",
                          isSelected ? "opacity-80" : "opacity-50",
                        )}
                      />
                    </button>
                  </li>
                );
              })}
              {visibleAreas.length === 0 && (
                <li className="px-2.5 py-4 font-ui text-xs text-[#5a5a58]">No matching areas.</li>
              )}
            </ul>
          </div>
        )}

        <div className="border border-[#d1d8e6] bg-white p-1 shadow-[6px_6px_0_0_rgba(0,56,168,0.12)]">
          <MapModeSwitch
            mode={view}
            onChange={changeView}
            className="mb-1 w-full shadow-none"
          />
          <button
            type="button"
            onClick={() => setResetSignal((value) => value + 1)}
            className="flex w-full items-center gap-2 px-2.5 py-2 font-ui text-[13px] text-[#3f4756] transition-colors hover:bg-[#eef4ff] hover:text-[#0038a8]"
          >
            <RotateCcw aria-hidden="true" className="size-4 shrink-0" />
            Reset view
          </button>
          <button
            type="button"
            onClick={() => setShowList((value) => !value)}
            aria-pressed={showList}
            className="flex w-full items-center gap-2 px-2.5 py-2 font-ui text-[13px] text-[#3f4756] transition-colors hover:bg-[#eef4ff] hover:text-[#0038a8]"
          >
            <List aria-hidden="true" className="size-4 shrink-0" />
            {showList ? "Hide list" : "Show list"}
          </button>
          <button
            type="button"
            onClick={() => setShowMarkers((value) => !value)}
            aria-pressed={showMarkers}
            className={cn(
              "flex w-full items-center gap-2 px-2.5 py-2 font-ui text-[13px] transition-colors hover:bg-[#eef4ff] hover:text-[#0038a8]",
              showMarkers ? "text-[#0038a8]" : "text-[#5a5a58]",
            )}
          >
            <MapPin aria-hidden="true" className="size-4 shrink-0" />
            Facilities {showMarkers ? "on" : "off"}
          </button>
          <button
            type="button"
            onClick={() => setShowPanel((value) => !value)}
            aria-pressed={showPanel}
            className="flex w-full items-center gap-2 px-2.5 py-2 font-ui text-[13px] text-[#3f4756] transition-colors hover:bg-[#eef4ff] hover:text-[#0038a8]"
          >
            <ArrowUpRight aria-hidden="true" className="size-4 shrink-0" />
            {showPanel ? "Hide panel" : "Show panel"}
          </button>
        </div>

        <div className="hidden border border-[#d1d8e6] bg-white p-3 font-ui text-[12px] text-[#5a5a58] md:block">
          <div className="mb-1.5 flex items-center gap-2 text-[#3f4756]">
            Showing: <span className="font-semibold">{levelLabel(level)}</span>
            {mappedCount > 0 && (
              <span className="text-[#5a5a58]">· {formatNumber(mappedCount)} mapped</span>
            )}
          </div>
          {showMarkers && (
            <div className="grid grid-cols-2 gap-x-3 gap-y-1">
              {CATEGORY_META.slice(0, 6).map((item) => (
                <span key={item.type} className="flex items-center gap-1.5">
                  <span
                    aria-hidden="true"
                    className="size-2 rounded-full"
                    style={{ background: categoryColor(item.type) }}
                  />
                  <span className="truncate">{item.label.replace(" facilities", "")}</span>
                </span>
              ))}
            </div>
          )}
          <div className="mt-2 leading-snug">
            {view === "satellite"
              ? "Drag to pan · scroll or pinch to zoom · click a boundary to drill down."
              : view === "3d"
                ? "Hover a name to find it · click an area to drill down · drag to pan · right-drag to orbit · scroll to zoom."
                : "Hover or focus a shape to find it · click or press Enter to drill down."}
          </div>
        </div>
      </div>

      {/* Mobile panel toggle is in the top row. Desktop panel sits on the right. */}

      <aside
        aria-label="Facility atlas details"
        className={cn(
          "absolute z-30 overflow-y-auto border border-[#d1d8e6] bg-white shadow-[8px_8px_0_0_rgba(0,56,168,0.12)] transition-all duration-500",
          "inset-x-2 bottom-2 max-h-[55%] md:inset-x-auto md:bottom-4 md:right-4 md:top-[4.5rem] md:max-h-none md:w-[400px]",
          !showPanel && "translate-y-[calc(100%-3.25rem)] md:translate-x-[calc(100%+1.5rem)] md:translate-y-0",
        )}
      >
        <button
          type="button"
          onClick={() => setShowPanel((value) => !value)}
          className="sticky top-0 z-10 flex w-full items-center justify-center border-b border-[#d1d8e6] bg-white py-2.5 font-ui text-[13px] font-bold text-[#0038a8] md:hidden"
        >
          {showPanel ? "Hide details ▾" : "Show details ▴"}
        </button>

        <div className="px-5 pb-4 pt-5">
          <p className="eyebrow text-[#0038a8]">
            Level {LEVEL_NUMBER[level]} · {levelLabel(level)}
          </p>
          <h1 className="mt-1.5 font-display text-2xl font-extrabold leading-tight tracking-tight text-[#0a0a0a]">
            {areaTitle}
          </h1>
          {level !== "country" && selectedArea && selectedArea.name !== areaTitle ? (
            <p className="mt-1 font-ui text-xs text-[#5a5a58]">{selectedArea.name}</p>
          ) : null}
          <p className="mt-1 font-ui text-xs text-[#5a5a58]">{subtitle}</p>

          {activeFilterLabels.length > 0 && (
            <div className="mt-3 border border-[#fcd116] bg-[#fffbe8] p-2.5">
              <div className="flex items-center justify-between gap-2">
                <p className="eyebrow text-[#6b4a00]">Directory filters</p>
                <button
                  type="button"
                  onClick={clearFacilityFilters}
                  className="border border-[#9a6700]/40 bg-white px-1.5 py-0.5 font-ui text-[10px] font-bold uppercase tracking-wide text-[#6b4a00] hover:border-[#9a6700]"
                >
                  Clear
                </button>
              </div>
              <div className="mt-1.5 flex flex-wrap gap-1">
                {activeFilterLabels.map((label) => (
                  <span
                    key={label}
                    className="border border-[#9a6700]/30 bg-white px-1.5 py-0.5 font-ui text-[10px] text-[#6b4a00]"
                  >
                    {label}
                  </span>
                ))}
              </div>
            </div>
          )}

          {selectedFacility && (
            <div className="mt-4 border border-[#0038a8]/30 bg-[#f4f8ff] p-3">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="eyebrow text-[#0038a8]">Selected facility</p>
                  <p className="mt-1 font-display text-base font-extrabold leading-snug text-[#0a0a0a]">
                    {selectedFacility.name}
                  </p>
                  <p className="mt-1 font-ui text-xs text-[#5a5a58]">
                    {categoryLabel(selectedFacility.facilityType)}
                    {selectedFacility.place ? ` · ${selectedFacility.place}` : ""}
                  </p>
                  {selectedFacility.precision ? (
                    <p className="mt-1 font-ui text-[11px] text-[#5a5a58]">
                      Location: {PRECISION_LABELS[selectedFacility.precision] ?? titleCase(selectedFacility.precision)}
                    </p>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={() => setSelectedFacility(null)}
                  aria-label="Clear selected facility"
                  className="flex size-7 shrink-0 items-center justify-center border border-[#d1d8e6] bg-white text-[#5a5a58] hover:text-[#0038a8]"
                >
                  <X aria-hidden="true" className="size-3.5" />
                </button>
              </div>
              <Link
                href={`/facilities/${selectedFacility.slug ?? selectedFacility.id}`}
                className="mt-3 inline-flex items-center gap-1 font-ui text-xs font-bold text-[#0038a8] underline underline-offset-2 hover:text-[#00226e]"
              >
                Open facility record
                <ArrowUpRight aria-hidden="true" className="size-3.5" />
              </Link>
            </div>
          )}

          <div className="mt-4 grid grid-cols-2 gap-2">
            <div className="border border-[#d1d8e6] bg-[#f4f7fc] p-3">
              <p className="font-display text-2xl font-extrabold tabular-nums text-[#00226e]">
                {facilitiesLoading && totalCount === 0 ? "—" : formatNumber(totalCount)}
              </p>
              <p className="mt-0.5 font-ui text-[11px] text-[#5a5a58]">registry records</p>
            </div>
            <div className="border border-[#d1d8e6] bg-white p-3">
              <p className="font-display text-2xl font-extrabold tabular-nums text-[#0038a8]">
                {mappedLoading && mappedCount === 0 ? "—" : formatNumber(mappedCount)}
              </p>
              <p className="mt-0.5 font-ui text-[11px] text-[#5a5a58]">mapped facilities</p>
            </div>
          </div>

          {categoryCounts && categoryCounts.length > 0 && (
            <section className="mt-5">
              <h2 className="font-display text-sm font-extrabold uppercase tracking-wide text-[#0a0a0a]">
                Facilities by category
              </h2>
              <ul className="mt-2 space-y-2">
                {categoryCounts.map((item) => (
                  <li key={item.type}>
                    <div className="mb-1 flex items-baseline justify-between gap-2 font-ui text-[12px]">
                      <span className="truncate text-[#3f4756]">{categoryLabel(item.type)}</span>
                      <span className="tabular-nums font-semibold text-[#00226e]">
                        {formatNumber(item.count)}
                      </span>
                    </div>
                    <div className="h-1.5 w-full bg-[#e8edf6]">
                      <div
                        className="h-full transition-[width] duration-700"
                        style={{
                          width: `${maxCategory > 0 ? Math.max(3, (item.count / maxCategory) * 100) : 0}%`,
                          background: categoryColor(item.type),
                        }}
                      />
                    </div>
                  </li>
                ))}
              </ul>
              {level === "country" ? (
                <p className="mt-2 font-ui text-[11px] text-[#5a5a58]">
                  Counts from the published registry statistics.
                </p>
              ) : null}
            </section>
          )}

          {showAreaList && (
            <section className="mt-5">
              <h2 className="font-display text-sm font-extrabold uppercase tracking-wide text-[#0a0a0a]">
                {childListLabel(level)}{" "}
                <span className="font-sans text-xs font-normal normal-case tracking-normal text-[#5a5a58]">
                  ({listAreas.length})
                </span>
              </h2>
              <div className="mt-2 grid grid-cols-2 gap-1.5">
                {listAreas.map((area) => {
                  const isSelected = area.id === selection.barangay;
                  return (
                    <button
                      key={area.id}
                      type="button"
                      aria-pressed={isSelected}
                      onMouseEnter={() => setHoveredAreaId(area.id)}
                      onMouseLeave={() => setHoveredAreaId(null)}
                      onClick={() => selectArea(area.id)}
                      className={cn(
                        "truncate border px-2.5 py-2 text-left font-ui text-xs transition-colors",
                        isSelected
                          ? "border-[#0038a8] bg-[#0038a8] font-semibold text-white"
                          : "border-[#e2e7f0] bg-[#f8faff] text-[#3f4756] hover:border-[#0038a8]/40 hover:bg-[#e8f1ff] hover:text-[#0038a8]",
                      )}
                      title={area.name}
                    >
                      {area.name}
                    </button>
                  );
                })}
              </div>
            </section>
          )}

          <section className="mt-5">
            <div className="flex items-center justify-between gap-2">
              <h2 className="font-display text-sm font-extrabold uppercase tracking-wide text-[#0a0a0a]">
                Recent facilities
              </h2>
              {mappedCount > 0 && showMarkers && (
                <span className="font-ui text-[11px] text-[#5a5a58]">
                  {displayMarkers.some((marker) => marker.kind === "point")
                    ? `${displayMarkers.filter((marker) => marker.kind === "point").length} markers`
                    : `${displayMarkers.length} clusters`}
                </span>
              )}
            </div>

            {facilities.length === 0 ? (
              facilitiesLoading ? (
                <div
                  role="status"
                  aria-label="Loading facility list"
                  className="mt-2 space-y-2 border border-[#d1d8e6] bg-[#f4f7fc] p-3"
                >
                  <div className="h-3 w-3/4 animate-pulse bg-[#dfe6f2]" />
                  <div className="h-3 w-1/2 animate-pulse bg-[#dfe6f2]" />
                  <div className="h-3 w-2/3 animate-pulse bg-[#dfe6f2]" />
                </div>
              ) : (
                <p className="mt-2 border border-[#d1d8e6] bg-[#f4f7fc] p-3 font-ui text-xs text-[#5a5a58]">
                  No published facilities are recorded for this area yet.
                </p>
              )
            ) : (
              <ul className="mt-2 divide-y divide-[#e2e7f0] border border-[#d1d8e6]">
                {facilities.slice(0, 6).map((item) => (
                  <li key={item.id}>
                    <div className="flex items-start gap-2 p-2.5 transition-colors hover:bg-[#f8faff]">
                      <span
                        aria-hidden="true"
                        className="mt-1.5 size-2 shrink-0 rounded-full"
                        style={{ background: categoryColor(item.facility_type) }}
                      />
                      <div className="min-w-0 flex-1">
                        <Link
                          href={`/facilities/${item.slug ?? item.id}`}
                          className="block truncate font-ui text-[13px] font-semibold text-[#0a0a0a] hover:text-[#0038a8]"
                        >
                          {facilityName(item)}
                        </Link>
                        <p className="mt-0.5 truncate font-ui text-[11px] text-[#5a5a58]">
                          {categoryLabel(item.facility_type)}
                          {facilityPlace(item) ? ` · ${facilityPlace(item)}` : ""}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => pickFacility(item)}
                        className="shrink-0 border border-[#d1d8e6] bg-white px-1.5 py-1 font-ui text-[10px] font-bold uppercase tracking-wide text-[#0038a8] hover:border-[#0038a8]"
                        aria-label={`Show ${facilityName(item)} on the map`}
                      >
                        Find
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <div className="mt-5 border-t border-[#d1d8e6] pt-3">
            <p className="font-ui text-[11px] leading-relaxed text-[#5a5a58]">
              Boundaries: PSA / NAMRIA (CC BY-IGO), via OCHA COD-AB and
              philippines-json-maps (MIT). A visual reference, not a legal survey. Facility
              positions keep their recorded precision; clustered markers are counts per grid
              cell.
            </p>
            {view === "satellite" ? (
              <p className="mt-2 font-ui text-[11px] leading-relaxed text-[#5a5a58]">
                {SATELLITE_ATTRIBUTION}
              </p>
            ) : null}
            <button
              type="button"
              onClick={() => changeView(view === "satellite" ? "3d" : "satellite")}
              className="mt-2 inline-flex items-center gap-1 font-ui text-xs font-bold text-[#0038a8] underline underline-offset-2 hover:text-[#00226e]"
            >
              {view === "satellite" ? "Open the 3D atlas" : "Open satellite imagery"}
              <ArrowUpRight aria-hidden="true" className="size-3.5" />
            </button>
          </div>
        </div>
      </aside>

      {geoError && !geoLoading && (
        <div className="absolute left-1/2 top-20 z-40 w-[min(28rem,calc(100%-2rem))] -translate-x-1/2 border border-[#9a6700] bg-[#fff8e1] p-3 font-ui text-sm text-[#6b4a00] shadow-[4px_4px_0_0_rgba(154,103,0,0.2)]">
          <p>{geoError} Facility records are still listed in the panel.</p>
          <button
            type="button"
            onClick={() => setRetryKey((value) => value + 1)}
            className="mt-2 border border-[#9a6700] bg-white px-2 py-1 font-ui text-xs font-bold text-[#6b4a00]"
          >
            Retry boundaries
          </button>
        </div>
      )}

      {mapError && (
        <div className="absolute bottom-4 left-1/2 z-40 -translate-x-1/2 border border-[#b42318] bg-[#fdf0ef] px-3 py-2 font-ui text-xs text-[#8f1c13] shadow-[4px_4px_0_0_rgba(180,35,24,0.18)]">
          {mapError}
        </div>
      )}

    </div>
  );
}
