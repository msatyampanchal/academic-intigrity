"""Measure PDF extraction against the publisher's own XML for openly licensed PMC articles.

    uv run python scripts/evaluate_extraction.py --articles 60

Recall:  share of the XML body's 5-word sequences found in the extracted text.
Order:   share of consecutive XML sequences that also appear in the same order.
Downloads are cached in datasets/cache, which is not in git.
"""

import argparse
import json
import re
import statistics
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))

from app.engines.extraction import ExtractionFailed, extract  # noqa: E402
from app.engines.similarity.text import tokenize  # noqa: E402
from app.integrations import pmc  # noqa: E402

CACHE = ROOT / "datasets" / "cache" / "pmc"
STARTS = ("PMC10100", "PMC11200", "PMC12000", "PMC6500", "PMC7800", "PMC8900", "PMC9500")


def cached(article_id: str, ext: str) -> bytes:
    path = CACHE / f"{article_id}.{ext}"
    if not path.exists():
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(pmc.fetch(f"{article_id}/{article_id}.{ext}"))
    return path.read_bytes()


def usable(article_id: str, need_pdf: bool = True) -> bool:
    meta = json.loads(cached(article_id, "json"))
    return meta["license_code"] in pmc.ALLOWED_LICENCES and (bool(meta.get("pdf_url")) or not need_pdf)


def sample(count: int, need_pdf: bool = True) -> list[str]:
    """The same articles every time: evenly spread over seven points in the archive."""
    each = count // len(STARTS) + 1
    chosen: list[list[str]] = []
    with ThreadPoolExecutor(16) as pool:
        for start in STARTS:
            ids = pmc.list_ids(start, each * 3)
            keep = pool.map(lambda i: usable(i, need_pdf), ids)
            chosen.append([i for i, ok in zip(ids, keep, strict=True) if ok][:each])
    return [i for group in zip(*chosen, strict=False) for i in group][:count]


def grams(words: list[str], n: int = 5) -> list[tuple[str, ...]]:
    return [tuple(words[i : i + n]) for i in range(len(words) - n + 1)]


def measure(article_id: str) -> dict | None:
    article = pmc.parse(cached(article_id, "xml"), json.loads(cached(article_id, "json")), article_id)
    if article is None:
        return None
    try:
        document = extract(cached(article_id, "pdf"), "pdf")
    except ExtractionFailed as exc:
        return {"id": article_id, "failed": exc.code}
    # Citation markers are typeset differently in XML and PDF, so digits are left out of the comparison.
    words = [[t.norm for t in tokenize(p) if not re.search(r"\d", t.norm)] for p in article.passages]
    got = [t.norm for t in tokenize(document.text) if not re.search(r"\d", t.norm)]
    where: dict[tuple[str, ...], list[int]] = {}
    for i, g in enumerate(grams(got)):
        where.setdefault(g, []).append(i)
    expected = [g for p in words for g in grams(p)]
    hits = [where.get(g) for g in expected]
    pairs = [(a, b) for a, b in zip(hits, hits[1:], strict=False) if a and b]
    kinds = {s.kind for s in document.sections}
    return {
        "id": article_id,
        "words": document.word_count,
        "recall": sum(h is not None for h in hits) / max(1, len(hits)),
        "order": sum(any(j > i and j - i < 60 for i in a for j in b) for a, b in pairs) / max(1, len(pairs)),
        "references": "references" in kinds,
        "language": document.language,
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--articles", type=int, default=60)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    with ThreadPoolExecutor(4) as pool:
        rows = [r for r in pool.map(measure, sample(args.articles)) if r]
    good = [r for r in rows if "failed" not in r]
    summary = {
        "articles": len(rows),
        "failed": [r for r in rows if "failed" in r],
        "recall_median": round(statistics.median(r["recall"] for r in good), 3),
        "recall_10th_percentile": round(statistics.quantiles([r["recall"] for r in good], n=10)[0], 3),
        "order_median": round(statistics.median(r["order"] for r in good), 3),
        "references_found": sum(r["references"] for r in good),
        "lowest": sorted(good, key=lambda r: r["recall"])[:5],
    }
    print(json.dumps(summary, indent=2))
    if args.json:
        args.json.write_text(json.dumps({"summary": summary, "articles": rows}, indent=1) + "\n")


if __name__ == "__main__":
    main()
