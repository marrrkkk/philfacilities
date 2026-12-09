import { expect, test } from "@playwright/test";

const PAGE = "/facilities/mcp";

test.describe("MCP guide", () => {
  test("is reachable from the header beside API", async ({ page }) => {
    await page.goto("/facilities/api");
    const desktopNav = page.getByRole("navigation", { name: "Main navigation" });
    if (await desktopNav.isVisible()) {
      await desktopNav.getByRole("link", { name: "MCP" }).click();
    } else {
      await page.getByRole("button", { name: "Menu" }).click();
      await page
        .getByRole("navigation", { name: "Mobile navigation" })
        .getByRole("link", { name: "MCP" })
        .click();
    }
    await expect(page).toHaveURL(/\/facilities\/mcp/);
    await expect(page.getByRole("heading", { level: 1 })).toContainText("AI client");
  });

  test("documents the read-only tools and client setup", async ({ page }) => {
    await page.goto(PAGE);
    await expect(
      page.getByRole("region", { name: "MCP tools and the API endpoints they call" }),
    ).toBeVisible();
    await expect(page.getByRole("row", { name: /search_facilities/ })).toContainText("/v1/facilities");
    await expect(page.getByRole("region", { name: "Local MCP client configuration" })).toContainText(
      "philfacilities-mcp",
    );
    await expect(
      page.getByRole("region", { name: "Hosted MCP client configuration" }),
    ).toContainText("https://mcp.example.org/mcp");
    await expect(page.getByRole("link", { name: "API reference" })).toHaveAttribute(
      "href",
      /\/facilities\/api$/,
    );
  });
});
