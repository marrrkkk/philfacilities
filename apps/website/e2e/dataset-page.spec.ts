import AxeBuilder from "@axe-core/playwright";
import { expect, test, type APIRequestContext } from "@playwright/test";

const API_ORIGIN = new URL(process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8010").origin;
const pagePath = (slug: string) => `/facilities/data/${slug}`;

type Source = { slug: string; license_identifier?: string | null };

async function listSources(request: APIRequestContext) {
  const response = await request.get(`${API_ORIGIN}/v1/sources`);
  expect(response.ok()).toBeTruthy();
  const sources = (await response.json()) as Source[];
  expect(sources.length).toBeGreaterThan(0);
  return sources;
}

async function firstSource(request: APIRequestContext) {
  return (await listSources(request))[0];
}

test.describe("dataset detail", () => {
  test("uses the overview and resources layout", async ({ page, request }) => {
    const source = await firstSource(request);
    await page.goto(pagePath(source.slug));

    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    for (const label of ["Publisher", "Category", "Resources", "Last Updated", "Tags"]) {
      await expect(page.locator("dt").filter({ hasText: label })).toBeVisible();
    }
    await expect(page.getByRole("heading", { name: "Resources", level: 2 })).toBeVisible();
    await expect(page.getByRole("region", { name: "Dataset resources" })).toBeVisible();
    for (const column of ["Name", "Format", "Size", "Description", "Actions"]) {
      await expect(page.getByRole("columnheader", { name: column })).toBeVisible();
    }
    await expect(page.getByText(/Showing \d+–\d+ of \d+ resources/)).toBeVisible();
    await expect(page.getByLabel("Items per page")).toBeVisible();

    const license = page.locator("dt").filter({ hasText: "License" });
    if (source.license_identifier) {
      await expect(license).toBeVisible();
    } else {
      await expect(license).toHaveCount(0);
    }
  });

  test("omits the license row when no license is recorded", async ({ page, request }) => {
    const source = (await listSources(request)).find((item) => !item.license_identifier);
    test.skip(!source, "every dataset has a recorded licence");

    await page.goto(pagePath(source!.slug));
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expect(page.locator("dt").filter({ hasText: "License" })).toHaveCount(0);
  });

  test("items-per-page control updates the visible range", async ({ page, request }) => {
    const source = await firstSource(request);
    const response = await request.get(
      `${API_ORIGIN}/v1/source-releases?dataset=${encodeURIComponent(source.slug)}&limit=50`,
    );
    expect(response.ok()).toBeTruthy();
    const releases = (await response.json()) as unknown[];
    test.skip(releases.length < 11, "this source has only one page of resources");

    await page.goto(pagePath(source.slug));
    await page.getByLabel("Items per page").selectOption("25");
    await expect(
      page.getByText(`Showing 1–${releases.length} of ${releases.length} resources`),
    ).toBeVisible();
  });

  test("keeps the layout inside the mobile viewport", async ({ page, request }, testInfo) => {
    test.skip(testInfo.project.name !== "mobile-chromium", "mobile viewport regression");
    const source = await firstSource(request);
    await page.goto(pagePath(source.slug));
    await page.waitForLoadState("networkidle");
    await expect(page.getByRole("status", { name: "Loading page" })).toHaveCount(0);
    const metrics = await page.evaluate(() => ({
      innerWidth: window.innerWidth,
      scrollWidth: document.documentElement.scrollWidth,
    }));
    expect(metrics.scrollWidth, `${pagePath(source.slug)} overflows`).toBeLessThanOrEqual(
      metrics.innerWidth,
    );
  });

  test("has no serious accessibility violations", async ({ page, request }) => {
    const source = await firstSource(request);
    await page.goto(pagePath(source.slug));
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();

    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
      .analyze();
    const blocking = results.violations.filter(
      (violation) => violation.impact === "serious" || violation.impact === "critical",
    );
    expect(blocking, JSON.stringify(blocking, null, 2)).toEqual([]);
  });
});
