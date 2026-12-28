"""Measure the similarity engine on openly licensed PMC articles with planted overlaps.

    uv run python scripts/evaluate_similarity.py

Each manuscript is a real article. Passages from other articles in the corpus are inserted, either
unchanged or with a share of their words replaced, deleted or added. We know exactly where they are.

Detection:  share of planted passages found, i.e. at least half their unchanged words are covered.
Background: identical wording found outside the planted passages. It is genuine shared text, usually
            boilerplate, and is listed so that a person can judge it.
Edits are mechanical. They do not represent human paraphrasing, which this engine does not claim to find.
"""

import argparse
import json
import random
import sys
import time
from collections import defaultdict
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

from evaluate_extraction import cached, sample  # noqa: E402

from app.engines.similarity.engine import Source, compare  # noqa: E402
from app.engines.similarity.text import fingerprints, tokenize  # noqa: E402
from app.engines.structure import Block, assemble  # noqa: E402
from app.integrations import pmc  # noqa: E402

LENGTHS = (15, 40, 100)
EDITS = (0.0, 0.1, 0.2, 0.3)


def load(article_id: str) -> tuple[str, list[str]] | None:
    article = pmc.parse(cached(article_id, "xml"), json.loads(cached(article_id, "json")), article_id)
    return (article_id, article.passages) if article else None


def edit(words: list[str], rate: float, vocabulary: list[str], rng: random.Random) -> list[str]:
    out = []
    for word in words:
        if rng.random() >= rate:
            out.append(word)
        elif (action := rng.random()) < 0.6:
            out.append(rng.choice(vocabulary))
        elif action < 0.8:
            out += [word, rng.choice(vocabulary)]
    return out


def trial(job: tuple) -> dict:
    seed, host, corpus, prints = job
    rng = random.Random(seed)  # noqa: S311 - repeatable test data, not security
    host_id, paragraphs = host
    paragraphs = list(paragraphs)
    vocabulary = " ".join(paragraphs).split()
    planted = []
    donors = rng.sample([c for c in corpus if c[0] != host_id], len(LENGTHS) * len(EDITS))
    for (length, rate), (donor_id, donor) in zip([(n, e) for n in LENGTHS for e in EDITS], donors, strict=True):
        long_enough = [p.split() for p in donor if len(p.split()) >= length]
        if not long_enough:
            continue
        words = rng.choice(long_enough)
        at = rng.randrange(len(words) - length + 1)
        text = " ".join(edit(words[at : at + length], rate, vocabulary, rng))
        planted.append({"text": text, "length": length, "edits": rate, "source": donor_id})
        paragraphs.insert(rng.randrange(len(paragraphs) + 1), text)
    document = assemble([Block(p) for p in paragraphs], None, [])
    tokens = [t.norm for t in tokenize(document.text)]
    wanted = fingerprints(tokens)
    candidates = [c for c in corpus if c[0] != host_id and wanted & prints[c[0]]]
    started = time.perf_counter()
    result = compare(document, [Source(i, "\n\n".join(p)) for i, p in candidates])
    seconds = time.perf_counter() - started
    zones = []
    for p in planted:
        start = document.text.index(p["text"])
        p["start"], p["end"] = start, start + len(p.pop("text"))
        zones.append((p["start"], p["end"]))
    spans = defaultdict(list)
    inside = outside = 0
    extra = []
    for f in result.findings:
        spans[f.source_id].append((f.char_start, f.char_end))
        if any(f.char_start < b and f.char_end > a for a, b in zones):
            inside += f.match.words
        else:
            outside += f.match.words
            extra.append(
                {"words": f.match.words, "common": f.common, "text": document.text[f.char_start : f.char_end]}
            )
    for p in planted:
        hit = sum(max(0, min(b, p["end"]) - max(a, p["start"])) for a, b in spans[p["source"]])
        p["found"] = hit >= 0.5 * (p["end"] - p["start"])
    return {
        "planted": planted,
        "inside": inside,
        "outside": outside,
        "extra": extra,
        "words": len(tokens),
        "seconds": seconds,
        "candidates": len(candidates),
    }


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--corpus", type=int, default=200)
    parser.add_argument("--manuscripts", type=int, default=40)
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    corpus = [a for a in map(load, sample(args.corpus)) if a]
    prints = {
        i: set().union(*(fingerprints([t.norm for t in tokenize(p)]) for p in passages)) for i, passages in corpus
    }
    with ProcessPoolExecutor(4) as pool:
        trials = list(pool.map(trial, [(s, corpus[s], corpus, prints) for s in range(args.manuscripts)]))
    table: dict[str, list[bool]] = defaultdict(list)
    for t in trials:
        for p in t["planted"]:
            table[f"{p['length']} words, {p['edits']:.0%} edited"].append(p["found"])
    extra = sorted((e for t in trials for e in t["extra"]), key=lambda e: -e["words"])
    inside, outside = sum(t["inside"] for t in trials), sum(t["outside"] for t in trials)
    report = {
        "corpus": len(corpus),
        "manuscripts": len(trials),
        "detection": {k: f"{sum(v)}/{len(v)}" for k, v in table.items()},
        "reported_words_that_were_planted": round(inside / (inside + outside), 3),
        "background_matches_per_manuscript": round(len(extra) / len(trials), 1),
        "background_share_of_text": round(outside / sum(t["words"] for t in trials), 4),
        "seconds_max": round(max(t["seconds"] for t in trials), 2),
        "candidates_max": max(t["candidates"] for t in trials),
        "longest_background": extra[:12],
        "shortest_background": extra[-12:],
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    if args.json:
        args.json.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")


if __name__ == "__main__":
    main()
