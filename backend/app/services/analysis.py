"""Starting, following and reading analyses."""

import uuid
from bisect import bisect_right

from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.deps import Workspace
from app.core import ratelimit
from app.core.audit import audit
from app.core.errors import AppError, forbidden, not_found
from app.core.permissions import P
from app.core.security import utcnow
from app.engines.document import ExtractedDocument
from app.engines.extraction import ocr
from app.engines.similarity import score
from app.engines.similarity.score import Exclusions, Scorable
from app.engines.similarity.text import tokenize
from app.integrations.storage import ObjectMissing
from app.models import AnalysisJob, AnalysisResult, Manuscript, ManuscriptVersion, SimilarityMatch, SourceDocument
from app.models.enums import AnalysisType, ExtractionStatus, JobStatus, MatchClassification, ResultOutcome
from app.schemas.analysis import (
    CoverageOut,
    ExcerptOut,
    JobOut,
    LimitationOut,
    MatchOut,
    ParaphraseOut,
    SectionOut,
    SimilarityOut,
    SourceOut,
)
from app.services import pipeline, sources
from app.services.manuscripts import visible_to
from app.workers.tasks import dispatch, run_analysis

LIMITATIONS = {
    "library_only": "Only the sources listed under coverage were compared. A low figure does not show that the text "
    "is original.",
    "reworded": "Wording that is identical or lightly edited is detected. Paraphrased and translated text usually is "
    "not.",
    "paraphrase_uncertain": "Reworded passages are found by a language model. It misses some, and it also flags "
    "unrelated text about the same subject. They are not part of the percentage. Read each one.",
    "paraphrase_library_only": "Reworded passages are looked for in the source library only, not in the author's other "
    "manuscripts.",
    "citation_nearby": "“Citation nearby” means a citation appears in the same sentence. It does not confirm that it "
    "refers to the matched source.",
    "no_reference_list": "No reference list was recognised, so references are counted as ordinary text.",
    "language": "The text is not recognised as English. Most of the library is in English.",
    "candidates_cut": f"More than {sources.MAX_CANDIDATES} sources shared wording. Only the closest were compared.",
    "text_recognition": "At least one page is a scan, read by text recognition set up for English. It makes mistakes, "
    "above all in columns, formulas, tables and names, so shared wording can be missed and the figure can be too low.",
    "poor_scan": "The scan is of poor quality and many words were probably misread. Do not rely on the figure.",
    "scan_text_layer": "Some pages are scans whose text was added by other software. Its accuracy is not known.",
    "scan_too_long": f"Only the first {ocr.MAX_PAGES} scanned pages were read. The rest were not checked.",
    "pages_without_text": "Some pages have no readable text. They were not checked.",
    "tracked_changes": "The document contains tracked changes. Deleted text was ignored.",
    "included_files_missing": "The LaTeX source includes other files that were not uploaded and were not checked.",
    "own_manuscripts_cut": f"Only your {pipeline.MAX_OWN_MANUSCRIPTS} most recent manuscripts were compared.",
    "own_manuscript_unreadable": "Text could not be read from at least one of your other manuscripts.",
    "too_short": "The text is too short for a meaningful percentage.",
    "no_sources": "There was nothing to compare with, so no percentage can be given.",
}
CONTEXT = 160  # characters shown on either side of a source passage


def get_version(db: Session, ws: Workspace, version_id: uuid.UUID) -> tuple[ManuscriptVersion, Manuscript]:
    row = db.execute(
        select(ManuscriptVersion, Manuscript)
        .join(Manuscript)
        .where(ManuscriptVersion.id == version_id, visible_to(ws))
    ).first()
    if row is None:
        raise not_found("Version")
    return row[0], row[1]


def get_job(db: Session, ws: Workspace, job_id: uuid.UUID, *, lock: bool = False) -> AnalysisJob:
    stmt = (
        select(AnalysisJob)
        .join(ManuscriptVersion, ManuscriptVersion.id == AnalysisJob.version_id)
        .join(Manuscript, Manuscript.id == ManuscriptVersion.manuscript_id)
        .where(AnalysisJob.id == job_id, visible_to(ws))
        .execution_options(populate_existing=True)
    )
    job = db.scalar(stmt.with_for_update(of=AnalysisJob) if lock else stmt)
    if job is None:
        raise not_found("Analysis")
    return job


def job_out(db: Session, job: AnalysisJob) -> JobOut:
    outcome = db.scalar(select(AnalysisResult.outcome).where(AnalysisResult.job_id == job.id))
    return JobOut(
        **{
            k: getattr(job, k)
            for k in ("id", "version_id", "analysis_type", "status", "error_code", "attempts", "created_at")
        },
        finished_at=job.finished_at,
        compare_own=bool(job.options.get("compare_own")),
        outcome=outcome if job.status is JobStatus.completed else None,
    )


def list_jobs(db: Session, ws: Workspace, manuscript_id: uuid.UUID) -> list[JobOut]:
    if db.scalar(select(Manuscript.id).where(Manuscript.id == manuscript_id, visible_to(ws))) is None:
        raise not_found("Manuscript")
    jobs = db.scalars(
        select(AnalysisJob)
        .join(ManuscriptVersion, ManuscriptVersion.id == AnalysisJob.version_id)
        .where(ManuscriptVersion.manuscript_id == manuscript_id)
        .order_by(AnalysisJob.created_at.desc())
        .limit(50)
    )
    return [job_out(db, j) for j in jobs]


def start_similarity(
    db: Session, ws: Workspace, version_id: uuid.UUID, compare_own: bool, idempotency_key: str
) -> JobOut:
    version, manuscript = get_version(db, ws, version_id)
    if compare_own and manuscript.owner_id != ws.user.id and not ws.can(P.manuscripts_read_all):
        # Otherwise a reviewer would learn about the author's other manuscripts.
        raise forbidden("Only the author or an editor can compare with the author's other manuscripts.")
    # The key belongs to the caller, so two people's keys cannot collide.
    key = f"{ws.user.id}:{idempotency_key}"
    same_key = select(AnalysisJob).where(
        AnalysisJob.organisation_id == ws.organisation.id, AnalysisJob.idempotency_key == key
    )
    if existing := db.scalar(same_key):
        return job_out(db, existing)
    ratelimit.hit(f"analysis:{ws.user.id}", 30, 3600)
    running = db.scalar(
        select(AnalysisJob.id).where(
            AnalysisJob.version_id == version.id,
            AnalysisJob.analysis_type == AnalysisType.similarity,
            AnalysisJob.status.not_in(pipeline.FINISHED),
        )
    )
    if running:
        raise AppError(409, "analysis_running", "This version is already being checked.", {"job_id": str(running)})
    job = AnalysisJob(
        id=uuid.uuid4(),
        organisation_id=ws.organisation.id,
        version_id=version.id,
        requested_by_id=ws.user.id,
        analysis_type=AnalysisType.similarity,
        status=JobStatus.uploaded,
        options={"compare_own": compare_own},
        idempotency_key=key,
    )
    db.add(job)
    _audit(db, ws, "analysis.started", manuscript.id, version.version_number)
    try:
        db.commit()
    except IntegrityError:  # the same click arrived twice at once
        db.rollback()
        if existing := db.scalar(same_key):
            return job_out(db, existing)
        raise
    dispatch(run_analysis, str(job.id))
    return job_out(db, get_job(db, ws, job.id))


def _audit(db: Session, ws: Workspace, action: str, manuscript_id: uuid.UUID, version: int) -> None:
    audit(
        db,
        action,
        actor_id=ws.user.id,
        organisation_id=ws.organisation.id,
        target=("manuscript", manuscript_id),
        ip=ws.ip,
        type="similarity",
        version=version,
    )


def cancel(db: Session, ws: Workspace, job_id: uuid.UUID) -> JobOut:
    job = _controllable(db, ws, job_id)
    if job.status in pipeline.FINISHED:
        raise AppError(409, "analysis_finished", "This check has already finished.")
    job.cancel_requested_at = utcnow()
    db.flush()
    pipeline.cancel_overdue(db, job.id)
    db.commit()
    return job_out(db, get_job(db, ws, job_id))


def retry(db: Session, ws: Workspace, job_id: uuid.UUID) -> JobOut:
    job = _controllable(db, ws, job_id)
    if job.status not in (JobStatus.failed, JobStatus.cancelled):
        raise AppError(409, "analysis_not_failed", "Only a failed or cancelled check can be run again.")
    ratelimit.hit(f"analysis:{ws.user.id}", 30, 3600)
    job.status, job.attempts = JobStatus.uploaded, 0
    job.error_code = job.cancel_requested_at = job.finished_at = None
    db.commit()
    dispatch(run_analysis, str(job.id))
    return job_out(db, get_job(db, ws, job_id))


def _controllable(db: Session, ws: Workspace, job_id: uuid.UUID) -> AnalysisJob:
    job = get_job(db, ws, job_id, lock=True)
    _, manuscript = get_version(db, ws, job.version_id)
    if ws.user.id not in (job.requested_by_id, manuscript.owner_id):
        raise forbidden("Only the person who started this check, or the author, can change it.")
    return job


def read_text(
    db: Session, ws: Workspace, version_id: uuid.UUID, manuscript_id: uuid.UUID | None = None
) -> ExtractedDocument:
    version, manuscript = get_version(db, ws, version_id)
    if manuscript_id not in (None, manuscript.id):
        raise not_found("Version")
    if version.extraction_status is ExtractionStatus.failed:
        raise AppError(422, version.extraction_error or "unreadable", "Text could not be read from this file.")
    if version.extraction_status is ExtractionStatus.pending:
        raise AppError(409, "text_not_ready", "The text is still being read. Try again in a moment.")
    try:
        return pipeline.read_document(version)
    except ObjectMissing:
        raise not_found("Version") from None


def similarity(db: Session, ws: Workspace, job_id: uuid.UUID, ex: Exclusions) -> SimilarityOut:
    """The stored matches with the reader's exclusions applied. Reading never changes the result."""
    job = get_job(db, ws, job_id)
    result = db.scalar(select(AnalysisResult).where(AnalysisResult.job_id == job.id))
    if job.status is not JobStatus.completed or result is None:
        raise AppError(409, "analysis_not_ready", "This check has no result yet.")
    rows = list(
        db.scalars(
            select(SimilarityMatch)
            .where(SimilarityMatch.result_id == result.id)
            .order_by(SimilarityMatch.char_start, SimilarityMatch.matched_words.desc())
        )
    )
    described, texts = _describe_sources(db, ws, rows)
    shown = [r for r in rows if _source_key(r) in described]
    parts, total = result.summary["parts"], result.summary["words"]
    scorable = {r.id: _scorable(r) for r in shown}
    reworded = [r for r in shown if r.classification is MatchClassification.potential_paraphrase]
    shown = [r for r in shown if r.classification is not MatchClassification.potential_paraphrase]
    everything = [scorable[r.id] for r in shown]
    in_scope = score.words_in_scope(total, parts, ex)
    covered = score.covered(everything, parts, ex)

    def percent(words: int, of: int) -> float:
        return round(100 * words / of, 1) if of else 0.0

    document = read_text(db, ws, job.version_id) if rows else None
    matches = _matches(document, shown, scorable, texts, parts, ex) if document else []
    paraphrases = _paraphrases(document, reworded, scorable, texts, ex) if document else []
    out_sources = []
    for key, info in described.items():
        mine = [scorable[r.id] for r in shown if _source_key(r) == key]
        words = score.size(score.covered(mine, parts, ex))
        out_sources.append(
            SourceOut(
                **info,
                id=key,
                matches=sum(m.included and m.source_id == key for m in matches),
                paraphrases=sum(p.included and p.source_id == key for p in paraphrases),
                words=words,
                percent=percent(words, in_scope),
                excluded=key in ex.sources,
            )
        )
    conclusive = result.outcome is ResultOutcome.conclusive
    return SimilarityOut(
        job=job_out(db, job),
        outcome=result.outcome,
        engine=result.engine,
        engine_version=result.engine_version,
        percent=percent(score.size(covered), in_scope) if conclusive else None,
        percent_before_exclusions=percent(score.size(score.covered(everything, parts, Exclusions())), total)
        if conclusive
        else None,
        matched_words=score.size(covered),
        words_in_scope=in_scope,
        total_words=total,
        sources=sorted(out_sources, key=lambda s: (-s.words, s.title)),
        matches=matches,
        paraphrases=paraphrases,
        hidden_matches=len(rows) - len(shown) - len(reworded),
        sections=_section_figures(parts, covered, ex, percent),
        coverage=CoverageOut.model_validate(result.coverage),
        limitations=[LimitationOut(code=c, text=LIMITATIONS[c]) for c in LIMITATIONS if c in result.limitations],
    )


def _source_key(row: SimilarityMatch) -> str:
    return str(row.source_id or row.source_version_id)


def _scorable(row: SimilarityMatch) -> Scorable:
    return Scorable(
        source=_source_key(row),
        runs=tuple((start, start + n) for start, _, n in row.runs),
        words=row.matched_words,
        quoted=row.is_quoted,
        cited=row.is_cited,
        common=row.is_common,
    )


def _describe_sources(
    db: Session, ws: Workspace, rows: list[SimilarityMatch]
) -> tuple[dict[str, dict], dict[str, str]]:
    """Leaves out manuscripts the reader may not open, and ones deleted since."""
    described: dict[str, dict] = {}
    texts: dict[str, str] = {}
    for s in db.scalars(select(SourceDocument).where(SourceDocument.id.in_({r.source_id for r in rows}))):
        texts[str(s.id)] = sources.load_text(db, s.id)
        described[str(s.id)] = {
            "kind": "library",
            "provider": sources.PROVIDERS.get(s.provider, s.provider),
            "manuscript_id": None,
            **{
                k: getattr(s, k)
                for k in (
                    "title",
                    "authors",
                    "published_on",
                    "doi",
                    "url",
                    "licence",
                    "retrieved_at",
                    "is_retracted",
                )
            },
        }
    own = db.execute(
        select(ManuscriptVersion, Manuscript)
        .join(Manuscript)
        .where(ManuscriptVersion.id.in_({r.source_version_id for r in rows}), visible_to(ws))
    )
    for version, manuscript in own:
        try:
            texts[str(version.id)] = pipeline.read_document(version).text
        except ObjectMissing:
            continue
        described[str(version.id)] = {
            "kind": "own",
            "title": f"{manuscript.title} (version {version.version_number})",
            "authors": [],
            "manuscript_id": manuscript.id,
            "retrieved_at": version.created_at,
            "is_retracted": False,
            **dict.fromkeys(("published_on", "doi", "url", "licence", "provider")),
        }
    return described, texts


def _matches(
    document: ExtractedDocument,
    rows: list[SimilarityMatch],
    scorable: dict[uuid.UUID, Scorable],
    texts: dict[str, str],
    parts: list[dict],
    ex: Exclusions,
) -> list[MatchOut]:
    tokens = tokenize(document.text)
    source_tokens = {key: tokenize(text) for key, text in texts.items()}
    part_starts = [p["start"] for p in parts]
    skipped = score.out_of_scope(parts, ex)
    out = []
    for r in rows:
        key = _source_key(r)
        theirs, source_text = source_tokens[key], texts[key]
        a, b = r.source_char_start, r.source_char_end
        in_scope = score.size(score.subtract(list(scorable[r.id].runs), skipped)) > 0
        out.append(
            MatchOut(
                id=r.id,
                source_id=key,
                classification=r.classification,
                char_start=r.char_start,
                char_end=r.char_end,
                identical=[(tokens[i].start, tokens[i + n - 1].end) for i, _, n in r.runs],
                words=r.matched_words,
                strength=float(r.strength),
                section=parts[bisect_right(part_starts, r.runs[0][0]) - 1]["kind"],
                page=bisect_right(document.page_starts, r.char_start) or None,
                quoted=r.is_quoted,
                cited=r.is_cited,
                common=r.is_common,
                included=in_scope and scorable[r.id].included(ex),
                source=ExcerptOut(
                    before=source_text[max(0, a - CONTEXT) : a],
                    text=source_text[a:b],
                    after=source_text[b : b + CONTEXT],
                    identical=[(theirs[j].start - a, theirs[j + n - 1].end - a) for _, j, n in r.runs],
                ),
            )
        )
    return out


def _paraphrases(
    document: ExtractedDocument,
    rows: list[SimilarityMatch],
    scorable: dict[uuid.UUID, Scorable],
    texts: dict[str, str],
    ex: Exclusions,
) -> list[ParaphraseOut]:
    starts = [s.start for s in document.sections]
    out = []
    for r in rows:
        key, a, b = _source_key(r), r.source_char_start, r.source_char_end
        section = document.sections[max(0, bisect_right(starts, r.char_start) - 1)].kind
        out.append(
            ParaphraseOut(
                id=r.id,
                source_id=key,
                char_start=r.char_start,
                char_end=r.char_end,
                words=r.matched_words,
                similarity=float(r.strength),
                section=section,
                page=bisect_right(document.page_starts, r.char_start) or None,
                quoted=r.is_quoted,
                cited=r.is_cited,
                included=scorable[r.id].included(ex) and not (section == "front_matter" and ex.front_matter),
                source=ExcerptOut(
                    before=texts[key][max(0, a - CONTEXT) : a],
                    text=texts[key][a:b],
                    after=texts[key][b : b + CONTEXT],
                    identical=[],
                ),
            )
        )
    return out


def _section_figures(parts: list[dict], covered: list, ex: Exclusions, percent) -> list[SectionOut]:  # noqa: ANN001
    words: dict[str, int] = {}
    matched: dict[str, int] = {}
    skipped = score.out_of_scope(parts, ex)
    for p in parts:
        span = score.subtract([(p["start"], p["end"])], skipped)
        if not span:
            continue
        words[p["kind"]] = words.get(p["kind"], 0) + score.size(span)
        inside = sum(max(0, min(b, p["end"]) - max(a, p["start"])) for a, b in covered)
        matched[p["kind"]] = matched.get(p["kind"], 0) + inside
    return [
        SectionOut(kind=k, words=n, matched_words=matched[k], percent=percent(matched[k], n))
        for k, n in words.items()
    ]
