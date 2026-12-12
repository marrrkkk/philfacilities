"use client";

import { Box, Map, Satellite } from "lucide-react";

import type { AtlasView } from "@/lib/atlas";
import { cn } from "@/lib/utils";

const MODES: {
  value: AtlasView;
  label: string;
  ariaLabel: string;
  icon: typeof Box;
}[] = [
  { value: "3d", label: "3D", ariaLabel: "3D map", icon: Box },
  { value: "2d", label: "2D", ariaLabel: "2D map", icon: Map },
  { value: "satellite", label: "Satellite", ariaLabel: "Satellite map", icon: Satellite },
];

export function MapModeSwitch({
  mode,
  onChange,
  compact = false,
  className,
}: {
  mode: AtlasView;
  onChange: (mode: AtlasView) => void;
  compact?: boolean;
  className?: string;
}) {
  return (
    <div
      role="group"
      aria-label="Map mode"
      className={cn(
        "flex overflow-hidden border-2 border-[#0b0c0c] bg-white",
        className,
      )}
    >
      {MODES.map((item) => {
        const Icon = item.icon;
        const active = mode === item.value;
        return (
          <button
            key={item.value}
            type="button"
            aria-label={item.ariaLabel}
            aria-pressed={active}
            onClick={() => onChange(item.value)}
            className={cn(
              "flex min-w-0 flex-1 items-center justify-center gap-1.5 font-sans transition-colors",
              compact ? "h-9 px-2 text-sm" : "h-10 px-3 text-base",
              active
                ? "bg-[#0b0c0c] font-bold text-white"
                : "text-[#0b0c0c] hover:bg-[#f4f8fb]",
            )}
          >
            <Icon aria-hidden="true" className="size-4 shrink-0" />
            <span className={cn("truncate", compact && "hidden sm:inline")}>{item.label}</span>
          </button>
        );
      })}
    </div>
  );
}
