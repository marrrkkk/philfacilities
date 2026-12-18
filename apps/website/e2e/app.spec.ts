import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Locator, type Page } from "@playwright/test";

// Defaults target the real local database. CI sets these to the deterministic
// synthetic demo because it cannot download restricted or bulk source files.
const SCHOOL_SEARCH =
  process.env.PHILFACILITIES_E2E_SCHOOL_SEARCH ?? "Mulanay Central Elementary";
const SCHOOL_NAME =
  process.env.PHILFACILITIES_E2E_SCHOOL_NAME ?? "Mulanay Central Elementary School";
const SCHOOL_SLUG =
  process.env.PHILFACILITIES_E2E_SCHOOL_SLUG ?? "mulanay-central-elementary-school";
const PROVINCE_CODE = process.env.PHILFACILITIES_E2E_PROVINCE_CODE ?? "0405600000";
const FILTER_SCHOOL_SEARCH =
  process.env.PHILFACILITIES_E2E_FILTER_SCHOOL_SEARCH ?? "Bantug na Munti Primary School";
const FILTER_SCHOOL_NAME =
  process.env.PHILFACILITIES_E2E_FILTER_SCHOOL_NAME ?? "Bantug na Munti Primary School";
const FILTER_PROVINCE_CODE =
  process.env.PHILFACILITIES_E2E_FILTER_PROVINCE_CODE ?? "0304900000";
const LOCATION_PRECISION =
  process.env.PHILFACILITIES_E2E_LOCATION_PRECISION ?? "map_geocoded";
const PRECISION_LABEL = process.env.PHILFACILITIES_E2E_PRECISION_LABEL ?? "Map geocoded";
const SOURCE_AGENCY = process.env.PHILFACILITIES_E2E_SOURCE_AGENCY ?? "osm";
const SOURCE_LABEL =
  process.env.PHILFACILITIES_E2E_SOURCE_LABEL ?? "HOT-OSM-PHL-EDUCATION";
const SOURCE_ATTRIBUTION =
  process.env.PHILFACILITIES_E2E_SOURCE_ATTRIBUTION ??
  "© OpenStreetMap contributors, via HOT and BetterGov.PH";
const SOURCE_RECORD_KEY = process.env.PHILFACILITIES_E2E_SOURCE_RECORD_KEY ?? "way/313366485";
const HEALTH_SLUG = process.env.PHILFACILITIES_E2E_HEALTH_SLUG ?? "";
const CONTACT_SLUG = process.env.PHILFACILITIES_E2E_CONTACT_SLUG ?? "";
const CONTACT_NAME = process.env.PHILFACILITIES_E2E_CONTACT_NAME ?? "";
const CONTACT_VALUE = process.env.PHILFACILITIES_E2E_CONTACT_VALUE ?? "";
// A query that returns more than one directory page from the synthetic demo
// (all demo records are labelled "Synthetic").
const PAGINATION_QUERY =
  process.env.PHILFACILITIES_E2E_PAGINATION_QUERY ?? "Synthetic";
const API_ORIGIN = new URL(
  process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8010",
).origin;
// Must match `basePath` in next.config.ts. Keep navigation assertions tied to
// this constant so a basePath change cannot silently leave tests hitting 404s.
const BASE_PATH = "/facilities";
const route = (path: string) => `${BASE_PATH}${path}`;

// A valid 1x1 PNG keeps satellite-mode tests deterministic without reaching
// the public imagery service.
const TILE_PNG = Buffer.from(
  "iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII=",
  "base64",
);

function escapeRegExp(value: string) {
  return value.replace(/[.*+?^${}()|[\]\\]/g, "\\$&");
}

async function expectDirectoryHeading(
  page: Page,
  name: string | RegExp = /Recently updated|Showing [\d,–]+ of [\d,]+ facilities/i,
) {
  // Local E2E runs against the full ingested database, where the unfiltered
  // directory can take 20s to render. CI uses the synthetic demo.
  await expect(page.getByRole("heading", { name })).toBeVisible({ timeout: 30_000 });
}

async function expectSearchQuery(page: Page, expected: string) {
  await expect
    .poll(() => new URL(page.url()).searchParams.get("q"), { timeout: 30_000 })
    .toBe(expected);
}

async function readTaxonomy(request: Page["request"]) {
  const response = await request.get(`${API_ORIGIN}/v1/taxonomy`);
  expect(response.ok()).toBeTruthy();
  return (await response.json()) as {
    categories: Array<{
      code: string;
      label: string;
      subtypes?: Array<{ code: string; label: string }>;
    }>;
  };
}

async function readHeaderState(page: Page) {
  return page.evaluate(() => {
    const header = document.querySelector("header");
    const headerBar = header?.firstElementChild;
    const nav = document.querySelector('nav[aria-label="Main navigation"]');
    const menu = header?.querySelector("button[aria-controls]");
    return {
      headerBackground: header ? getComputedStyle(header).backgroundColor : null,
      headerBarHeight: headerBar?.getBoundingClientRect().height,
      menuDisplay: menu ? getComputedStyle(menu).display : null,
      navDisplay: nav ? getComputedStyle(nav).display : null,
    };
  });
}

async function gotoHydrated(page: Page, path: string) {
  await page.goto(route(path));
  // Hydration reconciles uncontrolled inputs to defaultValue and can discard
  // keystrokes typed before the client bundle is interactive.
  await page.waitForFunction(() => document.documentElement.dataset.hydrated === "true");
}

async function expectMeasuredFocusRing(locator: Locator) {
  // Focused-text state in the product palette (blue + neutrals): 3px
  // transparent outline, brand-blue fill, white text, double shadow
  // (blue over black).
  await expect(locator).toHaveCSS("outline-style", "solid");
  await expect(locator).toHaveCSS("outline-width", "3px");
  await expect(locator).toHaveCSS("outline-color", "rgba(0, 0, 0, 0)");
  await expect(locator).toHaveCSS("outline-offset", "0px");
  await expect(locator).toHaveCSS("background-color", "rgb(29, 112, 184)");
  await expect(locator).toHaveCSS("color", "rgb(255, 255, 255)");
}

test.describe("directory", () => {
  test("search submits from the keyboard", async ({ page }) => {
    await gotoHydrated(page, "/directory");
    // Wait for the streamed results region before typing; hydration of that
    // boundary can replace the input and discard keystrokes typed too early.
    await expectDirectoryHeading(page);
    await page.locator("#site-search").focus();
    await page.keyboard.type(SCHOOL_SEARCH);
    await page.keyboard.press("Enter");

    await expectSearchQuery(page, SCHOOL_SEARCH);
    await expectDirectoryHeading(page, /Showing [\d,–]+ of [\d,]+ facilities/);
  });

  test("search narrows results and preserves the query in the URL", async ({ page }) => {
    await gotoHydrated(page, "/directory");
    await expectDirectoryHeading(page);

    await page.locator("#site-search").fill(SCHOOL_SEARCH);
    await page.getByRole("button", { name: "Search" }).click();

    await expectSearchQuery(page, SCHOOL_SEARCH);
    await expectDirectoryHeading(page, /Showing [\d,–]+ of [\d,]+ facilities/);
    await expect(
      page.getByRole("link", { name: SCHOOL_NAME, exact: true }),
    ).toBeVisible();
    await expect(
      page.locator("article").getByText(new RegExp(PRECISION_LABEL)).first(),
    ).toBeVisible();
    await expect(page.locator("article").first()).toContainText(SOURCE_RECORD_KEY);
  });

  test("search runs on submit without reloading the page", async ({ page }) => {
    await gotoHydrated(page, "/directory");
    await expectDirectoryHeading(page);
    await page.evaluate(() => {
      (window as Window & { __directoryNoReload?: boolean }).__directoryNoReload = true;
    });

    await page.locator("#site-search").fill(SCHOOL_SEARCH);
    // Typing alone must not run a search, change the URL, or hide the stats.
    expect(new URL(page.url()).searchParams.has("q")).toBe(false);
    await expect(page.getByText("Published facilities", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Search" }).click();
    await expect(page.getByText("Published facilities", { exact: true })).toHaveCount(0);

    await expectSearchQuery(page, SCHOOL_SEARCH);
    await expectDirectoryHeading(page, /Showing [\d,–]+ of [\d,]+ facilities/);
    await expect(page.getByRole("link", { name: SCHOOL_NAME, exact: true })).toBeVisible();
    // A full page load would clear the marker; the in-place search must keep it.
    expect(
      await page.evaluate(
        () => (window as Window & { __directoryNoReload?: boolean }).__directoryNoReload,
      ),
    ).toBe(true);
  });

  test("search keeps previous results visible without reloading the page", async ({ page }) => {
    await gotoHydrated(page, "/directory");
    await expectDirectoryHeading(page);
    // Delay only the browser-side search request so the in-flight state is observable.
    await page.route("**/v1/facilities?**", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 1500));
      await route.continue();
    });
    await page.evaluate(() => {
      (window as Window & { __directoryNoReload?: boolean }).__directoryNoReload = true;
    });

    await page.locator("#site-search").fill("Mulanay");
    await page.getByRole("button", { name: "Search" }).click();

    await expect(page.getByRole("button", { name: "Searching…" })).toBeVisible();
    await expect(page.getByText("Updating results…")).toBeVisible();
    await expect(page.locator("[class*=skeleton]")).toHaveCount(0);
    expect(
      await page.evaluate(
        () => (window as Window & { __directoryNoReload?: boolean }).__directoryNoReload,
      ),
    ).toBe(true);

    await expectDirectoryHeading(page, /Showing [\d,–]+ of [\d,]+ facilities/);
    await expect(page.getByText("Updating results…")).toHaveCount(0);
    await expect(page.getByRole("status", { name: "Loading page" })).toHaveCount(0);
  });

  test("pagination keeps the sort that produced the cursor", async ({ page }) => {
    await gotoHydrated(page, "/directory");
    await page.locator("#site-search").fill(PAGINATION_QUERY);
    // Enter submits the same form without the typeahead popup intercepting a
    // pointer click on the narrow mobile layout.
    await page.locator("#site-search").press("Enter");
    await expectDirectoryHeading(page, /Showing [\d,–]+ of [\d,]+ facilities/);

    const link = page.getByRole("link", { name: /Load next page/i });
    await expect(link).toBeVisible();
    const href = await link.getAttribute("href");
    const params = new URL(href ?? "/", "http://localhost").searchParams;
    expect(params.get("sort")).toBe("relevance");
    expect(params.get("cursor")).toBeTruthy();

    await link.click();
    await expectDirectoryHeading(page, /Showing [\d,–]+ of [\d,]+ facilities/);
    await expect(page.getByText("The directory could not be loaded")).toHaveCount(0);
  });

  test("applying filters keeps the search, shows loading, and survives a refresh", async ({
    page,
  }) => {
    await gotoHydrated(page, "/directory");
    await page.locator("#site-search").fill(SCHOOL_SEARCH);
    await page.getByRole("button", { name: "Search" }).click();
    await expectDirectoryHeading(page, /Showing [\d,–]+ of [\d,]+ facilities/);

    const filters = page.getByRole("region", { name: "Search and filter facilities" });
    await filters.locator("#filter-type").selectOption("school");
    await page.route("**/v1/facilities?**", async (route) => {
      await new Promise((resolve) => setTimeout(resolve, 1200));
      await route.continue();
    });
    await filters.getByRole("button", { name: "Apply filters" }).click();

    await expect(page.getByText("Updating results…")).toBeVisible();
    await expect(page.getByRole("button", { name: "Searching…" })).toBeVisible();
    await expectDirectoryHeading(page, /Showing [\d,–]+ of [\d,]+ facilities/);
    await expect
      .poll(() => new URL(page.url()).searchParams.get("type"))
      .toBe("school");
    await expect
      .poll(() => new URL(page.url()).searchParams.get("q"))
      .toBe(SCHOOL_SEARCH);

    await page.reload();
    await expect(page.locator("#site-search")).toHaveValue(SCHOOL_SEARCH);
    await expect(page.locator("#filter-type")).toHaveValue("school");
    await expectDirectoryHeading(page, /Showing [\d,–]+ of [\d,]+ facilities/);
    await expect(page.getByText("Published facilities", { exact: true })).toHaveCount(0);
  });

  test("a stale cursor falls back to the first page instead of failing", async ({
    page,
    request,
  }) => {
    const response = await request.get(
      `${API_ORIGIN}/v1/facilities?sort=relevance&q=${PAGINATION_QUERY}&limit=20`,
    );
    expect(response.ok()).toBeTruthy();
    const body = (await response.json()) as { next_cursor?: string | null };
    expect(body.next_cursor).toBeTruthy();

    await page.goto(
      route(
        `/directory?sort=updated&q=Mulanay&cursor=${encodeURIComponent(body.next_cursor ?? "")}`,
      ),
    );
    await expectDirectoryHeading(page, /Showing [\d,–]+ of [\d,]+ facilities/);
    await expect(page.getByText("That page link was out of date")).toBeVisible();
    await expect(page.getByText("The directory could not be loaded")).toHaveCount(0);
  });

  test("missing coordinates stay labelled as unknown", async ({ page }) => {
    await page.goto(route("/directory?has_coordinates=false"));
    await expectDirectoryHeading(page);
    await expect(page.getByText("Coordinates unknown").first()).toBeVisible();
  });

  test("compact search preserves active filters", async ({ page }) => {
    await gotoHydrated(
      page,
      `/directory?type=school&province_code=${PROVINCE_CODE}&source=${SOURCE_AGENCY}`,
    );
    const search = page.getByRole("search");
    await search.locator("#site-search").fill(SCHOOL_SEARCH);
    await search.getByRole("button", { name: "Search" }).click();

    await expectSearchQuery(page, SCHOOL_SEARCH);
    await expect(page).toHaveURL(/type=school/);
    await expect(page).toHaveURL(new RegExp(`province_code=${PROVINCE_CODE}`));
    await expect(page).toHaveURL(new RegExp(`source=${SOURCE_AGENCY}`));
    await expectDirectoryHeading(page, /Showing [\d,–]+ of [\d,]+ facilities/);
  });

  test("typo search still finds the intended facility", async ({ page }) => {
    test.skip(
      !SCHOOL_SEARCH.startsWith("Synthetic"),
      "typo assertions use the deterministic synthetic demo dataset",
    );
    await gotoHydrated(page, "/directory");
    await expectDirectoryHeading(page);
    await page.locator("#site-search").fill("Syntheic Demo School 01");
    await page.getByRole("button", { name: "Search" }).click();

    await expectSearchQuery(page, "Syntheic Demo School 01");
    await expectDirectoryHeading(page, /Showing [\d,–]+ of [\d,]+ facilities/);
    await expect(
      page.getByRole("link", { name: "Synthetic Demo School 01", exact: true }),
    ).toBeVisible();
  });

  test("typeahead suggestions are reachable and selectable", async ({ page }) => {
    test.skip(
      !SCHOOL_SEARCH.startsWith("Synthetic"),
      "typeahead assertions use the deterministic synthetic demo dataset",
    );
    await gotoHydrated(page, "/directory");
    await expectDirectoryHeading(page);
    await page.locator("#site-search").fill("syn dem");

    const listbox = page.getByRole("listbox");
    await expect(listbox).toBeVisible();
    await listbox.getByRole("option").first().getByRole("button").click();
    await expectSearchQuery(page, "Synthetic Demo School 01");
  });

  test("typeahead supports arrow keys, Enter and Escape", async ({ page }) => {
    test.skip(
      !SCHOOL_SEARCH.startsWith("Synthetic"),
      "typeahead assertions use the deterministic synthetic demo dataset",
    );
    await gotoHydrated(page, "/directory");
    await expectDirectoryHeading(page);
    const input = page.locator("#site-search");
    await input.fill("syn dem");

    const listbox = page.getByRole("listbox");
    await expect(listbox).toBeVisible();
    await input.press("ArrowDown");
    await expect(input).toHaveAttribute("aria-activedescendant", "site-search-option-0");
    await input.press("ArrowDown");
    await expect(input).toHaveAttribute("aria-activedescendant", "site-search-option-1");

    await input.press("Escape");
    await expect(listbox).toBeHidden();
    await expect(input).toBeFocused();

    // Refilling the same value emits no input event, so clear it first.
    await input.fill("");
    await input.fill("syn dem");
    await expect(listbox).toBeVisible();
    await input.press("ArrowDown");
    await input.press("Enter");
    await expectSearchQuery(page, "Synthetic Demo School 01");
    await expect(input).toBeFocused();
  });

  test("did-you-mean banner offers a correction", async ({ page }) => {
    test.skip(
      !SCHOOL_SEARCH.startsWith("Synthetic"),
      "suggestion assertions use the deterministic synthetic demo dataset",
    );
    await gotoHydrated(page, "/directory");
    await expectDirectoryHeading(page);
    await page.locator("#site-search").fill("Synthetc Dem Scool 99");
    await page.getByRole("button", { name: "Search" }).click();

    await expect(page.getByRole("button", { name: /synthetic/i }).first()).toBeVisible();
    await page.getByRole("button", { name: /synthetic/i }).first().click();
    await expect
      .poll(() => new URL(page.url()).searchParams.get("q"), { timeout: 30_000 })
      .not.toBe("Synthetc Dem Scool 99");
  });

  test("detected intent appears as a removable chip", async ({ page }) => {
    test.skip(
      !SCHOOL_SEARCH.startsWith("Synthetic"),
      "intent assertions use the deterministic synthetic demo dataset",
    );
    await gotoHydrated(page, "/directory?q=hospital%20in%20Synthetic%20City%20A1-1&sort=relevance");
    await expectDirectoryHeading(page);
    const chip = page.getByRole("button", { name: /Remove filter/ });
    await expect(chip.first()).toBeVisible();
    await chip.first().click();
    await expect
      .poll(() => new URL(page.url()).searchParams.get("ignore_intent"), { timeout: 10_000 })
      .toContain("type");
  });

  test("loads filter vocabularies from the API taxonomy", async ({ page, request }) => {
    const taxonomy = await readTaxonomy(request);
    const category = taxonomy.categories.find((item) => (item.subtypes?.length ?? 0) > 0);
    expect(category).toBeTruthy();
    const subtype = category?.subtypes?.[0];
    expect(subtype).toBeTruthy();

    await page.goto(route("/directory"));
    await expectDirectoryHeading(page);

    const categorySelect = page.locator("#filter-type");
    await expect(categorySelect.locator(`option[value="${category?.code}"]`)).toHaveText(
      category?.label ?? "",
    );
    const subtypeSelect = page.locator("#filter-subtype");
    await expect(subtypeSelect.locator(`option[value="${subtype?.code}"]`)).toHaveText(
      subtype?.label ?? "",
    );
    // The taxonomy endpoint is the source of truth; the directory must not
    // fall back to a second hardcoded list.
    const optionCount = await categorySelect.locator("option").count();
    expect(optionCount).toBe(taxonomy.categories.length + 1);
  });

  test("applies a taxonomy subtype filter and labels it", async ({ page, request }) => {
    const taxonomy = await readTaxonomy(request);
    const category = taxonomy.categories.find((item) => (item.subtypes?.length ?? 0) > 0);
    const subtype = category?.subtypes?.[0];
    expect(category).toBeTruthy();
    expect(subtype).toBeTruthy();

    await page.goto(
      route(
        `/directory?type=${category?.code}&subtype=${subtype?.code}&q=${encodeURIComponent(
          SCHOOL_SEARCH,
        )}`,
      ),
    );
    await expectDirectoryHeading(page);
    await expect(page.locator("#filter-type")).toHaveValue(category?.code ?? "");
    await expect(page.locator("#filter-subtype")).toHaveValue(subtype?.code ?? "");
    await expect(
      page
        .locator('[aria-label="Active filters"]')
        .getByText(`Subtype: ${subtype?.label ?? ""}`, { exact: true }),
    ).toBeVisible();
    await expect(page).toHaveURL(new RegExp(`subtype=${subtype?.code}`));
  });

  test("landing state shows measured coverage and recently updated records", async ({ page }) => {
    await gotoHydrated(page, "/directory");
    await expect(
      page.getByRole("heading", { name: /Public facility data you can search/i, level: 1 }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Recently updated", level: 2 }),
    ).toBeVisible();
    await expect(page.getByText("Published facilities", { exact: true })).toBeVisible();
    await expect(page.getByText("Source datasets", { exact: true })).toBeVisible();
    await expect(page.locator("article").first()).toBeVisible();
  });

  test("landing search submits to the directory under the basePath", async ({ page }) => {
    // Regression: the plain landing form once submitted to the bare origin
    // (/directory?...) instead of /facilities/directory and 404'd in prod.
    await gotoHydrated(page, "/");
    await page.locator("#site-search").fill("Mulanay");
    await page.getByRole("button", { name: "Search" }).click();
    await page.waitForURL((url) => url.pathname === route("/directory"));
    expect(new URL(page.url()).searchParams.get("q")).toBe("Mulanay");
    await expectDirectoryHeading(page, /Showing/);
  });

  test("facility-type chips link to type-filtered directory results", async ({ page }) => {
    await gotoHydrated(page, "/directory");
    await expect(page.getByRole("heading", { name: "Browse by facility type" })).toBeVisible();
    const schools = page.getByRole("link", { name: "Schools" });
    await expect(schools).toBeVisible();
    const href = await schools.getAttribute("href");
    expect(href).toContain("type=school");
    expect(href).not.toContain("subtype=");
    expect(href).not.toContain("capability=");
    await schools.click();
    await expectDirectoryHeading(page, /Showing/);
    expect(page.url()).toContain("type=school");
    await expect(page.locator("#filter-type")).toHaveValue("school");
  });

  test("facility cards link to the profile by title, without card action buttons", async ({
    page,
  }) => {
    await gotoHydrated(page, `/directory?q=${encodeURIComponent(SCHOOL_SEARCH)}`);
    await expectDirectoryHeading(page, /Showing/);
    // The card's View profile / Saved / Compare stack is gone; the title
    // link is the card's profile entry point.
    await expect(page.getByRole("link", { name: /View profile/ })).toHaveCount(0);
    await expect(page.getByRole("button", { name: `Save ${SCHOOL_NAME}` })).toHaveCount(0);
    await expect(page.getByRole("button", { name: /Compare/ })).toHaveCount(0);
    await page.getByRole("link", { name: SCHOOL_NAME }).first().click();
    await expect(page.getByRole("heading", { name: SCHOOL_NAME, level: 1 })).toBeVisible({
      timeout: 30_000,
    });
  });

  test("near me lists nearest facilities with straight-line distances", async ({ page, context }) => {
    await gotoHydrated(page, "/directory");
    // Geolocation permission is per-origin: grant it for this origin after
    // navigating, or the browser reports "permission denied".
    await context.grantPermissions(["geolocation"], {
      origin: new URL(page.url()).origin,
    });
    await context.setGeolocation({ latitude: 14.5995, longitude: 120.9842 });
    await page.getByRole("button", { name: "Near me" }).click();
    await expect(page.getByRole("heading", { name: /nearest facilities/i })).toBeVisible({
      timeout: 30_000,
    });
    await expect(page.getByText(/straight-line/).first()).toBeVisible();
  });

  test("near me denied permission leaves current results untouched", async ({ page, context }) => {
    await context.clearPermissions();
    await gotoHydrated(page, "/directory");
    await expect(page.getByText("Published facilities", { exact: true })).toBeVisible();
    await page.getByRole("button", { name: "Near me" }).click();
    await expect(page.getByRole("status").filter({ hasText: "Location unavailable" })).toBeVisible();
    await expect(page.getByText("Published facilities", { exact: true })).toBeVisible();
  });

  test("submitted search hides coverage figures but keeps the filters in view", async ({
    page,
  }) => {
    await gotoHydrated(page, "/directory");
    await expect(page.getByText("Published facilities", { exact: true })).toBeVisible();

    await page.locator("#site-search").fill(SCHOOL_SEARCH);
    await page.getByRole("button", { name: "Search" }).click();

    await expectDirectoryHeading(page, /Showing/);
    await expect(page.getByRole("heading", { name: "Browse facilities", level: 1 })).toBeVisible();
    await expect(page.getByText("Published facilities", { exact: true })).toHaveCount(0);
    const filters = page.getByRole("region", { name: "Search and filter facilities" });
    await expect(filters).toBeVisible();
    await expect(filters.locator("summary")).toContainText("More filters");
  });

  test("advanced filters stay available behind a compact disclosure", async ({ page }) => {
    await gotoHydrated(page, "/directory");
    const filters = page.getByRole("region", { name: "Search and filter facilities" });

    await expect(filters.locator("summary")).toContainText("More filters");
    await expect(filters.locator("#filter-subtype")).toBeHidden();
    await filters.locator("summary").click();
    await expect(filters.locator("#filter-subtype")).toBeVisible();

    await filters.locator("#filter-ownership").selectOption("government");
    await filters.getByRole("button", { name: "Apply filters" }).click();
    await expect(page).toHaveURL(/ownership=government/);
    await expect(filters.locator("summary")).toContainText("1 active");
  });
});

test.describe("facility profile", () => {
  test("shows provenance, source attribution, and quality caveats", async ({ page }) => {
    await page.goto(route(`/facilities/${SCHOOL_SLUG}`));

    await expect(
      page.getByRole("heading", { name: SCHOOL_NAME, level: 1 }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Where this information comes from" }),
    ).toBeVisible();
    await expect(page.getByText(SOURCE_LABEL).first()).toBeVisible();
    if (SOURCE_ATTRIBUTION) {
      await expect(page.getByText(SOURCE_ATTRIBUTION).first()).toBeVisible();
    }
    await expect(page.getByRole("heading", { name: /Data quality/i })).toBeVisible();
    await expect(page.getByText(SOURCE_RECORD_KEY, { exact: true }).first()).toBeVisible();
  });

  test("renders source-supplied contacts without promising live availability", async ({
    page,
  }) => {
    test.skip(!CONTACT_SLUG, "contact fixture not configured");
    await page.goto(route(`/facilities/${CONTACT_SLUG}`));
    await expect(
      page.getByRole("heading", { name: CONTACT_NAME, level: 1 }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Contacts and visiting information" }),
    ).toBeVisible();
    await expect(page.getByText(CONTACT_VALUE).first()).toBeVisible();
    await expect(page.getByText(/not live availability/)).toBeVisible();
  });

  test("health profile shows a before-you-go panel without promising availability", async ({
    page,
  }) => {
    test.skip(!HEALTH_SLUG, "health fixture not configured");
    await page.goto(route(`/facilities/${HEALTH_SLUG}`));
    await expect(page.getByRole("heading", { name: "Before you go" })).toBeVisible();
    await expect(page.getByText(/does not confirm the facility is open/)).toBeVisible();
  });

  test("compare page flags unknown ids instead of inventing rows", async ({ page }) => {
    await page.goto(route("/compare?ids=does-not-exist"));
    await expect(page.getByRole("heading", { name: "Compare facilities" })).toBeVisible();
    await expect(page.getByText("Not found / no longer published")).toBeVisible();
  });

  test("keeps wide tables inside their own scroll region on mobile", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "mobile-chromium", "mobile viewport regression");

    await page.goto(route(`/facilities/${SCHOOL_SLUG}`));
    await expect(
      page.getByRole("heading", { name: SCHOOL_NAME, level: 1 }),
    ).toBeVisible();

    const viewport = page.viewportSize();
    const metrics = await page.evaluate(() => ({
      innerWidth: window.innerWidth,
      scrollWidth: document.documentElement.scrollWidth,
    }));
    expect(metrics.innerWidth).toBe(viewport?.width);
    expect(metrics.scrollWidth).toBeLessThanOrEqual(metrics.innerWidth);

    const sourceRegion = page.getByRole("region", { name: "Source evidence" });
    await sourceRegion.scrollIntoViewIfNeeded();
    const table = await sourceRegion.evaluate((element) => ({
      clientWidth: element.clientWidth,
      scrollWidth: element.scrollWidth,
    }));
    expect(table.scrollWidth).toBeGreaterThan(table.clientWidth);
  });
});

test.describe("map", () => {
  test("opens on the 2D plan and switches to satellite imagery", async ({ page }) => {
    const cspViolations: string[] = [];
    page.on("console", (message) => {
      if (
        message.type() === "error" &&
        /content security policy|refused to (load|execute|apply)/i.test(message.text())
      ) {
        cspViolations.push(message.text());
      }
    });
    await page.route("**/tiles.maps.eox.at/**", (route) =>
      route.fulfill({ status: 200, contentType: "image/png", body: TILE_PNG }),
    );
    const tileResponse = page.waitForResponse(
      (response) =>
        response.url().includes("tiles.maps.eox.at") && response.status() === 200,
    );

    await page.goto(route("/map"));
    const modes = page.getByRole("group", { name: "Map mode" }).first();
    await expect(modes.getByRole("button", { name: "2D map" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await expect(page.locator("svg g.atlas-shapes > path")).toHaveCount(18, { timeout: 20_000 });

    await modes.getByRole("button", { name: "Satellite map" }).click();
    await expect(page).toHaveURL(/view=satellite/);
    await expect(page.locator("[data-satellite-map] canvas")).toBeVisible();
    await tileResponse;
    await expect(page.getByText(/Sentinel-2 cloudless © EOX/).first()).toBeVisible();
    expect(cspViolations).toEqual([]);
  });

  test("keeps the atlas area selector when satellite imagery fails", async ({ page }) => {
    await page.route("**/tiles.maps.eox.at/**", (route) => route.abort());

    await page.goto(route("/map?view=satellite"));
    await expect(page.locator("[data-satellite-map] canvas")).toBeVisible();
    await expect(page.getByText(/Satellite imagery could not load/)).toBeVisible({
      timeout: 20_000,
    });
    await expect(page.locator("aside h1")).toHaveText("Republic of the Philippines");
    await expect(page.getByRole("heading", { name: /Regions/ }).first()).toBeVisible();
  });

  test("carries directory filters into the map as removable chips", async ({ page }) => {
    await page.route("**/tiles.maps.eox.at/**", (route) =>
      route.fulfill({ status: 200, contentType: "image/png", body: TILE_PNG }),
    );
    await page.goto(
      route(
        `/directory?type=school&location_precision=${LOCATION_PRECISION}&province_code=${FILTER_PROVINCE_CODE}&updated_since=2026-11-01&q=${encodeURIComponent(FILTER_SCHOOL_SEARCH)}`,
      ),
    );
    const mapLink = page.getByRole("link", { name: "View on map" });
    const href = await mapLink.getAttribute("href");
    expect(href).toBeTruthy();

    const params = new URL(href ?? "/map", "http://localhost").searchParams;
    expect(params.get("type")).toBe("school");
    expect(params.get("location_precision")).toBe(LOCATION_PRECISION);
    expect(params.get("province_code")).toBe(FILTER_PROVINCE_CODE);
    expect(params.get("updated_since")).toBe("2026-11-01");
    expect(params.get("q")).toBe(FILTER_SCHOOL_SEARCH);
    expect(params.get("view")).toBe("satellite");
    expect([...params.values()]).not.toContain("undefined");

    await mapLink.click();
    await expect(page).toHaveURL(/view=satellite/);
    await expect(page).toHaveURL(/type=school/);
    await expect(page).toHaveURL(new RegExp(`location_precision=${LOCATION_PRECISION}`));
    await expect(page).toHaveURL(new RegExp(`province_code=${FILTER_PROVINCE_CODE}`));
    await expect(page).toHaveURL(/updated_since=2026-11-01/);

    await expect(page.getByText("Directory filters")).toBeVisible();
    await expect(page.getByRole("button", { name: "Clear", exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Recent facilities" })).toBeVisible();
    await expect(
      page.getByRole("link", { name: new RegExp(escapeRegExp(FILTER_SCHOOL_NAME)) }).first(),
    ).toBeVisible({ timeout: 20_000 });
  });

  test("redirects the retired atlas route and preserves its drill state", async ({ page }) => {
    await page.route("**/tiles.maps.eox.at/**", (route) =>
      route.fulfill({ status: 200, contentType: "image/png", body: TILE_PNG }),
    );

    await page.goto(route("/explore?r=100000000&view=satellite"));
    await expect(page).toHaveURL(/\/map\?.*r=100000000/);
    await expect(
      page
        .getByRole("group", { name: "Map mode" })
        .first()
        .getByRole("button", { name: "Satellite map" }),
    ).toHaveAttribute("aria-pressed", "true");
    await expect(page.locator("[data-satellite-map] canvas")).toBeVisible();
  });
});

test.describe("data dictionary", () => {
  test("documents missing-value, precision, and identity review semantics", async ({ page }) => {
    await page.goto(route("/data/dictionary"));
    await expect(
      page.getByRole("heading", {
        name: "Every field, its meaning, and what the data cannot tell you.",
        level: 1,
      }),
    ).toBeVisible();
    await expect(page.getByText(/Missing is not zero, false, or inactive/)).toBeVisible();
    await expect(page.getByRole("heading", { name: "Coordinate precision" })).toBeVisible();
    await expect(page.getByText("barangay_centroid", { exact: true })).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Identity matching and review" }),
    ).toBeVisible();
    await expect(page.getByText("merged", { exact: true })).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Contacts, roles, services, and relationships" }),
    ).toBeVisible();
    await expect(page.getByText("opening_hours", { exact: true })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Dataset coverage" })).toBeVisible();
    await expect(
      page.getByText("NATIONAL_OFFICIAL_INVENTORY", { exact: true }),
    ).toBeVisible();
    await expect(page.getByText("DISCOVERY_LAYER", { exact: true })).toBeVisible();
    await expect(page.getByRole("link", { name: "OpenAPI JSON" })).toBeVisible();
    await expect(
      page.locator("#main-content").getByRole("link", { name: "Dataset catalogue" }),
    ).toBeVisible();
  });
});

test.describe("methodology", () => {
  test("reaches the page from the header on desktop and mobile", async ({ page }) => {
    await page.goto(route("/"));
    const desktopNav = page.getByRole("navigation", { name: "Main navigation" });
    if (await desktopNav.isVisible()) {
      await desktopNav.getByRole("link", { name: "Methodology" }).click();
    } else {
      await page.getByRole("button", { name: "Menu" }).click();
      await page
        .getByRole("navigation", { name: "Main navigation" })
        .getByRole("link", { name: "Methodology" })
        .click();
    }
    await expect(page).toHaveURL(/\/facilities\/methodology/);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
  });

  test("jumps to a section and keeps the wide table focusable", async ({ page }) => {
    await page.goto(route("/methodology"));
    await page
      .getByRole("navigation", { name: "On this page" })
      .getByRole("link", { name: /Code map/ })
      .click();
    await expect(page).toHaveURL(/#techniques$/);

    const table = page.getByRole("region", {
      name: "Technique index with implementation modules",
    });
    await table.focus();
    await expect(table).toBeFocused();
  });
});

test.describe("source register", () => {
  test("shows coverage metadata and latest ingestion-run metrics", async ({ page }) => {
    await page.goto(route("/sources"));
    await expect(
      page.getByRole("heading", {
        name: "Agencies, releases, access paths, and rights.",
        level: 1,
      }),
    ).toBeVisible();
    await expect(
      page.getByRole("heading", { name: "Acquisition monitoring" }),
    ).toBeVisible();

    const monitoring = page.getByRole("region", { name: "Source monitoring" });
    await expect(
      monitoring.getByRole("columnheader", { name: "Latest ingestion run" }),
    ).toBeVisible();
    await expect(monitoring.getByText("Published", { exact: true }).first()).toBeVisible();
    await expect(page.getByText(/^Coverage: /).first()).toBeVisible();
  });
});

test.describe("status", () => {
  test("shows measured service state and identity review counts", async ({ page }) => {
    await page.goto(route("/status"));
    await expect(page.getByRole("heading", { name: "Service and data status" })).toBeVisible();
    await expect(page.getByRole("heading", { name: "Identity review" })).toBeVisible();
    await expect(page.getByText(/pending$/).first()).toBeVisible();
    await expect(page.getByRole("link", { name: "Pending candidates JSON" })).toBeVisible();
    await expect(page.getByText(/never merged automatically/)).toBeVisible();
  });

  test("shows latest ingestion runs and per-source run metrics", async ({ page }) => {
    await page.goto(route("/status"));
    await expect(
      page.getByRole("heading", { name: "Latest ingestion runs" }),
    ).toBeVisible();

    const finished = page.getByRole("region", { name: "Latest ingestion runs" });
    await expect(finished.getByRole("columnheader", { name: "Report" })).toBeVisible();
    await expect(finished.getByText("Published", { exact: true }).first()).toBeVisible();

    const monitoring = page.getByRole("region", { name: "Source acquisition monitoring" });
    await expect(
      monitoring.getByRole("columnheader", { name: "Latest run" }),
    ).toBeVisible();
    await expect(monitoring.getByText(/accepted|Acceptance unknown/).first()).toBeVisible();
  });
});

test.describe("keyboard access", () => {
  test("skip link moves focus to the main content", async ({ page }) => {
    await page.goto(route("/"));
    await page.keyboard.press("Tab");

    const skipLink = page.getByRole("link", { name: "Skip to main content" });
    await expect(skipLink).toBeFocused();
    await expect(skipLink).toBeInViewport();

    await page.keyboard.press("Enter");
    await expect(page.locator("#main-content")).toBeFocused();
    expect(new URL(page.url()).hash).toBe("#main-content");
  });

  test("desktop navigation is keyboard reachable and shows the measured focus ring", async ({
    page,
  }, testInfo) => {
    test.skip(testInfo.project.name !== "desktop-chromium", "desktop navigation focus test");

    await page.goto(route("/"));
    // Skip link, header wordmark, then the Directory link.
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");
    await page.keyboard.press("Tab");

    const directory = page
      .getByRole("navigation", { name: "Main navigation" })
      .getByRole("link", { name: "Directory" });
    await expect(directory).toBeFocused();
    await expectMeasuredFocusRing(directory);

    await page.keyboard.press("Enter");
    await expect(page).toHaveURL(/\/directory$/);
    await expect(page.getByRole("heading", { name: /Recently updated/i })).toBeVisible({
      timeout: 30_000,
    });
  });
});

test.describe("design tokens", () => {
  test("keeps the measured header, typography, button, and responsive geometry", async ({
    page,
  }, testInfo) => {
    test.skip(testInfo.project.name !== "desktop-chromium", "measured desktop tokens");

    await page.setViewportSize({ width: 1440, height: 900 });
    await page.goto(route("/"));

    // Single blue header bar: brand blue, logo padding 16px/12px around the
    // 31px wordmark. Logo + links fit one row above 1024px; below it the
    // Menu toggle replaces the list so the bar never wraps taller.
    const desktop = await readHeaderState(page);
    expect(desktop.headerBarHeight).toBe(59);
    expect(desktop.headerBackground).toBe("rgb(29, 112, 184)");
    expect(desktop.navDisplay).not.toBe("none");
    expect(desktop.menuDisplay).toBe("none");

    const fonts = await page.evaluate(() => {
      const heading = document.querySelector("h1");
      const bodyStyle = getComputedStyle(document.body);
      return {
        bodyFont: bodyStyle.fontFamily,
        headingFont: heading ? getComputedStyle(heading).fontFamily : null,
        headingSize: heading ? getComputedStyle(heading).fontSize : null,
      };
    });
    expect(fonts.bodyFont).toContain("Inter");
    expect(fonts.headingFont).toContain("Figtree");
    // GOV.UK heading-xl at desktop: point 48.
    expect(fonts.headingSize).toBe("48px");

    const browse = page.getByRole("link", { name: "Browse the directory" });
    const button = await browse.evaluate((element) => {
      const style = getComputedStyle(element);
      return {
        background: style.backgroundColor,
        height: element.getBoundingClientRect().height,
        radius: style.borderRadius,
        shadow: style.boxShadow,
      };
    });
    // Button: brand blue #1d70b8, 2px shade-50 bottom shadow, square.
    expect(button.height).toBe(39);
    expect(button.background).toBe("rgb(29, 112, 184)");
    expect(button.radius).toBe("0px");
    expect(button.shadow).toContain("rgb(15, 56, 92)");

    await page.setViewportSize({ width: 390, height: 844 });
    const mobile = await readHeaderState(page);
    expect(mobile.headerBarHeight).toBe(59);
    expect(mobile.navDisplay).toBe("none");
    expect(mobile.menuDisplay).not.toBe("none");

    await page.setViewportSize({ width: 768, height: 1024 });
    const tablet = await readHeaderState(page);
    expect(tablet.headerBarHeight).toBe(59);
    expect(tablet.navDisplay).toBe("none");
    expect(tablet.menuDisplay).not.toBe("none");

    await page.setViewportSize({ width: 1024, height: 768 });
    const referenceBreakpoint = await readHeaderState(page);
    expect(referenceBreakpoint.headerBarHeight).toBe(59);
    expect(referenceBreakpoint.navDisplay).toBe("none");
    expect(referenceBreakpoint.menuDisplay).not.toBe("none");

    await page.setViewportSize({ width: 1025, height: 768 });
    const narrowDesktop = await readHeaderState(page);
    expect(narrowDesktop.headerBarHeight).toBe(59);
    expect(narrowDesktop.navDisplay).not.toBe("none");
    expect(narrowDesktop.menuDisplay).toBe("none");
  });
});

test.describe("navigation", () => {
  test("mobile menu exposes the same primary destinations and closes on Escape", async ({
    page,
  }, testInfo) => {
    test.skip(testInfo.project.name !== "mobile-chromium", "mobile-only navigation behaviour");

    await gotoHydrated(page, "/");
    const menu = page.getByRole("button", { name: "Menu" });
    await expect(menu).toBeVisible();
    await menu.focus();
    await page.keyboard.press("Enter");

    const nav = page.getByRole("navigation", { name: "Main navigation" });
    await expect(nav).toBeVisible();
    const directory = nav.getByRole("link", { name: "Directory" });
    await expect(directory).toBeVisible();
    await expect(nav.getByRole("link", { name: "Data & Sources" })).toBeVisible();

    await page.keyboard.press("Tab");
    await expect(directory).toBeFocused();
    await expectMeasuredFocusRing(directory);

    await page.keyboard.press("Escape");
    await expect(nav).toBeHidden();
    await expect(menu).toBeFocused();

    // Choosing a destination closes the menu on the new page too: the
    // header stays mounted across soft navigations.
    await menu.click();
    await expect(nav).toBeVisible();
    await directory.click();
    await expect(page).toHaveURL(/\/directory$/);
    await expect(nav).toBeHidden();
  });
});

test.describe("security headers", () => {
  test("serves a nonce-based content security policy", async ({ request }) => {
    const first = await request.get("/");
    expect(first.ok()).toBeTruthy();
    const headers = first.headers();
    const policy = headers["content-security-policy"];
    expect(policy).toContain("default-src 'self'");
    expect(policy).toMatch(/script-src 'self' 'nonce-[^']+' 'strict-dynamic'/);
    expect(policy).not.toMatch(/script-src[^;]*'unsafe-inline'/);
    expect(policy).toContain("style-src 'self' 'nonce-");
    expect(policy).toContain("object-src 'none'");
    expect(policy).toContain("frame-ancestors 'none'");
    expect(policy).toContain("worker-src 'self' blob:");
    const apiOrigin = new URL(process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8010").origin;
    expect(policy).toContain(`connect-src 'self' ${apiOrigin}`);
    const satelliteOrigin = new URL(
      process.env.NEXT_PUBLIC_SATELLITE_TILE_URL ?? "https://tiles.maps.eox.at",
    ).origin;
    expect(policy).toContain(satelliteOrigin);

    const nonce = /script-src 'self' 'nonce-([^']+)'/.exec(policy ?? "")?.[1];
    expect(nonce).toBeTruthy();
    const html = await first.text();
    const scripts = html.match(/<script\b[^>]*>/g) ?? [];
    expect(scripts.length).toBeGreaterThan(0);
    for (const script of scripts) {
      expect(script).toContain(`nonce="${nonce}"`);
    }

    // A nonce is per response; a cached or reused value would defeat its purpose.
    const second = await request.get("/");
    expect(second.headers()["content-security-policy"]).not.toBe(policy);
  });

  test("baseline browser protections are present", async ({ request }) => {
    const response = await request.get("/");
    expect(response.ok()).toBeTruthy();
    const headers = response.headers();
    expect(headers["x-content-type-options"]).toBe("nosniff");
    expect(headers["x-frame-options"]).toBe("DENY");
    expect(headers["referrer-policy"]).toBe("strict-origin-when-cross-origin");
    expect(headers["permissions-policy"]).toContain("geolocation=(self)");
    expect(headers["content-security-policy"]).toContain("frame-ancestors 'none'");
    expect(headers["x-powered-by"]).toBeUndefined();
  });

  test("public pages do not violate the policy", async ({ page }) => {
    const violations: string[] = [];
    page.on("console", (message) => {
      if (
        message.type() === "error" &&
        /content security policy|refused to (load|execute|apply)/i.test(message.text())
      ) {
        violations.push(message.text());
      }
    });
    page.on("pageerror", (error) => violations.push(error.message));

    for (const path of [
      "/",
      "/directory",
      `/facilities/${SCHOOL_SLUG}`,
      "/data",
      "/data/dictionary",
      "/api",
      "/mcp",
      "/sources",
      "/status",
      "/about",
    ].map(route)) {
      await page.goto(path, { waitUntil: "load" });
      await page.waitForTimeout(150);
    }

    expect(violations).toEqual([]);
  });
});

test.describe("same-origin API proxy", () => {
  test("serves API responses through the web origin", async ({ request }) => {
    const response = await request.get("/facilities/api/v1/statistics");
    expect(response.ok()).toBeTruthy();
    const body = (await response.json()) as { facilities_total: number };
    expect(body.facilities_total).toBeGreaterThan(0);
  });

  test("redirects the bare origin to the app base path", async ({ request }) => {
    const response = await request.get("/", { maxRedirects: 0 });
    expect(response.status()).toBe(307);
    expect(response.headers().location).toBe("/facilities");
  });
});

test.describe("responsive layout", () => {
  test("public pages keep their content inside the mobile viewport", async ({ page }, testInfo) => {
    test.skip(testInfo.project.name !== "mobile-chromium", "mobile viewport regression");

    for (const path of [
      "/",
      "/directory",
      "/map",
      `/facilities/${SCHOOL_SLUG}`,
      "/data",
      "/data/dictionary",
      "/api",
      "/mcp",
      "/status",
    ].map(route)) {
      await page.goto(path, { waitUntil: "load" });
      // App Router streams the page after `load`; measuring during the
      // loading.tsx fallback destroys the evaluation context.
      await page.waitForLoadState("networkidle");
      await expect(page.getByRole("status", { name: "Loading page" })).toHaveCount(0);
      const metrics = await page.evaluate(() => ({
        innerWidth: window.innerWidth,
        scrollWidth: document.documentElement.scrollWidth,
      }));
      expect(metrics.scrollWidth, `${path} overflows the viewport`).toBeLessThanOrEqual(
        metrics.innerWidth,
      );
    }
  });
});

test.describe("accessibility", () => {
  for (const path of [
    "/",
    "/directory",
    "/map",
    `/facilities/${SCHOOL_SLUG}`,
    "/data",
    "/data/dictionary",
    "/methodology",
    "/api",
    "/mcp",
    "/status",
  ].map(route)) {
    test(`axe finds no serious or critical violations on ${path}`, async ({ page }) => {
      await page.goto(path, { waitUntil: "load" });
      await page.waitForLoadState("networkidle");
      await expect(page.getByRole("status", { name: "Loading page" })).toHaveCount(0);
      const results = await new AxeBuilder({ page })
        .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"])
        .analyze();
      const blocking = results.violations.filter(
        (violation) => violation.impact === "serious" || violation.impact === "critical",
      );
      expect(blocking, JSON.stringify(blocking, null, 2)).toEqual([]);
    });
  }
});
