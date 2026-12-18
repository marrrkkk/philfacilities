import assert from "node:assert/strict";
import { test } from "node:test";

import {
  facilityTypeChips,
  facilityTypeHref,
  facilityTypeLabel,
} from "../src/lib/facility-types.ts";

test("plain labels replace abstract taxonomy labels for known types", () => {
  assert.equal(facilityTypeLabel("school", "Education"), "Schools");
  assert.equal(facilityTypeLabel("health_facility", "Healthcare"), "Health facilities");
  assert.equal(facilityTypeLabel("government_office", "Government administration"), "Government offices");
  assert.equal(facilityTypeLabel("library", "Library and knowledge"), "Libraries");
});

test("unknown types keep the taxonomy label, then the code", () => {
  assert.equal(facilityTypeLabel("new_type", "New type"), "New type");
  assert.equal(facilityTypeLabel("new_type"), "new_type");
});

test("href filters by category type and preserves region_code only", () => {
  const current = new URLSearchParams(
    "region_code=07&cursor=abc&type=library&subtype=PUBLIC_LIBRARY&capability=blood_service",
  );
  const href = facilityTypeHref("school", current);
  assert.equal(href, "/directory?type=school&region_code=07");
});

test("chips map categories in order with plain labels", () => {
  const chips = facilityTypeChips([
    { code: "health_facility", label: "Healthcare" },
    { code: "school", label: "Education" },
  ]);
  assert.deepEqual(chips, [
    { code: "health_facility", label: "Health facilities", href: "/directory?type=health_facility" },
    { code: "school", label: "Schools", href: "/directory?type=school" },
  ]);
});
