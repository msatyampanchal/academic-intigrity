"""Measure text recognition on scanned pages.

    uv run python scripts/evaluate_ocr.py [--articles 8] [--pages 4]

Simulated scans: pages of openly licensed PMC articles are turned into pictures, spoiled, and read back. The PDF's
own text for the same pages is the truth. Recall and precision count 5-word sequences, order ignored.
"Still matched" is the share of words the similarity engine finds when the scan is compared with its own original,
as if the whole text had been copied. Without scanning it is 100%.

  clean: 300 dpi, straight      office: 200 dpi, tilted 0.7 degrees, slightly blurred, light noise, JPEG
  poor:  120 dpi, tilted 1.5 degrees, more blur and noise, strong JPEG compression

Real scans: medical journals printed in the 1860s, public domain (CC0), scanned for PubMed Central. No correct
text exists, so only the share of pages read and Tesseract's own confidence are given.
"""

import argparse
import io
import json
import statistics
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

from evaluate_extraction import cached, grams, sample  # noqa: E402

from app.engines.extraction import ExtractionFailed, extract, ocr  # noqa: E402
from app.engines.similarity import engine  # noqa: E402
from app.engines.similarity.text import tokenize  # noqa: E402

QUALITIES = {  # dpi, tilt, blur, noise, JPEG quality
    "clean": (300, 0, 0, 0, 95),
    "office": (200, 0.7, 0.6, 8, 75),
    "poor": (120, 1.5, 0.8, 18, 40),
}


def spoil(page: pdfium.PdfPage, quality: str, rng: np.random.Generator) -> Image.Image:
    dpi, tilt, blur, noise, _ = QUALITIES[quality]
    image = page.render(scale=dpi / 72, grayscale=True).to_pil().convert("L")
    image = image.rotate(tilt, Image.Resampling.BICUBIC, fillcolor=255).filter(ImageFilter.GaussianBlur(blur))
    pixels = np.asarray(image, np.float32) * 0.88 + 15 + rng.normal(0, noise, image.size[::-1])
    return Image.fromarray(np.clip(pixels, 0, 255).astype(np.uint8))


def scan(data: bytes, pages: int, quality: str) -> tuple[bytes, bytes]:
    """The first pages as pictures only, and the same pages with their text."""
    doc = pdfium.PdfDocument(data)
    keep = list(range(min(pages, len(doc))))
    rng = np.random.default_rng(1)
    images = [spoil(doc[i], quality, rng) for i in keep]
    dpi, *_, jpeg = QUALITIES[quality]
    pictures, original = io.BytesIO(), io.BytesIO()
    images[0].save(pictures, "PDF", save_all=True, append_images=images[1:], resolution=dpi, quality=jpeg)
    part = pdfium.PdfDocument.new()
    part.import_pages(doc, keep)
    part.save(original)
    return pictures.getvalue(), original.getvalue()


def measure(job: tuple[str, str, int]) -> dict:
    article, quality, pages = job
    pictures, original = scan(cached(article, "pdf"), pages, quality)
    text = extract(original, "pdf").text
    truth = Counter(grams([t.norm for t in tokenize(text)]))
    try:
        document = extract(pictures, "pdf")
    except ExtractionFailed as exc:
        return {"id": article, "quality": quality, "failed": exc.code}
    got = Counter(grams([t.norm for t in tokenize(document.text)]))
    findings = engine.compare(document, [engine.Source("original", text)]).findings
    matched = {i for f in findings for r in f.match.runs for i in range(r.start, r.start + r.length)}
    same = (truth & got).total()
    return {
        "id": article,
        "quality": quality,
        "recall": round(same / truth.total(), 3),
        "precision": round(same / max(1, got.total()), 3),
        "still_matched": round(len(matched) / max(1, len(tokenize(document.text))), 3),
        "warnings": document.warnings,
    }


def historical(count: int, pages: int) -> list[dict]:
    from app.integrations import pmc

    rows = []
    for article in pmc.list_ids("PMC1000", 60):
        meta = json.loads(cached(article, "json"))
        if not (meta["is_historical_ocr"] and meta["license_code"] == "CC0" and meta.get("pdf_url")):
            continue
        doc = pdfium.PdfDocument(cached(article, "pdf"))
        keep = list(range(min(pages, len(doc))))
        found = ocr.read(doc, keep)
        rows.append(
            {
                "id": article,
                "citation": meta.get("citation"),
                "pages": len(keep),
                "read": sum(p.readable for p in found.values()),
                "confidence": [round(p.confidence) for p in found.values()],
            }
        )
        if len(rows) == count:
            break
    return rows


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--articles", type=int, default=8)
    parser.add_argument("--pages", type=int, default=4)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    jobs = [(a, q, args.pages) for a in sample(args.articles) for q in QUALITIES]
    with ThreadPoolExecutor(1) as pool:  # each document already uses four processors
        rows = list(pool.map(measure, jobs))
    old = historical(6, args.pages)
    summary = {}
    for quality in QUALITIES:
        mine = [r for r in rows if r["quality"] == quality]
        good = [r for r in mine if "failed" not in r]
        summary[quality] = {
            "documents": len(mine),
            "refused": len(mine) - len(good),
            "recall_median": statistics.median(r["recall"] for r in good) if good else None,
            "recall_lowest": min((r["recall"] for r in good), default=None),
            "still_matched_median": statistics.median(r["still_matched"] for r in good) if good else None,
            "still_matched_lowest": min((r["still_matched"] for r in good), default=None),
            "marked_as_poor": sum("poor_scan" in r["warnings"] for r in good),
            "precision_median": statistics.median(r["precision"] for r in good) if good else None,
        }
    report = {"pages_each": args.pages, "simulated": summary, "documents": rows, "scans_from_the_1860s": old}
    print(json.dumps(report, indent=1))
    if args.json:
        args.json.write_text(json.dumps(report, indent=1) + "\n")


if __name__ == "__main__":
    main()
