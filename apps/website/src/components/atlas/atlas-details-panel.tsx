"use client";

import Link from "next/link";
import { ArrowUpRight, X } from "lucide-react";

import {
  childListLabel,
  levelLabel,
  type AtlasLevel,
  type AtlasMarker,
  type AtlasView,
} from "@/lib/atlas";
import { formatNumber, PRECISION_LABELS, titleCase } from "@/lib/format";
import { SATELLITE_ATTRIBUTION } from "@/lib/map-style";
import type { TermLabels } from "@/lib/taxonomy";
import { cn } from "@/lib/utils";

import {
  LEVEL_NUMBER,
  categoryColor,
  categoryLabel,
  facilityName,
  facilityPlace,
  type AtlasFacility,
  type CategoryCount,
  type SelectedFacility,
} from "./facility-atlas-helpers";

type Props = {
  level: AtlasLevel;
  areaTitle: string;
  selectedAreaName: string | null;
  subtitle: string;
  activeFilterLabels: string[];
  onClearFilters: () => void;
  selectedFacility: SelectedFacility | null;
  onClearSelectedFacility: () => void;
  totalCount: number;
  facilitiesLoading: boolean;
  mappedCount: number;
  mappedLoading: boolean;
  categoryCounts: CategoryCount[] | null;
  maxCategory: number;
  showAreaList: boolean;
  listAreas: { id: string; name: string }[];
  selectedBarangay: string | null;
  onHoverArea: (id: string | null) => void;
  onSelectArea: (id: string) => void;
  facilities: AtlasFacility[];
  displayMarkers: AtlasMarker[];
  showMarkers: boolean;
  onPickFacility: (item: AtlasFacility) => void;
  view: AtlasView;
  onChangeView: (view: AtlasView) => void;
  showPanel: boolean;
  onTogglePanel: () => void;
  categoryLabels: TermLabels;
};

export function AtlasDetailsPanel({
  level,
  areaTitle,
  selectedAreaName,
  subtitle,
  activeFilterLabels,
  onClearFilters,
  selectedFacility,
  onClearSelectedFacility,
  totalCount,
  facilitiesLoading,
  mappedCount,
  mappedLoading,
  categoryCounts,
  maxCategory,
  showAreaList,
  listAreas,
  selectedBarangay,
  onHoverArea,
  onSelectArea,
  facilities,
  displayMarkers,
  showMarkers,
  onPickFacility,
  view,
  onChangeView,
  showPanel,
  onTogglePanel,
  categoryLabels,
}: Props) {
  return (
      <aside
        aria-label="Facility atlas details"
        className={cn(
          "absolute z-30 overflow-y-auto border border-border bg-white shadow-hard-panel transition-all duration-500",
          "inset-x-2 bottom-2 max-h-[55%] md:inset-x-auto md:bottom-4 md:right-4 md:top-[4.5rem] md:max-h-none md:w-[400px]",
          !showPanel && "translate-y-[calc(100%-3.25rem)] md:translate-x-[calc(100%+1.5rem)] md:translate-y-0",
        )}
      >
        <button
          type="button"
          onClick={() => onTogglePanel()}
          className="sticky top-0 z-10 flex w-full items-center justify-center border-b border-border bg-white py-2.5 font-ui text-[13px] font-bold text-primary md:hidden"
        >
          {showPanel ? "Hide details ▾" : "Show details ▴"}
        </button>

        <div className="px-5 pb-4 pt-5">
          <p className="eyebrow text-primary">
            Level {LEVEL_NUMBER[level]} · {levelLabel(level)}
          </p>
          <h1 className="mt-1.5 font-display text-2xl font-extrabold leading-tight tracking-tight text-foreground">
            {areaTitle}
          </h1>
          {level !== "country" && selectedAreaName ? (
            <p className="mt-1 font-ui text-xs text-muted-foreground">{selectedAreaName}</p>
          ) : null}
          <p className="mt-1 font-ui text-xs text-muted-foreground">{subtitle}</p>

          {activeFilterLabels.length > 0 && (
            <div className="mt-3 border border-accent bg-warning-soft p-2.5">
              <div className="flex items-center justify-between gap-2">
                <p className="eyebrow text-warning-ink">Directory filters</p>
                <button
                  type="button"
                  onClick={onClearFilters}
                  className="border border-warning/40 bg-white px-1.5 py-0.5 font-ui text-[10px] font-bold uppercase tracking-wide text-warning-ink hover:border-warning"
                >
                  Clear
                </button>
              </div>
              <div className="mt-1.5 flex flex-wrap gap-1">
                {activeFilterLabels.map((label) => (
                  <span
                    key={label}
                    className="border border-warning/30 bg-white px-1.5 py-0.5 font-ui text-[10px] text-warning-ink"
                  >
                    {label}
                  </span>
                ))}
              </div>
            </div>
          )}

          {selectedFacility && (
            <div className="mt-4 border border-primary/30 bg-surface-alt p-3">
              <div className="flex items-start justify-between gap-2">
                <div className="min-w-0">
                  <p className="eyebrow text-primary">Selected facility</p>
                  <p className="mt-1 font-display text-base font-extrabold leading-snug text-foreground">
                    {selectedFacility.name}
                  </p>
                  <p className="mt-1 font-ui text-xs text-muted-foreground">
                    {categoryLabel(categoryLabels, selectedFacility.facilityType)}
                    {selectedFacility.place ? ` · ${selectedFacility.place}` : ""}
                  </p>
                  {selectedFacility.precision ? (
                    <p className="mt-1 font-ui text-[11px] text-muted-foreground">
                      Location: {PRECISION_LABELS[selectedFacility.precision] ?? titleCase(selectedFacility.precision)}
                    </p>
                  ) : null}
                </div>
                <button
                  type="button"
                  onClick={() => onClearSelectedFacility()}
                  aria-label="Clear selected facility"
                  className="flex size-7 shrink-0 items-center justify-center border border-border bg-white text-muted-foreground hover:text-primary"
                >
                  <X aria-hidden="true" className="size-3.5" />
                </button>
              </div>
              <Link
                href={`/facilities/${selectedFacility.slug ?? selectedFacility.id}`}
                className="mt-3 inline-flex items-center gap-1 font-ui text-xs font-bold text-primary underline underline-offset-2 hover:text-blue-dark"
              >
                Open facility record
                <ArrowUpRight aria-hidden="true" className="size-3.5" />
              </Link>
            </div>
          )}

          <div className="mt-4 grid grid-cols-2 gap-2">
            <div className="border border-border bg-secondary p-3">
              <p className="font-display text-2xl font-extrabold tabular-nums text-blue-dark">
                {facilitiesLoading && totalCount === 0 ? "—" : formatNumber(totalCount)}
              </p>
              <p className="mt-0.5 font-ui text-[11px] text-muted-foreground">registry records</p>
            </div>
            <div className="border border-border bg-white p-3">
              <p className="font-display text-2xl font-extrabold tabular-nums text-primary">
                {mappedLoading && mappedCount === 0 ? "—" : formatNumber(mappedCount)}
              </p>
              <p className="mt-0.5 font-ui text-[11px] text-muted-foreground">mapped facilities</p>
            </div>
          </div>

          {categoryCounts && categoryCounts.length > 0 && (
            <section className="mt-5">
              <h2 className="font-display text-sm font-extrabold uppercase tracking-wide text-foreground">
                Facilities by category
              </h2>
              <ul className="mt-2 space-y-2">
                {categoryCounts.map((item) => (
                  <li key={item.type}>
                    <div className="mb-1 flex items-baseline justify-between gap-2 font-ui text-[12px]">
                      <span className="truncate text-slate-ink">{categoryLabel(categoryLabels, item.type)}</span>
                      <span className="tabular-nums font-semibold text-blue-dark">
                        {formatNumber(item.count)}
                      </span>
                    </div>
                    <div className="h-1.5 w-full bg-surface-line">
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
                <p className="mt-2 font-ui text-[11px] text-muted-foreground">
                  Counts from the published registry statistics.
                </p>
              ) : null}
            </section>
          )}

          {showAreaList && (
            <section className="mt-5">
              <h2 className="font-display text-sm font-extrabold uppercase tracking-wide text-foreground">
                {childListLabel(level)}{" "}
                <span className="font-sans text-xs font-normal normal-case tracking-normal text-muted-foreground">
                  ({listAreas.length})
                </span>
              </h2>
              <div className="mt-2 grid grid-cols-2 gap-1.5">
                {listAreas.map((area) => {
                  const isSelected = area.id === selectedBarangay;
                  return (
                    <button
                      key={area.id}
                      type="button"
                      aria-pressed={isSelected}
                      onMouseEnter={() => onHoverArea(area.id)}
                      onMouseLeave={() => onHoverArea(null)}
                      onClick={() => onSelectArea(area.id)}
                      className={cn(
                        "truncate border px-2.5 py-2 text-left font-ui text-xs transition-colors",
                        isSelected
                          ? "border-primary bg-primary font-semibold text-white"
                          : "border-line-soft bg-atlas-hover text-slate-ink hover:border-primary/40 hover:bg-selection hover:text-primary",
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
              <h2 className="font-display text-sm font-extrabold uppercase tracking-wide text-foreground">
                Recent facilities
              </h2>
              {mappedCount > 0 && showMarkers && (
                <span className="font-ui text-[11px] text-muted-foreground">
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
                  className="mt-2 space-y-2 border border-border bg-secondary p-3"
                >
                  <div className="h-3 w-3/4 animate-pulse bg-surface-skeleton" />
                  <div className="h-3 w-1/2 animate-pulse bg-surface-skeleton" />
                  <div className="h-3 w-2/3 animate-pulse bg-surface-skeleton" />
                </div>
              ) : (
                <p className="mt-2 border border-border bg-secondary p-3 font-ui text-xs text-muted-foreground">
                  No published facilities are recorded for this area yet.
                </p>
              )
            ) : (
              <ul className="mt-2 divide-y divide-line-soft border border-border">
                {facilities.slice(0, 6).map((item) => (
                  <li key={item.id}>
                    <div className="flex items-start gap-2 p-2.5 transition-colors hover:bg-atlas-hover">
                      <span
                        aria-hidden="true"
                        className="mt-1.5 size-2 shrink-0 rounded-full"
                        style={{ background: categoryColor(item.facility_type) }}
                      />
                      <div className="min-w-0 flex-1">
                        <Link
                          href={`/facilities/${item.slug ?? item.id}`}
                          className="block truncate font-ui text-[13px] font-semibold text-foreground hover:text-primary"
                        >
                          {facilityName(item)}
                        </Link>
                        <p className="mt-0.5 truncate font-ui text-[11px] text-muted-foreground">
                          {categoryLabel(categoryLabels, item.facility_type)}
                          {facilityPlace(item) ? ` · ${facilityPlace(item)}` : ""}
                        </p>
                      </div>
                      <button
                        type="button"
                        onClick={() => onPickFacility(item)}
                        className="shrink-0 border border-border bg-white px-1.5 py-1 font-ui text-[10px] font-bold uppercase tracking-wide text-primary hover:border-primary"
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

          <div className="mt-5 border-t border-border pt-3">
            <p className="font-ui text-[11px] leading-relaxed text-muted-foreground">
              Boundaries: PSA / NAMRIA (CC BY-IGO), via OCHA COD-AB and
              philippines-json-maps (MIT). A visual reference, not a legal survey. Facility
              positions keep their recorded precision; clustered markers are counts per grid
              cell.
            </p>
            {view === "satellite" ? (
              <p className="mt-2 font-ui text-[11px] leading-relaxed text-muted-foreground">
                {SATELLITE_ATTRIBUTION}
              </p>
            ) : null}
            <button
              type="button"
              onClick={() => onChangeView(view === "satellite" ? "3d" : "satellite")}
              className="mt-2 inline-flex items-center gap-1 font-ui text-xs font-bold text-primary underline underline-offset-2 hover:text-blue-dark"
            >
              {view === "satellite" ? "Open the 3D atlas" : "Open satellite imagery"}
              <ArrowUpRight aria-hidden="true" className="size-3.5" />
            </button>
          </div>
        </div>
      </aside>

  );
}
