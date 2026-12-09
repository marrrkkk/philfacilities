"use client";

import type { ComponentProps } from "react";

import type { AtlasMarker, AtlasView } from "@/lib/atlas";

import { AtlasMap } from "./atlas-map";
import { SatelliteMap } from "./satellite-map";

type MapProps = ComponentProps<typeof AtlasMap>;
type SatelliteProps = ComponentProps<typeof SatelliteMap>;
type Props = {
  view: AtlasView;
  features: MapProps["features"];
  context: MapProps["context"];
  selectedId: string | null;
  focusId: string | null;
  selectedFacilityId: string | null;
  highlightId: string | null;
  markers: AtlasMarker[];
  displayMarkers: AtlasMarker[];
  resetSignal: number;
  showMarkers: boolean;
  geoLoading: boolean;
  areaName: string;
  focusBounds: SatelliteProps["bounds"];
  hasOpened3d: boolean;
  onSelectArea: (id: string) => void;
  onMarker: (marker: AtlasMarker) => void;
  onHover: (id: string | null) => void;
  onViewportChange: SatelliteProps["onViewportChange"];
};

export function AtlasMapLayer({
  view, features, context, selectedId, focusId, selectedFacilityId,
  highlightId, markers, displayMarkers, resetSignal, showMarkers, geoLoading, areaName,
  focusBounds, hasOpened3d, onSelectArea, onMarker, onHover, onViewportChange,
}: Props) {
  return (
    <>
      {view === "satellite" ? (
        <SatelliteMap
          features={features}
          context={context}
          selectedId={selectedId}
          selectedFacilityId={selectedFacilityId}
          markers={displayMarkers}
          resetSignal={resetSignal}
          showMarkers={showMarkers}
          areaName={areaName}
          bounds={focusBounds}
          onSelect={onSelectArea}
          onMarker={onMarker}
          onViewportChange={onViewportChange}
        />
      ) : (
        <AtlasMap
          features={features}
          context={context}
          selectedId={selectedId}
          focusId={focusId}
          selectedFacilityId={selectedFacilityId}
          highlightId={highlightId}
          markers={markers}
          mode={view}
          keepScene={hasOpened3d}
          resetSignal={resetSignal}
          showMarkers={showMarkers}
          areaName={areaName}
          // While the next collection loads, the previous shapes stay visible.
          // Disable area selection so a click cannot be interpreted against the
          // old level's ids; markers and breadcrumbs remain available.
          onSelect={geoLoading ? undefined : onSelectArea}
          onMarker={onMarker}
          onHover={geoLoading ? undefined : onHover}
        />
      )}

    </>
  );
}
