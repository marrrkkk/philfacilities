/**
 * Public atlas library surface. Implementation is grouped by responsibility:
 * `atlas/types` (shared shapes), `atlas/selection` (URL and PSGC rules), and
 * `atlas/geo` (boundary loading and geometry). Imports of `@/lib/atlas` stay
 * unchanged for callers.
 */
export * from "./atlas/types";
export * from "./atlas/selection";
export * from "./atlas/geo";
