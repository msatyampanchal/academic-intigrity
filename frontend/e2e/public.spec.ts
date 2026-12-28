import { expect, test } from "@playwright/test";
import { expectAccessible, expectNoSidewaysScroll } from "./helpers";

const pages = ["/", "/how-it-works", "/privacy", "/terms", "/academic-integrity-policy", "/data-retention", "/login", "/register", "/forgot-password", "/verify-email", "/nowhere"];

for (const colorScheme of ["light", "dark"] as const) {
  test(`public pages are accessible in ${colorScheme} mode and log no errors`, async ({ browser }) => {
    const page = await (await browser.newContext({ colorScheme })).newPage();
    const errors: string[] = [];
    page.on("pageerror", (e) => errors.push(e.message));
    page.on("console", (m) => m.type() === "error" && errors.push(m.text()));
    for (const path of pages) {
      await page.goto(path);
      await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
      await expectAccessible(page);
      await expectNoSidewaysScroll(page);
      if (path === "/" && process.env.SHOTS) await page.screenshot({ path: `${process.env.SHOTS}/home-${colorScheme}.png`, fullPage: true });
    }
    // Expected: the signed-out refresh (401) and the deliberate 404.
    expect(errors.filter((e) => !/status of (401|404)/.test(e))).toEqual([]);
  });
}

test("signed-out visitors are sent to sign in, then back", async ({ page }) => {
  await page.goto("/manuscripts");
  await expect(page).toHaveURL(/login/);
  expect(await page.evaluate(() => sessionStorage.getItem("after-login"))).toBe("/manuscripts");
});
