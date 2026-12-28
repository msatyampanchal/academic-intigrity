"""Downloads the sentence model and checks it. Uses only the standard library, so image builds can run it alone.

    python -m app.integrations.model var/models

all-MiniLM-L6-v2 in ONNX format, as published by the Chroma project. Apache 2.0.
"""

import hashlib
import io
import os
import sys
import tarfile
import urllib.request
from pathlib import Path

URL = "https://chroma-onnx-models.s3.amazonaws.com/all-MiniLM-L6-v2/onnx.tar.gz"
SHA256 = "913d7300ceae3b2dbc2c50d1de4baacab4be7b9380491c27fab7418616a16ec3"
NAME = "all-MiniLM-L6-v2"
FILES = ("model.onnx", "tokenizer.json")


def fetch(parent: Path) -> Path:
    folder = parent / NAME
    if all((folder / f).is_file() for f in FILES):
        return folder
    with urllib.request.urlopen(URL, timeout=120) as response:  # noqa: S310 - fixed https address
        data = response.read()
    if hashlib.sha256(data).hexdigest() != SHA256:
        raise SystemExit("The downloaded model does not have the expected checksum. Nothing was installed.")
    folder.mkdir(parents=True, exist_ok=True)
    with tarfile.open(fileobj=io.BytesIO(data)) as archive:
        for name in FILES:
            content = archive.extractfile(f"onnx/{name}")
            assert content  # noqa: S101 - the checksum fixes the contents
            partial = folder / f"{name}.partial"
            partial.write_bytes(content.read())
            os.replace(partial, folder / name)
    return folder


if __name__ == "__main__":
    print(fetch(Path(sys.argv[1])))
