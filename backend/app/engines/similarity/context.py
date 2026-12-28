"""What surrounds a match: quotation marks, citations, and which part of the manuscript it is in."""

import re
from bisect import bisect_left, bisect_right

from app.engines.document import ExtractedDocument
from app.engines.similarity.text import Token

_QUOTES = re.compile(
    '\u201c[^\u201c\u201d\n]{10,1500}\u201d|"[^"\n]{10,1500}"|\u00ab[^\u00ab\u00bb\n]{10,1500}\u00bb'
    "|(?<!\\w)\u2018[^\u2018\n]{10,1500}?\u2019(?!\\w)"
)
_CITATION = re.compile(
    r"\[\d{1,3}(?:\s*[,;\u2013-]\s*\d{1,3})*\]"  # [3], [1, 4-6]
    r"|\([^()\n]{0,200}?\b(?:19|20)\d{2}[a-z]?\b[^()\n]{0,200}?\)"  # (Rao, 2019), Rao (2019)
)
_SENTENCE = re.compile(r"(?<=[.!?])[\"\u201d\u2019)\]]*\s+(?=[\"\u201c\u2018(\[]?[A-Z0-9])|\n+")
_ABBREVIATION = re.compile(r"(?:\b(?:et al|e\.g|i\.e|cf|vs|Fig|Figs|Eq|Ref|Refs|Dr|Prof|No|approx)|\b[A-Z])\.$")

Range = tuple[int, int]


def quoted_ranges(text: str) -> list[Range]:
    return [m.span() for m in _QUOTES.finditer(text)]


def sentences(text: str) -> list[Range]:
    out, start = [], 0
    for m in _SENTENCE.finditer(text):
        if "\n" not in m.group() and _ABBREVIATION.search(text[max(0, m.start() - 12) : m.start()]):
            continue
        if m.start() > start:
            out.append((start, m.start()))
        start = m.end()
    if start < len(text):
        out.append((start, len(text)))
    return out


def cited_sentences(text: str) -> list[Range]:
    return [(a, b) for a, b in sentences(text) if _CITATION.search(text, a, b)]


def word_range(tokens: list[Token], start: int, end: int) -> Range:
    """Convert character positions to word positions."""
    return (
        bisect_left(tokens, start, key=lambda t: t.start),
        bisect_right(tokens, end - 1, key=lambda t: t.start),
    )


def parts(document: ExtractedDocument, tokens: list[Token]) -> list[dict]:
    """The document's sections in words, with neighbours of the same kind merged. No headings: they are content."""
    out: list[dict] = []
    for section in document.sections:
        start, end = word_range(tokens, section.start, section.end)
        if start == end:
            continue
        if out and out[-1]["kind"] == section.kind:
            out[-1]["end"] = end
        else:
            out.append({"kind": section.kind, "start": start, "end": end})
    return out
