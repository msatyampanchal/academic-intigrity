import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { expectAccessible, expectNoSidewaysScroll, mailLink, registerAndSignIn, signIn } from "./helpers";

const SHOTS = process.env.SHOTS;

test("a scholar's manuscript from upload to deletion", async ({ page }) => {
  await registerAndSignIn(page, "ada@example.org");
  await expect(page.getByRole("heading", { name: "Add your first manuscript" })).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("link", { name: "Add manuscript" }).first().click();
  await page.getByRole("button", { name: "Add manuscript" }).click();
  await expect(page.getByText("Choose a file or paste your text.")).toBeVisible();
  await page.getByRole("textbox", { name: "Title" }).fill("Carbon storage in coastal wetlands");
  await page.getByLabel("Discipline").fill("Marine ecology");
  await page.getByLabel("Manuscript file").setInputFiles({ name: "draft.txt", mimeType: "text/plain", buffer: Buffer.from("First draft of the text.") });
  await expectAccessible(page);
  await page.getByRole("button", { name: "Add manuscript" }).click();

  await expect(page.getByRole("heading", { name: "Carbon storage in coastal wetlands" })).toBeVisible();
  await expect(page.getByText("5 words")).toBeVisible();
  await expectAccessible(page);

  // The downloaded bytes are the uploaded bytes.
  const downloading = page.waitForEvent("download");
  await page.getByRole("button", { name: "Download version 1" }).click();
  const download = await downloading;
  expect(download.suggestedFilename()).toBe("draft.txt");
  expect(readFileSync(await download.path(), "utf8")).toBe("First draft of the text.");

  // The same file again is caught, and can be overridden.
  await page.getByRole("button", { name: "Add version" }).click();
  const dialog = page.getByRole("dialog");
  await dialog.getByLabel("What changed").fill("Re-sent");
  await dialog.getByLabel("Manuscript file").setInputFiles({ name: "again.txt", mimeType: "text/plain", buffer: Buffer.from("First draft of the text.") });
  await dialog.getByRole("button", { name: "Add version" }).click();
  await expect(dialog.getByText("You already have this file")).toBeVisible();
  await expectAccessible(page);
  await dialog.getByRole("button", { name: "Add it anyway" }).click();
  await expect(dialog).toBeHidden();
  await expect(page.getByRole("heading", { name: "Version 2" })).toBeVisible();
  await expect(page.getByText("Re-sent")).toBeVisible();

  await page.reload(); // the session survives without a token in storage
  await expect(page.getByRole("heading", { name: "Version 2" })).toBeVisible();
  expect(await page.evaluate(() => JSON.stringify({ ...localStorage, ...sessionStorage }))).not.toContain("eyJ");
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/manuscript.png`, fullPage: true });

  await page.getByRole("link", { name: "Dashboard" }).last().click();
  await expect(page.getByText("2 files in the last 12 months")).toBeVisible();
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/dashboard.png`, fullPage: true });
  await page.getByRole("button", { name: "Use dark mode" }).click();
  await expectAccessible(page);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/dashboard-dark.png`, fullPage: true });

  await page.getByRole("searchbox", { name: "Search manuscripts by title" }).fill("wetlands");
  await page.keyboard.press("Enter");
  await expectAccessible(page);
  await page.getByRole("cell").getByRole("link", { name: "Carbon storage in coastal wetlands" }).click();
  await page.getByRole("button", { name: "Delete" }).click();
  await page.getByRole("button", { name: "Delete permanently" }).click();
  await expect(page).toHaveURL(/\/manuscripts$/);
  await expect(page.getByRole("heading", { name: "Add your first manuscript" })).toBeVisible();
});

test("a rejected file explains itself; a large one passes the proxy", async ({ page }) => {
  await registerAndSignIn(page, "large@example.org");
  await page.goto("/manuscripts/new");
  await page.getByRole("textbox", { name: "Title" }).fill("Large");
  await page.getByLabel("Manuscript file").setInputFiles({ name: "fake.pdf", mimeType: "application/pdf", buffer: Buffer.from("not a pdf") });
  await page.getByRole("button", { name: "Add manuscript" }).click();
  await expect(page.getByText("This does not look like a valid PDF file.")).toBeVisible();
  await page.getByLabel("Manuscript file").setInputFiles({ name: "big.txt", mimeType: "text/plain", buffer: Buffer.alloc(24 * 1024 * 1024, "word ") });
  await page.getByRole("button", { name: "Add manuscript" }).click();
  await expect(page.getByText("big.txt")).toBeVisible();
  await expect(page.getByText("TXT, 24 MB")).toBeVisible({ timeout: 30_000 });
});

test("settings: profile, consent, retention and password", async ({ page, browser }) => {
  await registerAndSignIn(page, "settings@example.org");
  await page.goto("/settings");
  await page.getByLabel("ORCID").fill("0000-0002-1825-0098");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText("check digit does not match")).toBeVisible();
  await page.getByLabel("ORCID").fill("0000-0002-1825-0097");
  await page.getByRole("button", { name: "Save profile" }).click();
  await expect(page.getByText("Profile saved.")).toBeVisible();
  await expectAccessible(page);

  await page.getByRole("tab", { name: "Privacy" }).click();
  const training = page.getByRole("switch", { name: "Model training and evaluation" });
  await expect(training).not.toBeChecked();
  await training.click();
  await expect(training).toBeChecked();
  await page.reload();
  await expect(training).toBeChecked();
  await page.getByLabel("Delete manuscripts after").selectOption("30");
  await expect(page.getByText("permanently deleted within an hour")).toBeVisible();
  await page.getByRole("button", { name: "Save retention period" }).click();
  await expect(page.getByText("permanently deleted within an hour")).toBeHidden();
  await expectAccessible(page);

  const other = await (await browser.newContext()).newPage();
  await signIn(other, "settings@example.org");
  await expect(other.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await page.getByRole("tab", { name: "Security" }).click();
  await expect(page.getByText("This device")).toBeVisible();
  await expectAccessible(page);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/security.png`, fullPage: true });
  await page.getByLabel("Current password").fill("correct horse battery");
  await page.getByLabel("New password").fill("an entirely new passphrase");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByText("Password changed.")).toBeVisible();
  await other.reload();
  await expect(other).toHaveURL(/login/);
});

test("a forgotten password can be reset", async ({ page }) => {
  await registerAndSignIn(page, "forgot@example.org");
  await page.getByRole("button", { name: "Your account" }).click();
  await page.getByRole("menuitem", { name: "Sign out" }).click();
  await expect(page).toHaveURL(/login/);
  await page.goto("/forgot-password");
  await page.getByLabel("Email").fill("forgot@example.org");
  await page.getByRole("button", { name: "Send reset link" }).click();
  await page.goto(await mailLink("forgot@example.org", "reset_password"));
  await page.getByLabel("New password").fill("the replacement passphrase");
  await page.getByRole("button", { name: "Change password" }).click();
  await expect(page.getByRole("heading", { name: "Password changed" })).toBeVisible();
  await signIn(page, "forgot@example.org", "the replacement passphrase");
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
});

test("two tabs reloading together both stay signed in", async ({ page, context }) => {
  await registerAndSignIn(page, "tabs@example.org");
  const second = await context.newPage();
  await second.goto("/dashboard");
  await Promise.all([page.reload(), second.reload()]);
  for (const tab of [page, second]) await expect(tab.getByRole("heading", { name: "Dashboard" })).toBeVisible();
  await page.reload();
  await expect(page.getByRole("heading", { name: "Dashboard" })).toBeVisible();
});

test("works on a phone", async ({ browser }) => {
  const page = await (await browser.newContext({ viewport: { width: 360, height: 740 } })).newPage();
  await registerAndSignIn(page, "phone@example.org");
  await page.goto("/manuscripts/new");
  await page.getByRole("textbox", { name: "Title" }).fill("A very long title about " + "electroencephalographically ".repeat(4));
  await page.getByText("Paste text").click();
  await page.getByLabel("Text", { exact: true }).fill("Some words");
  await page.getByRole("button", { name: "Add manuscript" }).click();
  await expect(page.getByRole("heading", { name: "Version 1" })).toBeVisible();
  for (const url of [page.url(), "/dashboard", "/manuscripts", "/settings?tab=security", "/"]) {
    await page.goto(url);
    await expect(page.getByRole("heading", { level: 1 })).toBeVisible();
    await expectNoSidewaysScroll(page);
  }
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/home-phone.png` });
  await page.goto("/dashboard");
  await page.getByRole("button", { name: "Open menu" }).click();
  await expectAccessible(page);
  await page.getByRole("dialog").getByRole("link", { name: "Manuscripts" }).click();
  await expect(page.getByRole("heading", { name: "Manuscripts" })).toBeVisible();
});
