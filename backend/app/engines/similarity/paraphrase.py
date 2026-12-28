"""Finds passages that say the same thing as a source in other words.

A sentence model places sentences with similar meaning close together. Closeness alone is weak evidence:
routine statements ("p < 0.05 was considered significant") are close to hundreds of papers. So a sentence is
reported only if

- it is very close to a source and few papers resemble it (ALONE), or
- it and a neighbouring sentence are both close to neighbouring sentences of one source (TOGETHER).

These findings never count towards the similarity percentage.
"""

from collections import defaultdict
from collections.abc import Callable
from dataclasses import dataclass

from app.engines.document import ExtractedDocument
from app.engines.similarity import context
from app.engines.similarity.text import tokenize

NAME = "paraphrase"
VERSION = "1.0.0"  # change whenever a change here can alter a result
ALONE = 0.80
TOGETHER = 0.70
RARE_ALONE = 2  # at most this many sources may be as close as TOGETHER
RARE_TOGETHER = 3
REACH = 2  # how many sentences apart neighbours may be in the manuscript
SOURCE_REACH = 3  # and in the source
MIN_WORDS = 8
MAX_WORDS = 120  # longer "sentences" are tables or lists
NEIGHBOURS = 30  # source sentences to look up for each sentence; must exceed RARE_TOGETHER sources comfortably
# Declarations are formulaic everywhere, so closeness means nothing there.
SKIPPED_SECTIONS = {
    "references",
    "funding",
    "conflicts",
    "acknowledgements",
    "data_availability",
    "ethics",
}

Range = tuple[int, int]


@dataclass(frozen=True)
class Hit:
    source_id: str
    position: int  # sentence number in the source
    char_start: int
    char_end: int
    similarity: float


@dataclass(frozen=True)
class Paraphrase:
    source_id: str
    char_start: int
    char_end: int
    source_char_start: int
    source_char_end: int
    words: int
    similarity: float  # mean over its sentences
    quoted: bool
    cited: bool


def sentences(text: str) -> list[Range]:
    """The sentences worth comparing: long enough to carry a statement, short enough to be one."""
    return [(a, b) for a, b in context.sentences(text) if MIN_WORDS <= len(text[a:b].split()) <= MAX_WORDS]


def eligible(document: ExtractedDocument) -> list[Range]:
    skipped = [(s.start, s.end) for s in document.sections if s.kind in SKIPPED_SECTIONS]
    return [(a, b) for a, b in sentences(document.text) if not any(x <= a < y for x, y in skipped)]


def find(
    document: ExtractedDocument,
    nearest: Callable[[list[str]], list[list[Hit]]],
    already_found: list[Range],
) -> list[Paraphrase]:
    """`already_found` holds passages with identical wording. They count as neighbours but are not reported again."""
    ranges = eligible(document)
    hits = [_best_per_source(h) for h in nearest([document.text[a:b] for a, b in ranges])] if ranges else []
    close = [{s: h for s, h in per.items() if h.similarity >= TOGETHER} for per in hits]
    chosen: dict[str, dict[int, Hit]] = defaultdict(dict)
    for i, mine in enumerate(close):
        for source, hit in mine.items():
            if hit.similarity >= ALONE and len(mine) <= RARE_ALONE:
                chosen[source][i] = hit
            for j in range(i + 1, min(i + 1 + REACH, len(close))):
                other = close[j].get(source)
                if (
                    other
                    and 0 < abs(other.position - hit.position) <= SOURCE_REACH
                    and min(len(mine), len(close[j])) <= RARE_TOGETHER
                ):
                    chosen[source][i], chosen[source][j] = hit, other
    known = {i for i, r in enumerate(ranges) if _covered(r, already_found)}
    out = []
    for source, found in chosen.items():
        for group in _groups({i: h for i, h in found.items() if i not in known}):
            out.append(_finding(document, ranges, source, group))
    return sorted(out, key=lambda p: (p.char_start, -p.similarity))


def _best_per_source(hits: list[Hit]) -> dict[str, Hit]:
    best: dict[str, Hit] = {}
    for hit in hits:
        if hit.source_id not in best or hit.similarity > best[hit.source_id].similarity:
            best[hit.source_id] = hit
    return best


def _covered(sentence: Range, found: list[Range]) -> bool:
    a, b = sentence
    return sum(max(0, min(b, y) - max(a, x)) for x, y in found) >= (b - a) / 2


def _groups(found: dict[int, Hit]) -> list[list[tuple[int, Hit]]]:
    """Consecutive sentences close to the same part of a source are one passage."""
    groups: list[list[tuple[int, Hit]]] = []
    for i in sorted(found):
        if groups:
            last, hit = groups[-1][-1]
            if i - last <= 1 and abs(found[i].position - hit.position) <= SOURCE_REACH:
                groups[-1].append((i, found[i]))
                continue
        groups.append([(i, found[i])])
    return groups


def _finding(
    document: ExtractedDocument, ranges: list[Range], source: str, group: list[tuple[int, Hit]]
) -> Paraphrase:
    text = document.text
    start, end = ranges[group[0][0]][0], ranges[group[-1][0]][1]
    hits = [h for _, h in group]

    def touches(marks: list[Range]) -> bool:
        return any(a < end and b > start for a, b in marks)

    return Paraphrase(
        source_id=source,
        char_start=start,
        char_end=end,
        source_char_start=min(h.char_start for h in hits),
        source_char_end=max(h.char_end for h in hits),
        words=len(tokenize(text[start:end])),
        similarity=sum(h.similarity for h in hits) / len(hits),
        quoted=touches(context.quoted_ranges(text)),
        # One citation usually covers a whole restated passage, unlike copied wording.
        cited=touches(context.cited_sentences(text)),
    )
