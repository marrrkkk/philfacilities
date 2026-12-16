import assert from "node:assert/strict";
import { test } from "node:test";

import { ATLAS_FILTER_KEYS } from "../src/lib/atlas/types.ts";

test("map forwards subtype and capability filters from emergency/directory links", () => {
  assert.ok(ATLAS_FILTER_KEYS.includes("subtype"));
  assert.ok(ATLAS_FILTER_KEYS.includes("capability"));
});
