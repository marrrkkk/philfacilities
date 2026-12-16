import { expect, test } from "@playwright/test";

const BASE_PATH = "/facilities";
const route = (path: string) => `${BASE_PATH}${path}`;

test.describe("emergency pages", () => {
  test("index lists the three topics and hotlines", async ({ page }) => {
    await page.goto(route("/emergency"));
    await expect(page.getByRole("heading", { name: "Emergency first aid & where to go" })).toBeVisible();
    for (const title of ["Animal Bite (Rabies Prevention)", "Snakebite", "Chest Pain & Stroke Signs"]) {
      await expect(page.getByRole("link", { name: title })).toBeVisible();
    }
    await expect(page.getByRole("link", { name: /911 Emergency/ })).toBeVisible();
  });

  test("snakebite page is honest about unrecorded antivenom stock", async ({ page }) => {
    await page.goto(route("/emergency/snakebite"));
    await expect(page.getByText(/antivenom stock is not recorded/i)).toBeVisible();
    const cta = page.getByRole("link", { name: "Find hospitals" });
    await expect(cta).toBeVisible();
    expect(await cta.getAttribute("href")).toContain("subtype=HOSPITAL");
    const mapCta = page.getByRole("link", { name: "Show on map" });
    await expect(mapCta).toBeVisible();
    expect(await mapCta.getAttribute("href")).toContain("/map?");
    expect(await mapCta.getAttribute("href")).toContain("subtype=HOSPITAL");
  });

  test("animal bite page links to the audited capability filter", async ({ page }) => {
    await page.goto(route("/emergency/animal-bite-rabies"));
    const cta = page.getByRole("link", { name: "Find animal bite centers" });
    await expect(cta).toBeVisible();
    expect(await cta.getAttribute("href")).toContain("capability=animal_bite_center");
    await expect(page.getByText(/Source: official guidance/).first()).toBeVisible();
  });

  test("unknown topic is a 404", async ({ page }) => {
    const response = await page.goto(route("/emergency/does-not-exist"));
    expect(response?.status()).toBe(404);
  });
});
