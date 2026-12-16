import assert from "node:assert/strict";
import { test } from "node:test";

import { formatDistanceLabel, parseNearParams } from "../src/lib/near-me.ts";

test("parseNearParams accepts valid coordinates and defaults radius", () => {
  assert.deepEqual(parseNearParams(new URLSearchParams("near=1&lat=14.6&lon=121.0")), {
    lat: 14.6,
    lon: 121.0,
    radiusM: 5000,
  });
  assert.deepEqual(
    parseNearParams(new URLSearchParams("near=1&lat=14.6&lon=121.0&radius_m=2000")),
    { lat: 14.6, lon: 121.0, radiusM: 2000 },
  );
});

test("parseNearParams rejects inactive, malformed and out-of-range input", () => {
  assert.equal(parseNearParams(new URLSearchParams("lat=14.6&lon=121.0")), null);
  assert.equal(parseNearParams(new URLSearchParams("near=1&lat=999&lon=121.0")), null);
  assert.equal(parseNearParams(new URLSearchParams("near=1&lat=abc&lon=121.0")), null);
  assert.equal(parseNearParams(new URLSearchParams("near=1&lat=14.6")), null);
  assert.equal(
    parseNearParams(new URLSearchParams("near=1&lat=14.6&lon=121.0&radius_m=999999")),
    null,
  );
});

test("distance label is straight-line and carries precision", () => {
  assert.equal(
    formatDistanceLabel(850, "Building"),
    "≈ 850 m straight-line · recorded point: Building",
  );
  assert.equal(
    formatDistanceLabel(12345, "Barangay centroid"),
    "≈ 12.3 km straight-line · recorded point: Barangay centroid",
  );
});
