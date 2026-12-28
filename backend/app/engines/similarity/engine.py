"""Compares one extracted manuscript with candidate sources."""

from collections import defaultdict
from collections.abc import Callable, Iterable
from dataclasses import dataclass, replace

from app.engines.document import ExtractedDocument
from app.engines.similarity import context, match
from app.engines.similarity.text import Token, tokenize

NAME = "overlap"
VERSION = "1.0.0"  # change whenever a change here can alter a result
MIN_DOCUMENT_WORDS = 100
COMMON_SOURCES = 5  # a short match found in this many sources is treated as a common phrase
COMMON_MAX_WORDS = 15


Mark = tuple[bool, bool, str]  # quoted, cited, section


class Cancelled(Exception):
    pass


@dataclass(frozen=True)
class Source:
    id: str
    text: str


@dataclass(frozen=True)
class Finding:
    source_id: str
    match: match.Match
    char_start: int
    char_end: int
    source_char_start: int
    source_char_end: int
    quoted: bool
    cited: bool
    common: bool


@dataclass(frozen=True)
class Result:
    findings: list[Finding]
    word_count: int
    parts: list[dict]
    sources_compared: int


def compare(
    document: ExtractedDocument, sources: Iterable[Source], cancelled: Callable[[], bool] = lambda: False
) -> Result:
    tokens = tokenize(document.text)
    manuscript = match.Manuscript([t.norm for t in tokens])
    parts = context.parts(document, tokens)
    marks = _context_of_words(document.text, tokens, parts)
    findings: list[Finding] = []
    compared = 0
    for source in sources:
        if cancelled():
            raise Cancelled
        compared += 1
        source_tokens = tokenize(source.text)
        for whole in manuscript.compare([t.norm for t in source_tokens]):
            for m, (quoted, cited, _) in split_by_context(whole, marks):
                start, end = _chars(tokens, m.start, m.end)
                source_start, source_end = _chars(source_tokens, m.source_start, m.source_end)
                findings.append(
                    Finding(source.id, m, start, end, source_start, source_end, quoted, cited, common=False)
                )
    return Result(_mark_common(findings), len(tokens), parts, compared)


def _context_of_words(text: str, tokens: list[Token], parts: list[dict]) -> list[Mark]:
    quoted, cited = bytearray(len(tokens)), bytearray(len(tokens))
    for flags, ranges in ((quoted, context.quoted_ranges(text)), (cited, context.cited_sentences(text))):
        for a, b in ranges:
            for i in range(*context.word_range(tokens, a, b)):
                flags[i] = 1
    kinds = [p["kind"] for p in parts for _ in range(p["start"], p["end"])]
    return [(bool(q), bool(c), kind) for q, c, kind in zip(quoted, cited, kinds, strict=True)]


def split_by_context(whole: match.Match, marks: list[Mark]) -> list[tuple[match.Match, Mark]]:
    """Divide a match where quoted or cited text ends, or a new section begins.

    Without this, one citation inside a long copied passage would mark all of it as cited, and
    leaving out cited matches would hide the rest. A piece too short to report joins its larger neighbour.
    """
    pieces: list[tuple[Mark, list[tuple[int, int]]]] = []
    for run in whole.runs:
        for k in range(run.length):
            mark = marks[run.start + k]
            if not pieces or pieces[-1][0] != mark:
                pieces.append((mark, []))
            pieces[-1][1].append((run.start + k, run.source_start + k))
    while len(pieces) > 1 and len(min(pieces, key=lambda p: len(p[1]))[1]) < match.MIN_WORDS:
        i = min(range(len(pieces)), key=lambda n: len(pieces[n][1]))
        near = [n for n in (i - 1, i + 1) if 0 <= n < len(pieces)]
        j = max(near, key=lambda n: len(pieces[n][1]))
        first, second = min(i, j), max(i, j)
        pieces[first : second + 1] = [(pieces[j][0], pieces[first][1] + pieces[second][1])]
    return [(match.Match(_runs(words)), mark) for mark, words in pieces]


def _runs(pairs: list[tuple[int, int]]) -> tuple[match.Run, ...]:
    runs: list[list[int]] = []
    for i, j in pairs:
        if runs and (i, j) == (runs[-1][0] + runs[-1][2], runs[-1][1] + runs[-1][2]):
            runs[-1][2] += 1
        else:
            runs.append([i, j, 1])
    return tuple(match.Run(*r) for r in runs)


def _chars(tokens: list[Token], start: int, end: int) -> tuple[int, int]:
    return tokens[start].start, tokens[end - 1].end


def _mark_common(findings: list[Finding]) -> list[Finding]:
    """A short phrase that several sources share is standard wording, not evidence of one source."""
    sources_at: dict[int, set[str]] = defaultdict(set)
    for f in findings:
        for word in range(f.match.start, f.match.end):
            sources_at[word].add(f.source_id)
    return [
        replace(f, common=True)
        if f.match.words <= COMMON_MAX_WORDS
        and all(len(sources_at[w]) >= COMMON_SOURCES for w in range(f.match.start, f.match.end))
        else f
        for f in findings
    ]
