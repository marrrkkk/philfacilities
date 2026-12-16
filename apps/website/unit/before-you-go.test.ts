import assert from "node:assert/strict";
import { test } from "node:test";

import {
  accreditationSummary,
  bedCapacitySource,
  directionsUrl,
  publishedPhones,
  telHref,
} from "../src/lib/before-you-go.ts";

test("directions require coordinates with known precision", () => {
  assert.equal(
    directionsUrl(7.0672, 125.6021, "building"),
    "https://www.openstreetmap.org/directions?to=7.0672%2C125.6021",
  );
  assert.equal(directionsUrl(7.0672, 125.6021, "unknown"), null);
  assert.equal(directionsUrl(null, 125.6021, "building"), null);
  assert.equal(directionsUrl(7.0672, null, "building"), null);
});

test("telHref normalises published phones and rejects short junk", () => {
  assert.equal(telHref("(082) 222-8000"), "tel:(082)222-8000");
  assert.equal(telHref("+63 82 222 8000"), "tel:+63822228000");
  assert.equal(telHref(""), null);
  assert.equal(telHref(null), null);
  assert.equal(telHref("123"), null);
});

test("publishedPhones dedupes by normalised phone keeping first as-of", () => {
  const phones = publishedPhones([
    { telephone: "(082) 222-8000", source_as_of: "2026-09-01" },
    { telephone: "(082)222-8000", source_as_of: "2026-10-01" },
    { telephone: " ", source_as_of: null },
    { telephone: "(02) 8888-8999", source_as_of: null },
  ]);
  assert.deepEqual(phones, [
    { phone: "(082) 222-8000", sourceAsOf: "2026-09-01" },
    { phone: "(02) 8888-8999", sourceAsOf: null },
  ]);
});

test("accreditationSummary groups by authority with latest as-of and validity", () => {
  const summary = accreditationSummary([
    { authority: "PhilHealth", source_as_of: "2025-01-01", valid_until: "2025-12-31" },
    { authority: "PhilHealth", source_as_of: "2026-06-01", valid_until: "2026-12-31" },
    { authority: "DOH", source_as_of: null, valid_until: null },
  ]);
  assert.deepEqual(summary, [
    { authority: "DOH", sourceAsOf: null, validUntil: null },
    { authority: "PhilHealth", sourceAsOf: "2026-06-01", validUntil: "2026-12-31" },
  ]);
  assert.deepEqual(accreditationSummary([]), []);
});

test("bed capacity prefers health profile then accreditation, never zero-fakes", () => {
  assert.deepEqual(bedCapacitySource(250, 200), { value: 250, source: "health profile" });
  assert.deepEqual(bedCapacitySource(null, 200), { value: 200, source: "PhilHealth accreditation" });
  assert.equal(bedCapacitySource(null, null), null);
  assert.deepEqual(bedCapacitySource(0, null), { value: 0, source: "health profile" });
});
