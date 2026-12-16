/**
 * Client-side compare selection: facility ids only (max 3). The compare
 * page re-fetches every record by id, so nothing stale is ever rendered
 * from storage.
 */
export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export const COMPARE_KEY = "philfacilities_compare_ids_v1";
export const COMPARE_MAX = 3;
export const COMPARE_CHANGED_EVENT = "philfacilities:compare-changed";

export function notifyCompareChanged(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(COMPARE_CHANGED_EVENT));
  }
}

function defaultStorage(): StorageLike | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

export function loadCompareIds(storage: StorageLike | null = defaultStorage()): string[] {
  if (!storage) return [];
  try {
    const raw = storage.getItem(COMPARE_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    const ids = parsed.filter((v): v is string => typeof v === "string" && v.length > 0);
    return [...new Set(ids)].slice(0, COMPARE_MAX);
  } catch {
    return [];
  }
}

export function toggleCompareId(
  id: string,
  storage: StorageLike | null = defaultStorage(),
): string[] {
  const current = loadCompareIds(storage);
  let next: string[];
  if (current.includes(id)) {
    next = current.filter((entry) => entry !== id);
  } else if (current.length >= COMPARE_MAX) {
    next = current;
  } else {
    next = [...current, id];
  }
  if (storage) {
    try {
      storage.setItem(COMPARE_KEY, JSON.stringify(next));
    } catch {
      // Storage blocked/full: in-memory result still drives this render.
    }
  }
  return next;
}
