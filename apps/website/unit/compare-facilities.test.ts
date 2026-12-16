import assert from "node:assert/strict";
import { test } from "node:test";

import {
  COMPARE_MAX,
  loadCompareIds,
  toggleCompareId,
  type StorageLike,
} from "../src/lib/compare-facilities.ts";

function fakeStorage(initial: Record<string, string> = {}): StorageLike {
  const map = new Map(Object.entries(initial));
  return {
    getItem: (key) => map.get(key) ?? null,
    setItem: (key, value) => void map.set(key, value),
  };
}

test("toggle adds, removes, dedupes and caps at COMPARE_MAX", () => {
  const storage = fakeStorage();
  assert.deepEqual(toggleCompareId("a", storage), ["a"]);
  assert.deepEqual(toggleCompareId("a", storage), []);
  toggleCompareId("a", storage);
  toggleCompareId("b", storage);
  toggleCompareId("c", storage);
  assert.equal(COMPARE_MAX, 3);
  assert.deepEqual(toggleCompareId("d", storage), ["a", "b", "c"]);
  assert.deepEqual(loadCompareIds(storage), ["a", "b", "c"]);
});

test("corrupt storage loads as empty; non-string ids are dropped", () => {
  assert.deepEqual(loadCompareIds(fakeStorage({ k: "x" })), []);
  assert.deepEqual(loadCompareIds(null), []);
});
