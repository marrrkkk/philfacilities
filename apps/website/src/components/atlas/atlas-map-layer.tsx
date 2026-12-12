"use client";

import type { ComponentProps } from "react";

import type { AtlasMarker, AtlasView } from "@/lib/atlas";

import { AtlasMap } from "./atlas-map";
import { SatelliteMap } from "./satellite-map";

type SatelliteProps = ComponentProps<typeof SatelliteMap>;
type Props = {
  view: AtlasView;
  features: ComponentProps<typeof AtlasMap>["features"];
  context: SatelliteProps["context"];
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
  onSelectArea: (id: string) => void;
  onMarker: (marker: AtlasMarker) => void;
  onHover: (id: string | null) => void;
  onViewportChange: SatelliteProps["onViewportChange"];
};

export function AtlasMapLayer({
  view, features, context, selectedId, focusId, selectedFacilityId,
  highlightId, markers, displayMarkers, resetSignal, showMarkers, geoLoading, areaName,
  focusBounds, onSelectArea, onMarker, onHover, onViewportChange,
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
          resetSignal={resetSignal}
          features={features}
          selectedId={selectedId}
          focusId={focusId}
          selectedFacilityId={selectedFacilityId}
          highlightId={highlightId}
          markers={markers}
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
