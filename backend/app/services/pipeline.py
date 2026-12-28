"""What the workers do with a manuscript: extract its text, then run an engine on it."""

import logging
import uuid
from collections.abc import Iterator
from datetime import timedelta

from celery.exceptions import SoftTimeLimitExceeded
from sqlalchemy import delete, func, select, text, update
from sqlalchemy.orm import Session

from app.core.db import get_engine
from app.core.security import utcnow
from app.engines.document import ExtractedDocument
from app.engines.extraction import ExtractionFailed, extract
from app.engines.similarity import embedding, engine, paraphrase
from app.engines.similarity.engine import Cancelled, Source
from app.engines.similarity.text import tokenize
from app.integrations.storage import get_storage
from app.models import AnalysisJob, AnalysisResult, Manuscript, ManuscriptVersion, Notification, SimilarityMatch
from app.models.enums import ExtractionStatus, JobStatus, MatchClassification, ResultOutcome
from app.services import meaning, sources
from app.services.files import count_words

log = logging.getLogger(__name__)

MAX_ATTEMPTS = 3
MAX_OWN_MANUSCRIPTS = 50
FINISHED = (JobStatus.completed, JobStatus.failed, JobStatus.cancelled)


class Gone(Exception):
    """The manuscript was deleted while work was under way."""


def text_key(version: ManuscriptVersion) -> str:
    return f"{version.organisation_id}/{version.manuscript_id}/{version.id}.text"


def read_document(version: ManuscriptVersion) -> ExtractedDocument:
    return ExtractedDocument.from_json(get_storage().get(text_key(version)))


def _live_version(db: Session, version_id: uuid.UUID, *, lock: bool = False) -> ManuscriptVersion:
    stmt = (
        select(ManuscriptVersion)
        .join(Manuscript)
        .where(
            ManuscriptVersion.id == version_id,
            ManuscriptVersion.storage_key.is_not(None),
            Manuscript.deleted_at.is_(None),
        )
    )
    # A share lock on the manuscript makes a deletion wait, so it always sees what we wrote.
    version = db.scalar(stmt.with_for_update(read=True, of=Manuscript) if lock else stmt)
    if version is None:
        raise Gone
    return version


def ensure_extracted(db: Session, version_id: uuid.UUID) -> ExtractedDocument:
    """Read a version's text once. A check started while a long scan is being read waits for that result."""
    version = _live_version(db, version_id)
    if version.extraction_status is ExtractionStatus.completed:
        return read_document(version)
    with get_engine().connect().execution_options(isolation_level="AUTOCOMMIT") as lock:
        lock.execute(text("SELECT pg_advisory_lock(hashtextextended(:k, 1))"), {"k": str(version_id)})
        try:
            db.rollback()  # see what the other worker stored
            return _extract(db, version_id)
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(hashtextextended(:k, 1))"), {"k": str(version_id)})


def _extract(db: Session, version_id: uuid.UUID) -> ExtractedDocument:
    version = _live_version(db, version_id)
    if version.extraction_status is ExtractionStatus.completed:
        return read_document(version)
    assert version.storage_key  # noqa: S101 - _live_version requires it
    try:
        document = extract(get_storage().get(version.storage_key), version.format.value)
    except ExtractionFailed as exc:
        version.extraction_status = ExtractionStatus.failed
        version.extraction_error = exc.code
        db.commit()
        raise
    db.rollback()  # end the read transaction before locking
    version = _live_version(db, version_id, lock=True)
    get_storage().put(text_key(version), document.to_json())
    version.extraction_status = ExtractionStatus.completed
    version.extraction_error = None
    version.extraction_warnings = document.warnings
    version.word_count = count_words(document.text)
    version.language = document.language
    db.commit()
    return document


def run_analysis(db: Session, job_id: uuid.UUID) -> None:
    """Run a job once, even if the queue delivers it twice at the same moment."""
    with get_engine().connect() as lock:
        if not lock.scalar(text("SELECT pg_try_advisory_lock(hashtextextended(:k, 0))"), {"k": str(job_id)}):
            return
        try:
            _run(db, job_id)
        finally:
            lock.execute(text("SELECT pg_advisory_unlock(hashtextextended(:k, 0))"), {"k": str(job_id)})


def _run(db: Session, job_id: uuid.UUID) -> None:
    job = db.get(AnalysisJob, job_id, populate_existing=True)
    if job is None or job.status in FINISHED:
        return
    if job.attempts >= MAX_ATTEMPTS:
        return _finish(db, job_id, JobStatus.failed, "worker_lost")
    job.attempts += 1
    job.started_at = utcnow()
    job.error_code = None
    try:
        _stage(db, job, JobStatus.extracting)
        document = ensure_extracted(db, job.version_id)
        _stage(db, job, JobStatus.analysing_similarity)
        _similarity(db, job, document)
        _finish(db, job_id, JobStatus.completed)
    except Cancelled:
        _finish(db, job_id, JobStatus.cancelled)
    except Gone:
        _finish(db, job_id, JobStatus.cancelled, "manuscript_deleted")
    except ExtractionFailed as exc:
        _finish(db, job_id, JobStatus.failed, exc.code)
    except SoftTimeLimitExceeded:
        _finish(db, job_id, JobStatus.failed, "timed_out")
    except Exception as exc:
        # The type only: messages from parsers and the database can quote the manuscript.
        log.error("analysis %s failed: %s", job_id, type(exc).__name__)  # noqa: TRY400
        _finish(db, job_id, JobStatus.failed, "internal_error")


def _cancel_requested(db: Session, job_id: uuid.UUID) -> bool:
    return db.scalar(select(AnalysisJob.cancel_requested_at).where(AnalysisJob.id == job_id)) is not None


def _stage(db: Session, job: AnalysisJob, status: JobStatus) -> None:
    job.status = status
    db.commit()
    if _cancel_requested(db, job.id):
        raise Cancelled


def _finish(db: Session, job_id: uuid.UUID, status: JobStatus, error: str | None = None) -> None:
    db.rollback()
    job = db.get(AnalysisJob, job_id, populate_existing=True)
    if job is None:
        return  # removed together with the manuscript
    job.status, job.error_code, job.finished_at = status, error, utcnow()
    if status is not JobStatus.cancelled:
        version = db.get(ManuscriptVersion, job.version_id)
        assert version is not None  # noqa: S101 - foreign key
        done = status is JobStatus.completed
        db.add(
            Notification(
                user_id=job.requested_by_id,
                kind="analysis",
                title="Similarity check finished" if done else "Similarity check could not be completed",
                link=f"/manuscripts/{version.manuscript_id}/similarity",
            )
        )
    db.commit()


def _own_sources(db: Session, version: ManuscriptVersion, limitations: set[str]) -> Iterator[Source]:
    """The latest version of the same author's other manuscripts in the same workspace."""
    owner = select(Manuscript.owner_id).where(Manuscript.id == version.manuscript_id).scalar_subquery()
    newest = (
        select(func.max(ManuscriptVersion.version_number))
        .where(ManuscriptVersion.manuscript_id == Manuscript.id)
        .correlate(Manuscript)
        .scalar_subquery()
    )
    ids = list(
        db.scalars(
            select(ManuscriptVersion.id)
            .join(Manuscript)
            .where(
                Manuscript.organisation_id == version.organisation_id,
                Manuscript.owner_id == owner,
                Manuscript.id != version.manuscript_id,
                Manuscript.deleted_at.is_(None),
                ManuscriptVersion.version_number == newest,
            )
            .order_by(Manuscript.updated_at.desc())
            .limit(MAX_OWN_MANUSCRIPTS + 1)
        )
    )
    if len(ids) > MAX_OWN_MANUSCRIPTS:
        limitations.add("own_manuscripts_cut")
    for version_id in ids[:MAX_OWN_MANUSCRIPTS]:
        try:
            yield Source(str(version_id), ensure_extracted(db, version_id).text)
        except ExtractionFailed:
            limitations.add("own_manuscript_unreadable")
        except Gone:
            continue


def _similarity(db: Session, job: AnalysisJob, document: ExtractedDocument) -> None:
    version = _live_version(db, job.version_id)
    limitations = {"library_only", "reworded", "citation_nearby"}
    limitations |= {w.partition(":")[0] for w in document.warnings}
    if not any(s.kind == "references" for s in document.sections):
        limitations.add("no_reference_list")
    if document.language != "en":
        limitations.add("language")
    library = sources.library(db)
    candidate_ids, cut = sources.find_candidates(db, [t.norm for t in tokenize(document.text)])
    if cut:
        limitations.add("candidates_cut")
    counts = {"library": 0, "own": 0}

    def compared() -> Iterator[Source]:
        for source in sources.stream(db, candidate_ids):
            counts["library"] += 1
            yield source
        if job.options.get("compare_own"):
            for source in _own_sources(db, version, limitations):
                counts["own"] += 1
                yield source

    job_id = job.id
    result = engine.compare(document, compared(), lambda: _cancel_requested(db, job_id))
    reworded, meaning_coverage = _paraphrases(db, document, result)
    if meaning_coverage:
        limitations = limitations - {"reworded"} | {"paraphrase_uncertain"}
        if job.options.get("compare_own"):
            limitations.add("paraphrase_library_only")
    if _cancel_requested(db, job_id):
        raise engine.Cancelled
    outcome = ResultOutcome.conclusive
    if not library and not counts["own"]:
        outcome = ResultOutcome.unavailable
        limitations.add("no_sources")
    elif result.word_count < engine.MIN_DOCUMENT_WORDS:
        outcome = ResultOutcome.inconclusive
        limitations.add("too_short")

    db.rollback()
    _live_version(db, job.version_id, lock=True)
    db.execute(delete(AnalysisResult).where(AnalysisResult.job_id == job_id))
    row = AnalysisResult(
        id=uuid.uuid4(),
        organisation_id=job.organisation_id,
        job_id=job_id,
        outcome=outcome,
        engine=engine.NAME,
        engine_version=engine.VERSION,
        summary={"words": result.word_count, "parts": result.parts},
        limitations=sorted(limitations),
        coverage={
            "library": [{**p, "updated_at": p["updated_at"].isoformat()} for p in library],
            "library_compared": counts["library"],
            "own_requested": bool(job.options.get("compare_own")),
            "own_compared": counts["own"],
            "paraphrase": meaning_coverage,
        },
    )
    db.add(row)
    db.flush()
    if outcome is ResultOutcome.conclusive:
        library_ids = {str(i) for i in candidate_ids}
        db.add_all(_match_row(job.organisation_id, row.id, f, library_ids) for f in result.findings)
        db.add_all(_paraphrase_row(job.organisation_id, row.id, p) for p in reworded)
    db.commit()


def _paraphrases(
    db: Session, document: ExtractedDocument, result: engine.Result
) -> tuple[list[paraphrase.Paraphrase], dict | None]:
    """Findings and what was searched, or None if paraphrase detection could not run."""
    embed = meaning.embedder()
    documents = meaning.searchable(db)
    if (
        embed is None
        or not documents
        or document.language != "en"
        or result.word_count < engine.MIN_DOCUMENT_WORDS
    ):
        return [], None
    found = paraphrase.find(
        document,
        lambda texts: meaning.nearest(db, embed(texts)),
        [(f.char_start, f.char_end) for f in result.findings],
    )
    return found, {"documents": documents, "model": embedding.MODEL, "engine_version": paraphrase.VERSION}


def _paraphrase_row(organisation_id: uuid.UUID, result_id: uuid.UUID, p: paraphrase.Paraphrase) -> SimilarityMatch:
    return SimilarityMatch(
        organisation_id=organisation_id,
        result_id=result_id,
        source_id=uuid.UUID(p.source_id),
        classification=MatchClassification.potential_paraphrase,
        char_start=p.char_start,
        char_end=p.char_end,
        source_char_start=p.source_char_start,
        source_char_end=p.source_char_end,
        runs=[],
        matched_words=p.words,
        strength=round(min(p.similarity, 1), 4),
        is_cited=p.cited,
        is_quoted=p.quoted,
        is_common=False,
    )


def _match_row(
    organisation_id: uuid.UUID, result_id: uuid.UUID, f: engine.Finding, library_ids: set[str]
) -> SimilarityMatch:
    from_library = f.source_id in library_ids
    return SimilarityMatch(
        organisation_id=organisation_id,
        result_id=result_id,
        source_id=uuid.UUID(f.source_id) if from_library else None,
        source_version_id=None if from_library else uuid.UUID(f.source_id),
        classification=MatchClassification.exact if f.match.strength == 1 else MatchClassification.near_exact,
        char_start=f.char_start,
        char_end=f.char_end,
        source_char_start=f.source_char_start,
        source_char_end=f.source_char_end,
        runs=[[r.start, r.source_start, r.length] for r in f.match.runs],
        matched_words=f.match.words,
        strength=round(f.match.strength, 4),
        is_cited=f.cited,
        is_quoted=f.quoted,
        is_common=f.common,
    )


def stalled(db: Session) -> tuple[list[uuid.UUID], list[uuid.UUID]]:
    """Text never extracted, and jobs that stopped moving, after longer than either can take."""
    before = utcnow() - timedelta(minutes=45)
    versions = db.scalars(
        select(ManuscriptVersion.id)
        .join(Manuscript)
        .where(
            ManuscriptVersion.extraction_status == ExtractionStatus.pending,
            ManuscriptVersion.created_at < before,
            ManuscriptVersion.storage_key.is_not(None),
            Manuscript.deleted_at.is_(None),
        )
        .order_by(ManuscriptVersion.created_at)
        .limit(200)
    )
    jobs = db.scalars(
        select(AnalysisJob.id)
        .where(AnalysisJob.status.not_in(FINISHED), AnalysisJob.updated_at < before)
        .order_by(AnalysisJob.created_at)
        .limit(200)
    )
    return list(versions), list(jobs)


def cancel_overdue(db: Session, job_id: uuid.UUID) -> None:
    """Cancel a job no worker has started, without waiting for one."""
    db.execute(
        update(AnalysisJob)
        .where(AnalysisJob.id == job_id, AnalysisJob.status == JobStatus.uploaded)
        .values(status=JobStatus.cancelled, finished_at=utcnow())
    )
