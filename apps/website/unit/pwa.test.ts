import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

test("manifest is scoped to the app basePath and standalone", () => {
  // manifest.ts is static config behind Next's "@/" alias, which plain node
  // cannot resolve; assert its declared values from source instead.
  const source = readFileSync(new URL("../src/app/manifest.ts", import.meta.url), "utf8");
  assert.ok(source.includes('display: "standalone"'));
  assert.ok(source.includes("start_url: `${basePath}/`"), source);
  assert.ok(source.includes("scope: `${basePath}/`"), source);
  assert.ok(source.includes("env.basePath"), "basePath comes from the single env reader");
});

test("service worker never caches API traffic", () => {
  const sw = readFileSync(new URL("../public/sw.js", import.meta.url), "utf8");
  // API/proxy traffic must bypass the cache entirely (facility data is no-store).
  assert.ok(sw.includes("/api/"), "sw must passthrough /api/ requests");
  assert.ok(sw.includes("/v1/"), "sw must passthrough /v1/ requests");
  // Offline value is the directory shell only (scope-relative).
  assert.ok(sw.includes('"directory"'), "precache directory page");
  assert.ok(!sw.includes('"emergency"'), "emergency pages are gone");
  // Versioned cache that activation can prune.
  assert.match(sw, /pf-shell-v\d+/);
});

test("service worker caches navigations only for the directory allowlist", () => {
  const sw = readFileSync(new URL("../public/sw.js", import.meta.url), "utf8");
  assert.ok(sw.includes("ALLOWLIST"), "navigation caching must be allowlist-gated");
  assert.ok(sw.includes("directory"), "allowlist includes directory");
  assert.ok(!sw.includes('"emergency"'), "allowlist no longer includes emergency");
  // No serving one query's page for another within the navigate handler.
  assert.ok(!/navigate[\s\S]{0,400}ignoreSearch:\s*true/.test(sw), "no ignoreSearch fallback");
});

test("precache paths derive from the registration scope, not a hardcoded basePath", () => {
  const sw = readFileSync(new URL("../public/sw.js", import.meta.url), "utf8");
  assert.ok(sw.includes("registration.scope"), "scope-derived precache URLs");
});

test("disabling the flag deletes shell caches, not only unregisters", () => {
  const register = readFileSync(
    new URL("../src/components/layout/service-worker-register.tsx", import.meta.url),
    "utf8",
  );
  assert.ok(register.includes("caches.delete"), "flag-off path deletes caches");
  assert.ok(register.includes("pf-shell-"), "only pf-shell caches are deleted");
});
