import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { test } from "node:test";

test("landing search form submits under the deployed basePath", () => {
  // A plain <form action> bypasses Next's basePath handling (next/link does
  // not), so action="/directory" submitted to the bare origin and 404'd
  // instead of reaching /facilities/directory. Assert from source: the
  // component sits behind the "@/" alias plain node cannot resolve.
  const source = readFileSync(
    new URL("../src/components/directory/search-form.tsx", import.meta.url),
    "utf8",
  );
  assert.ok(source.includes("action={`${env.basePath}/directory`}"), source);
  assert.ok(!source.includes('action="/directory"'), source);
  assert.ok(source.includes('from "@/lib/env"'), "basePath comes from the single env reader");
});
