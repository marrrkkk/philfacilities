/**
 * Client-side saved-facility references. Only identifiers are stored —
 * never facility payloads — so the list always re-fetches current data
 * and cannot render stale coordinates/phones after a merge or edit.
 */
export interface SavedFacilityRef {
  id: string;
  slug: string | null;
  displayName: string;
  savedAt: string;
}

export interface StorageLike {
  getItem(key: string): string | null;
  setItem(key: string, value: string): void;
}

export const SAVED_KEY = "philfacilities_saved_facilities_v1";

/** Dispatched on `window` after any saved-list change so mounted islands sync. */
export const SAVED_CHANGED_EVENT = "philfacilities:saved-changed";

export function notifySavedChanged(): void {
  if (typeof window !== "undefined") {
    window.dispatchEvent(new Event(SAVED_CHANGED_EVENT));
  }
}

function defaultStorage(): StorageLike | null {
  try {
    return typeof window === "undefined" ? null : window.localStorage;
  } catch {
    return null;
  }
}

function isValidRef(value: unknown): value is SavedFacilityRef {
  if (typeof value !== "object" || value === null) return false;
  const ref = value as Record<string, unknown>;
  return (
    typeof ref.id === "string" &&
    ref.id.length > 0 &&
    typeof ref.displayName === "string" &&
    ref.displayName.length > 0 &&
    (typeof ref.slug === "string" || ref.slug === null) &&
    typeof ref.savedAt === "string"
  );
}

export function loadSavedFacilities(storage: StorageLike | null = defaultStorage()): SavedFacilityRef[] {
  if (!storage) return [];
  try {
    const raw = storage.getItem(SAVED_KEY);
    if (!raw) return [];
    const parsed: unknown = JSON.parse(raw);
    if (!Array.isArray(parsed)) return [];
    return parsed.filter(isValidRef);
  } catch {
    return [];
  }
}

function persist(refs: SavedFacilityRef[], storage: StorageLike | null): SavedFacilityRef[] {
  if (storage) {
    try {
      storage.setItem(SAVED_KEY, JSON.stringify(refs));
    } catch {
      // Storage full/blocked: the in-memory result still drives this render.
    }
  }
  return refs;
}

export function toggleSavedFacility(
  ref: SavedFacilityRef,
  storage: StorageLike | null = defaultStorage(),
): SavedFacilityRef[] {
  const current = loadSavedFacilities(storage);
  const next = current.some((entry) => entry.id === ref.id)
    ? current.filter((entry) => entry.id !== ref.id)
    : [...current, ref];
  return persist(next, storage);
}

export function isSavedFacility(id: string, storage: StorageLike | null = defaultStorage()): boolean {
  return loadSavedFacilities(storage).some((entry) => entry.id === id);
}

export function removeSavedFacility(id: string, storage: StorageLike | null = defaultStorage()): SavedFacilityRef[] {
  return persist(loadSavedFacilities(storage).filter((entry) => entry.id !== id), storage);
}
