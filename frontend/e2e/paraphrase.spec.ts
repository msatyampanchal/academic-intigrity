import { expect, test } from "@playwright/test";
import { expectAccessible, registerAndSignIn } from "./helpers";

const SHOTS = process.env.SHOTS;

const REWORDED =
  "Because decomposition proceeds slowly where oxygen is absent, the wet ground of the Lower Tarn marsh can store carbon for hundreds of years, but draining it undoes this in a handful of years. Each morning, before the reeds were flooded again, we recorded 17 imaginary herons on the dyke to the north.";
const filler = Array.from({ length: 15 }, (_, i) => `Clause ${i} lists entry${i} beside label${i} and code${i} in ledger${i}.`).join(" ");

test("a reworded passage is shown beside its source and leaves the percentage alone", async ({ page }) => {
  await registerAndSignIn(page, "reword@example.org");
  await page.goto("/manuscripts/new");
  await page.getByRole("textbox", { name: "Title" }).fill("Reworded marsh");
  await page.getByText("Paste text").click();
  await page.getByLabel("Text", { exact: true }).fill(`Introduction\n\n${filler}\n\n${REWORDED}`);
  await page.getByRole("button", { name: "Add manuscript" }).click();
  await page.getByRole("link", { name: "Similarity" }).click();
  await page.getByRole("button", { name: "Start similarity check" }).click();

  await expect(page.getByTestId("percent")).toHaveText("0%", { timeout: 45_000 });
  await expect(page.getByText("1 more passage may restate a source")).toBeVisible();
  const marks = page.getByRole("region", { name: "Manuscript text" }).locator("mark");
  await expect(marks).toHaveCount(1);
  await expect(marks).toHaveText(`${REWORDED}1`);
  await expect(page.getByText("A language model judged these close in meaning")).toBeVisible();
  await expect(page.getByRole("region", { name: "Source passage" })).toContainText("northern dyke");
  await expectAccessible(page);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/paraphrase.png`, fullPage: true });

  await page.getByLabel("Show possible paraphrases (1)").uncheck();
  await expect(marks).toHaveCount(0);
  await expect(page.getByText("No shared passages")).toBeVisible();
});
