"""Reads text from pictures of pages with Tesseract. Runs only inside the sandboxed child process.

Pages are passed through pipes, so no picture or text of a manuscript is written to disk.
"""

import csv
import io
import os
import shutil
import subprocess
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass

import numpy as np
import pypdfium2 as pdfium

DPI = 300
MAX_PIXELS = 20_000_000  # a page at 300 dpi has 9 million
MAX_PAGES = 200
PAGE_SECONDS = 60
MIN_LINE_CONFIDENCE = 50  # below this a "line" is usually part of a figure
MIN_PAGE_CONFIDENCE = 60  # below this the page is reported as unreadable rather than guessed at
MIN_PAGE_WORDS = 5
POOR_CONFIDENCE = 85  # below this on average, many words are wrong (see scripts/evaluate_ocr.py)
LANGUAGE = "eng"


@dataclass(frozen=True)
class Page:
    lines: list[str]  # an empty string ends a paragraph
    confidence: float  # mean over words, 0 to 100
    blank: bool = False

    @property
    def readable(self) -> bool:
        return self.confidence >= MIN_PAGE_CONFIDENCE and sum(len(x.split()) for x in self.lines) >= MIN_PAGE_WORDS


BLANK = Page([], 0, blank=True)
UNREADABLE = Page([], 0)


def program() -> str | None:
    return shutil.which("tesseract", path=os.defpath)


def read(doc: pdfium.PdfDocument, numbers: Iterable[int]) -> dict[int, Page]:
    """Pages are drawn one at a time, because PDFium is not thread-safe, and recognised side by side."""
    command = program()
    assert command  # noqa: S101 - callers check
    workers = min(4, os.cpu_count() or 1)
    out: dict[int, Page] = {}
    numbers = list(numbers)
    with ThreadPoolExecutor(workers) as pool:
        for at in range(0, len(numbers), workers):  # in small groups, so few pictures are in memory
            group = numbers[at : at + workers]
            pictures = [_draw(doc[n]) for n in group]
            out.update(
                zip(group, pool.map(lambda p: _recognise(command, p) if p else BLANK, pictures), strict=True)
            )
    return out


def _draw(page: pdfium.PdfPage) -> bytes | None:
    """A greyscale picture in PGM format, or None if the page is one plain colour."""
    width, height = page.get_size()
    scale = min(DPI / 72, (MAX_PIXELS / max(1, width * height)) ** 0.5)
    pixels = page.render(scale=scale, grayscale=True).to_numpy().reshape(-1, round_up(width * scale))
    if np.ptp(pixels) < 40:
        return None
    return b"P5 %d %d 255\n" % (pixels.shape[1], pixels.shape[0]) + pixels.tobytes()


def round_up(x: float) -> int:
    return int(-(-x // 1))


def _recognise(command: str, picture: bytes) -> Page:
    try:
        done = subprocess.run(  # noqa: S603 - fixed command, no shell
            [command, "stdin", "stdout", "-l", LANGUAGE, "--psm", "1", "--dpi", str(DPI), "tsv"],
            input=picture,
            stdout=subprocess.PIPE,
            stderr=subprocess.DEVNULL,
            timeout=PAGE_SECONDS,
            env={"LANG": "C.UTF-8", "OMP_THREAD_LIMIT": "1"},
        )
    except subprocess.TimeoutExpired:
        return UNREADABLE
    return parse(done.stdout.decode("utf-8", errors="replace")) if done.returncode == 0 else UNREADABLE


def parse(tsv: str) -> Page:
    """Tesseract's table has a row per word, numbered by block, paragraph and line."""
    lines: dict[tuple[str, str, str], list[tuple[str, float]]] = {}
    for row in csv.DictReader(io.StringIO(tsv), delimiter="\t", quoting=csv.QUOTE_NONE):
        if row["level"] == "5" and (row["text"] or "").strip():
            key = (row["block_num"], row["par_num"], row["line_num"])
            lines.setdefault(key, []).append((row["text"], float(row["conf"])))
    out: list[str] = []
    scores: list[float] = []
    paragraph = None
    for (block, par, _), words in lines.items():
        if sum(c for _, c in words) / len(words) < MIN_LINE_CONFIDENCE:
            continue
        line = " ".join(w for w, _ in words)
        # Text that runs on into the next column is one paragraph.
        runs_on = out and out[-1][-1:].isalpha() and line[0].islower()
        if out and (block, par) != paragraph and not runs_on:
            out.append("")
        paragraph = (block, par)
        out.append(line)
        scores += [c for _, c in words]
    return Page(out, sum(scores) / len(scores) if scores else 0)
