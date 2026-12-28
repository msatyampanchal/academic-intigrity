"""Scanned pages. The pictures are drawn here from invented text."""

import io
import threading

import pypdfium2 as pdfium
import pytest
from PIL import Image, ImageDraw, ImageFont
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen import canvas

from app.core.db import new_session
from app.engines.extraction import ExtractionFailed, extract, formats, ocr
from app.engines.structure import assemble
from app.models import ManuscriptVersion
from app.models.enums import ExtractionStatus
from app.services import pipeline
from tests.test_analysis import check
from tests.test_engines import pdf as typed_pdf

pytestmark = pytest.mark.skipif(not ocr.program(), reason="tesseract not installed")

LINES = [
    "Methods",
    "Waterlogged soils in the invented marsh hold carbon for",
    "centuries because decay is slow without oxygen, and",
    "drainage of the marsh reverses this balance.",
]


def picture(lines=LINES, turn=0) -> Image.Image:
    image = Image.new("L", (1700, 2200), 255)
    pen, font = ImageDraw.Draw(image), ImageFont.load_default(44)
    for i, line in enumerate(lines):
        pen.text((150, 200 + i * 70), line, 0, font)
    return image.rotate(turn, expand=True)


def pdf(*pages: Image.Image) -> bytes:
    out = io.BytesIO()
    pages[0].save(out, "PDF", save_all=True, append_images=pages[1:], resolution=200)
    return out.getvalue()


BLANK = Image.new("L", (1700, 2200), 255)


@pytest.mark.parametrize("turn", [0, 90])
def test_a_scan_is_read(turn):
    d = extract(pdf(picture(turn=turn), picture(turn=turn)), "pdf")
    assert " ".join(LINES[1:]) in d.text
    assert d.sections[0].kind == "methods"
    assert d.warnings == ["text_recognition:2"] and len(d.page_starts) == 2


def test_blank_pages_are_not_reported_as_unread():
    assert extract(pdf(picture(), BLANK), "pdf").warnings == ["text_recognition:1"]


def test_a_page_that_cannot_be_read_is_reported_not_guessed():
    scribble = Image.effect_noise((1700, 2200), 120)
    assert extract(pdf(picture(), scribble), "pdf").warnings == ["text_recognition:1", "pages_without_text:1"]
    with pytest.raises(ExtractionFailed) as e:
        extract(pdf(scribble), "pdf")
    assert e.value.code == "no_text"


def test_only_scanned_pages_are_recognised():
    """A page with its own text keeps it; nothing is read twice."""
    doc = pdfium.PdfDocument(
        typed_pdf([["Typed words that are already text and long enough to keep as they are."]])
    )
    doc.import_pages(pdfium.PdfDocument(pdf(picture())))
    out = io.BytesIO()
    doc.save(out)
    d = extract(out.getvalue(), "pdf")
    assert d.text.count("Typed words that are already text") == 1 and "Waterlogged soils" in d.text
    assert d.warnings == ["text_recognition:1"]


@pytest.mark.parametrize("invisible", [True, False])
def test_text_added_to_a_scan_by_other_software_is_mentioned(invisible):
    """Some programs write invisible text; others write normal text and paint the scan over it."""
    out = io.BytesIO()
    page = canvas.Canvas(out, pagesize=(612, 792))
    if invisible:
        page.drawImage(ImageReader(picture()), 0, 0, 612, 792)
    text = page.beginText(50, 700)
    text.setTextRenderMode(3 if invisible else 0)
    for line in LINES * 3:
        text.textLine(line)
    page.drawText(text)
    if not invisible:
        page.drawImage(ImageReader(picture()), 0, 0, 612, 792)
    page.save()
    d = extract(out.getvalue(), "pdf")
    assert d.warnings == ["scan_text_layer:1"] and "Waterlogged soils" in d.text


def test_without_the_program_a_scan_is_refused(monkeypatch):
    monkeypatch.setattr(ocr, "program", lambda: None)
    with pytest.raises(formats.NoText):
        formats.read_pdf(pdf(picture()))


def test_long_scans_are_cut_and_say_so(monkeypatch):
    monkeypatch.setattr(ocr, "MAX_PAGES", 1)
    d = assemble(*formats.read_pdf(pdf(picture(), picture())))
    assert d.warnings == ["text_recognition:1", "scan_too_long:1", "pages_without_text:1"]


def test_low_confidence_is_flagged(monkeypatch):
    monkeypatch.setattr(ocr, "read", lambda doc, numbers: {n: ocr.Page(LINES, 70) for n in numbers})
    assert "poor_scan" in formats.read_pdf(pdf(picture()))[2]


def test_tesseract_table_is_turned_into_lines():
    head = "level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext"
    rows = [
        ("1", "1", "1", 95, "First"),
        ("1", "1", "1", 91, '"word'),
        ("2", "1", "1", 90, "continues"),
        ("3", "1", "1", 20, "@#~"),
        ("4", "1", "1", 88, "Second"),
    ]
    page = ocr.parse(
        "\n".join([head, *(f"5\t1\t{b}\t{p}\t{n}\t1\t0\t0\t0\t0\t{c}\t{w}" for b, p, n, c, w in rows)])
    )
    assert page.lines == ['First "word', "continues", "", "Second"]
    assert page.confidence == pytest.approx(91)


def test_a_scan_is_checked_and_labelled(user):
    a = user()
    m = a.upload(content=pdf(picture()), filename="scan.pdf").json()
    r = a.get(f"/analysis/{check(a, m)}/similarity").json()
    assert "text_recognition" in {x["code"] for x in r["limitations"]}


def test_two_workers_read_a_file_once(user, db, monkeypatch):
    a = user()
    m = a.upload(content=b"Some invented text to read.").json()
    version_id = m["latest_version"]["id"]
    version = db.get(ManuscriptVersion, version_id)
    version.extraction_status = ExtractionStatus.pending
    db.commit()
    calls, started, real = [], threading.Event(), pipeline.extract

    def slow(*args):
        calls.append(1)
        started.set()
        threading.Event().wait(0.5)
        return real(*args)

    monkeypatch.setattr(pipeline, "extract", slow)

    def work():
        with new_session() as mine:
            texts.append(pipeline.ensure_extracted(mine, version_id).text)

    texts: list[str] = []
    threads = [threading.Thread(target=work) for _ in range(2)]
    for t in threads:
        t.start()
    for t in threads:
        t.join(20)
    assert texts == ["Some invented text to read."] * 2 and calls == [1]
