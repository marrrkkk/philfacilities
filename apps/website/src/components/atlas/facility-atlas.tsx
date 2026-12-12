"use client";

import { useCallback, useEffect, useMemo, useRef, useState } from "react";

import { AtlasAreaSidebar, AtlasTopBar } from "@/components/atlas/atlas-map-controls";
import { AtlasDetailsPanel } from "@/components/atlas/atlas-details-panel";
import { AtlasMapLayer } from "@/components/atlas/atlas-map-layer";
import { AtlasStatusNotices, AtlasUnavailable } from "@/components/atlas/atlas-status";

import type { SatelliteViewport } from "@/components/atlas/satellite-map";
import {
  type FacilityMapPointsResponse,
  getFacilityMap,
  getStatistics,
  listFacilities,
} from "@/lib/api";
import {
  ATLAS_FILTER_KEYS,
  areaBbox,
  areaFilter,
  atlasSelectionLevel,
  featureArea,
  findArea,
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
  type AtlasMarker,
  type AtlasView,
} from "@/lib/atlas";
import { formatNumber } from "@/lib/format";
import type { TermLabels } from "@/lib/taxonomy";

import {
  CATEGORY_ORDER,
  areaOptions,
  breadcrumbTrail,
  filterAreaOptions,
  filterLabels,
  facilityName,
  facilityPlace,
  markersFromMapData,
  parseFilters,
  parseSelection,
  parseView,
  urlFor,
  type AtlasFacility,
  type CategoryCount,
  type CompactList,
  type SelectedFacility,
  type Selection,
} from "./facility-atlas-helpers";

// Category totals change only when the area or filters change. Keeping the
// last result per key makes drilling back out of an area instant and avoids
// re-running a dozen count queries for a panel the user has already seen.
const CATEGORY_CACHE_MS = 60_000;
const categoryCountCache = new Map<string, { at: number; counts: CategoryCount[] }>();

export function FacilityAtlas({
  initialRegion,
  initialProvince,
  initialMunicipality,
  initialBarangay,
  initialView = "2d",
  initialFilters = {},
  categoryLabels,
}: {
  initialRegion: string | null;
  initialProvince: string | null;
  initialMunicipality: string | null;
  initialBarangay: string | null;
  initialView?: AtlasView;
  initialFilters?: AtlasFacilityFilters;
  categoryLabels: TermLabels;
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
  // Marker requests at barangay level must not filter by barangay_code: most
  // facilities carry only a municipality-level location code, so that filter
  // made markers vanish (and undercount) in both 2D and satellite modes. The
  // map request is already scoped by the selected area's/viewport bbox, so
  // municipality scope + bbox keeps every facility actually in view. The
  // panel list and category counts keep the stricter barangay filter.
  const mapQueryFilters = useMemo(() => {
    if (level !== "barangay" || !selection.municipality) return queryFilters;
    return {
      ...facilityFilters,
      municipality_code: selection.municipality.padStart(10, "0"),
    };
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, [level, queryFilters, facilityFilterKey, selection.municipality]);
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
        ...mapQueryFilters,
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
  }, [bbox, level, mapEnabled, mapKey, mapQueryFilters]);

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
        ...mapQueryFilters,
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
  }, [mapQueryFilters, satelliteKey, satelliteScope, satelliteViewport, view]);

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
    const cached = categoryCountCache.get(key);
    const cachedIsFresh = Boolean(cached && Date.now() - cached.at < CATEGORY_CACHE_MS);

    function commitCounts(counts: CategoryCount[]) {
      if (controller.signal.aborted) return;
      categoryCountCache.set(key, { at: Date.now(), counts });
      while (categoryCountCache.size > 32) {
        const oldest = categoryCountCache.keys().next().value;
        if (oldest == null) break;
        categoryCountCache.delete(oldest);
      }
      setCategoryResult({ key, counts });
    }

    const hasFacilityFilters = Object.keys(facilityFilters).length > 0;

    // The counts are supporting detail for the side panel. Let the map, list
    // and tiles start first instead of competing for the same API workers.
    const timer = window.setTimeout(() => {
      if (cachedIsFresh && cached) {
        commitCounts(cached.counts);
        return;
      }
      if (level === "country" && !hasFacilityFilters) {
        getStatistics()
          .then((stats) => {
            commitCounts(
              Object.entries(stats.by_category ?? {})
                .map(([type, count]) => ({ type, count }))
                .sort((left, right) => right.count - left.count)
                .slice(0, 8),
            );
          })
          .catch(() => commitCounts([]));
        return;
      }

      Promise.all(
        CATEGORY_ORDER.map((item) =>
          listFacilities(
            { limit: 1, total: true, type: item, ...queryFilters },
            { signal: controller.signal },
          )
            .then((response) => ({ type: item, count: response.total }))
            .catch(() => null),
        ),
      )
        .then((rows) => {
          commitCounts(
            rows
              .filter(
                (row): row is CategoryCount =>
                  row !== null && typeof row.count === "number" && row.count > 0,
              )
              .sort((left, right) => right.count - left.count),
          );
        })
        .catch(() => commitCounts([]));
    }, cachedIsFresh ? 0 : 260);

    return () => {
      window.clearTimeout(timer);
      controller.abort();
    };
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

  const listAreas = useMemo(
    () => areaOptions(index, features, level, selection),
    [features, index, level, selection],
  );
  const visibleAreas = useMemo(() => filterAreaOptions(listAreas, filter), [filter, listAreas]);

  const totalCount = facilityTotal ?? activeMapData?.total ?? 0;
  const mappedCount = activeMapData?.total ?? 0;
  const maxCategory = categoryCounts?.reduce((max, item) => Math.max(max, item.count), 0) ?? 0;

  const breadcrumbs = useMemo(
    () => breadcrumbTrail(level, selection, regionArea, provinceArea, municipalityArea, selectedArea),
    [level, municipalityArea, provinceArea, regionArea, selectedArea, selection],
  );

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

  const activeFilterLabels = useMemo(
    () => filterLabels(facilityFilters, categoryLabels),
    [facilityFilters, categoryLabels],
  );

  if (indexError) return <AtlasUnavailable message={indexError} />;

  return (
    <div className="relative h-[calc(100dvh-var(--header-height))] min-h-[38rem] w-full overflow-hidden border-t border-border bg-atlas-bg">
      <div className="pointer-events-none absolute inset-0 atlas-backdrop" />

      <AtlasMapLayer
        view={view}
        features={features}
        context={context}
        selectedId={selection.barangay}
        focusId={level === "barangay" ? selection.barangay : null}
        selectedFacilityId={selectedFacility?.id ?? null}
        highlightId={geoLoading ? null : hoveredAreaId}
        markers={markers}
        displayMarkers={displayMarkers}
        resetSignal={resetSignal}
        showMarkers={showMarkers}
        geoLoading={geoLoading}
        areaName={fullAreaTitle}
        focusBounds={focusBounds}
        onSelectArea={selectArea}
        onMarker={handleFacilityMarker}
        onHover={setHoveredAreaId}
        onViewportChange={setSatelliteViewport}
      />

      <AtlasTopBar
        level={level}
        breadcrumbs={breadcrumbs}
        visibleAreas={visibleAreas}
        listAreas={listAreas}
        showAreaList={showAreaList}
        showPanel={showPanel}
        view={view}
        onGoUp={goUp}
        onNavigate={navigate}
        onSelectArea={selectArea}
        onChangeView={changeView}
        onReset={() => setResetSignal((value) => value + 1)}
        onTogglePanel={() => setShowPanel((value) => !value)}
      />


      <AtlasAreaSidebar
        level={level}
        view={view}
        showList={showList}
        showAreaList={showAreaList}
        showMarkers={showMarkers}
        showPanel={showPanel}
        filter={filter}
        visibleAreas={visibleAreas}
        listAreas={listAreas}
        selectedBarangay={selection.barangay}
        hoveredAreaId={hoveredAreaId}
        mappedCount={mappedCount}
        categoryLabels={categoryLabels}
        onFilterChange={setFilter}
        onHoverArea={setHoveredAreaId}
        onSelectArea={selectArea}
        onChangeView={changeView}
        onReset={() => setResetSignal((value) => value + 1)}
        onToggleList={() => setShowList((value) => !value)}
        onToggleMarkers={() => setShowMarkers((value) => !value)}
        onTogglePanel={() => setShowPanel((value) => !value)}
      />

      {/* Mobile panel toggle is in the top row. Desktop panel sits on the right. */}

      <AtlasDetailsPanel
        level={level}
        areaTitle={areaTitle}
        selectedAreaName={level !== "country" && selectedArea && selectedArea.name !== areaTitle ? selectedArea.name : null}
        subtitle={subtitle}
        activeFilterLabels={activeFilterLabels}
        onClearFilters={clearFacilityFilters}
        selectedFacility={selectedFacility}
        onClearSelectedFacility={() => setSelectedFacility(null)}
        totalCount={totalCount}
        facilitiesLoading={facilitiesLoading}
        mappedCount={mappedCount}
        mappedLoading={mappedLoading}
        categoryCounts={categoryCounts}
        maxCategory={maxCategory}
        showAreaList={showAreaList}
        listAreas={listAreas}
        selectedBarangay={selection.barangay}
        onHoverArea={setHoveredAreaId}
        onSelectArea={selectArea}
        facilities={facilities}
        displayMarkers={displayMarkers}
        showMarkers={showMarkers}
        onPickFacility={pickFacility}
        view={view}
        onChangeView={changeView}
        showPanel={showPanel}
        onTogglePanel={() => setShowPanel((value) => !value)}
        categoryLabels={categoryLabels}
      />
      <AtlasStatusNotices
        geoError={geoError}
        geoLoading={geoLoading}
        mapError={mapError}
        onRetryBoundaries={() => setRetryKey((value) => value + 1)}
      />

      {mapError && (
        <div className="absolute bottom-4 left-1/2 z-40 -translate-x-1/2 border border-destructive bg-danger-bg px-3 py-2 font-ui text-xs text-danger-ink shadow-danger">
          {mapError}
        </div>
      )}

    </div>
  );
}
