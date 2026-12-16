import assert from "node:assert/strict";
import { test } from "node:test";

import { HEALTH_SERVICES, healthServiceBySubtype, healthServiceHref } from "../src/lib/health-services.ts";

test("every chip maps to an existing health subtype filter", () => {
  for (const service of HEALTH_SERVICES) {
    assert.match(service.subtype, /^[A-Z_]+$/);
    const href = healthServiceHref(service);
    assert.ok(href.startsWith("/directory?type=health_facility&subtype="), href);
    assert.ok(href.includes(`subtype=${service.subtype}`), href);
  }
});

test("href preserves region_code and drops cursor", () => {
  const dialysis = HEALTH_SERVICES.find((s) => s.code === "dialysis");
  assert.ok(dialysis);
  const current = new URLSearchParams("region_code=07&cursor=abc&type=school");
  const href = healthServiceHref(dialysis, current);
  assert.ok(href.includes("region_code=07"), href);
  assert.ok(!href.includes("cursor"), href);
  assert.ok(!href.includes("type=school"), href);
});

test("known subtypes resolve, unknown subtypes do not", () => {
  assert.equal(healthServiceBySubtype("DIALYSIS_CENTER")?.code, "dialysis");
  assert.equal(healthServiceBySubtype("LIBRARY"), undefined);
});
