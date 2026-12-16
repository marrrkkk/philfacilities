/**
 * Interface-language (UI chrome) strings in English, Filipino, and Cebuano.
 *
 * Scope is deliberately chrome only: navigation, buttons, and section
 * headings. Facility names, source values, addresses, taxonomy labels and
 * emergency medical copy are never translated here — they stay exactly as
 * published. Missing keys fall back to English rather than rendering blank.
 */
export type Locale = "en" | "fil" | "ceb";

export const LOCALES: readonly Locale[] = ["en", "fil", "ceb"];

export const UI_KEYS = [
  "nav_directory",
  "nav_map",
  "nav_saved",
  "nav_emergency",
  "nav_data",
  "nav_methodology",
  "nav_api",
  "nav_mcp",
  "nav_about",
  "menu",
  "save",
  "saved",
  "compare",
  "before_you_go",
  "find_by_service",
  "near_me",
] as const;

export type UiKey = (typeof UI_KEYS)[number];

export const LOCALE_KEY = "pf_locale";
export const LOCALE_CHANGED_EVENT = "philfacilities:locale-changed";

export const UI_STRINGS: Record<Locale, Record<UiKey, string>> = {
  en: {
    nav_directory: "Directory",
    nav_map: "Map",
    nav_saved: "Saved",
    nav_emergency: "Emergency",
    nav_data: "Data & Sources",
    nav_methodology: "Methodology",
    nav_api: "API",
    nav_mcp: "MCP",
    nav_about: "About",
    menu: "Menu",
    save: "Save",
    saved: "Saved",
    compare: "Compare",
    before_you_go: "Before you go",
    find_by_service: "Find by service",
    near_me: "Near me",
  },
  fil: {
    nav_directory: "Direktoryo",
    nav_map: "Mapa",
    nav_saved: "Na-save",
    nav_emergency: "Emergency",
    nav_data: "Data at Pinagmulan",
    nav_methodology: "Metodolohiya",
    nav_api: "API",
    nav_mcp: "MCP",
    nav_about: "Tungkol",
    menu: "Menu",
    save: "I-save",
    saved: "Na-save",
    compare: "Ihambing",
    before_you_go: "Bago ka pumunta",
    find_by_service: "Maghanap ayon sa serbisyo",
    near_me: "Malapit sa akin",
  },
  ceb: {
    nav_directory: "Direktoryo",
    nav_map: "Mapa",
    nav_saved: "Na-save",
    nav_emergency: "Emergency",
    nav_data: "Data ug Gigikanan",
    nav_methodology: "Metodolohiya",
    nav_api: "API",
    nav_mcp: "MCP",
    nav_about: "Bahin",
    menu: "Menu",
    save: "I-save",
    saved: "Na-save",
    compare: "Itandi",
    before_you_go: "Sa dili pa moadto",
    find_by_service: "Pangitaa pinaagi sa serbisyo",
    near_me: "Duol kanako",
  },
};

export function parseLocale(value: string | null | undefined): Locale {
  return value === "fil" || value === "ceb" ? value : "en";
}

export function t(locale: Locale, key: UiKey): string {
  const strings = UI_STRINGS[locale] ?? UI_STRINGS.en;
  return strings[key] ?? UI_STRINGS.en[key] ?? key;
}

export function notifyLocaleChanged(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(LOCALE_CHANGED_EVENT));
  }
}
