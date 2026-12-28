"""The similarity percentage.

    words covered by at least one included match / words in scope

Coverage is a union: a word found in five sources counts once. Leaving out the reference list or
the front matter removes it from both sides of the division. Leaving out quoted, cited or short
matches removes only the matches.
"""

from dataclasses import dataclass

Range = tuple[int, int]


@dataclass(frozen=True)
class Exclusions:
    references: bool = False
    front_matter: bool = False
    quoted: bool = False
    cited: bool = False
    common: bool = False
    min_words: int = 0
    sources: frozenset[str] = frozenset()


@dataclass(frozen=True)
class Scorable:
    """The part of a match that scoring needs."""

    source: str
    runs: tuple[Range, ...]  # identical words, as word positions in the manuscript
    words: int
    quoted: bool
    cited: bool
    common: bool

    def included(self, ex: Exclusions) -> bool:
        return not (
            (ex.quoted and self.quoted)
            or (ex.cited and self.cited)
            or (ex.common and self.common)
            or self.words < ex.min_words
            or self.source in ex.sources
        )


def merge(ranges: list[Range]) -> list[Range]:
    out: list[Range] = []
    for start, end in sorted(ranges):
        if out and start <= out[-1][1]:
            out[-1] = (out[-1][0], max(out[-1][1], end))
        else:
            out.append((start, end))
    return out


def subtract(ranges: list[Range], holes: list[Range]) -> list[Range]:
    out = []
    for start, end in ranges:
        for a, b in holes:
            if b <= start or a >= end:
                continue
            if a > start:
                out.append((start, a))
            start = b
        if start < end:
            out.append((start, end))
    return out


def size(ranges: list[Range]) -> int:
    return sum(b - a for a, b in ranges)


def out_of_scope(parts: list[dict], ex: Exclusions) -> list[Range]:
    kinds = {k for k, on in (("references", ex.references), ("front_matter", ex.front_matter)) if on}
    return merge([(p["start"], p["end"]) for p in parts if p["kind"] in kinds])


def covered(matches: list[Scorable], parts: list[dict], ex: Exclusions) -> list[Range]:
    runs = merge([r for m in matches if m.included(ex) for r in m.runs])
    return subtract(runs, out_of_scope(parts, ex))


def words_in_scope(total: int, parts: list[dict], ex: Exclusions) -> int:
    return total - size(out_of_scope(parts, ex))
