import AxeBuilder from "@axe-core/playwright";
import { expect, test, type Page } from "@playwright/test";

/**
 * Correction-intake checks are self-contained: the POST is mocked, and the
 * form itself is rendered through a dev-only preview page so no API is needed.
 *
 * NEXT_PUBLIC_* values are inlined at build/compile time. Playwright's dev
 * server inherits the env used to start the suite, so the "flag on" checks are
 * skipped by default and run with:
 *
 *   NEXT_PUBLIC_CORRECTION_INTAKE_ENABLED=true pnpm --filter @philfacilities/web test:e2e
 *
 * The "flag off" check always runs against the default (disabled) build.
 */
const BASE_PATH = "/facilities";
const route = (path: string) => `${BASE_PATH}${path}`;
const API_ORIGIN = new URL(process.env.NEXT_PUBLIC_API_URL ?? "http://127.0.0.1:8010").origin;
const INTAKE_URL = `${API_ORIGIN}/intake/corrections`;
const FLAG_ON = process.env.NEXT_PUBLIC_CORRECTION_INTAKE_ENABLED === "true";
const TURNSTILE_ON = Boolean(process.env.NEXT_PUBLIC_CORRECTION_TURNSTILE_SITEKEY);
const PREVIEW = route("/intake-preview");

async function gotoHydrated(page: Page, path: string) {
  await page.goto(path);
  await page.waitForFunction(() => document.documentElement.dataset.hydrated === "true");
}

async function previewAvailable(page: Page) {
  const response = await page.request.get(PREVIEW);
  return response.ok();
}

test.describe("correction intake (flag off)", () => {
  test("shows no form and keeps the disabled explanation", async ({ page }) => {
    test.skip(FLAG_ON, "run with the intake flag unset to test the disabled state");

    await page.goto(route("/about#corrections"));
    await expect(
      page.getByText("Correction intake is not enabled in this deployment"),
    ).toBeVisible();
    await expect(page.getByRole("heading", { name: "Suggest a correction" })).toHaveCount(0);
    // The informational route stays reachable even when intake is disabled.
    await expect(page).toHaveURL(/#corrections$/);
  });
});

test.describe("correction intake (flag on)", () => {
  test.beforeEach(async ({ page }) => {
    test.skip(!FLAG_ON, "start the suite with NEXT_PUBLIC_CORRECTION_INTAKE_ENABLED=true");
    test.skip(TURNSTILE_ON, "interaction checks assume no Turnstile site key");
    test.skip(
      !(await previewAvailable(page)),
      "the component preview route is dev-only (production builds skip these checks)",
    );
    await gotoHydrated(page, PREVIEW);
  });

  test("renders the allowlisted fields, no PII inputs, and the published value", async ({
    page,
  }) => {
    const form = page.locator("form");
    await expect(form.getByRole("heading", { name: "Suggest a correction" })).toBeVisible();
    await expect(
      page.getByText(
        "Do not include personal, patient, learner, or restricted source data.",
        { exact: false },
      ),
    ).toBeVisible();

    const options = await form.locator('select[name="attribute_name"] option').evaluateAll(
      (nodes) => nodes.map((node) => (node as HTMLOptionElement).value),
    );
    expect(options).toEqual([
      "",
      "facility_subtype",
      "ownership",
      "ownership_type",
      "operator_type",
      "record_status",
    ]);

    // No name, email, phone, or contact fields of any kind.
    const fieldNames = await form
      .locator("input, select, textarea")
      .evaluateAll((nodes) =>
        nodes.map((node) => ({
          name: (node as HTMLInputElement).name,
          type: (node as HTMLInputElement).type,
        })),
      );
    expect(fieldNames).toEqual([
      { name: "attribute_name", type: "select-one" },
      { name: "proposed_value", type: "text" },
      { name: "reason", type: "textarea" },
      { name: "evidence_url", type: "url" },
    ]);
    expect(fieldNames.map((field) => field.type)).not.toContain("email");

    await form.locator('select[name="attribute_name"]').selectOption("facility_subtype");
    await expect(page.getByText("Currently published value")).toBeVisible();
    await expect(page.getByText("Community Center", { exact: true })).toBeVisible();

    await expect(form.locator('input[name="proposed_value"]')).toHaveAttribute("maxlength", "500");
    await expect(form.locator('textarea[name="reason"]')).toHaveAttribute("maxlength", "1000");
  });

  test("validates the required fields and rejects a non-https evidence URL", async ({ page }) => {
    const form = page.locator("form");
    await form.getByRole("button", { name: "Submit correction" }).click();
    await expect(page.getByText("Choose a field from the list.")).toBeVisible();
    await expect(page.getByText("Enter the value you believe should be published.")).toBeVisible();
    await expect(page.getByText("Explain why this value should change.")).toBeVisible();
    await expect(page.locator('select[name="attribute_name"]')).toBeFocused();

    await form.locator('select[name="attribute_name"]').selectOption("ownership");
    await form.locator('input[name="proposed_value"]').fill("private");
    await form.locator('textarea[name="reason"]').fill("Reviewed agency release, 2026 Q1.");
    await form.locator('input[name="evidence_url"]').fill("http://example.gov.ph/notice");
    await form.getByRole("button", { name: "Submit correction" }).click();
    await expect(page.getByText("Use a public https:// URL.")).toBeVisible();
  });

  test("posts only the allowlisted payload and shows the review-only success state", async ({
    page,
  }) => {
    let posted: unknown;
    await page.route(INTAKE_URL, async (route) => {
      posted = route.request().postDataJSON();
      await route.fulfill({
        status: 201,
        contentType: "application/json",
        body: JSON.stringify({
          id: "22222222-2222-4222-8222-222222222222",
          status: "pending",
          facility_id: "11111111-1111-4111-8111-111111111111",
          attribute_name: "ownership",
          observed_value: "government",
          created_at: "2026-11-24T00:00:00Z",
          message: "Queued for review.",
        }),
      });
    });

    const form = page.locator("form");
    await form.locator('select[name="attribute_name"]').selectOption("ownership");
    await form.locator('input[name="proposed_value"]').fill("private");
    await form.locator('textarea[name="reason"]').fill("Reviewed agency release, 2026 Q1.");
    await form.locator('input[name="evidence_url"]').fill("https://example.gov.ph/notice");
    await form.getByRole("button", { name: "Submit correction" }).click();

    await expect(
      page.getByText("Submitted for review. No public data was changed."),
    ).toBeVisible();
    const body = posted as Record<string, unknown>;
    expect(Object.keys(body).sort()).toEqual([
      "attribute_name",
      "evidence_url",
      "facility_id",
      "proposed_value",
      "reason",
    ]);
    expect(body.attribute_name).toBe("ownership");
    expect(body.facility_id).toBe("11111111-1111-4111-8111-111111111111");
  });

  test("announces every flat error code in the live region", async ({ page }) => {
    const cases: Array<[string, RegExp]> = [
      ["intake_disabled", /intake is not available/i],
      ["facility_not_found", /facility could not be found/i],
      ["invalid_attribute", /cannot be reported here/i],
      ["turnstile_failed", /verification did not complete/i],
      ["validation_error", /check the fields and try again/i],
      ["rate_limit_exceeded", /too many submissions/i],
    ];
    let code = "";
    await page.route(INTAKE_URL, async (route) => {
      await route.fulfill({
        status: code === "rate_limit_exceeded" ? 429 : 400,
        contentType: "application/json",
        body: JSON.stringify({
          code,
          message: "Rejected.",
          details: null,
          request_id: "req-1",
        }),
      });
    });

    const form = page.locator("form");
    const live = page.locator('[aria-live="polite"]');
    for (const [errorCode, message] of cases) {
      code = errorCode;
      await form.locator('select[name="attribute_name"]').selectOption("ownership");
      await form.locator('input[name="proposed_value"]').fill("private");
      await form.locator('textarea[name="reason"]').fill("Reviewed agency release, 2026 Q1.");
      await form.getByRole("button", { name: "Submit correction" }).click();
      await expect(live).toContainText(message);
    }
  });

  test("the form has no serious accessibility violations", async ({ page }) => {
    const results = await new AxeBuilder({ page })
      .withTags(["wcag2a", "wcag2aa", "wcag21a", "wcag21aa", "wcag22aa"])
      .analyze();
    const blocking = results.violations.filter(
      (violation) => violation.impact === "serious" || violation.impact === "critical",
    );
    expect(blocking, JSON.stringify(blocking, null, 2)).toEqual([]);
  });
});

test.describe("correction intake and CSP", () => {
  test("keeps one nonce-based policy and no violations with intake enabled", async ({ page }) => {
    test.skip(!FLAG_ON, "intake-off CSP is already covered by app.spec.ts");

    const violations: string[] = [];
    page.on("console", (message) => {
      // Dev mode's React overlay mutates inline styles; production does not.
      // Those are not script/frame policy failures, which are what we gate on.
      if (
        message.type() === "error" &&
        !/applying inline style/i.test(message.text()) &&
        /content security policy|refused to (load|execute|apply)/i.test(message.text())
      ) {
        violations.push(message.text());
      }
    });
    page.on("pageerror", (error) => violations.push(error.message));

    const response = await page.request.get(PREVIEW);
    test.skip(!response.ok(), "the component preview route is dev-only");
    const policy = response.headers()["content-security-policy"] ?? "";
    expect(policy).toMatch(/script-src 'self' 'nonce-[^']+' 'strict-dynamic'/);
    expect(policy).toContain("frame-ancestors 'none'");
    expect(policy).toContain("default-src 'self'");
    const sitekey = process.env.NEXT_PUBLIC_CORRECTION_TURNSTILE_SITEKEY;
    if (sitekey) {
      expect(policy).toContain("frame-src 'self' https://challenges.cloudflare.com");
    } else {
      expect(policy).toContain("frame-src 'none'");
      expect(policy).not.toContain("challenges.cloudflare.com");
    }

    const nonce = /script-src 'self' 'nonce-([^']+)'/.exec(policy)?.[1];
    expect(nonce).toBeTruthy();
    const html = await response.text();
    const scripts = html.match(/<script\b[^>]*>/g) ?? [];
    expect(scripts.length).toBeGreaterThan(0);
    for (const script of scripts) expect(script).toContain(`nonce="${nonce}"`);

    await gotoHydrated(page, PREVIEW);
    await expect(page.getByRole("heading", { name: "Suggest a correction" })).toBeVisible();
    expect(violations).toEqual([]);
  });
});
