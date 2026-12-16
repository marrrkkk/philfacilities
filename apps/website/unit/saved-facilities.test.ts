import assert from "node:assert/strict";
import { test } from "node:test";

import {
  loadSavedFacilities,
  SAVED_KEY,
  toggleSavedFacility,
  type SavedFacilityRef,
  type StorageLike,
} from "../src/lib/saved-facilities.ts";

function fakeStorage(initial: Record<string, string> = {}): StorageLike & { map: Map<string, string> } {
  const map = new Map(Object.entries(initial));
  return {
    map,
    getItem: (key) => map.get(key) ?? null,
    setItem: (key, value) => void map.set(key, value),
  };
}

const ref = (id: string): SavedFacilityRef => ({
  id,
  slug: `slug-${id}`,
  displayName: `Facility ${id}`,
  savedAt: "2026-12-16T00:00:00.000Z",
});

test("toggle adds then removes by id and persists identifiers only", () => {
  const storage = fakeStorage();
  assert.deepEqual(toggleSavedFacility(ref("a"), storage), [ref("a")]);
  const raw = storage.map.get(SAVED_KEY) ?? "";
  assert.ok(!raw.includes("telephone"), raw);
  assert.ok(!raw.includes("address"), raw);
  assert.deepEqual(JSON.parse(raw), [ref("a")]);
  assert.deepEqual(toggleSavedFacility(ref("a"), storage), []);
  assert.deepEqual(loadSavedFacilities(storage), []);
});

test("load drops corrupt JSON and invalid entries", () => {
  assert.deepEqual(loadSavedFacilities(fakeStorage({ [SAVED_KEY]: "not json" })), []);
  const storage = fakeStorage({
    [SAVED_KEY]: JSON.stringify([ref("ok"), { id: 3 }, { displayName: "No id" }, null]),
  });
  assert.deepEqual(loadSavedFacilities(storage), [ref("ok")]);
});

test("load with no storage returns empty (server-safe); toggle is in-memory only", () => {
  assert.deepEqual(loadSavedFacilities(null), []);
  assert.deepEqual(toggleSavedFacility(ref("x"), null), [ref("x")]);
  assert.deepEqual(loadSavedFacilities(null), []);
});
