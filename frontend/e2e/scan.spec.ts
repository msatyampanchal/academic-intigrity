import { expect, test } from "@playwright/test";
import { expectAccessible, registerAndSignIn } from "./helpers";

const SHOTS = process.env.SHOTS;

/** A PDF whose only content is one JPEG that fills the page, as a scanner makes it. */
function scannedPdf(jpeg: Buffer, width: number, height: number): Buffer {
  const parts: Buffer[] = [Buffer.from("%PDF-1.4\n")];
  const offsets: number[] = [];
  const add = (body: string, stream?: Buffer) => {
    offsets.push(parts.reduce((n, p) => n + p.length, 0));
    parts.push(Buffer.from(`${offsets.length} 0 obj\n${body}\n`));
    if (stream) parts.push(Buffer.from("stream\n"), stream, Buffer.from("\nendstream\n"));
    parts.push(Buffer.from("endobj\n"));
  };
  const draw = Buffer.from("595 0 0 842 0 0 cm /I Do");
  add("<< /Type /Catalog /Pages 2 0 R >>");
  add("<< /Type /Pages /Kids [3 0 R] /Count 1 >>");
  add("<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /XObject << /I 5 0 R >> >> >>");
  add(`<< /Length ${draw.length} >>`, draw);
  add(
    `<< /Type /XObject /Subtype /Image /Width ${width} /Height ${height} /ColorSpace /DeviceRGB /BitsPerComponent 8 /Filter /DCTDecode /Length ${jpeg.length} >>`,
    jpeg,
  );
  const start = parts.reduce((n, p) => n + p.length, 0);
  const table = offsets.map((o) => `${String(o).padStart(10, "0")} 00000 n \n`).join("");
  parts.push(Buffer.from(`xref\n0 6\n0000000000 65535 f \n${table}trailer << /Size 6 /Root 1 0 R >>\nstartxref\n${start}\n%%EOF`));
  return Buffer.concat(parts);
}

test("a scanned page is read, compared and labelled", async ({ page, browser }) => {
  const paper = await browser.newPage({ viewport: { width: 1190, height: 1684 } });
  const filler = Array.from({ length: 12 }, () => "Our visitors walked slowly beside the quiet water and wrote short notes about what they saw.").join(" ");
  await paper.setContent(
    `<body style="margin:120px;font:26px/1.6 serif"><h2>Introduction</h2><p>${filler}</p><p>Waterlogged soils in the invented marsh of
    Lower Tarn hold carbon for centuries because decay is slow without oxygen, and drainage of the marsh reverses this balance within
    only a few years.</p></body>`,
  );
  const jpeg = await paper.screenshot({ type: "jpeg", quality: 90 });
  await paper.close();

  await registerAndSignIn(page, "scan@example.org");
  await page.goto("/manuscripts/new");
  await page.getByRole("textbox", { name: "Title" }).fill("Scanned marsh");
  await page.locator('input[type="file"]').setInputFiles({ name: "scan.pdf", mimeType: "application/pdf", buffer: scannedPdf(jpeg, 1190, 1684) });
  await page.getByRole("button", { name: "Add manuscript" }).click();
  await page.getByRole("link", { name: "Similarity" }).click();
  await page.getByRole("button", { name: "Start similarity check" }).click();

  await expect(page.getByText("Read from a scan")).toBeVisible({ timeout: 45_000 });
  await expect(page.getByTestId("percent")).not.toHaveText("0%");
  await expect(page.getByRole("region", { name: "Source passage" })).toContainText("Waterlogged soils");
  await expectAccessible(page);
  if (SHOTS) await page.screenshot({ path: `${SHOTS}/scan.png`, fullPage: true });
});
