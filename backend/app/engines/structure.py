"""Turns extracted blocks into a document: joins lines, finds headings and sections."""

import re
import statistics
import unicodedata
from collections import Counter
from dataclasses import dataclass

from app.engines.document import ExtractedDocument, Section

WORD = re.compile(r"\w+")
INVISIBLE = re.compile("[\u200b-\u200f\u2060-\u2064\ufeff\u202a-\u202e]")
SPACES = re.compile(r"[ \t\u00a0\u2000-\u200a\u202f\u3000]+")
MAX_FRONT_MATTER = 800  # words
YEAR = re.compile(r"\b(?:19|20)\d{2}\b")
NUMBERING = re.compile(r"^(?:(?:\d{1,2}(?:\.\d{1,2})*|[IVX]{1,5}|[A-H])[.)]?\s+)")

KINDS: dict[str, str] = {
    "abstract": r"(?:structured )?abstract|summary",
    "keywords": r"key ?words",
    "introduction": r"introduction|background(?: and (?:aims?|objectives?))?",
    "literature": r"(?:literature|related) (?:review|works?)|theoretical (?:background|framework)",
    "methods": r"(?:(?:research|(?:materials?|patients?|subjects?) and) )?method(?:s|ology)?(?: and materials?)?"
    r"|study design|experimental(?: section| procedures?)?",
    "results": r"results?|findings|results? and discussions?",
    "discussion": r"(?:general )?discussions?|discussions? and conclusions?",
    "conclusion": r"conclusions?|concluding remarks",
    "limitations": r"limitations?(?: of the study)?|strengths and limitations",
    "references": r"references?(?: cited| list)?|bibliography|works cited|literature cited",
    "acknowledgements": r"acknowledge?ments?",
    "funding": r"funding(?: (?:statement|information|sources?))?|financial support",
    "ethics": r"ethic(?:s|al)(?: (?:statement|approval|considerations?|declarations?))*"
    r"|ethics approval and consent to participate|institutional review board statement",
    "conflicts": r"(?:declaration of )?(?:conflicts?|competing) (?:of )?interests?(?: statement)?|disclosures?",
    "data_availability": r"(?:data|code)(?: and (?:code|materials?))? availability(?: statement)?"
    r"|availability of data(?: and materials?)?",
    "appendix": r"appendi(?:x|ces)(?: [A-Z0-9]+)?|supplementary (?:materials?|information|data)",
}
_KINDS = [(kind, re.compile(rf"(?:{pattern})[.:]?", re.IGNORECASE)) for kind, pattern in KINDS.items()]


@dataclass
class Block:
    text: str
    page: int | None = None
    heading: bool = False  # the format itself says so


def section_kind(line: str) -> str | None:
    line = NUMBERING.sub("", line.strip())
    if len(line) > 80:
        return None
    return next((kind for kind, pattern in _KINDS if pattern.fullmatch(line)), None)


def clean(text: str) -> str:
    """NFC, no invisible characters (also used to hide copying), single spaces."""
    text = INVISIBLE.sub("", unicodedata.normalize("NFC", text)).replace("\u00ad", "")
    return SPACES.sub(" ", text).strip()


def paragraphs_from_lines(pages: list[list[str]]) -> list[Block]:
    """Rebuild paragraphs from the visual lines of a paginated document."""
    pages = _without_running_heads(pages)
    lengths = [len(line) for page in pages for line in page if len(line) > 20]
    typical = statistics.median(lengths) if lengths else 0
    blocks: list[Block] = []
    current: list[str] = []
    page_of_current = 0

    def flush() -> None:
        if current:
            blocks.append(Block(_join(current), page_of_current))
            current.clear()

    for number, page in enumerate(pages):
        for raw in page:
            line = clean(raw)
            if not line:
                flush()
                continue
            if section_kind(line) and line[0] not in "([" and not line[0].islower():
                flush()
                blocks.append(Block(line, number, heading=True))
                continue
            if not current:
                page_of_current = number
            current.append(line)
            if len(line) < typical * 0.75 and re.search(r"[.!?:][\"”’)\]\d,–-]*$", line):
                flush()
    flush()
    return blocks


def _join(lines: list[str]) -> str:
    out = lines[0]
    for line in lines[1:]:
        # pdfium marks a hyphen it recognises as a line-break hyphen with U+FFFE or U+0002.
        if out[-1] in "\ufffe\x02":
            out = out[:-1] + line
        elif out.endswith("-") and len(out) > 1 and out[-2].islower() and line[0].islower():
            out = out[:-1] + line
        else:
            out = f"{out} {line}"
    return out


def _without_running_heads(pages: list[list[str]]) -> list[list[str]]:
    """Drop page headers, footers and page numbers: lines at a page's edge that keep recurring."""
    if len(pages) < 3:
        return pages

    def key(line: str) -> str:
        return re.sub(r"\d+", "#", clean(line))

    def edges(page: list[str]) -> set[int]:
        filled = [i for i, line in enumerate(page) if line.strip()]
        return {*filled[:3], *filled[-3:]}

    seen = Counter(k for page in pages for k in {key(page[i]) for i in edges(page)})
    limit = max(3, len(pages) * 0.4)
    return [
        [line for i, line in enumerate(page) if not (i in edge and seen[key(line)] >= limit)]
        for page in pages
        for edge in [edges(page)]
    ]


def assemble(blocks: list[Block], page_count: int | None, warnings: list[str]) -> ExtractedDocument:
    parts: list[str] = []
    paragraphs: list[tuple[int, int]] = []
    heads: list[tuple[int, str, str]] = []
    page_starts: list[int] = []
    position = 0
    for block in blocks:
        text = "".join(c for c in clean(block.text) if c == "\n" or unicodedata.category(c) not in ("Cc", "Cn"))
        if not text:
            continue
        if block.page is not None:
            while len(page_starts) <= block.page:
                page_starts.append(position)
        kind = section_kind(text)
        if kind or block.heading:
            heads.append((position, kind or "other", text))
        parts.append(text)
        paragraphs.append((position, position + len(text)))
        position += len(text) + 2
    text = "\n\n".join(parts)
    if page_count and page_starts:
        page_starts += [len(text)] * (page_count - len(page_starts))
    return ExtractedDocument(
        text=text,
        paragraphs=paragraphs,
        sections=_sections(_with_unheaded_references(heads, text), text),
        page_starts=page_starts,
        language=detect_language(text),
        word_count=sum(1 for _ in WORD.finditer(text)),
        warnings=warnings,
    )


def _with_unheaded_references(heads: list[tuple[int, str, str]], text: str) -> list[tuple[int, str, str]]:
    """Some journals print a numbered list with no heading. Recognise [1] [2] [3]... with years in between."""
    if any(kind == "references" for _, kind, _ in heads):
        return heads
    marks = [(int(m.group(1)), m.start()) for m in re.finditer(r"\[(\d{1,3})\]", text)]
    best: tuple[int, int] | None = None
    for i, (number, start) in enumerate(marks):
        if number != 1:
            continue
        length, last = 1, start
        for n, position in marks[i + 1 :]:
            entry = text[last:position]
            if n != length + 1 or not 25 < position - last < 1500 or not YEAR.search(entry):
                break
            length, last = n, position
        if length >= 8 and (best is None or length > best[0]):
            best = (length, start)
    return sorted([*heads, (best[1], "references", "")]) if best else heads


def _sections(heads: list[tuple[int, str, str]], text: str) -> list[Section]:
    """A subheading we do not recognise belongs to the recognised section above it."""
    end = len(text)
    first = heads[0][0] if heads else end
    # A long stretch before the first known heading is a paper with unusual headings, not a title page.
    opening = "front_matter" if len(WORD.findall(text, 0, first)) <= MAX_FRONT_MATTER else "other"
    out = [Section(opening, None, 0, first)] if first else []
    current = "other"
    for i, (start, kind, heading) in enumerate(heads):
        current = kind if kind != "other" else current
        out.append(Section(current, heading or None, start, heads[i + 1][0] if i + 1 < len(heads) else end))
    return out


def detect_language(text: str) -> str | None:
    """ISO 639-1 code, or None when there is too little text or no clear answer."""
    from langdetect import DetectorFactory, detect_langs
    from langdetect.lang_detect_exception import LangDetectException

    DetectorFactory.seed = 0
    if len(text) < 200:
        return None
    middle = len(text) // 2
    try:
        best = detect_langs(text[max(0, middle - 5000) : middle + 5000])[0]
    except LangDetectException:
        return None
    return best.lang if best.prob > 0.9 else None
