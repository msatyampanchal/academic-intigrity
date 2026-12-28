"""Paraphrase detection. Vectors here are made by hand, except in the last test, which uses the real model."""

import hashlib
import os
import subprocess
import sys
from pathlib import Path

import numpy as np
import pypdfium2 as pdfium
import pytest
from sqlalchemy import func, select

from app.engines.similarity import embedding
from app.engines.similarity.paraphrase import Hit, find
from app.integrations import model, pmc
from app.models import SourceSentence
from app.services import meaning, sources
from tests.test_analysis import check
from tests.test_engines import doc, words

REAL_MODEL = Path(__file__).parents[1] / "var" / "models" / model.NAME


def sentence(topic: int, seed: int) -> str:
    """Different words for every seed, but the same meaning (for `embed`) whenever the topic is the same."""
    a, b, c, d = words(4, seed)
    return f"Topic{topic} shows that the {a} and the {b} were found with a {c} in the {d}."


def embed(texts: list[str]) -> np.ndarray:
    out = []
    for text in texts:
        key = text.split()[0] if text.startswith("Topic") else text
        rng = np.random.default_rng(int(hashlib.sha256(key.encode()).hexdigest()[:8], 16))
        v = rng.normal(size=embedding.DIMENSIONS)
        out.append(v / np.linalg.norm(v))
    return np.array(out)


def hit(source: str, position: int, similarity: float) -> Hit:
    return Hit(source, position, position * 100, position * 100 + 90, similarity)


def run(hits: list[list[Hit]], text: str | None = None, known=()):
    text = text or " ".join(sentence(i, i) for i in range(len(hits)))
    return text, find(doc(text), lambda texts: hits[: len(texts)], list(known))


def test_one_very_close_sentence_is_reported_only_if_it_is_unusual():
    assert len(run([[hit("a", 0, 0.85)]])[1]) == 1
    assert run([[hit("a", 0, 0.79)]])[1] == []
    assert run([[hit(s, 0, 0.85) for s in "abc"]])[1] == []


def test_neighbours_close_to_the_same_place_are_one_passage():
    text, (p,) = run([[hit("a", 4, 0.72)], [hit("a", 5, 0.76)], [hit("b", 0, 0.75)]])
    assert text[p.char_start : p.char_end] == f"{sentence(0, 0)} {sentence(1, 1)}"
    assert (p.source_id, p.source_char_start, p.source_char_end) == ("a", 400, 590)
    assert p.similarity == pytest.approx(0.74)


def test_neighbours_far_apart_in_the_source_or_from_different_sources_are_not():
    assert run([[hit("a", 4, 0.75)], [hit("a", 30, 0.75)]])[1] == []
    assert run([[hit("a", 4, 0.75)], [hit("b", 5, 0.75)]])[1] == []
    assert run([[hit("a", 4, 0.75)], [hit("a", 4, 0.75)]])[1] == []  # one source sentence is not two


def test_copied_wording_supports_its_neighbour_but_is_not_reported_twice():
    first = len(sentence(0, 0))
    text, (p,) = run([[hit("a", 4, 0.99)], [hit("a", 5, 0.75)]], known=[(0, first)])
    assert text[p.char_start : p.char_end] == sentence(1, 1)


def test_declarations_and_references_are_skipped():
    document = doc("Methods", sentence(0, 0), "Funding", sentence(1, 1), "References", sentence(2, 2))
    seen = []
    find(document, lambda texts: seen.extend(texts) or [[] for _ in texts], [])
    assert seen == [sentence(0, 0)]


def add_source(db, name, *topics, seed=100):
    passage = " ".join(sentence(t, seed + i) for i, t in enumerate(topics))
    sources.store(
        db, "pmc", pmc.Article(name, name, [], None, None, "https://x.example", "CC BY", False, [passage])
    )
    db.commit()


@pytest.fixture
def library(db, monkeypatch):
    add_source(db, "PMC1.1", 1, 2, 3)
    add_source(db, "PMC2.1", 50, 51, seed=200)
    monkeypatch.setattr(meaning, "embedder", lambda: embed)
    while meaning.index_next(db, embed):
        pass


FILLER = " ".join(sentence(900 + i, 900 + i) for i in range(10))


def test_a_paraphrase_is_listed_but_never_counted(user, client, library):
    a = user()
    reworded = f"{sentence(1, 11)} {sentence(2, 12)}"
    m = a.upload(content=f"Methods\n\n{FILLER}\n\n{reworded}".encode()).json()
    job = check(a, m)
    r = a.get(f"/analysis/{job}/similarity").json()
    assert r["percent"] == 0 and r["matched_words"] == 0 and r["matches"] == []
    (p,) = r["paraphrases"]
    text = a.get(f"/manuscripts/{m['id']}/versions/{m['latest_version']['id']}/text").json()["text"]
    assert text[p["char_start"] : p["char_end"]] == reworded
    assert p["source"]["text"] == f"{sentence(1, 100)} {sentence(2, 101)}"
    assert p["section"] == "methods" and p["included"] and p["similarity"] == pytest.approx(1, abs=0.01)
    (s,) = r["sources"]
    assert (s["title"], s["matches"], s["paraphrases"], s["percent"]) == ("PMC1.1", 0, 1, 0)
    assert r["coverage"]["paraphrase"]["documents"] == 2 and r["hidden_matches"] == 0
    codes = {x["code"] for x in r["limitations"]}
    assert "paraphrase_uncertain" in codes and "reworded" not in codes

    out = a.get(f"/analysis/{job}/similarity", params={"sources": s["id"]}).json()
    assert not out["paraphrases"][0]["included"]

    report = a.post("/reports", json={"job_id": job}).json()
    pdf = client.get(a.post(f"/reports/{report['id']}/export").json()["url"]).content
    printed = "\n".join(p.get_textpage().get_text_bounded() for p in pdfium.PdfDocument(pdf))
    assert "Possible paraphrases" in printed and "not part of the percentage" in printed


def test_without_the_model_the_result_says_so(user, db):
    add_source(db, "PMC1.1", 1, 2, 3)
    a = user()
    m = a.upload(content=f"{FILLER} {sentence(1, 11)} {sentence(2, 12)}".encode()).json()
    r = a.get(f"/analysis/{check(a, m)}/similarity").json()
    assert r["paraphrases"] == [] and r["coverage"]["paraphrase"] is None
    assert "reworded" in {x["code"] for x in r["limitations"]}


def test_manuscript_vectors_are_not_stored(user, db, library):
    before = db.scalar(select(func.count()).select_from(SourceSentence))
    a = user()
    check(a, a.upload(content=f"{FILLER} {sentence(1, 11)}".encode()).json())
    assert db.scalar(select(func.count()).select_from(SourceSentence)) == before == 5


def test_indexing_can_be_repeated_and_positions_are_exact(db, library):
    assert not meaning.index_next(db, embed)
    row = db.scalars(select(SourceSentence).where(SourceSentence.position == 1)).first()
    content = sources.load_text(db, row.source_id)
    assert content[row.char_start : row.char_end].startswith("Topic")


def test_a_model_with_the_wrong_checksum_is_refused(tmp_path, monkeypatch):
    import io

    monkeypatch.setattr(model.urllib.request, "urlopen", lambda *a, **k: io.BytesIO(b"tampered"))
    with pytest.raises(SystemExit):
        model.fetch(tmp_path)
    assert list(tmp_path.iterdir()) == []


@pytest.mark.skipif(not (REAL_MODEL / "model.onnx").is_file(), reason="model not installed")
def test_real_model():
    a, b, c = embedding.Embedder(REAL_MODEL)(
        ["The trial enrolled 40 patients with asthma.", "Forty asthma patients took part.", "Banks raised rates."]
    )
    assert a @ a == pytest.approx(1, abs=1e-4)
    assert a @ b > 0.7 > 0.3 > a @ c


@pytest.mark.skipif(not (REAL_MODEL / "model.onnx").is_file(), reason="model not installed")
def test_the_model_library_does_not_report_usage(tmp_path):
    """Official ONNX Runtime packages create a device ID and contact Microsoft unless told not to."""
    env = {k: v for k, v in os.environ.items() if k != "ORT_DISABLE_TELEMETRY"}
    code = (
        "import sys; from pathlib import Path; from app.engines.similarity.embedding import Embedder; "
        "Embedder(Path(sys.argv[1]))(['A short sentence.'])"
    )
    subprocess.run(
        [sys.executable, "-c", code, str(REAL_MODEL)],
        env={**env, "HOME": str(tmp_path), "XDG_CACHE_HOME": str(tmp_path / "cache")},
        check=True,
    )
    assert [p for p in tmp_path.rglob("*") if p.is_file()] == []
