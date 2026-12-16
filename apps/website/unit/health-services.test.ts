import assert from "node:assert/strict";
import { test } from "node:test";

import {
  capabilityStates,
  HEALTH_SERVICES,
  healthServiceBySubtype,
  healthServiceHref,
} from "../src/lib/health-services.ts";

test("every chip maps to an existing subtype or audited capability filter", () => {
  for (const service of HEALTH_SERVICES) {
    const href = healthServiceHref(service);
    assert.ok(href.startsWith("/directory?type=health_facility&"), href);
    if (service.capability) {
      assert.ok(href.includes(`capability=${service.capability}`), href);
    } else {
      assert.match(service.subtype ?? "", /^[A-Z_]+$/);
      assert.ok(href.includes(`subtype=${service.subtype}`), href);
    }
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

test("blood, dialysis and birthing chips link by audited capability (ADR 0017)", () => {
  const expected: Record<string, string> = {
    "blood-centers": "blood_service",
    dialysis: "dialysis_center",
    "birthing-homes": "birthing_home",
  };
  for (const [chip, capability] of Object.entries(expected)) {
    const service = HEALTH_SERVICES.find((s) => s.code === chip);
    assert.ok(service, chip);
    const href = healthServiceHref(service);
    assert.ok(href.includes(`capability=${capability}`), `${chip}: ${href}`);
    assert.ok(!href.includes("subtype="), `${chip}: ${href}`);
  }
});

test("animal bite chip links by audited capability, not subtype", () => {
  const animalBite = HEALTH_SERVICES.find((s) => s.code === "animal-bite");
  assert.ok(animalBite);
  const href = healthServiceHref(animalBite);
  assert.ok(href.includes("capability=animal_bite_center"), href);
  assert.ok(!href.includes("subtype="), href);
});

test("capabilityStates marks only the stated detail as available", () => {
  const states = capabilityStates("Animal Bite Treatment Center");
  const byCode = Object.fromEntries(states.map((s) => [s.code, s.state]));
  assert.equal(byCode.animal_bite_center, "available");
  assert.equal(byCode.dialysis_center, "not_recorded");
  assert.equal(byCode.blood_service, "not_recorded");
  assert.equal(byCode.birthing_home, "not_recorded");
  assert.ok(states.every((s) => s.state !== "not_available"));
});

test("capabilityStates with no detail records nothing as available", () => {
  for (const detail of [null, undefined, "", "Hospital"]) {
    assert.ok(capabilityStates(detail).every((s) => s.state === "not_recorded"));
  }
});

test("known subtypes resolve, unknown subtypes do not", () => {
  assert.equal(healthServiceBySubtype("HOSPITAL")?.code, "hospitals");
  assert.equal(healthServiceBySubtype("LIBRARY"), undefined);
});
