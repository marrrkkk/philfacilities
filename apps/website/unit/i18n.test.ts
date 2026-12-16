import assert from "node:assert/strict";
import { test } from "node:test";

import { LOCALES, parseLocale, t, UI_KEYS, UI_STRINGS } from "../src/lib/i18n.ts";

test("every locale translates every UI key", () => {
  for (const locale of LOCALES) {
    for (const key of UI_KEYS) {
      assert.ok(UI_STRINGS[locale][key]?.trim(), `${locale}.${key}`);
    }
  }
});

test("t falls back to English for unknown keys/locales", () => {
  assert.equal(t("fil", "nav_directory"), "Direktoryo");
  assert.equal(t("ceb", "nav_map"), "Mapa");
  // @ts-expect-error runtime fallback for untyped callers
  assert.equal(t("fil", "does_not_exist"), "does_not_exist");
  // @ts-expect-error runtime fallback for untyped callers
  assert.equal(t("xx", "nav_directory"), "Directory");
});

test("parseLocale accepts supported codes and defaults to English", () => {
  assert.equal(parseLocale("fil"), "fil");
  assert.equal(parseLocale("ceb"), "ceb");
  assert.equal(parseLocale("en"), "en");
  assert.equal(parseLocale("fr"), "en");
  assert.equal(parseLocale(null), "en");
  assert.equal(parseLocale(undefined), "en");
});
