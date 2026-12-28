"""The library of openly licensed text that manuscripts are compared with."""

import uuid
from collections.abc import Iterator
from concurrent.futures import ThreadPoolExecutor

from sqlalchemy import func, select, text
from sqlalchemy.orm import Session

from app.core.security import utcnow
from app.engines.similarity.engine import Source
from app.engines.similarity.text import fingerprints, tokenize
from app.integrations import pmc
from app.models import SourceDocument, SourcePassage

PROVIDERS = {"pmc": "PubMed Central Open Access"}
MAX_CANDIDATES = 300


def library(db: Session) -> list[dict]:
    """What is searched, for the coverage statement."""
    rows = db.execute(
        select(SourceDocument.provider, func.count(), func.max(SourceDocument.retrieved_at))
        .where(SourceDocument.organisation_id.is_(None))
        .group_by(SourceDocument.provider)
        .order_by(SourceDocument.provider)
    )
    return [
        {"provider": PROVIDERS.get(provider, provider), "documents": n, "updated_at": updated}
        for provider, n, updated in rows
    ]


def find_candidates(db: Session, words: list[str]) -> tuple[list[uuid.UUID], bool]:
    """Library documents sharing a fingerprint, and whether the list was cut short.

    Wording found in few sources ranks above wording found in many, so boilerplate cannot crowd out a real source.
    """
    hashes = list(fingerprints(words))
    if not hashes:
        return [], False
    rows = db.execute(
        text("""
            WITH hits AS (
                -- One index lookup per fingerprint. Testing whole arrays with && is far slower.
                SELECT DISTINCT p.source_id, wanted.hash
                FROM unnest(CAST(:hashes AS bigint[])) AS wanted(hash)
                JOIN source_passages p ON p.fingerprints @> ARRAY[wanted.hash]
                JOIN source_documents d ON d.id = p.source_id AND d.organisation_id IS NULL
            ),
            rarity AS (SELECT hash, 1.0 / count(*) AS weight FROM hits GROUP BY hash)
            SELECT source_id FROM hits JOIN rarity USING (hash)
            GROUP BY source_id
            ORDER BY sum(weight) DESC, source_id
            LIMIT :limit
        """),
        {"hashes": hashes, "limit": MAX_CANDIDATES + 1},
    )
    ids = [r.source_id for r in rows]
    return ids[:MAX_CANDIDATES], len(ids) > MAX_CANDIDATES


def load_text(db: Session, source_id: uuid.UUID) -> str:
    """A source's full text. Match positions refer to exactly this string."""
    return "\n\n".join(
        db.scalars(
            select(SourcePassage.content)
            .where(SourcePassage.source_id == source_id)
            .order_by(SourcePassage.position)
        )
    )


def stream(db: Session, ids: list[uuid.UUID]) -> Iterator[Source]:
    for source_id in ids:
        yield Source(str(source_id), load_text(db, source_id))


def store(db: Session, provider: str, article: pmc.Article) -> None:
    source = SourceDocument(
        id=uuid.uuid4(),
        provider=provider,
        external_id=article.external_id,
        title=article.title,
        authors=article.authors,
        published_on=article.published_on,
        doi=article.doi,
        url=article.url,
        licence=article.licence,
        retrieved_at=utcnow(),
        is_retracted=article.is_retracted,
    )
    db.add(source)
    db.flush()
    db.add_all(
        SourcePassage(
            source_id=source.id,
            position=i,
            content=passage,
            fingerprints=sorted(fingerprints([t.norm for t in tokenize(passage)])),
        )
        for i, passage in enumerate(article.passages)
    )


def ingest_pmc(db: Session, ids: list[str]) -> dict[str, int]:
    """Add articles whose licence allows it. Safe to repeat: a stored version is never changed."""
    known = set(
        db.scalars(
            select(SourceDocument.external_id).where(
                SourceDocument.provider == "pmc", SourceDocument.external_id.in_(ids)
            )
        )
    )
    counts = {"added": 0, "already_stored": len(known), "licence_or_no_text": 0, "failed": 0}

    def load(article_id: str) -> pmc.Article | None | Exception:
        try:
            return pmc.load(article_id)
        except Exception as exc:  # one broken article must not stop a long import
            return exc

    with ThreadPoolExecutor(12) as pool:
        for article in pool.map(load, [i for i in dict.fromkeys(ids) if i not in known]):
            if isinstance(article, Exception):
                counts["failed"] += 1
            elif article is None:
                counts["licence_or_no_text"] += 1
            else:
                store(db, "pmc", article)
                db.commit()
                counts["added"] += 1
    return counts
