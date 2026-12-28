"""Issuing, listing, downloading and verifying reports."""

import hashlib
import secrets
import uuid
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, func, select
from sqlalchemy.orm import Session

from app.api.deps import Workspace
from app.core.audit import audit
from app.core.config import get_settings
from app.core.errors import AppError, not_found
from app.core.permissions import P
from app.core.security import read_token, sign_token, utcnow
from app.engines.similarity.score import Exclusions
from app.integrations.storage import ObjectMissing, get_storage
from app.models import Manuscript, ManuscriptVersion, Report, User
from app.models.enums import ReportType, ResultOutcome
from app.reports.similarity import ReportInfo, render
from app.schemas.analysis import ReportIn, ReportOut, VerificationOut
from app.schemas.common import Paging
from app.services import analysis
from app.services.manuscripts import visible_to

ALPHABET = "23456789ABCDEFGHJKLMNPQRSTUVWXYZ"  # no characters that are easily confused


def _new_code() -> str:
    raw = "".join(secrets.choice(ALPHABET) for _ in range(16))  # 80 bits
    return "-".join(raw[i : i + 4] for i in range(0, 16, 4))


def exclusions(options) -> Exclusions:  # noqa: ANN001 - ExclusionsIn
    return Exclusions(**{**options.model_dump(), "sources": frozenset(options.sources)})


def _readable(ws: Workspace) -> ColumnElement[bool]:
    """An editor sees every report in the organisation; everyone else sees the ones they made."""

    mine = Report.created_by_id == ws.user.id
    if ws.can(P.manuscripts_read_all):
        return visible_to(ws)
    return visible_to(ws) & mine


def create(db: Session, ws: Workspace, body: ReportIn) -> ReportOut:
    job = analysis.get_job(db, ws, body.job_id)
    view = analysis.similarity(db, ws, job.id, exclusions(body.exclusions))
    if view.outcome is not ResultOutcome.conclusive:
        raise AppError(409, "no_conclusive_result", "A report needs a check that produced a result.")
    version, manuscript = analysis.get_version(db, ws, job.version_id)
    owner = db.get(User, manuscript.owner_id)
    document = analysis.read_text(db, ws, version.id)
    s = get_settings()
    report_id, code, issued = uuid.uuid4(), _new_code(), utcnow()
    pdf = render(
        ReportInfo(
            platform=s.platform_name,
            code=code,
            verify_url=f"{s.public_url.rstrip('/')}/verify/{code}",
            title=manuscript.title,
            author=owner.full_name if body.include_author and owner else None,
            submitted_at=version.created_at,
            issued_at=issued,
            version=version.version_number,
            sha256=version.sha256,
        ),
        view,
        body.exclusions,
        lambda m: document.text[m.char_start : m.char_end],
    )
    # Locked so that a deletion happening now either sees this report or stops it.
    if (
        db.scalar(
            select(Manuscript.id)
            .where(Manuscript.id == manuscript.id, visible_to(ws))
            .with_for_update(read=True)
            .execution_options(populate_existing=True)
        )
        is None
    ):
        raise not_found("Manuscript")
    report = Report(
        id=report_id,
        organisation_id=ws.organisation.id,
        version_id=version.id,
        created_by_id=ws.user.id,
        report_type=ReportType.full_technical,
        verification_code=code,
        content_sha256=hashlib.sha256(pdf).hexdigest(),
        result_ids=[str(job.id)],
        options={**body.exclusions.model_dump(), "percent": view.percent},
        storage_key=f"{ws.organisation.id}/{manuscript.id}/reports/{report_id}",
        created_at=issued,
    )
    storage = get_storage()
    storage.put(report.storage_key, pdf)
    try:
        db.add(report)
        audit(
            db,
            "report.created",
            actor_id=ws.user.id,
            organisation_id=ws.organisation.id,
            target=("manuscript", manuscript.id),
            ip=ws.ip,
        )
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(report.storage_key)
        raise
    return _out(report, version, manuscript.title)


def _out(report: Report, version: ManuscriptVersion, title: str) -> ReportOut:
    return ReportOut(
        id=report.id,
        manuscript_id=version.manuscript_id,
        manuscript_title=title,
        version_number=version.version_number,
        report_type=report.report_type,
        verification_code=report.verification_code,
        content_sha256=report.content_sha256,
        percent=report.options["percent"],
        created_at=report.created_at,
    )


def search(
    db: Session, ws: Workspace, page: Paging, manuscript_id: uuid.UUID | None
) -> tuple[list[ReportOut], int]:
    where = [_readable(ws)]
    if manuscript_id:
        where.append(Manuscript.id == manuscript_id)
    joined = (
        select(Report, ManuscriptVersion, Manuscript.title)
        .join(ManuscriptVersion, ManuscriptVersion.id == Report.version_id)
        .join(Manuscript, Manuscript.id == ManuscriptVersion.manuscript_id)
        .where(*where)
    )
    total = db.scalar(select(func.count()).select_from(joined.subquery())) or 0
    rows = db.execute(joined.order_by(Report.created_at.desc(), Report.id).limit(page.limit).offset(page.offset))
    return [_out(r, v, t) for r, v, t in rows], total


def get(db: Session, ws: Workspace, report_id: uuid.UUID) -> ReportOut:
    row = db.execute(
        select(Report, ManuscriptVersion, Manuscript.title)
        .join(ManuscriptVersion, ManuscriptVersion.id == Report.version_id)
        .join(Manuscript, Manuscript.id == ManuscriptVersion.manuscript_id)
        .where(Report.id == report_id, _readable(ws))
    ).first()
    if row is None:
        raise not_found("Report")
    return _out(*row)


def export_link(db: Session, ws: Workspace, report_id: uuid.UUID) -> tuple[str, datetime]:
    get(db, ws, report_id)
    ttl = timedelta(seconds=get_settings().download_url_seconds)
    token = sign_token("report", {"rep": str(report_id), "sub": str(ws.user.id)}, ttl)
    return f"/api/v1/files/reports/{token}", utcnow() + ttl


def read_file(db: Session, token: str, ip: str | None) -> tuple[Report, bytes]:
    invalid = AppError(410, "link_expired", "This download link has expired. Request a new one.")
    claims = read_token("report", token)
    report = db.get(Report, uuid.UUID(claims["rep"])) if claims else None
    user = db.get(User, uuid.UUID(claims["sub"])) if claims else None
    if report is None or user is None or user.suspended_at:
        raise invalid
    version = db.get(ManuscriptVersion, report.version_id)
    manuscript = db.get(Manuscript, version.manuscript_id) if version else None
    if manuscript is None or manuscript.deleted_at:
        raise invalid
    try:
        data = get_storage().get(report.storage_key)
    except ObjectMissing:
        raise invalid from None
    audit(
        db,
        "report.downloaded",
        actor_id=user.id,
        organisation_id=report.organisation_id,
        target=("manuscript", manuscript.id),
        ip=ip,
    )
    db.commit()
    return report, data


def verify(db: Session, code: str) -> VerificationOut:
    """Public. Says only that a report was issued, when, and what the file's hash is."""
    report = db.scalar(
        select(Report)
        .join(ManuscriptVersion, ManuscriptVersion.id == Report.version_id)
        .join(Manuscript, Manuscript.id == ManuscriptVersion.manuscript_id)
        .where(
            Report.verification_code == code.strip().upper(),
            Report.revoked_at.is_(None),
            Manuscript.deleted_at.is_(None),
        )
    )
    if report is None:
        return VerificationOut(valid=False, issued_at=None, content_sha256=None)
    return VerificationOut(valid=True, issued_at=report.created_at, content_sha256=report.content_sha256)
