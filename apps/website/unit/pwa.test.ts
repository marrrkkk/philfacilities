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
  // Offline value is the saved list and emergency pages only.
  assert.ok(sw.includes("/facilities/saved"), "precache saved page");
  assert.ok(sw.includes("/facilities/emergency"), "precache emergency pages");
  // Versioned cache that activation can prune.
  assert.match(sw, /pf-shell-v\d+/);
});
