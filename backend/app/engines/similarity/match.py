"""Finds text shared by a manuscript and one source.

1. Every identical run of SEED or more words is found.
2. Runs that follow each other closely in both texts are chained, which bridges small edits.
3. A chain is reported if enough of its words are identical.

Only identical words are counted. The words an author changed are never added to the total.
"""

from collections import defaultdict
from dataclasses import dataclass

SEED = 4  # shortest identical run worth chaining
MAX_GAP = 6  # words that may differ between two runs of one chain
MIN_WORDS = 8  # identical words needed to report a match
MIN_DENSITY = 0.6  # identical words / length of the longer side
MAX_REPEATS = 50  # a phrase occurring more often than this in the manuscript cannot start a run


@dataclass(frozen=True)
class Run:
    start: int  # word index in the manuscript
    source_start: int  # word index in the source
    length: int


@dataclass(frozen=True)
class Match:
    runs: tuple[Run, ...]

    @property
    def start(self) -> int:
        return self.runs[0].start

    @property
    def end(self) -> int:
        return self.runs[-1].start + self.runs[-1].length

    @property
    def source_start(self) -> int:
        return self.runs[0].source_start

    @property
    def source_end(self) -> int:
        return self.runs[-1].source_start + self.runs[-1].length

    @property
    def words(self) -> int:
        return sum(r.length for r in self.runs)

    @property
    def strength(self) -> float:
        """1.0 when the passages are word-for-word identical."""
        return self.words / max(self.end - self.start, self.source_end - self.source_start)


class Manuscript:
    """The manuscript's words, indexed once and compared with many sources."""

    def __init__(self, words: list[str]):
        self.words = words
        index: dict[tuple[str, ...], list[int]] = defaultdict(list)
        for i in range(len(words) - SEED + 1):
            index[tuple(words[i : i + SEED])].append(i)
        self.index = {gram: places for gram, places in index.items() if len(places) <= MAX_REPEATS}

    def compare(self, source: list[str]) -> list[Match]:
        return _without_overlaps(_chains(self._runs(source)))

    def _runs(self, source: list[str]) -> list[Run]:
        words, runs = self.words, []
        for j in range(len(source) - SEED + 1):
            for i in self.index.get(tuple(source[j : j + SEED]), ()):
                if i and j and words[i - 1] == source[j - 1]:
                    continue  # inside a run that was already found
                n = SEED
                while i + n < len(words) and j + n < len(source) and words[i + n] == source[j + n]:
                    n += 1
                runs.append(Run(i, j, n))
        return sorted(runs, key=lambda r: (r.start, r.source_start))


def _chains(runs: list[Run]) -> list[Match]:
    done: list[Match] = []
    open_chains: list[list[Run]] = []
    for run in runs:
        best, best_gap = None, None
        still_open = []
        for chain in open_chains:
            last = chain[-1]
            gap = run.start - (last.start + last.length)
            source_gap = run.source_start - (last.source_start + last.length)
            if gap > MAX_GAP:
                done += _reportable(chain)
                continue
            still_open.append(chain)
            if gap >= 0 and 0 <= source_gap <= MAX_GAP and (best_gap is None or gap + source_gap < best_gap):
                best, best_gap = chain, gap + source_gap
        open_chains = still_open
        if best is not None:
            best.append(run)
        else:
            open_chains.append([run])
    for chain in open_chains:
        done += _reportable(chain)
    return done


def _reportable(chain: list[Run]) -> list[Match]:
    match = Match(tuple(chain))
    if match.words >= MIN_WORDS and match.strength >= MIN_DENSITY:
        return [match]
    return [Match((run,)) for run in chain if run.length >= MIN_WORDS]


def _without_overlaps(matches: list[Match]) -> list[Match]:
    """If a passage matches several places in one source, keep the longest."""
    kept: list[Match] = []
    for match in sorted(matches, key=lambda m: (-m.words, m.start)):
        if all(match.end <= k.start or match.start >= k.end for k in kept):
            kept.append(match)
    return sorted(kept, key=lambda m: m.start)
