"""Sentence vectors for the source library, and the search for sentences close in meaning.

Only openly licensed library text is stored as vectors. A manuscript's vectors exist in memory for the length of
its check: a vector can reveal part of the text it was made from.
"""

import logging
from collections.abc import Callable
from functools import cache

import numpy as np
from sqlalchemy import delete, func, insert, select, text
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.engines.similarity import embedding, paraphrase
from app.engines.similarity.paraphrase import Hit
from app.models import SourceDocument, SourceSentence
from app.services import sources

log = logging.getLogger(__name__)
Embed = Callable[[list[str]], np.ndarray]


@cache
def embedder() -> Embed | None:
    """None when the model has not been installed. Checks then run without paraphrase detection and say so."""
    folder = get_settings().embedding_model_path
    if not (folder / "model.onnx").is_file():
        log.warning("Paraphrase detection is off: no model in %s", folder)
        return None
    return embedding.load(folder)


def searchable(db: Session) -> int:
    return (
        db.scalar(
            select(func.count())
            .select_from(SourceDocument)
            .where(SourceDocument.organisation_id.is_(None), SourceDocument.embedding_model == embedding.MODEL)
        )
        or 0
    )


def index_next(db: Session, embed: Embed) -> bool:
    """Store the vectors of one source that has none. False when all are done. Safe to run several at once."""
    source = db.scalar(
        select(SourceDocument)
        .where(
            SourceDocument.organisation_id.is_(None),
            SourceDocument.embedding_model.is_distinct_from(embedding.MODEL),
        )
        .order_by(SourceDocument.id)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    if source is None:
        return False
    content = sources.load_text(db, source.id)
    ranges = paraphrase.sentences(content)
    db.execute(delete(SourceSentence).where(SourceSentence.source_id == source.id))
    if ranges:
        vectors = embed([content[a:b] for a, b in ranges])
        db.execute(
            insert(SourceSentence),
            [
                {"source_id": source.id, "position": i, "char_start": a, "char_end": b, "embedding": v}
                for i, ((a, b), v) in enumerate(zip(ranges, vectors, strict=True))
            ],
        )
    source.embedding_model = embedding.MODEL
    db.commit()
    return True


def nearest(db: Session, vectors: np.ndarray) -> list[list[Hit]]:
    """The closest library sentences to each vector, closest first."""
    db.execute(text("SET LOCAL hnsw.ef_search = 100"))
    rows = db.execute(
        text("""
            SELECT q.i, n.source_id, n.position, n.char_start, n.char_end, 1 - n.distance AS similarity
            FROM unnest(CAST(:vectors AS text[])) WITH ORDINALITY AS q(vector, i)
            CROSS JOIN LATERAL (
                SELECT s.*, s.embedding <=> CAST(q.vector AS halfvec(384)) AS distance
                FROM source_sentences s
                ORDER BY s.embedding <=> CAST(q.vector AS halfvec(384))
                LIMIT :neighbours
            ) n
            JOIN source_documents d ON d.id = n.source_id AND d.organisation_id IS NULL
            ORDER BY q.i, n.distance
        """),
        {
            "vectors": ["[" + ",".join(f"{x:.5f}" for x in v) + "]" for v in vectors],
            "neighbours": paraphrase.NEIGHBOURS,
        },
    )
    out: list[list[Hit]] = [[] for _ in vectors]
    for r in rows:
        out[r.i - 1].append(Hit(str(r.source_id), r.position, r.char_start, r.char_end, r.similarity))
    return out
