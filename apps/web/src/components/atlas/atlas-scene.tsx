"use client";

import { useEffect, useRef } from "react";

import { atlasShade, type AtlasFeatureCollection } from "@/lib/atlas";

import {
  AtlasRenderer,
  type AtlasSceneCallbacks,
  type AtlasSceneMarker,
} from "./atlas-three";

export function AtlasScene({
  features,
  context,
  selectedId,
  focusBox,
  resetSignal,
  markers,
  showMarkers,
  selectedFacilityId,
  highlightId,
  onSelect,
  onMarker,
  onHover,
  onError,
}: {
  features: AtlasFeatureCollection | null;
  context?: AtlasFeatureCollection | null;
  selectedId?: string | null;
  focusBox: [number, number, number, number] | null;
  resetSignal: number;
  markers: AtlasSceneMarker[];
  showMarkers: boolean;
  selectedFacilityId?: string | null;
  highlightId?: string | null;
  onSelect?: (id: string) => void;
  onMarker?: (id: string) => void;
  onHover?: (id: string | null) => void;
  onError?: () => void;
}) {
  const containerRef = useRef<HTMLDivElement>(null);
  const overlayRef = useRef<HTMLDivElement>(null);
  const rendererRef = useRef<AtlasRenderer | null>(null);
  const callbacksRef = useRef<AtlasSceneCallbacks>({ onSelect, onMarker, onHover, onError });

  useEffect(() => {
    callbacksRef.current = { onSelect, onMarker, onHover, onError };
  }, [onError, onHover, onMarker, onSelect]);

  useEffect(() => {
    const container = containerRef.current;
    const overlay = overlayRef.current;
    if (!container || !overlay) return;
    const renderer = new AtlasRenderer(container, overlay, callbacksRef);
    rendererRef.current = renderer;
    return () => {
      renderer.dispose();
      rendererRef.current = null;
    };
  }, []);

  useEffect(() => {
    rendererRef.current?.setData(features, atlasShade);
  }, [features]);

  useEffect(() => {
    rendererRef.current?.setContext(context ?? null);
  }, [context]);

  useEffect(() => {
    rendererRef.current?.setSelected(selectedId ?? null);
  }, [selectedId, features]);

  useEffect(() => {
    if (focusBox) rendererRef.current?.flyTo(focusBox);
    // `resetSignal` is intentionally part of the trigger: pressing Reset
    // re-frames the same bounds.
  }, [focusBox, resetSignal]);

  useEffect(() => {
    rendererRef.current?.setMarkers(showMarkers ? markers : []);
  }, [markers, showMarkers]);

  useEffect(() => {
    rendererRef.current?.setSelectedMarker(selectedFacilityId ?? null);
  }, [selectedFacilityId]);

  useEffect(() => {
    rendererRef.current?.setHighlight(highlightId ?? null);
  }, [highlightId, features]);

  return (
    <div className="absolute inset-0" aria-hidden="true">
      <div ref={containerRef} className="absolute inset-0" />
      <div
        ref={overlayRef}
        className="pointer-events-none absolute inset-0 overflow-hidden"
      />
    </div>
  );
}
