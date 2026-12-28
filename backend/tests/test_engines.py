"""Extraction and similarity engines, with synthetic text only."""

import io
import random
import zipfile

import pytest
from reportlab.lib.pagesizes import A4
from reportlab.pdfgen import canvas

from app.engines.extraction import ExtractionFailed, extract
from app.engines.similarity import context, score
from app.engines.similarity.engine import Cancelled, Source, compare
from app.engines.similarity.score import Exclusions, Scorable
from app.engines.similarity.text import GUARANTEED, fingerprints, tokenize
from app.engines.structure import Block, assemble
from app.integrations import pmc

W = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"'


def words(n: int, seed: int) -> list[str]:
    """Distinct nonsense words, so nothing matches by accident."""
    rng = random.Random(seed)
    return ["".join(rng.choices("bcdfghjklmnpqrstvwxyz", k=3)) + str(seed) + "x" + str(i) for i in range(n)]


def doc(*paragraphs: str):
    return assemble([Block(p) for p in paragraphs], None, [])


def zipped(**files: str) -> bytes:
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as z:
        for name, data in files.items():
            z.writestr(name.replace("__", "/") + ".xml", data)
    return buffer.getvalue()


def pdf(pages: list[list[str]]) -> bytes:
    buffer = io.BytesIO()
    c = canvas.Canvas(buffer, pagesize=A4)
    for lines in pages:
        for i, line in enumerate(lines):
            c.drawString(60, 780 - i * 14, line)
        c.showPage()
    c.save()
    return buffer.getvalue()


# --- extraction ----------------------------------------------------------------------------------


def test_pdf_pages_headings_hyphens_and_running_heads():
    pages = [
        [
            "Journal of Tests 2026",
            *(["Abstract"] if n == 1 else []),
            f"The {name} study of synthetic rivers shows that water moves downhill when noth-",
            f"ing blocks its way and nobody is watching it, says {name}.",
            f"Page {n}",
        ]
        for n, name in enumerate(("Asha", "Bela", "Chitra"), 1)
    ]
    pages.append(["References", "1. Someone A. A paper. 2020."])
    d = extract(pdf(pages), "pdf")
    assert "when nothing blocks" in d.text
    assert "Journal of Tests" not in d.text and "Page 2" not in d.text
    assert [s.kind for s in d.sections] == ["abstract", "references"]
    assert len(d.page_starts) == 4 and d.text[d.page_starts[3] :].startswith("References")
    for a, b in d.paragraphs:
        assert d.text[a:b].strip() == d.text[a:b] != ""


def test_pdf_without_text_is_reported_not_scored():
    with pytest.raises(ExtractionFailed) as e:
        extract(pdf([[], []]), "pdf")
    assert e.value.code == "no_text"


def test_docx_headings_footnotes_and_tracked_deletions():
    p = '<w:p>{}<w:r><w:t xml:space="preserve">{}</w:t></w:r></w:p>'
    style = '<w:pPr><w:pStyle w:val="H1"/></w:pPr>'
    body = p.format(style, "2. Methods") + p.format("", "We measured ") + p.format(style, "Sampling")
    deleted = "<w:p><w:del><w:r><w:delText>secret</w:delText></w:r></w:del><w:r><w:t>kept</w:t></w:r></w:p>"
    d = extract(
        zipped(
            word__document=f"<w:document {W}><w:body>{body}{deleted}</w:body></w:document>",
            word__styles=f'<w:styles {W}><w:style w:styleId="H1"><w:name w:val="heading 1"/></w:style></w:styles>',
            word__footnotes=f"<w:footnotes {W}><w:footnote>{p.format('', 'A footnote.')}</w:footnote></w:footnotes>",
        ),
        "docx",
    )
    assert "secret" not in d.text and "kept" in d.text and "A footnote." in d.text
    assert [(s.kind, s.heading) for s in d.sections] == [("methods", "2. Methods"), ("methods", "Sampling")]
    assert d.warnings == ["tracked_changes"]


def test_odt():
    base = "urn:oasis:names:tc:opendocument:xmlns"
    ns = f'xmlns:o="{base}:office:1.0" xmlns:t="{base}:text:1.0"'
    xml = (
        f"<o:document-content {ns}><o:body><o:text><t:h>Results</t:h>"
        "<t:p>Two<t:s/>words <t:span>and more</t:span></t:p></o:text></o:body></o:document-content>"
    )
    d = extract(zipped(content=xml), "odt")
    assert d.text == "Results\n\nTwo words and more" and d.sections[0].kind == "results"


def test_tex_and_rtf():
    tex = (
        r"\documentclass{article}\title{On Rivers}\begin{document}\begin{abstract}Short.\end{abstract}"
        "\n\\section{Introduction}\nRivers \\emph{flow} \\cite{a}. % hidden note\n\n"
        r"\begin{thebibliography}{9}\bibitem{a} Someone. 2020.\end{thebibliography}\end{document}"
    )
    d = extract(tex.encode(), "tex")
    assert "Rivers flow [0]." in d.text and "hidden" not in d.text
    assert [s.kind for s in d.sections] == ["front_matter", "abstract", "introduction", "references"]
    assert extract(rb"{\rtf1\ansi Caf\'e9 \b bold\b0\par Next}", "rtf").text == "Café bold\n\nNext"


def test_xml_entities_are_not_expanded(tmp_path):
    secret = tmp_path / "secret"
    secret.write_text("leaked")
    xml = (
        f'<!DOCTYPE d [<!ENTITY x SYSTEM "file://{secret}">]><w:document {W}><w:body>'
        "<w:p><w:r><w:t>visible &x;</w:t></w:r></w:p></w:body></w:document>"
    )
    try:
        assert "leaked" not in extract(zipped(word__document=xml), "docx").text
    except ExtractionFailed as exc:
        assert exc.code == "unreadable"


def test_parser_process_gets_no_secrets(monkeypatch):
    import subprocess

    seen = {}
    real = subprocess.run

    def spy(*args, **kw):
        seen.update(kw["env"])
        return real(*args, **kw)

    monkeypatch.setattr(subprocess, "run", spy)
    extract(b"Some plain text.", "txt")
    assert set(seen) == {"LANG", "PYTHONDONTWRITEBYTECODE"}


def test_damaged_file_is_unreadable():
    with pytest.raises(ExtractionFailed) as e:
        extract(b"not a zip", "docx")
    assert e.value.code == "unreadable"


def test_invisible_characters_cannot_hide_copied_text():
    assert doc("co\u200bpied te\u00adxt").text == "copied text"


def test_a_paper_without_known_headings_is_not_all_front_matter():
    assert [s.kind for s in doc(" ".join(words(900, 1))).sections] == ["other"]


def test_numbered_references_without_a_heading():
    entries = " ".join(f"[{i}] A. Author, J. Test {2000 + i}, 1, {i}." for i in range(1, 12))
    d = doc("Introduction", "Rivers flow [1] and flow [2] again.", entries)
    assert [s.kind for s in d.sections] == ["introduction", "references"]
    assert d.text[d.sections[1].start :].startswith("[1] A. Author")


# --- matching ------------------------------------------------------------------------------------


def test_a_citation_covers_its_own_sentence_only():
    """One citation must not excuse the rest of a copied passage."""
    a, b = " ".join(words(30, 1)), " ".join(words(30, 2))
    d = doc(f"{a.capitalize()} [4]. {b.capitalize()}.")
    first, second = compare(d, [Source("s", f"{a}. {b}.")]).findings
    assert (first.cited, first.match.words) == (True, 30)
    assert (second.cited, second.match.words) == (False, 30)


def test_every_shared_run_of_the_guaranteed_length_shares_a_fingerprint():
    for seed in range(200):
        rng = random.Random(seed)
        shared = words(GUARANTEED, 1)
        a = words(rng.randrange(30), 2) + shared + words(rng.randrange(30), 3)
        b = words(rng.randrange(30), 4) + shared + words(rng.randrange(30), 5)
        assert fingerprints(a) & fingerprints(b)


def test_exact_match_positions():
    shared = " ".join(words(20, 1))
    d = doc(" ".join(words(50, 2)), f"{' '.join(words(5, 3))} {shared} {' '.join(words(5, 4))}")
    source = f"{' '.join(words(30, 5))} {shared.upper()}"
    (f,) = compare(d, [Source("s", source)]).findings
    assert d.text[f.char_start : f.char_end] == shared
    assert source[f.source_char_start : f.source_char_end] == shared.upper()
    assert f.match.words == 20 and f.match.strength == 1


def test_edited_passage_counts_only_identical_words():
    original = words(30, 1)
    edited = [*original[:10], "changed", *original[11:20], *original[21:]]  # one replaced, one deleted
    (f,) = compare(doc(" ".join(edited)), [Source("s", " ".join(original))]).findings
    assert f.match.words == 28 and 0.9 < f.match.strength < 1


def test_unrelated_and_very_short_overlaps_are_not_reported():
    shared = " ".join(words(7, 1))
    d = doc(f"{' '.join(words(60, 2))} {shared}")
    assert compare(d, [Source("s", f"{shared} {' '.join(words(60, 3))}")]).findings == []


def test_repetitive_text_stays_fast():
    d = doc("the same words again " * 5000)
    compare(d, [Source("s", "the same words again " * 5000)])


def test_common_phrase_needs_many_sources():
    phrase, passage = " ".join(words(9, 1)), " ".join(words(40, 2))
    sources = [Source(str(i), f"{phrase} {' '.join(words(20, 10 + i))}") for i in range(5)]
    d = doc(f"{phrase} {' '.join(words(20, 3))} {passage}")
    result = compare(d, [*sources, Source("one", passage)])
    assert {f.source_id: f.common for f in result.findings} == {**{str(i): True for i in range(5)}, "one": False}
    assert not any(f.common for f in compare(d, sources[:4]).findings)


def test_quotation_and_citation_are_noticed():
    a, b, c = (" ".join(words(12, i)) for i in (1, 2, 3))
    d = doc(f"As noted, \u201c{a}\u201d. Then {b} (Rao et al., 2019). Finally {c}.")
    found = compare(d, [Source("s", f"{a}. {b}. {c}.")]).findings
    flags = {d.text[f.char_start : f.char_end]: (f.quoted, f.cited) for f in found}
    assert flags == {a: (True, False), b: (False, True), c: (False, False)}


@pytest.mark.parametrize(
    ("text", "cited"),
    [
        ("Shown before [3, 5\u20137].", True),
        ("Rao (2019) showed it.", True),
        ("Shown by Rao et al. in a trial (2019a).", True),
        ("It cost (about 300) rupees.", False),
        ("In 2019 it rained.", False),
    ],
)
def test_citation_markers(text, cited):
    assert bool(context.cited_sentences(text)) is cited


def test_cancelling_stops_the_comparison():
    with pytest.raises(Cancelled):
        compare(doc("some text"), [Source("s", "other")], lambda: True)


# --- scoring -------------------------------------------------------------------------------------


def item(source, *runs, **flags):
    base = {"quoted": False, "cited": False, "common": False, **flags}
    return Scorable(source, runs, sum(b - a for a, b in runs), **base)


def test_a_word_in_several_sources_counts_once():
    matches = [item("a", (0, 20)), item("b", (10, 30)), item("c", (5, 15))]
    assert score.size(score.covered(matches, [], Exclusions())) == 30


def test_exclusions():
    parts = [
        {"kind": "front_matter", "start": 0, "end": 10},
        {"kind": "methods", "start": 10, "end": 80},
        {"kind": "references", "start": 80, "end": 100},
    ]
    matches = [
        item("a", (5, 15)),
        item("b", (30, 40), quoted=True),
        item("c", (50, 58), cited=True),
        item("d", (75, 90)),
    ]

    def measure(**kw):
        ex = Exclusions(**kw)
        return score.size(score.covered(matches, parts, ex)), score.words_in_scope(100, parts, ex)

    assert measure() == (43, 100)
    assert measure(references=True) == (33, 80)
    assert measure(front_matter=True) == (38, 90)
    assert measure(quoted=True, cited=True) == (25, 100)
    assert measure(min_words=10) == (35, 100)
    assert measure(sources=frozenset({"a", "d"})) == (18, 100)


# --- source library ------------------------------------------------------------------------------

JATS = """<article><front><article-meta><title-group>
<article-title>On <italic>synthetic</italic> rivers</article-title>
</title-group><contrib-group><contrib contrib-type="author">
<name><surname>Rao</surname><given-names>A</given-names></name>
</contrib></contrib-group><pub-date><year>2021</year></pub-date><pub-date><day>9</day><month>3</month><year>2020</year>
</pub-date><abstract><p>This abstract has more than forty characters in it.</p></abstract></article-meta></front><body>
<sec><title>Methods</title><p>A paragraph that is certainly longer than forty characters. <fig><p>Hidden
caption, also longer than forty characters.</p></fig></p></sec></body><back><ref-list>
<p>Reference text longer than forty characters is skipped.</p>
</ref-list></back></article>"""
META = {
    "license_code": "CC BY",
    "doi": "10.5555/x",
    "title": "t",
    "is_retracted": True,
    "is_historical_ocr": False,
}


def test_pmc_article_is_parsed():
    a = pmc.parse(JATS.encode(), META, "PMC1.1")
    assert a and (a.title, a.authors, str(a.published_on)) == ("On synthetic rivers", ["A Rao"], "2020-03-09")
    assert a.is_retracted and len(a.passages) == 2
    assert not any("Hidden" in p or "Reference" in p for p in a.passages)


@pytest.mark.parametrize("licence", ["CC BY-NC", "CC BY-ND", "TDM", None])
def test_text_we_may_not_store_is_never_fetched(monkeypatch, licence):
    import json

    fetched = []

    def fetch(path):
        fetched.append(path)
        return json.dumps({**META, "license_code": licence}).encode()

    monkeypatch.setattr(pmc, "fetch", fetch)
    assert pmc.load("PMC1.1") is None
    assert fetched == ["PMC1.1/PMC1.1.json"]


def test_tokenize_keeps_positions():
    text = "Na\u00efve \ufb01sh, NA\u00cfVE"
    assert [(t.norm, text[t.start : t.end]) for t in tokenize(text)] == [
        ("na\u00efve", "Na\u00efve"),
        ("fish", "\ufb01sh"),
        ("na\u00efve", "NA\u00cfVE"),
    ]
