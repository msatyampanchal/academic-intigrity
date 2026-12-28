"""One reader per format. Runs only inside the sandboxed child process (see __main__.py)."""

import io
import re
import zipfile

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_c
from lxml import etree

from app.engines.extraction import ocr
from app.engines.structure import Block, paragraphs_from_lines, section_kind

W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"
ODT_TEXT = "{urn:oasis:names:tc:opendocument:xmlns:text:1.0}"
ODT_OFFICE = "{urn:oasis:names:tc:opendocument:xmlns:office:1.0}"
Extracted = tuple[list[Block], int | None, list[str]]


class NoText(Exception):
    """The document opened but holds no readable text, typically a scan."""


def _xml(data: bytes) -> etree._Element:
    parser = etree.XMLParser(resolve_entities=False, no_network=True, load_dtd=False, huge_tree=False)
    return etree.fromstring(data, parser)


def read_pdf(data: bytes) -> Extracted:
    doc = pdfium.PdfDocument(data)
    pages: list[list[str]] = []
    scans: list[int] = []
    foreign = 0  # scans whose text was added by other software
    for number, page in enumerate(doc):
        text = page.get_textpage().get_text_bounded()
        pages.append(re.split(r"\r\n|\n|\r", text))
        size = len(text.strip())
        picture, hidden = _scan(page)
        # A scan can carry a little real text, such as a library's download notice.
        if size < 20 or (size < 300 and picture):
            scans.append(number)
        elif picture and hidden:
            foreign += 1
    warnings = []
    unread = len(scans)
    if scans and ocr.program():
        found = ocr.read(doc, scans[: ocr.MAX_PAGES])
        for number, page in found.items():
            if page.readable:
                pages[number] = page.lines
        confidence = [p.confidence for p in found.values() if p.readable]
        recognised = len(confidence)
        unread -= recognised + sum(p.blank for p in found.values())
        if recognised:
            warnings.append(f"text_recognition:{recognised}")
            if sum(confidence) / recognised < ocr.POOR_CONFIDENCE:
                warnings.append("poor_scan")
        if len(scans) > ocr.MAX_PAGES:
            warnings.append(f"scan_too_long:{len(scans) - ocr.MAX_PAGES}")
    if not any(line.strip() for page in pages for line in page) or (unread and unread == len(pages)):
        raise NoText
    if foreign:
        warnings.append(f"scan_text_layer:{foreign}")
    if unread:
        warnings.append(f"pages_without_text:{unread}")
    return paragraphs_from_lines(pages), len(pages), warnings


def _scan(page: pdfium.PdfPage) -> tuple[bool, bool]:
    """Whether one picture covers most of the page, and whether most text is hidden: invisible or under it."""
    width, height = page.get_size()
    picture = False
    hidden = visible = 0
    for item in page.get_objects(filter=[pdfium_c.FPDF_PAGEOBJ_IMAGE, pdfium_c.FPDF_PAGEOBJ_TEXT], max_depth=2):
        if item.type == pdfium_c.FPDF_PAGEOBJ_TEXT:
            mode = pdfium_c.FPDFTextObj_GetTextRenderMode(item)
            if mode == pdfium_c.FPDF_TEXTRENDERMODE_INVISIBLE:
                hidden += 1
            else:
                visible += 1
            continue
        left, bottom, right, top = item.get_bounds()
        shown = max(0, min(right, width) - max(left, 0)) * max(0, min(top, height) - max(bottom, 0))
        if shown > 0.7 * width * height:
            picture = True
            hidden, visible = hidden + visible, 0  # objects are painted in this order
    return picture, hidden > visible


def read_docx(data: bytes) -> Extracted:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        names = set(archive.namelist())
        roots = [_xml(archive.read("word/document.xml"))]
        roots += [_xml(archive.read(n)) for n in ("word/footnotes.xml", "word/endnotes.xml") if n in names]
        styles = _heading_styles(_xml(archive.read("word/styles.xml"))) if "word/styles.xml" in names else set()
    blocks = []
    tracked = False
    for root in roots:
        for p in root.iter(f"{W}p"):
            text = ""
            for node in p.iter(f"{W}t", f"{W}tab", f"{W}br", f"{W}noBreakHyphen", f"{W}delText"):
                tracked |= node.tag == f"{W}delText"
                if next(node.iterancestors(f"{W}p")) is not p:
                    continue  # text boxes are visited as their own paragraphs
                if node.tag == f"{W}t":
                    text += node.text or ""
                elif node.tag != f"{W}delText":
                    text += "-" if node.tag == f"{W}noBreakHyphen" else " "
            style = p.find(f"{W}pPr/{W}pStyle")
            level = p.find(f"{W}pPr/{W}outlineLvl")
            heading = (style is not None and style.get(f"{W}val") in styles) or level is not None
            blocks.append(Block(text, heading=heading and len(text) < 200))
    return blocks, None, ["tracked_changes"] if tracked else []


def _heading_styles(root: etree._Element) -> set[str]:
    out = set()
    for style in root.iter(f"{W}style"):
        name = style.find(f"{W}name")
        if name is not None and re.match(r"heading \d", name.get(f"{W}val", ""), re.IGNORECASE):
            out.add(style.get(f"{W}styleId"))
    return out


def read_odt(data: bytes) -> Extracted:
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        root = _xml(archive.read("content.xml"))
    body = root.find(f"{ODT_OFFICE}body/{ODT_OFFICE}text")
    if body is None:
        raise NoText
    for deleted in body.findall(f"{ODT_TEXT}tracked-changes"):
        body.remove(deleted)
    blocks = [
        Block(_odt_text(node), heading=node.tag == f"{ODT_TEXT}h")
        for node in body.iter(f"{ODT_TEXT}p", f"{ODT_TEXT}h")
    ]
    return blocks, None, []


def _odt_text(node: etree._Element) -> str:
    out = node.text or ""
    for child in node:
        if child.tag in (f"{ODT_TEXT}s", f"{ODT_TEXT}tab", f"{ODT_TEXT}line-break"):
            out += " "
        elif child.tag != f"{ODT_TEXT}note":  # the note's own paragraphs are visited separately
            out += _odt_text(child)
        out += child.tail or ""
    return out


def _plain(text: str) -> list[Block]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    chunks = re.split(r"\n\s*\n", text)
    if len(chunks) == 1:
        chunks = text.split("\n")
    blocks = []
    for chunk in chunks:
        first, _, rest = chunk.strip().partition("\n")
        if rest and section_kind(first):  # a heading with no blank line after it
            blocks += [Block(first), Block(" ".join(rest.split("\n")))]
        else:
            blocks.append(Block(" ".join(chunk.split("\n"))))
    return blocks


def read_txt(data: bytes) -> Extracted:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return _plain(data.decode("utf-16")), None, []
    try:
        return _plain(data.decode("utf-8-sig")), None, []
    except UnicodeDecodeError:
        return _plain(data.decode("cp1252")), None, []


def read_rtf(data: bytes) -> Extracted:
    from striprtf.striprtf import rtf_to_text

    text = rtf_to_text(data.decode("cp1252", errors="replace"), errors="replace")
    return [Block(line) for line in text.split("\n")], None, []


def read_tex(data: bytes) -> Extracted:
    from pylatexenc.latex2text import LatexNodes2Text

    source = read_text_source(data)
    match = re.search(r"\\begin\{document\}(.*?)(?:\\end\{document\}|\Z)", source, re.DOTALL)
    title = re.search(r"\\title\{([^{}]*)\}", source)
    body = match.group(1) if match else source
    body = re.sub(r"\\begin\{abstract\}", "\n\n\\\\section{Abstract}\n\n", body)
    body = re.sub(r"\\begin\{thebibliography\}(\{[^}]*\})?", "\n\n\\\\section{References}\n\n", body)
    body = re.sub(r"\\bibitem(\[[^\]]*\])?\{[^}]*\}", "\n\n", body)
    body = re.sub(r"\\cite\w*\*?(?:\[[^\]]*\])*\{[^}]*\}", "[0]", body)  # keeps "a citation is here"
    body = re.sub(
        r"\\begin\{(equation|align|table|figure|tabular)\*?\}.*?\\end\{\1\*?\}", "\n\n", body, flags=re.DOTALL
    )
    pieces = re.split(r"\\(?:chapter|(?:sub)*section|paragraph)\*?\{((?:[^{}]|\{[^{}]*\})*)\}", body)
    convert = LatexNodes2Text(math_mode="text", strict_latex_spaces=False).latex_to_text
    blocks = [Block(convert(title.group(1)))] if title else []
    for i, piece in enumerate(pieces):
        if i % 2:
            blocks.append(Block(convert(piece), heading=True))
        else:
            blocks += [Block(" ".join(p.split())) for p in re.split(r"\n\s*\n", convert(piece))]
    warnings = ["included_files_missing"] if re.search(r"\\(?:input|include)\{", body) else []
    return blocks, None, warnings


def read_text_source(data: bytes) -> str:
    try:
        text = data.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = data.decode("cp1252")
    return re.sub(r"(?<!\\)%.*", "", text)


READERS = {
    "pdf": read_pdf,
    "docx": read_docx,
    "odt": read_odt,
    "txt": read_txt,
    "rtf": read_rtf,
    "tex": read_tex,
}
