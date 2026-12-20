import { expect, test } from "@playwright/test";

const BASE_PATH = "/facilities";
const route = (path: string) => `${BASE_PATH}${path}`;
const FLAG_ON = process.env.NEXT_PUBLIC_PWA_ENABLED === "true";

test.describe("offline shell (flag-gated)", () => {
  test.skip(!FLAG_ON, "start the suite with NEXT_PUBLIC_PWA_ENABLED=true");

  test("directory shell loads offline; API data is never served stale", async ({ page, context }) => {
    await page.goto(route("/directory"));
    await expect(page.getByRole("heading", { name: /Public facility data/ })).toBeVisible();
    await page.evaluate(() =>
      navigator.serviceWorker.ready.then((registration) => registration.active?.postMessage("ping")),
    );
    await page.waitForFunction(
      async () => {
        const registration = await navigator.serviceWorker.ready;
        return Boolean(registration.active);
      },
      undefined,
      { timeout: 15_000 },
    );

    await context.setOffline(true);
    await page.reload();
    await expect(page.getByRole("heading", { name: /Public facility data/ })).toBeVisible({
      timeout: 15_000,
    });
    // A facility API call made offline must fail, not resolve from cache.
    const apiStatus = await page.evaluate(async () => {
      try {
        const response = await fetch("/facilities/api/v1/statistics");
        return response.status;
      } catch {
        return 0;
      }
    });
    expect(apiStatus).toBe(0);
  });
});
