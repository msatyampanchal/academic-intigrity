import { readFileSync } from "node:fs";
import { expect, test } from "@playwright/test";
import { expectAccessible, expectNoSidewaysScroll, registerAndSignIn } from "./helpers";

const SHOTS = process.env.SHOTS;

const COPIED = "Waterlogged soils in the invented marsh of Lower Tarn hold carbon for centuries because decay is slow without oxygen";
const EDITED = "We counted seventeen imaginary herons along the southern dyke every morning before the tide returned";
const filler = (n: number) =>
  Array.from({ length: n }, (_, i) => `Sentence ${i} says something plain about topic${i}, method${i} and outcome${i}.`).join(" ");

// 𝑥 takes two JavaScript units but one character on the server, so it would shift every later highlight.
const TEXT = `Introduction

Let 𝑥 and 𝑦 be two of the 𝑛 quantities. ${filler(8)} ${COPIED} (Example et al., 2020). ${filler(4)}

Methods

${filler(6)} ${EDITED}. ${filler(3)}

References

1. Example T, Sample U. An invented study of the Lower Tarn marsh. 2020.`;

test("a similarity check, from start to verified report", async ({ page, browser }) => {
  test.setTimeout(120_000);
  await registerAndSignIn(page, "sim@example.org");
  await page.goto("/manuscripts/new");
  await page.getByRole("textbox", { name: "Title" }).fill("Marsh carbon");
  await page.getByText("Paste text").click();
  await page.getByLabel("Text", { exact: true }).fill(TEXT);
  await page.getByRole("button", { name: "Add manuscript" }).click();
  await page.getByRole("link", { name: "Similarity" }).click();
  await expect(page.getByText("The library holds 1 article from PubMed Central Open Access")).toBeVisible();
  await expectAccessible(page);
  await page.getByRole("button", { name: "Start similarity check" }).click();

  const percent = page.getByTestId("percent");
  await expect(percent).toBeVisible({ timeout: 30_000 });
  const first = await percent.innerText();
  const text = page.getByRole("region", { name: "Manuscript text" });
  await expect(text.locator("mark")).toHaveCount(2);
  await expect(text.locator("mark").first()).toHaveText(`${COPIED}1`);
  await expect(text.locator("mark").last()).toHaveText(`${EDITED}2`);
  await expect(page.getByText("Passage 1 of 2")).toBeVisible();
  await expect(page.getByText("Citation nearby", { exact: true })).toBeVisible();
  await expect(page.getByRole("region", { name: "Source passage" }).locator("mark")).toHaveText(COPIED);
  await page.getByRole("button", { name: "Passage 2, lightly edited" }).click();
  await expect(page.getByText("Passage 2 of 2")).toBeVisible();
  await expect(page.getByRole("region", { name: "Source passage" })).toContainText("northern dyke");
  await expectAccessible(page);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/similarity.png`, fullPage: true });

  // Leaving out cited text lowers the figure and removes the highlight.
  await page.getByLabel("Text with a citation nearby").check();
  await expect(text.locator("mark")).toHaveCount(1);
  await expect(percent).not.toHaveText(first);
  const second = await percent.innerText();
  expect(parseFloat(second)).toBeLessThan(parseFloat(first));
  await page.getByLabel("Count An invented study").uncheck();
  await expect(percent).toHaveText("0%");
  await expect(page.getByText("Every match is left out by your settings.")).toBeVisible();
  await page.getByLabel("Count An invented study").check();
  await expect(percent).toHaveText(second);

  await page.getByRole("button", { name: "Create PDF report" }).click();
  const dialog = page.getByRole("dialog");
  await expectAccessible(page);
  await dialog.getByRole("button", { name: "Create report" }).click();
  const code = await dialog.locator("strong").innerText();
  const downloading = page.waitForEvent("download");
  await dialog.getByRole("button", { name: "Download PDF" }).click();
  const file = readFileSync(await (await downloading).path());
  expect(file.subarray(0, 5).toString()).toBe("%PDF-");
  await page.keyboard.press("Escape");

  await page.getByRole("link", { name: "Reports" }).click();
  await expect(page.getByRole("cell", { name: second })).toBeVisible();
  await expectAccessible(page);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/reports.png` });

  // Anyone can verify it, without learning what it is about.
  const visitor = await (await browser.newContext()).newPage();
  await visitor.goto(`/verify/${code}`);
  await expect(visitor.getByText("A report with this code was issued here")).toBeVisible();
  await expect(visitor.getByText("Marsh carbon")).toHaveCount(0);
  const input = visitor.getByLabel("Report PDF");
  await input.setInputFiles({ name: "r.pdf", mimeType: "application/pdf", buffer: file });
  await expect(visitor.getByText("This file is exactly as issued")).toBeVisible();
  await input.setInputFiles({ name: "r.pdf", mimeType: "application/pdf", buffer: Buffer.concat([file, Buffer.from(" ")]) });
  await expect(visitor.getByText("This file is not the one issued")).toBeVisible();
  await expectAccessible(visitor);
  if (SHOTS) await visitor.screenshot({ path: `${SHOTS}/verify.png` });
  await visitor.goto("/verify/AAAA-BBBB-CCCC-DDDD");
  await expect(visitor.getByText("No current report has this code")).toBeVisible();

  // Phone width and dark mode.
  await page.goBack();
  await expect(percent).toBeVisible();
  await page.setViewportSize({ width: 360, height: 740 });
  await expectNoSidewaysScroll(page);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/similarity-phone.png`, fullPage: true });
  await page.setViewportSize({ width: 1280, height: 900 });
  await page.getByRole("button", { name: "Use dark mode" }).click();
  await expectAccessible(page);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/similarity-dark.png`, fullPage: true });
});

test("a short text gets no percentage", async ({ page }) => {
  await registerAndSignIn(page, "short@example.org");
  await page.goto("/manuscripts/new");
  await page.getByRole("textbox", { name: "Title" }).fill("Note");
  await page.getByText("Paste text").click();
  await page.getByLabel("Text", { exact: true }).fill(COPIED);
  await page.getByRole("button", { name: "Add manuscript" }).click();
  await page.getByRole("link", { name: "Similarity" }).click();
  await page.getByRole("button", { name: "Start similarity check" }).click();
  await expect(page.getByText("No percentage for this check")).toBeVisible({ timeout: 30_000 });
  await expect(page.getByText("too short for a meaningful percentage").first()).toBeVisible();
  await expect(page.getByTestId("percent")).toHaveCount(0);
  await expectAccessible(page);
});
