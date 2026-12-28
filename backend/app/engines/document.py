"""What every engine reads: a manuscript's text plus where its parts begin and end."""

import json
from dataclasses import asdict, dataclass, field


@dataclass(frozen=True)
class Section:
    kind: str  # one of structure.KINDS, or "other"
    heading: str | None
    start: int
    end: int


@dataclass(frozen=True)
class ExtractedDocument:
    """All positions are character offsets into `text`."""

    text: str
    paragraphs: list[tuple[int, int]]
    sections: list[Section]
    page_starts: list[int]  # empty when the format has no fixed pages
    language: str | None
    word_count: int
    warnings: list[str] = field(default_factory=list)

    def to_json(self) -> bytes:
        return json.dumps(asdict(self), ensure_ascii=False).encode()

    @classmethod
    def from_json(cls, data: bytes) -> "ExtractedDocument":
        raw = json.loads(data)
        raw["paragraphs"] = [tuple(p) for p in raw["paragraphs"]]
        raw["sections"] = [Section(**s) for s in raw["sections"]]
        return cls(**raw)
