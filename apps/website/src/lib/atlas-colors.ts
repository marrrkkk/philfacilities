/**
 * Single source of truth for colours used by the atlas renderers.
 *
 * Tailwind classes can read the CSS tokens in `app/globals.css`, but SVG,
 * canvas and Three.js need concrete colour strings. Keep those literals here
 * instead of repeating them across render passes and components. When a token
 * changes in `globals.css`, change it here in the same commit.
 */

export const MARKER_COLORS: Record<string, string> = {
  school: "#0038a8",
  health_facility: "#c2410c",
  government_office: "#6d28d9",
  emergency_facility: "#b91c1c",
  library: "#0f766e",
  museum: "#a16207",
  public_market: "#b45309",
  public_space: "#15803d",
  transport_facility: "#475569",
  utility_facility: "#7c3aed",
  environmental_monitoring: "#0891b2",
  cultural_facility: "#be185d",
  social_welfare_facility: "#db2777",
  community_facility: "#1c64f2",
};

export const MARKER_FALLBACK = "#1c64f2";

export function markerColor(type: string): string {
  return MARKER_COLORS[type] ?? MARKER_FALLBACK;
}

/** Seven-tint sequence shared by the 2D SVG and 3D scene (mirrors --atlas-shade-*). */
export const ATLAS_SHADES = [
  "#dbe8ff",
  "#e6efff",
  "#d2e1ff",
  "#eaf2ff",
  "#cddcfc",
  "#dfeaff",
  "#d7e5ff",
];

/** Colours used by the satellite canvas draw passes. */
export const SATELLITE_COLORS = {
  ocean: "#0b1c2c",
  cluster: "#0038a8",
  sun: "#fcd116",
  white: "#ffffff",
  markerFallback: MARKER_FALLBACK,
  contextFill: "rgba(255, 255, 255, 0.035)",
  contextStroke: "rgba(196, 219, 246, 0.6)",
  areaFill: "rgba(0, 56, 168, 0.12)",
  areaStroke: "rgba(143, 180, 251, 0.92)",
  selectedFill: "rgba(252, 209, 22, 0.24)",
  selectedStroke: "#fcd116",
  hoverFill: "rgba(143, 180, 251, 0.3)",
  hoverStroke: "#ffffff",
} as const;

/** Three.js scene colours (hex strings for THREE.Color, numbers for materials). */
export const THREE_COLORS = {
  hover: "#8fb4fb",
  selectedFrom: "#1c64f2",
  selectedTo: "#004072",
  selectedOutline: 0x004072,
  outline: 0x1c64f2,
  contextFill: 0xeef3fb,
  contextLine: 0xb9d3f2,
} as const;

/** Colours used by the 2D SVG plan and the profile MapLibre marker. */
export const MAP_UI_COLORS = {
  primary: "#0038a8",
  header: "#00226e",
  hover: "#8fb4fb",
  white: "#ffffff",
  halo: "rgba(0, 56, 168, 0.16)",
} as const;
