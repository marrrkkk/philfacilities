import assert from "node:assert/strict";
import { test } from "node:test";

import {
  EMERGENCY_HOTLINES,
  EMERGENCY_TOPICS,
  getEmergencyTopic,
} from "../src/lib/emergencies.ts";

test("exactly the three v1 topics, in order", () => {
  assert.deepEqual(
    EMERGENCY_TOPICS.map((t) => t.slug),
    ["animal-bite-rabies", "snakebite", "chest-pain-stroke"],
  );
  assert.equal(getEmergencyTopic("snakebite")?.title, "Snakebite");
  assert.equal(getEmergencyTopic("nope"), undefined);
});

test("every step carries an official source URL", () => {
  for (const topic of EMERGENCY_TOPICS) {
    assert.ok(topic.steps.length >= 3, topic.slug);
    for (const step of topic.steps) {
      assert.ok(step.text.length > 10);
      assert.ok(step.sourceUrl.startsWith("https://"), `${topic.slug}: ${step.sourceUrl}`);
    }
  }
});

test("CTAs point at honest directory filters", () => {
  assert.ok(
    getEmergencyTopic("animal-bite-rabies")?.capabilityCta.href.includes(
      "capability=animal_bite_center",
    ),
  );
  for (const slug of ["snakebite", "chest-pain-stroke"] as const) {
    const href = getEmergencyTopic(slug)?.capabilityCta.href ?? "";
    assert.ok(href.includes("type=health_facility"), href);
    assert.ok(href.includes("subtype=HOSPITAL"), href);
  }
});

test("snakebite page is honest that antivenom stock is not recorded", () => {
  const note = getEmergencyTopic("snakebite")?.notRecordedNote ?? "";
  assert.match(note, /antivenom stock is not recorded/i);
});

test("only verified hotlines are shown (911 + Red Cross 143)", () => {
  assert.deepEqual(
    EMERGENCY_HOTLINES.map((h) => h.number),
    ["911", "143"],
  );
  const emergency = EMERGENCY_HOTLINES.find((h) => h.number === "911");
  assert.ok(emergency);
  assert.equal(emergency.href, "tel:911");
  assert.ok(EMERGENCY_HOTLINES.every((h) => h.href.startsWith("tel:")));
  const serialized = JSON.stringify(EMERGENCY_HOTLINES);
  assert.ok(!serialized.includes("8524"), serialized);
  assert.ok(!serialized.includes("8807"), serialized);
});

test("chest-pain topic cites cardiovascular guidance, not only stroke", () => {
  const topic = getEmergencyTopic("chest-pain-stroke");
  assert.ok(topic?.steps.some((s) => s.sourceUrl.includes("cardiovascular-diseases")));
});
