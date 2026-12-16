import { expect, test } from "@playwright/test";

const ILOCOS = "100000000";
const ILOCOS_NORTE = "102800000";
const LAOAG = "102812000";
const LAOAG_BARANGAY = "102812068";
const LAOAG_BARANGAY_NAME = "Bgy. No. 5, San Pedro";

// A valid 1x1 PNG keeps satellite-mode tests deterministic without reaching
// the public imagery service.
const TILE_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
  "base64",
);

test.describe("facility map", () => {
  test("opens on the 2D plan and switches to satellite imagery", async ({ page }) => {
    test.skip(test.info().project.name === "mobile-chromium", "Desktop mode switch check");
    await page.route("**/tiles.maps.eox.at/**", (route) =>
      route.fulfill({ status: 200, contentType: "image/png", body: TILE_PNG }),
    );

    await page.goto("/facilities/map");
    const modes = page.getByRole("group", { name: "Map mode" }).first();
    await expect(modes.getByRole("button", { name: "2D map" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await expect(page.locator("svg g.atlas-shapes > path")).toHaveCount(18, { timeout: 20_000 });

    await modes.getByRole("button", { name: "Satellite map" }).click();
    await expect(page).toHaveURL(/view=satellite/);
    await expect(page.locator("[data-satellite-map] canvas")).toBeVisible();
    await expect(page.getByText(/Sentinel-2 cloudless © EOX/).first()).toBeVisible();
    await expect(
      page.getByRole("heading", { name: /Regions/ }).first(),
    ).toBeVisible();

    // A shareable URL restores the satellite view directly.
    await page.reload();
    await expect(
      page
        .getByRole("group", { name: "Map mode" })
        .first()
        .getByRole("button", { name: "Satellite map" }),
    ).toHaveAttribute("aria-pressed", "true");
    await expect(page.locator("[data-satellite-map] canvas")).toBeVisible();
  });

  test("divides satellite count clusters as the map zooms", async ({ page, isMobile }) => {
    test.skip(isMobile, "Desktop wheel-zoom check");
    await page.route("**/tiles.maps.eox.at/**", (route) =>
      route.fulfill({ status: 200, contentType: "image/png", body: TILE_PNG }),
    );
    const zooms: string[] = [];
    await page.route("**/v1/facilities/map?**", async (route) => {
      const url = new URL(route.request().url());
      const zoom = url.searchParams.get("zoom") ?? "6";
      zooms.push(zoom);
      const clusters = Number(zoom) >= 7 ? 45 : 24;
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          bbox: url.searchParams.get("bbox") ?? "",
          zoom: Number(zoom),
          total: 168917,
          mode: "clusters",
          points: [],
          clusters: Array.from({ length: clusters }, (_, index) => ({
            latitude: 12 + (index % 6) * 0.8,
            longitude: 121 + Math.floor(index / 6) * 0.8,
            count: 100 + index,
            label: `${100 + index} facilities`,
          })),
        }),
      });
    });

    await page.goto("/facilities/map?view=satellite");
    await expect(page.locator("[data-satellite-map] canvas")).toBeVisible();
    await expect(page.locator("aside")).toContainText("24 clusters");

    await page.mouse.move(720, 450);
    await page.mouse.wheel(0, -600);
    await expect(page.locator("aside")).toContainText("45 clusters");
    const zoomLevels = zooms.map(Number);
    expect(Math.min(...zoomLevels)).toBeLessThan(7);
    expect(Math.max(...zoomLevels)).toBeGreaterThanOrEqual(7);
  });

  test("pinching satellite does not drill when fingers lift", async ({ page }) => {
    await page.route("**/tiles.maps.eox.at/**", (route) =>
      route.fulfill({ status: 200, contentType: "image/png", body: TILE_PNG }),
    );
    await page.goto("/facilities/map?view=satellite");
    await expect(page.locator("[data-satellite-map] canvas")).toBeVisible();
    await expect(page.locator("aside")).toContainText("Level 1");

    // Two-finger pinch over land (Luzon), then lift one finger at a time.
    // The second lift must not be treated as a tap that drills down.
    await page.evaluate(() => {
      const canvas = document.querySelector(
        "[data-satellite-map] canvas",
      ) as HTMLCanvasElement;
      const rect = canvas.getBoundingClientRect();
      const x = rect.left + rect.width * 0.6;
      const y = rect.top + rect.height * 0.38;
      const send = (type: string, pointerId: number, clientX: number, clientY: number) =>
        canvas.dispatchEvent(
          new PointerEvent(type, {
            pointerId,
            pointerType: "touch",
            clientX,
            clientY,
            bubbles: true,
            cancelable: true,
          }),
        );
      send("pointerdown", 11, x - 12, y);
      send("pointerdown", 12, x + 12, y);
      send("pointermove", 11, x - 70, y);
      send("pointermove", 12, x + 70, y);
      send("pointerup", 11, x - 70, y);
      send("pointerup", 12, x + 70, y);
    });

    await expect(page.locator("aside")).toContainText("Level 1");
  });

  test("keeps the 2D plan visible while drilling without a rendering overlay", async ({
    page,
    isMobile,
  }) => {
    test.skip(isMobile, "Desktop area list check");
    await page.route("**/atlas/geo/r/100000000.json", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 400));
      await route.continue();
    });

    await page.goto("/facilities/map");
    await expect(page.locator("svg g.atlas-shapes > path")).toHaveCount(18, { timeout: 20_000 });
    await page.locator('svg path[aria-label="Region I (Ilocos Region)"]').first().focus();
    await page.keyboard.press("Enter");

    await page.waitForTimeout(100);
    await expect(page.getByText("Rendering the archipelago", { exact: false })).toHaveCount(0);
    await expect(page.locator("svg g.atlas-shapes > path")).toHaveCount(18);
    await expect(page.locator("aside h1")).toHaveText("Ilocos");
    await expect(page.locator("aside")).toContainText("Provinces & districts");
  });

  test("drills from region to province to municipality to barangay", async ({
    page,
    isMobile,
  }) => {
    test.skip(isMobile, "Desktop controls and the map path keyboard drill-down");
    await page.route("**/tiles.maps.eox.at/**", (route) =>
      route.fulfill({ status: 200, contentType: "image/png", body: TILE_PNG }),
    );
    // Hold the region boundary response long enough to observe the transition:
    // the old collection must stay on screen and no rendering overlay may
    // appear while the next level loads.
    await page.route("**/atlas/geo/r/100000000.json", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 400));
      await route.continue();
    });
    // The synthetic demo has no facility inside the Laoag barangay viewport.
    // Supply one at that barangay's centre so the marker interaction is exercised
    // against real UI behaviour without changing the demo fixture counts.
    const mapRequestUrls: string[] = [];
    await page.route("**/v1/facilities/map?**", async (route) => {
      mapRequestUrls.push(route.request().url());
      await route.fulfill({
        status: 200,
        contentType: "application/json",
        body: JSON.stringify({
          bbox: "120.5864,18.1943,120.5957,18.2098",
          zoom: 14,
          total: 1,
          mode: "points",
          points: [
            {
              id: "00000000-0000-7000-8000-000000000001",
              slug: "synthetic-demo-school-01",
              name: "Synthetic Demo School 01",
              facility_type: "school",
              inclusion_class: "GOVERNMENT_FACILITY",
              precision: "source_gps",
              latitude: 18.20205,
              longitude: 120.59105,
            },
          ],
          clusters: [],
        }),
      });
    });

    await page.goto("/facilities/map?view=2d");
    await expect(
      page.getByRole("heading", { name: "Republic of the Philippines" }),
    ).toBeVisible();
    await expect(page.locator("svg g.atlas-shapes > path")).toHaveCount(18);

    const region = page.locator('svg path[aria-label="Region I (Ilocos Region)"]');
    await region.focus();
    await expect(page.getByText("Region I (Ilocos Region)", { exact: false }).first()).toBeVisible();
    await page.keyboard.press("Enter");
    await page.waitForTimeout(100);
    await expect(page.getByText("Rendering the archipelago", { exact: false })).toHaveCount(0);
    // The national shapes remain until the region collection is ready.
    await expect(page.locator("svg g.atlas-shapes > path")).toHaveCount(18);

    await expect(page).toHaveURL(new RegExp(`r=${ILOCOS}`));
    await expect(page.locator("aside h1")).toHaveText("Ilocos");
    await expect(page.locator("svg g.atlas-shapes > path")).toHaveCount(4);

    await page.locator('svg path[aria-label="Ilocos Norte"]').focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(new RegExp(`p=${ILOCOS_NORTE}`));
    await expect(page.locator("aside h1")).toHaveText("Ilocos Norte");
    await expect(page.locator("svg g.atlas-shapes > path")).toHaveCount(23);

    await page.locator('svg path[aria-label="City of Laoag"]').focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(new RegExp(`m=${LAOAG}`));
    await expect(page.locator("aside h1")).toHaveText("Laoag");
    await expect(page.locator("svg g.atlas-shapes > path")).toHaveCount(80);
    await expect(page.locator("aside")).toContainText("Barangays");
    await expect(page.locator("aside")).toContainText("(80)");

    // The fifth level draws and selects barangays.
    const barangay = page.locator(`svg path[aria-label="${LAOAG_BARANGAY_NAME}"]`);
    await barangay.focus();
    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(new RegExp(`b=${LAOAG_BARANGAY}`));
    await expect(page.locator("aside h1")).toHaveText(LAOAG_BARANGAY_NAME);
    await expect(barangay).toHaveAttribute("aria-pressed", "true");
    await expect(page.locator("svg g.atlas-shapes > path")).toHaveCount(80);

    // A point opens the facility summary; make sure the marker layer is on.
    const facilityToggle = page.getByRole("button", { name: /^Facilities (on|off)$/ });
    if ((await facilityToggle.getAttribute("aria-pressed")) === "false") {
      await facilityToggle.click();
    }
    const marker = page.locator("svg g.atlas-marker.cursor-pointer").first();
    // The local API can take several seconds to aggregate a dense barangay
    // viewport, especially after the preceding test's national map request.
    await expect(marker).toBeVisible({ timeout: 30_000 });
    await marker.click({ force: true });
    // Marker requests at barangay level scope by municipality + bbox, not by
    // barangay_code (most facilities carry only a municipality location code).
    expect(mapRequestUrls.some((u) => u.includes("municipality_code=0102812000"))).toBe(true);
    expect(mapRequestUrls.some((u) => u.includes("barangay_code="))).toBe(false);
    await expect(page.locator("aside")).toContainText("Selected facility");
    await expect(page.getByRole("link", { name: /Open facility record/ })).toBeVisible();

    // Satellite mode, reset, and back to the plan view.
    const modes = page.getByRole("group", { name: "Map mode" }).first();
    await modes.getByRole("button", { name: "Satellite map" }).click();
    await expect(page).toHaveURL(/view=satellite/);
    await expect(page.locator("[data-satellite-map] canvas")).toBeVisible();
    await expect(page.getByText(/Sentinel-2 cloudless © EOX/).first()).toBeVisible();

    await page.getByRole("button", { name: "Reset view" }).click();
    await modes.getByRole("button", { name: "2D map" }).click();
    await expect(page.locator("svg g.atlas-shapes > path")).toHaveCount(80);

    // Up one level returns to the municipality and clears the barangay code.
    await page.getByRole("button", { name: "Up one level" }).click();
    await expect(page).toHaveURL(new RegExp(`m=${LAOAG}`));
    await expect(page).not.toHaveURL(new RegExp(`b=${LAOAG_BARANGAY}`));
    await expect(page.locator("aside h1")).toHaveText("Laoag");
  });

  test("pans and zooms the 2D plan with drag and wheel, like satellite", async ({
    page,
    isMobile,
  }) => {
    test.skip(isMobile, "Desktop mouse drag/wheel check");
    await page.goto("/facilities/map");
    const regionShape = page.locator('svg path[aria-label="Region I (Ilocos Region)"]');
    await expect(regionShape).toBeVisible({ timeout: 20_000 });
    const before = await regionShape.boundingBox();
    expect(before).not.toBeNull();

    // Drag pans the plan without selecting the area under the cursor.
    await page.mouse.move(before!.x + before!.width / 2, before!.y + before!.height / 2);
    await page.mouse.down();
    await page.mouse.move(before!.x + before!.width / 2 + 140, before!.y + before!.height / 2 + 50, {
      steps: 12,
    });
    await page.mouse.up();
    const afterDrag = await regionShape.boundingBox();
    expect(afterDrag!.x).toBeGreaterThan(before!.x + 100);
    await expect(page).not.toHaveURL(/r=100000000/);

    // Wheel zooms around the cursor.
    await page.mouse.move(720, 450);
    await page.mouse.wheel(0, -600);
    await page.waitForTimeout(300);
    const afterWheel = await regionShape.boundingBox();
    expect(afterWheel!.width).toBeGreaterThan(before!.width * 1.5);
  });

  test("fits the mobile viewport and drills down with the area picker", async ({
    page,
    isMobile,
  }) => {
    test.skip(!isMobile, "Mobile layout check");
    await page.route("**/tiles.maps.eox.at/**", (route) =>
      route.fulfill({ status: 200, contentType: "image/png", body: TILE_PNG }),
    );

    await page.goto("/facilities/map");
    const modes = page.getByRole("group", { name: "Map mode" }).first();
    await modes.getByRole("button", { name: "2D map" }).click();
    await expect(page.locator("aside h1")).toHaveText("Republic of the Philippines");

    const width = await page.evaluate(() => ({
      scroll: document.documentElement.scrollWidth,
      viewport: window.innerWidth,
    }));
    expect(width.scroll).toBeLessThanOrEqual(width.viewport);

    await page.getByLabel("Jump to an area").selectOption(ILOCOS);
    await expect(page).toHaveURL(new RegExp(`r=${ILOCOS}`));
    await expect(page.locator("aside h1")).toHaveText("Ilocos");
    await expect(page.locator("svg g.atlas-shapes > path")).toHaveCount(4);

    await page.getByLabel("Jump to an area").selectOption(ILOCOS_NORTE);
    await expect(page).toHaveURL(new RegExp(`p=${ILOCOS_NORTE}`));
    await expect(page.locator("aside h1")).toHaveText("Ilocos Norte");

    await page.getByLabel("Jump to an area").selectOption(LAOAG);
    await expect(page).toHaveURL(new RegExp(`m=${LAOAG}`));
    await expect(page.locator("aside h1")).toHaveText("Laoag");
    await expect(page.locator("svg g.atlas-shapes > path")).toHaveCount(80);

    await page.getByLabel("Jump to an area").selectOption(LAOAG_BARANGAY);
    await expect(page).toHaveURL(new RegExp(`b=${LAOAG_BARANGAY}`));
    await expect(page.locator("aside h1")).toHaveText(LAOAG_BARANGAY_NAME);

    await modes.getByRole("button", { name: "Satellite map" }).click();
    await expect(page.locator("[data-satellite-map] canvas")).toBeVisible();

    await page.getByRole("button", { name: /Hide details/ }).click();
    await expect(page.getByRole("button", { name: /Show details/ })).toBeVisible();
  });
});
