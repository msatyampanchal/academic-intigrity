"""Turns sentences into vectors whose cosine similarity reflects closeness in meaning.

The model runs locally. No text leaves the machine.
"""

import os
from functools import cache
from pathlib import Path

import numpy as np

# The official ONNX Runtime packages report usage to Microsoft unless this is set before the library loads.
os.environ["ORT_DISABLE_TELEMETRY"] = "1"

import onnxruntime  # noqa: E402
from tokenizers import Padding, Tokenizer, Truncation  # noqa: E402

MODEL = "all-MiniLM-L6-v2"
DIMENSIONS = 384
MAX_TOKENS = 256
BATCH = 64


class Embedder:
    def __init__(self, folder: Path, threads: int = 0):
        tokenizer = Tokenizer.from_file(str(folder / "tokenizer.json"))
        tokenizer.truncation = Truncation(max_length=MAX_TOKENS)
        tokenizer.padding = Padding()  # to the longest text in each batch
        self.tokenizer = tokenizer.compile()
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = threads
        self.session = onnxruntime.InferenceSession(
            str(folder / "model.onnx"), options, providers=["CPUExecutionProvider"]
        )

    def __call__(self, texts: list[str]) -> np.ndarray:
        """One unit-length row per text, so a dot product is the cosine similarity."""
        out = np.zeros((len(texts), DIMENSIONS), np.float32)
        order = sorted(range(len(texts)), key=lambda i: len(texts[i]))  # similar lengths together: less padding
        for at in range(0, len(order), BATCH):
            chosen = order[at : at + BATCH]
            encoded = self.tokenizer.encode_batch([texts[i] for i in chosen])
            ids = np.array([e.ids for e in encoded], np.int64)
            mask = np.array([e.attention_mask for e in encoded], np.int64)
            hidden = self.session.run(
                None, {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
            )[0]
            weight = mask[..., None].astype(np.float32)
            mean = (hidden * weight).sum(1) / weight.sum(1)
            out[chosen] = mean / np.linalg.norm(mean, axis=1, keepdims=True)
        return out


@cache
def load(folder: Path) -> Embedder:
    return Embedder(folder)
