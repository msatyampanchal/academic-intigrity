"""Text extraction in a separate, limited process.

Parsers are the part of the platform most exposed to hostile files. The child gets the file on
stdin and nothing else: no environment (so no keys or database address), and hard limits on
memory, processor time, open files and written files.
"""

import subprocess
import sys
from pathlib import Path

from app.engines.document import ExtractedDocument

TIMEOUT = 1200  # a long scan; parsing itself is limited to 170 seconds of processor time
BACKEND = Path(__file__).resolve().parents[3]


class ExtractionFailed(Exception):
    """`code` is stable and safe to show: no_text, unreadable, timed_out."""

    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def extract(data: bytes, fmt: str) -> ExtractedDocument:
    try:
        done = subprocess.run(  # noqa: S603 - fixed command, no shell
            [sys.executable, "-m", "app.engines.extraction", fmt],
            input=data,
            capture_output=True,
            timeout=TIMEOUT,
            cwd=BACKEND,
            env={"LANG": "C.UTF-8", "PYTHONDONTWRITEBYTECODE": "1"},
        )
    except subprocess.TimeoutExpired:
        raise ExtractionFailed("timed_out") from None
    if done.returncode == 3:
        raise ExtractionFailed("no_text")
    if done.returncode != 0:
        raise ExtractionFailed("unreadable")  # stderr can quote the manuscript, so it is not logged
    return ExtractedDocument.from_json(done.stdout)
