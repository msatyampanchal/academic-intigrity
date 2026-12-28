"""The similarity report as a PDF. Pure rendering: every figure comes from the caller."""

import io
from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime
from html import escape
from pathlib import Path

from reportlab.lib import colors
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import CondPageBreak, KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from app.schemas.analysis import ExclusionsIn, MatchOut, ParaphraseOut, SimilarityOut

NAVY, SLATE, LINE, WASH = (colors.HexColor(c) for c in ("#102A43", "#475569", "#CBD5E1", "#F1F5F9"))
MAX_MATCHES = 200
MAX_PASSAGE = 1200
SECTION_NAMES = {
    "front_matter": "Title and front matter",
    "data_availability": "Data availability",
    "conflicts": "Conflicts of interest",
    "literature": "Literature review",
    "other": "Unlabelled text",
}

for _name, _file in (("Sans", "DejaVuSans"), ("Sans-Bold", "DejaVuSans-Bold"), ("Serif", "DejaVuSerif")):
    pdfmetrics.registerFont(TTFont(_name, Path(__file__).parent / "fonts" / f"{_file}.ttf"))
pdfmetrics.registerFontFamily("Sans", normal="Sans", bold="Sans-Bold", italic="Sans", boldItalic="Sans-Bold")
pdfmetrics.registerFontFamily("Serif", normal="Serif", bold="Serif", italic="Serif", boldItalic="Serif")

BODY = ParagraphStyle("body", fontName="Sans", fontSize=8.5, leading=12.5, textColor=NAVY)
SMALL = ParagraphStyle("small", BODY, fontSize=7.5, leading=10.5, textColor=SLATE)
TITLE = ParagraphStyle("title", BODY, fontName="Serif", fontSize=17, leading=22)
H2 = ParagraphStyle("h2", BODY, fontName="Sans-Bold", fontSize=11, leading=15, spaceBefore=12, spaceAfter=5)
FIGURE = ParagraphStyle("figure", BODY, fontName="Sans-Bold", fontSize=24, leading=29)
PASSAGE = ParagraphStyle("passage", BODY, fontName="Serif", fontSize=8, leading=11.5)


@dataclass(frozen=True)
class ReportInfo:
    platform: str
    code: str
    verify_url: str
    title: str
    author: str | None
    submitted_at: datetime
    issued_at: datetime
    version: int
    sha256: str


def section_name(kind: str) -> str:
    return SECTION_NAMES.get(kind, kind.replace("_", " ").capitalize())


def when(value: datetime) -> str:
    return f"{value:%d %B %Y, %H:%M} UTC"


def _p(text: str, style: ParagraphStyle = BODY) -> Paragraph:
    return Paragraph(escape(text), style)


def _table(rows: list[list], widths: list[float], header: bool = True) -> Table:
    style = [
        ("VALIGN", (0, 0), (-1, -1), "TOP"),
        ("LINEBELOW", (0, 0), (-1, -1), 0.4, LINE),
        ("LEFTPADDING", (0, 0), (-1, -1), 4),
        ("RIGHTPADDING", (0, 0), (-1, -1), 4),
    ]
    if header:
        style.append(("BACKGROUND", (0, 0), (-1, 0), WASH))
    return Table(rows, colWidths=[w * mm for w in widths], repeatRows=1 if header else 0, style=TableStyle(style))


def _marked(text: str, ranges: list[tuple[int, int]]) -> Paragraph:
    """Identical words are underlined, so the mark survives black-and-white printing."""
    cut = len(text) > MAX_PASSAGE
    text = text[:MAX_PASSAGE]
    out, at = "", 0
    for a, b in ranges:
        if a >= len(text):
            break
        out += escape(text[at:a]) + f'<u><font backColor="#DBEAFE">{escape(text[a:b])}</font></u>'
        at = min(b, len(text))
    return Paragraph(out + escape(text[at:]) + (" …" if cut else ""), PASSAGE)


def exclusion_text(ex: ExclusionsIn) -> str:
    parts = [
        name
        for name, on in (
            ("the reference list", ex.references),
            ("the title and front matter", ex.front_matter),
            ("matches inside quotation marks", ex.quoted),
            ("matches with a citation nearby", ex.cited),
            ("phrases common to five or more sources", ex.common),
            (f"matches shorter than {ex.min_words} words", ex.min_words > 0),
            (f"{len(ex.sources)} source(s) chosen by the reader", bool(ex.sources)),
        )
        if on
    ]
    return ", ".join(parts) if parts else "nothing"


def render(
    info: ReportInfo, view: SimilarityOut, ex: ExclusionsIn, text_of: Callable[[MatchOut | ParaphraseOut], str]
) -> bytes:
    included = [m for m in view.matches if m.included]
    reworded = [p for p in view.paraphrases if p.included]
    counted = [s for s in view.sources if s.matches]
    listed = [s for s in view.sources if s.matches or s.paraphrases]
    number = {s.id: i for i, s in enumerate(listed, 1)}
    c = view.coverage

    story = [
        _p(info.platform, SMALL),
        _p("Similarity report", H2),
        _p(info.title, TITLE),
        Spacer(1, 8),
        _table(
            [
                [_p(k, SMALL), _p(v)]
                for k, v in (
                    ("Report", info.code),
                    ("Author", info.author or "Withheld"),
                    ("Submitted", f"{when(info.submitted_at)}, version {info.version}"),
                    ("Checked", when(view.job.finished_at or view.job.created_at)),
                    ("Issued", when(info.issued_at)),
                    ("Document identifier", f"SHA-256 {info.sha256}"),
                    ("Words compared", f"{view.words_in_scope:,} of {view.total_words:,}"),
                )
            ],
            [36, 134],
            header=False,
        ),
        _p("Summary", H2),
        _p(f"{view.percent}%", FIGURE),
        _p(
            f"of the words compared also appear, in the same order, in at least one source: "
            f"{view.matched_words:,} words in {len(included)} matches from {len(counted)} sources."
        ),
        *(
            [
                Spacer(1, 4),
                _p(
                    f"{len(reworded)} more passage(s) may restate a source in other words. They are listed "
                    "separately and are not part of the percentage."
                ),
            ]
            if reworded
            else []
        ),
        Spacer(1, 4),
        _p(
            f"Left out: {exclusion_text(ex)}. With nothing left out the figure is {view.percent_before_exclusions}%."
        ),
        Spacer(1, 6),
        _p(
            "This measures shared wording. It is not a finding of plagiarism or misconduct. Shared wording can be "
            "quotation, standard method descriptions, the author's own earlier work or coincidence. A person must "
            "read each match in context."
        ),
        *[_p(item.text) for item in view.limitations if item.code in ("text_recognition", "poor_scan")],
        _p("What was compared", H2),
        _p(
            "; ".join(
                f"{p.provider}: {p.documents:,} documents, updated {p.updated_at:%d %B %Y}" for p in c.library
            )
            or "The source library was empty."
        ),
        _p(
            f"The author's other manuscripts: {c.own_compared} compared."
            if c.own_requested
            else "The author's other manuscripts were not compared."
        ),
        _p(
            f"Reworded passages were looked for in {c.paraphrase.documents:,} library documents."
            if c.paraphrase
            else "Reworded passages were not looked for."
        ),
        _p("Nothing else was searched: no websites, subscription databases or student papers."),
    ]
    if view.hidden_matches:
        story.append(_p(f"{view.hidden_matches} match(es) with unavailable manuscripts are not included."))

    story += [
        _p("By section", H2),
        _table(
            [[_p(h, SMALL) for h in ("Section", "Words", "Matched", "Share")]]
            + [
                [_p(section_name(s.kind)), _p(f"{s.words:,}"), _p(f"{s.matched_words:,}"), _p(f"{s.percent}%")]
                for s in view.sections
            ],
            [80, 30, 30, 30],
        ),
    ]
    if listed:
        story += [
            _p("Sources", H2),
            _p("One passage can match several sources, so these shares can add up to more than the total.", SMALL),
            Spacer(1, 4),
            _table(
                [[_p(h, SMALL) for h in ("", "Source", "Words", "Share")]]
                + [
                    [
                        _p(str(number[s.id])),
                        _source(s),
                        _p(f"{s.words:,}" if s.matches else "Not counted"),
                        _p(f"{s.percent}%" if s.matches else "–"),
                    ]
                    for s in listed
                ],
                [9, 125, 18, 18],
            ),
        ]
    if included:
        story += [_p("Matches", H2), _p("Identical words are underlined.", SMALL), Spacer(1, 4)]
        story += [_match(i, m, number[m.source_id], text_of(m)) for i, m in enumerate(included[:MAX_MATCHES], 1)]
        if len(included) > MAX_MATCHES:
            story.append(
                _p(f"The first {MAX_MATCHES} of {len(included)} matches are printed. All are counted and online.")
            )
    if reworded:
        story += [
            CondPageBreak(60 * mm),  # keeps the heading with the first passage
            _p("Possible paraphrases", H2),
            _p(
                "A language model judged these passages close in meaning to a source. It can be wrong, and "
                "restating a cited source is normal. They are not part of the percentage.",
                SMALL,
            ),
            Spacer(1, 4),
        ]
        story += [
            _paraphrase(i, p, number[p.source_id], text_of(p)) for i, p in enumerate(reworded[:MAX_MATCHES], 1)
        ]
        if len(reworded) > MAX_MATCHES:
            story.append(_p(f"The first {MAX_MATCHES} of {len(reworded)} are printed. All are online."))
    story += [
        _p("Method", H2),
        _p(
            f"Engine {view.engine} {view.engine_version}. Candidate sources are found by shared five-word "
            "fingerprints; any identical run of eight words is certain to be found within a paragraph of a "
            "library source. Each candidate is then compared word by word. Runs of identical words separated by "
            "small edits are joined if at least 60% of the passage is identical. The percentage is the number of "
            "distinct words covered by a match, divided by the words compared. A word found in several sources "
            "counts once, and changed words are not counted."
        ),
        *(
            [
                Spacer(1, 4),
                _p(
                    f"Possible paraphrases: engine {c.paraphrase.engine_version}, model {c.paraphrase.model}, run on "
                    "the platform's own servers. A sentence is listed if it is very close in meaning to a source "
                    "and few sources resemble it, or if neighbouring sentences are both close to neighbouring "
                    "sentences of one source."
                ),
            ]
            if c.paraphrase
            else []
        ),
        _p("Limitations", H2),
        *[
            _p(f"• {item.text}")
            for item in view.limitations
            if item.code not in ("text_recognition", "poor_scan")  # already in the summary
        ],
        _p("Verification", H2),
        _p(
            f"Check that this report is genuine at {info.verify_url}. That page shows the issue date and the "
            "file's fingerprint. It shows no title, author or result."
        ),
    ]

    def footer(canvas, doc) -> None:  # noqa: ANN001
        canvas.setFont("Sans", 7)
        canvas.setFillColor(SLATE)
        canvas.drawString(20 * mm, 11 * mm, f"{info.code}   Evidence for a person to assess, not a verdict.")
        canvas.drawRightString(190 * mm, 11 * mm, f"Page {doc.page}")

    buffer = io.BytesIO()
    SimpleDocTemplate(
        buffer,
        pagesize=A4,
        leftMargin=20 * mm,
        rightMargin=20 * mm,
        topMargin=18 * mm,
        bottomMargin=20 * mm,
        title=f"Similarity report {info.code}",
        author=info.platform,
    ).build(story, onFirstPage=footer, onLaterPages=footer)
    return buffer.getvalue()


def _source(s) -> list[Paragraph]:  # noqa: ANN001 - SourceOut
    authors = ", ".join(s.authors[:3]) + (" et al." if len(s.authors) > 3 else "")
    facts = [
        authors,
        f"{s.published_on:%d %B %Y}" if s.published_on else "",
        f"doi:{s.doi}" if s.doi else "",
        s.url or "",
        f"{s.provider}, {s.licence}" if s.provider else "The author's own manuscript",
        f"retrieved {s.retrieved_at:%d %B %Y}" if s.kind == "library" and s.retrieved_at else "",
        "RETRACTED" if s.is_retracted else "",
    ]
    return [_p(s.title), _p(" · ".join(f for f in facts if f), SMALL)]


def _match(i: int, m: MatchOut, source: int, text: str) -> KeepTogether:
    notes = [
        "word for word" if m.classification == "exact" else f"{m.strength:.0%} of the wording identical",
        f"{m.words} words",
        section_name(m.section),
        f"page {m.page}" if m.page else "",
        "in quotation marks" if m.quoted else "",
        "citation nearby" if m.cited else "",
        "common phrase" if m.common else "",
    ]
    own = [(a - m.char_start, b - m.char_start) for a, b in m.identical]
    return _side_by_side(i, notes, source, _marked(text, own), _marked(m.source.text, m.source.identical))


def _paraphrase(i: int, p: ParaphraseOut, source: int, text: str) -> KeepTogether:
    notes = [
        f"closeness in meaning {p.similarity:.2f}",
        section_name(p.section),
        f"page {p.page}" if p.page else "",
        "in quotation marks" if p.quoted else "",
        "citation nearby" if p.cited else "no citation nearby",
    ]
    return _side_by_side(i, notes, source, _marked(text, []), _marked(p.source.text, []))


def _side_by_side(i: int, notes: list[str], source: int, ours: Paragraph, theirs: Paragraph) -> KeepTogether:
    return KeepTogether(
        [
            _p(f"{i}. " + " · ".join(n for n in notes if n), SMALL),
            Table(
                [
                    [_p("Manuscript", SMALL), _p(f"Source {source}", SMALL)],
                    [ours, theirs],
                ],
                colWidths=[85 * mm, 85 * mm],
                style=TableStyle(
                    [
                        ("VALIGN", (0, 0), (-1, -1), "TOP"),
                        ("LINEBEFORE", (1, 0), (1, -1), 0.4, LINE),
                        ("LINEBELOW", (0, -1), (-1, -1), 0.4, LINE),
                    ]
                ),
            ),
            Spacer(1, 5),
        ]
    )
