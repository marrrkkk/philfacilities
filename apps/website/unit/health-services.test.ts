import assert from "node:assert/strict";
import { test } from "node:test";

import { capabilityStates } from "../src/lib/health-services.ts";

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
