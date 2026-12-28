"""Words with positions, and the fingerprints used to find candidate sources."""

import hashlib
import re
import unicodedata
from dataclasses import dataclass

GRAM = 5  # words per fingerprint
WINDOW = 4  # any shared run of GRAM + WINDOW - 1 = 8 words is guaranteed to share a fingerprint
GUARANTEED = GRAM + WINDOW - 1

_WORD = re.compile(r"\w+")


@dataclass(frozen=True, slots=True)
class Token:
    norm: str
    start: int
    end: int


def tokenize(text: str) -> list[Token]:
    return [
        Token(unicodedata.normalize("NFKC", m.group()).casefold(), m.start(), m.end())
        for m in _WORD.finditer(text)
    ]


def _hash(words: list[str]) -> int:
    digest = hashlib.blake2b(" ".join(words).encode(), digest_size=8).digest()
    return int.from_bytes(digest, "big", signed=True)  # fits a PostgreSQL bigint


def fingerprints(words: list[str]) -> set[int]:
    """Winnowing (Schleimer, Wilkerson and Aiken, 2003): the smallest hash of every window."""
    hashes = [_hash(words[i : i + GRAM]) for i in range(len(words) - GRAM + 1)]
    if len(hashes) <= WINDOW:
        return {min(hashes)} if hashes else set()
    return {min(hashes[i : i + WINDOW]) for i in range(len(hashes) - WINDOW + 1)}
