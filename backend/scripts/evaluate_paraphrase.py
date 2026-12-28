"""Measure paraphrase detection on openly licensed PMC articles.

    uv run python scripts/evaluate_paraphrase.py [--parasci FOLDER]

Unrelated papers: every sentence of each paper is compared with all the other papers. Nothing was planted, so
whatever is reported is a false alarm or genuinely similar routine text. The thresholds were chosen on the first
120 papers of the sample; this uses the 80 after them.

Rewritten passages: datasets/paraphrase holds passages and rewrites of them, written by an AI model for this test.
Each is planted in an unrelated paper. A passage is found if a finding on it points at
the original passage. Pointing at another part of the right paper is counted separately.

ParaSCI (optional, not included here): sentence pairs collected automatically from papers. Some are not true
paraphrases, so perfect recall is neither possible nor desirable.
"""

import argparse
import json
import random
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "backend"))
sys.path.insert(0, str(ROOT / "backend" / "scripts"))

from evaluate_extraction import sample  # noqa: E402
from evaluate_similarity import load  # noqa: E402

from app.engines.similarity import embedding, engine, paraphrase  # noqa: E402
from app.engines.similarity.match import Manuscript  # noqa: E402
from app.engines.similarity.text import tokenize  # noqa: E402
from app.engines.structure import Block, assemble  # noqa: E402

MODEL = ROOT / "backend" / "var" / "models" / embedding.MODEL
TUNED_ON = 120


class Remember:
    """Each sentence is embedded once."""

    def __init__(self, embed: embedding.Embedder):
        self.embed, self.known = embed, {}

    def __call__(self, texts: list[str]) -> np.ndarray:
        if new := [t for t in dict.fromkeys(texts) if t not in self.known]:
            self.known.update(zip(new, self.embed(new), strict=True))
        return np.array([self.known[t] for t in texts])


class Library:
    def __init__(self, papers: list[tuple[str, list[str]]], embed: Remember):
        self.texts = {i: "\n\n".join(p) for i, p in papers}
        self.rows = [
            (i, n, a, b) for i, t in self.texts.items() for n, (a, b) in enumerate(paraphrase.sentences(t))
        ]
        self.owner = np.array([r[0] for r in self.rows])
        self.vectors = embed([self.texts[i][a:b] for i, _, a, b in self.rows])

    def nearest(self, vectors: np.ndarray, without: str) -> list[list[paraphrase.Hit]]:
        close = vectors @ self.vectors.T
        close[:, self.owner == without] = -1
        top = np.argpartition(-close, paraphrase.NEIGHBOURS, axis=1)[:, : paraphrase.NEIGHBOURS]
        return [[paraphrase.Hit(*self.rows[j], float(close[i, j])) for j in top[i]] for i in range(len(vectors))]


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--parasci", type=Path, help="A checkout of github.com/dqxiu/ParaSCI")
    parser.add_argument("--json", type=Path)
    args = parser.parse_args()
    embed = Remember(embedding.Embedder(MODEL))
    passages = json.loads((ROOT / "datasets/paraphrase/passages.json").read_text())
    ids = sample(TUNED_ON + 80)
    unseen = ids[TUNED_ON:]
    papers = [a for a in map(load, unseen + sorted({p["source"] for p in passages} - set(unseen))) if a]
    library = Library(papers, embed)

    def check(paper: str, blocks: list[str]) -> tuple[list[paraphrase.Paraphrase], str, int]:
        document = assemble([Block(b) for b in blocks], None, [])
        others = [engine.Source(i, t) for i, t in library.texts.items() if i != paper]
        exact = [(f.char_start, f.char_end) for f in engine.compare(document, others).findings]
        found = paraphrase.find(document, lambda t: library.nearest(embed(t), paper), exact)
        return found, document.text, len(paraphrase.eligible(document))

    flagged = total = 0
    counts, examples = [], []
    hosts = [p for p in papers if p[0] in unseen]
    for paper, blocks in hosts:
        found, text, sentences = check(paper, blocks)
        spans = {(p.char_start, p.char_end) for p in found}
        flagged += sum(any(a < y and b > x for x, y in spans) for a, b in paraphrase.sentences(text))
        total += sentences
        counts.append(len(spans))
        examples += [
            {
                "similarity": round(p.similarity, 2),
                "paper": text[p.char_start : p.char_end][:220],
                "source": library.texts[p.source_id][p.source_char_start : p.source_char_end][:220],
            }
            for p in found
        ]

    rng = random.Random(5)  # noqa: S311 - repeatable test data, not security
    outcomes = []
    for p in passages:
        paper, blocks = rng.choice([h for h in hosts if h[0] != p["source"]])
        at = rng.randrange(len(blocks) + 1)
        found, text, _ = check(paper, [*blocks[:at], p["paraphrase"], *blocks[at:]])
        a = text.index(p["paraphrase"])
        here = [f for f in found if f.char_start < a + len(p["paraphrase"]) and f.char_end > a]
        source = library.texts[p["source"]]
        start = source.index(p["original"][:60])
        end = start + len(p["original"])
        right_paper = [f for f in here if f.source_id == p["source"]]
        words = tokenize(p["paraphrase"]), tokenize(p["original"])
        outcomes.append(
            {
                "source": p["source"],
                "found": any(f.source_char_start < end and f.source_char_end > start for f in right_paper),
                "right_paper": bool(right_paper),
                "wrong_sources": len({f.source_id for f in here} - {p["source"]}),
                "found_by_exact_matching": bool(
                    Manuscript([t.norm for t in words[0]]).compare([t.norm for t in words[1]])
                ),
            }
        )
    counts.sort()
    report = {
        "model": embedding.MODEL,
        "engine_version": paraphrase.VERSION,
        "library_papers": len(papers),
        "library_sentences": len(library.rows),
        "unrelated_papers": {
            "papers": len(hosts),
            "sentences_flagged": f"{flagged}/{total}",
            "share_flagged": round(flagged / total, 4),
            "findings_median": counts[len(counts) // 2],
            "findings_90th_percentile": counts[int(len(counts) * 0.9)],
            "examples": random.Random(6).sample(examples, min(15, len(examples))),  # noqa: S311
        },
        "rewritten_passages": {
            "found": f"{sum(o['found'] for o in outcomes)}/{len(outcomes)}",
            "right_paper": f"{sum(o['right_paper'] for o in outcomes)}/{len(outcomes)}",
            "found_by_exact_matching": f"{sum(o['found_by_exact_matching'] for o in outcomes)}/{len(outcomes)}",
            "with_a_wrong_source_as_well": sum(o["wrong_sources"] > 0 for o in outcomes),
            "outcomes": outcomes,
        },
    }
    if args.parasci:
        report["parasci_single_sentences"] = parasci(args.parasci, embed)
    print(json.dumps(report, indent=1, ensure_ascii=False))
    if args.json:
        args.json.write_text(json.dumps(report, indent=1, ensure_ascii=False) + "\n")


def parasci(folder: Path, embed: Remember) -> dict:
    out = {}
    for part in ("ACL", "arXiv"):
        lines = [(folder / f"Data/ParaSCI-{part}/val/val.{x}").read_text().splitlines() for x in ("src", "tgt")]
        pairs = random.Random(7).sample(list(zip(*lines, strict=True)), 500)  # noqa: S311
        pairs = [
            (a, b)
            for a, b in pairs
            if not Manuscript([t.norm for t in tokenize(a)]).compare([t.norm for t in tokenize(b)])
        ]
        close = (embed([a for a, _ in pairs]) * embed([b for _, b in pairs])).sum(1)
        out[part] = {
            "pairs_exact_matching_misses": len(pairs),
            "close_enough_alone": round(float((close >= paraphrase.ALONE).mean()), 3),
            "close_enough_with_a_neighbour": round(float((close >= paraphrase.TOGETHER).mean()), 3),
        }
    return out


if __name__ == "__main__":
    main()
