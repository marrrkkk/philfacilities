"use client";

import { useSyncExternalStore } from "react";

import {
  LOCALE_CHANGED_EVENT,
  LOCALE_KEY,
  notifyLocaleChanged,
  parseLocale,
  type Locale,
} from "@/lib/i18n";

function subscribe(onChange: () => void): () => void {
  window.addEventListener("storage", onChange);
  window.addEventListener(LOCALE_CHANGED_EVENT, onChange);
  return () => {
    window.removeEventListener("storage", onChange);
    window.removeEventListener(LOCALE_CHANGED_EVENT, onChange);
  };
}

function readLocale(): Locale {
  try {
    return parseLocale(window.localStorage.getItem(LOCALE_KEY));
  } catch {
    return "en";
  }
}

/** Current UI locale; English on the server and on first paint. */
export function useLocale(): Locale {
  return useSyncExternalStore(subscribe, readLocale, () => "en");
}

export function setLocale(locale: Locale): void {
  try {
    window.localStorage.setItem(LOCALE_KEY, locale);
  } catch {
    // Storage blocked: still update the document language for this session.
  }
  document.documentElement.lang = locale;
  notifyLocaleChanged();
}
