"""Upload validation. The declared content type is ignored: the bytes decide."""

import io
import re
import unicodedata
import zipfile
from dataclasses import dataclass
from pathlib import PurePath

import pypdfium2 as pdfium

from app.core.config import get_settings
from app.core.errors import AppError
from app.models.enums import DocumentFormat

MAX_ZIP_ENTRIES = 5000
MAX_UNZIPPED = 300 * 1024 * 1024

# Both are linear-time: they run over whole uploads inside the request.
WORD = re.compile(r"\w\S*")  # one match per whitespace-separated token that has a letter or digit
CONTROL = re.compile(r"[\x00-\x08\x0b\x0e-\x1f\x7f-\x9f]")

MEDIA_TYPES = {
    DocumentFormat.pdf: "application/pdf",
    DocumentFormat.docx: "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    DocumentFormat.odt: "application/vnd.oasis.opendocument.text",
    DocumentFormat.rtf: "application/rtf",
    DocumentFormat.txt: "text/plain; charset=utf-8",
    DocumentFormat.tex: "application/x-tex",
}


@dataclass(frozen=True)
class ValidatedFile:
    filename: str
    format: DocumentFormat
    page_count: int | None = None
    word_count: int | None = None


def _invalid(code: str, message: str) -> AppError:
    return AppError(422, code, message)


def clean_filename(name: str) -> str:
    name = PurePath(name.replace("\\", "/")).name
    name = "".join(c for c in unicodedata.normalize("NFC", name) if unicodedata.category(c)[0] != "C")
    stem, dot, ext = name.strip().rpartition(".")
    return f"{stem[:180]}{dot}{ext[:20]}" or "manuscript"


def validate(filename: str, data: bytes) -> ValidatedFile:
    s = get_settings()
    filename = clean_filename(filename)
    if not data:
        raise _invalid("empty_file", "The file is empty.")
    if len(data) > s.max_upload_bytes:
        raise AppError(413, "too_large", f"Files can be at most {s.max_upload_mb} MB.")
    try:
        fmt = DocumentFormat(filename.rpartition(".")[2].lower())
    except ValueError:
        raise _invalid("unsupported_format", "Upload a PDF, DOCX, ODT, RTF, TXT or TEX file.") from None

    if fmt is DocumentFormat.pdf:
        return ValidatedFile(filename, fmt, page_count=_check_pdf(data))
    if fmt in (DocumentFormat.docx, DocumentFormat.odt):
        _check_zip(data, fmt)
        return ValidatedFile(filename, fmt)
    if fmt is DocumentFormat.rtf:
        if not data.startswith(b"{\\rtf"):
            raise _mismatch(fmt)
        return ValidatedFile(filename, fmt)

    text = _decode_text(data)
    return ValidatedFile(filename, fmt, word_count=count_words(text) if fmt is DocumentFormat.txt else None)


def count_words(text: str) -> int:
    """Whitespace-separated tokens containing at least one letter or digit."""
    return sum(1 for _ in WORD.finditer(text))


def _mismatch(fmt: DocumentFormat) -> AppError:
    return _invalid("content_mismatch", f"This does not look like a valid {fmt.value.upper()} file.")


def _check_pdf(data: bytes) -> int:
    if b"%PDF-" not in data[:1024]:
        raise _mismatch(DocumentFormat.pdf)
    try:
        doc = pdfium.PdfDocument(data)
    except pdfium.PdfiumError as exc:
        if "password" in str(exc).lower():
            raise _invalid(
                "password_protected", "This PDF is password-protected. Upload a copy without a password."
            ) from exc
        raise _invalid("corrupt_file", "This PDF is damaged and cannot be opened.") from exc
    try:
        pages = len(doc)
    finally:
        doc.close()
    limit = get_settings().max_pages
    if not 0 < pages <= limit:
        raise _invalid("page_limit", f"PDFs must have between 1 and {limit} pages.")
    return pages


def _check_zip(data: bytes, fmt: DocumentFormat) -> None:
    if data.startswith(bytes.fromhex("d0cf11e0a1b11ae1")):  # OLE container: encrypted OOXML or legacy .doc
        raise _invalid(
            "password_protected",
            "This document is password-protected or in the old .doc format. "
            "Save an unprotected .docx copy and upload that.",
        )
    try:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            entries = archive.infolist()
            if len(entries) > MAX_ZIP_ENTRIES or sum(e.file_size for e in entries) > MAX_UNZIPPED:
                raise _invalid("suspicious_archive", "This document expands to an unreasonable size.")
            names = {e.filename for e in entries}
            if fmt is DocumentFormat.docx:
                if not {"[Content_Types].xml", "word/document.xml"} <= names:
                    raise _mismatch(fmt)
                if any(n.lower().endswith("vbaproject.bin") for n in names):
                    raise _invalid("macros_not_allowed", "Documents containing macros are not accepted.")
            else:
                if "content.xml" not in names or "mimetype" not in names:
                    raise _mismatch(fmt)
                with archive.open("mimetype") as fh:
                    if fh.read(100).strip() != MEDIA_TYPES[fmt].encode():
                        raise _mismatch(fmt)
                if "META-INF/manifest.xml" in names:
                    with archive.open("META-INF/manifest.xml") as fh:
                        if b"encryption-data" in fh.read(1024 * 1024):
                            raise _invalid("password_protected", "This document is password-protected.")
    except (zipfile.BadZipFile, NotImplementedError, RuntimeError, EOFError) as exc:
        raise _invalid("corrupt_file", "This document is damaged and cannot be opened.") from exc


def _decode_text(data: bytes) -> str:
    encodings = ["utf-16"] if data[:2] in (b"\xff\xfe", b"\xfe\xff") else ["utf-8-sig", "cp1252"]
    for encoding in encodings:
        try:
            text = data.decode(encoding)
        except UnicodeDecodeError:
            continue
        if CONTROL.search(text):
            break
        if not text.strip():
            raise _invalid("empty_file", "The file contains no text.")
        return text
    raise _invalid("content_mismatch", "This file is not plain text.")
