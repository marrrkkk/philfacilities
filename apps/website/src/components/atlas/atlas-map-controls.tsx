"use client";

import { ArrowLeft, ArrowUpRight, ChevronRight, Layers, List, MapPin, RotateCcw, Search } from "lucide-react";

import { MapModeSwitch } from "@/components/map/map-mode-switch";
import { Input, Select } from "@/components/ui/input";
import {
  childListLabel,
  levelLabel,
  type AtlasLevel,
  type AtlasSelection,
  type AtlasView,
} from "@/lib/atlas";
import { formatNumber } from "@/lib/format";
import type { TermLabels } from "@/lib/taxonomy";
import { cn } from "@/lib/utils";

import { CATEGORY_ORDER, categoryColor, categoryLabel } from "./facility-atlas-helpers";

type AreaOption = { id: string; name: string };
type Crumb = { label: string; selection: AtlasSelection };

type TopBarProps = {
  level: AtlasLevel;
  breadcrumbs: Crumb[];
  visibleAreas: AreaOption[];
  listAreas: AreaOption[];
  showAreaList: boolean;
  showPanel: boolean;
  view: AtlasView;
  onGoUp: () => void;
  onNavigate: (selection: AtlasSelection) => void;
  onSelectArea: (id: string) => void;
  onChangeView: (view: AtlasView) => void;
  onReset: () => void;
  onTogglePanel: () => void;
};

type SidebarProps = {
  level: AtlasLevel;
  view: AtlasView;
  showList: boolean;
  showAreaList: boolean;
  showMarkers: boolean;
  showPanel: boolean;
  filter: string;
  visibleAreas: AreaOption[];
  listAreas: AreaOption[];
  selectedBarangay: string | null;
  hoveredAreaId: string | null;
  mappedCount: number;
  categoryLabels: TermLabels;
  onFilterChange: (value: string) => void;
  onHoverArea: (id: string | null) => void;
  onSelectArea: (id: string) => void;
  onChangeView: (view: AtlasView) => void;
  onReset: () => void;
  onToggleList: () => void;
  onToggleMarkers: () => void;
  onTogglePanel: () => void;
};


export function AtlasTopBar({
  level, breadcrumbs, visibleAreas, listAreas, showAreaList, showPanel, view,
  onGoUp, onNavigate, onSelectArea, onChangeView, onReset, onTogglePanel,
}: TopBarProps) {
  return (
    <>
      {/* Top-left navigation */}
      <div className="absolute left-4 right-4 top-4 z-30 flex flex-wrap items-center gap-2 md:right-auto md:max-w-[55%]">
        {level !== "country" && (
          <button
            type="button"
            onClick={onGoUp}
            aria-label="Up one level"
            className="flex h-9 w-9 shrink-0 items-center justify-center border border-border bg-white text-primary shadow-hard transition-colors hover:bg-selection"
          >
            <ArrowLeft aria-hidden="true" className="size-4" />
          </button>
        )}
        <nav
          aria-label="Breadcrumb"
          className="flex max-w-full flex-wrap items-center gap-1 border border-border bg-white px-3 py-1.5 font-ui text-xs shadow-hard"
        >
          {breadcrumbs.map((crumb, position) => (
            <span key={`${crumb.label}-${position}`} className="flex items-center gap-1">
              {position > 0 && <span className="text-surface-ink">/</span>}
              <button
                type="button"
                onClick={() => onNavigate(crumb.selection)}
                className={cn(
                  "max-w-[180px] truncate px-1 py-0.5 transition-colors hover:text-primary",
                  position === breadcrumbs.length - 1
                    ? "font-bold text-blue-dark"
                    : "text-muted-foreground",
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
                if (event.target.value) onSelectArea(event.target.value);
              }}
              className="bg-white shadow-hard"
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
              onChange={onChangeView}
              compact
              className="min-w-0 flex-[2]"
            />
            <button
              type="button"
              onClick={() => onReset()}
              className="flex h-9 min-w-0 flex-1 items-center justify-center gap-1 border border-border bg-white px-1.5 font-ui text-[12.5px] font-bold text-blue-dark shadow-hard"
            >
              <RotateCcw aria-hidden="true" className="size-4 shrink-0" />
              Reset
            </button>
            <button
              type="button"
              onClick={() => onTogglePanel()}
              className={cn(
                "flex h-9 min-w-0 flex-1 items-center justify-center gap-1 border border-border bg-white px-1.5 font-ui text-[12.5px] font-bold text-blue-dark shadow-hard",
                showPanel && "text-primary",
              )}
              aria-pressed={showPanel}
            >
              <List aria-hidden="true" className="size-4 shrink-0" />
              Details
            </button>
          </div>
        </div>
      </div>
    </>
  );
}

export function AtlasAreaSidebar({
  level, view, showList, showAreaList, showMarkers, showPanel, filter,
  visibleAreas, listAreas, selectedBarangay, hoveredAreaId, mappedCount,
  categoryLabels, onFilterChange, onHoverArea, onSelectArea, onChangeView,
  onReset, onToggleList, onToggleMarkers, onTogglePanel,
}: SidebarProps) {
  return (
    <>
      {/* Left column: child list + controls */}
      <div className="pointer-events-none absolute bottom-4 left-4 top-[4.5rem] z-20 hidden w-64 flex-col gap-2 md:flex [&>*]:pointer-events-auto">
        {showList && showAreaList && (
          <div className="flex min-h-0 flex-1 flex-col overflow-hidden border border-border bg-white shadow-hard-lg">
            <div className="border-b border-border p-2.5">
              <div className="mb-2 flex items-center justify-between px-1">
                <span className="font-ui text-[12.5px] font-bold text-foreground">
                  {childListLabel(level)}{" "}
                  <span className="font-normal text-muted-foreground">({listAreas.length})</span>
                </span>
                <Layers aria-hidden="true" className="size-3.5 text-primary" />
              </div>
              <label className="relative block">
                <Search
                  aria-hidden="true"
                  className="pointer-events-none absolute left-2.5 top-1/2 size-3.5 -translate-y-1/2 text-muted-foreground"
                />
                <span className="sr-only">Filter areas</span>
                <Input
                  value={filter}
                  onChange={(event) => onFilterChange(event.target.value)}
                  placeholder="Filter…"
                  className="h-9 pl-8 font-ui text-[13px]"
                />
              </label>
            </div>
            <ul className="flex-1 overflow-y-auto p-1.5" onMouseLeave={() => onHoverArea(null)}>
              {visibleAreas.map((area) => {
                const isHighlighted = area.id === hoveredAreaId;
                const isSelected = area.id === selectedBarangay;
                return (
                  <li key={area.id}>
                    <button
                      type="button"
                      aria-current={isSelected ? "true" : undefined}
                      onMouseEnter={() => onHoverArea(area.id)}
                      onFocus={() => onHoverArea(area.id)}
                      onBlur={() => onHoverArea(null)}
                      onClick={() => onSelectArea(area.id)}
                      className={cn(
                        "flex w-full items-center justify-between gap-2 px-2.5 py-1.5 text-left font-ui text-[13px] transition-colors",
                        isSelected
                          ? "bg-primary font-semibold text-white"
                          : isHighlighted
                            ? "bg-selection font-semibold text-primary"
                            : "text-slate-ink hover:bg-atlas-soft hover:text-primary",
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
                <li className="px-2.5 py-4 font-ui text-xs text-muted-foreground">No matching areas.</li>
              )}
            </ul>
          </div>
        )}

        <div className="border border-border bg-white p-1 shadow-hard-lg">
          <MapModeSwitch
            mode={view}
            onChange={onChangeView}
            className="mb-1 w-full shadow-none"
          />
          <button
            type="button"
            onClick={() => onReset()}
            className="flex w-full items-center gap-2 px-2.5 py-2 font-ui text-[13px] text-slate-ink transition-colors hover:bg-atlas-soft hover:text-primary"
          >
            <RotateCcw aria-hidden="true" className="size-4 shrink-0" />
            Reset view
          </button>
          <button
            type="button"
            onClick={() => onToggleList()}
            aria-pressed={showList}
            className="flex w-full items-center gap-2 px-2.5 py-2 font-ui text-[13px] text-slate-ink transition-colors hover:bg-atlas-soft hover:text-primary"
          >
            <List aria-hidden="true" className="size-4 shrink-0" />
            {showList ? "Hide list" : "Show list"}
          </button>
          <button
            type="button"
            onClick={() => onToggleMarkers()}
            aria-pressed={showMarkers}
            className={cn(
              "flex w-full items-center gap-2 px-2.5 py-2 font-ui text-[13px] transition-colors hover:bg-atlas-soft hover:text-primary",
              showMarkers ? "text-primary" : "text-muted-foreground",
            )}
          >
            <MapPin aria-hidden="true" className="size-4 shrink-0" />
            Facilities {showMarkers ? "on" : "off"}
          </button>
          <button
            type="button"
            onClick={() => onTogglePanel()}
            aria-pressed={showPanel}
            className="flex w-full items-center gap-2 px-2.5 py-2 font-ui text-[13px] text-slate-ink transition-colors hover:bg-atlas-soft hover:text-primary"
          >
            <ArrowUpRight aria-hidden="true" className="size-4 shrink-0" />
            {showPanel ? "Hide panel" : "Show panel"}
          </button>
        </div>

        <div className="hidden border border-border bg-white p-3 font-ui text-[12px] text-muted-foreground md:block">
          <div className="mb-1.5 flex items-center gap-2 text-slate-ink">
            Showing: <span className="font-semibold">{levelLabel(level)}</span>
            {mappedCount > 0 && (
              <span className="text-muted-foreground">· {formatNumber(mappedCount)} mapped</span>
            )}
          </div>
          {showMarkers && (
            <div className="grid grid-cols-2 gap-x-3 gap-y-1">
              {CATEGORY_ORDER.slice(0, 6).map((item) => (
                <span key={item} className="flex items-center gap-1.5">
                  <span
                    aria-hidden="true"
                    className="size-2 rounded-full"
                    style={{ background: categoryColor(item) }}
                  />
                  <span className="truncate">{categoryLabel(categoryLabels, item).replace(" facilities", "")}</span>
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
    </>
  );
}
