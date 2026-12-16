import { expect, test } from "@playwright/test";

const PAGE = "/facilities/api";

test.describe("API reference", () => {
  test("search and family filters narrow the endpoint list", async ({ page }) => {
    await page.goto(PAGE);
    const count = page.locator("p[aria-live='polite']").first();
    await expect(count).toContainText("41 of 41 endpoints");

    await page.getByLabel("Find an endpoint").fill("geography");
    await expect(count).toContainText("of 41 endpoints");
    await expect(page.getByRole("button", { name: /geographies/ }).first()).toBeVisible();
    await expect(page.getByRole("button", { name: /downloads\/schools/ })).toHaveCount(0);

    await page.getByLabel("Find an endpoint").fill("");
    await page.getByLabel("Family").selectOption("Downloads");
    await expect(count).toContainText("4 of 41 endpoints");
    await expect(page.locator("button[aria-pressed]").filter({ hasText: "/v1/facilities" })).toHaveCount(0);
  });

  test("selecting an endpoint updates the example request", async ({ page }) => {
    await page.goto(PAGE);
    await page.getByRole("button", { name: /downloads\/schools\.csv/ }).click();

    await expect(page.locator("pre[aria-label='Example request'] code")).toHaveText(
      /\/v1\/downloads\/schools\.csv"$/,
    );
    await expect(page.getByRole("link", { name: "Open request" })).toHaveAttribute(
      "href",
      /\/v1\/downloads\/schools\.csv$/,
    );
    await expect(
      page.locator("button[aria-pressed]").filter({ hasText: "/v1/downloads/schools.csv" }),
    ).toHaveAttribute("aria-pressed", "true");
  });

  test("docs endpoint panel starts closed on mobile and closes on selection", async (
    { page },
    testInfo,
  ) => {
    test.skip(testInfo.project.name !== "mobile-chromium", "mobile docs layout");
    await page.goto("/facilities/api/docs");
    await expect(page.getByRole("heading", { name: "Public read API" })).toBeVisible();

    const browse = page.getByRole("button", { name: /Browse endpoints/ });
    await expect(browse).toBeVisible();
    await expect(browse).toHaveAttribute("aria-expanded", "false");
    await expect(page.getByLabel("Find an endpoint")).toBeHidden();

    await browse.click();
    await expect(browse).toHaveAttribute("aria-expanded", "true");
    await expect(page.getByLabel("Find an endpoint")).toBeVisible();

    // Selecting a section closes the panel and reveals its content. (The
    // static sections keep this independent of the OpenAPI fetch.)
    await page.getByRole("button", { name: "Errors", exact: true }).click();
    await expect(browse).toHaveAttribute("aria-expanded", "false");
    await expect(page.getByLabel("Find an endpoint")).toBeHidden();
    await expect(page.getByRole("heading", { name: "Error responses" })).toBeVisible();
  });

  test("keeps the anchors used by other pages", async ({ page }) => {
    await page.goto(PAGE);
    await expect(page.locator("#examples")).toBeAttached();
    await expect(page.locator("#openapi")).toBeAttached();
  });
});
