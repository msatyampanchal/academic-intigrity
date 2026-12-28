"""Deletion of manuscript content: on request, by retention policy, and as a safety net."""

import logging
import uuid
from datetime import timedelta

from sqlalchemy import delete, func, select, update
from sqlalchemy.orm import Session

from app.core.audit import audit
from app.core.security import utcnow
from app.integrations.storage import get_storage
from app.models import (
    AnalysisJob,
    Citation,
    DataRetentionSetting,
    DocumentChunk,
    DocumentSection,
    Manuscript,
    ManuscriptReference,
    ManuscriptVersion,
    Notification,
    Report,
    UserSession,
    UserToken,
)
from app.services import pipeline

log = logging.getLogger(__name__)

CONTENT_TABLES = (AnalysisJob, Citation, ManuscriptReference, DocumentChunk, DocumentSection)


def mark_deleted(
    db: Session, manuscript: Manuscript, *, reason: str, actor_id: uuid.UUID | None, ip: str | None = None
) -> None:
    """Hide the manuscript and erase identifying text now; `purge` then destroys the files."""
    manuscript.deleted_at = utcnow()
    manuscript.deletion_reason = reason
    manuscript.title = ""
    db.execute(
        update(ManuscriptVersion)
        .where(ManuscriptVersion.manuscript_id == manuscript.id)
        .values(original_filename="", sha256="", note=None)
    )
    audit(
        db,
        "manuscript.deleted",
        actor_id=actor_id,
        organisation_id=manuscript.organisation_id,
        target=("manuscript", manuscript.id),
        ip=ip,
        reason=reason,
    )


def purge(db: Session, manuscript_id: uuid.UUID) -> None:
    versions = db.scalars(
        select(ManuscriptVersion)
        .join(Manuscript)
        .where(
            Manuscript.id == manuscript_id,
            Manuscript.deleted_at.is_not(None),
            ManuscriptVersion.storage_key.is_not(None),
        )
    ).all()
    for version in versions:
        reports = select(Report).where(Report.version_id == version.id)
        for report in db.scalars(reports):
            get_storage().delete(report.storage_key)
            db.delete(report)
        get_storage().delete(pipeline.text_key(version))
        assert version.storage_key  # noqa: S101 - filtered above
        get_storage().delete(version.storage_key)
        version.storage_key = None
        for table in CONTENT_TABLES:
            db.execute(delete(table).where(table.version_id == version.id))
        audit(
            db,
            "manuscript.file_destroyed",
            organisation_id=version.organisation_id,
            target=("manuscript_version", version.id),
        )
        db.commit()  # per file, so a later failure does not lose track of what is already gone


def sweep(db: Session) -> None:
    now = utcnow()
    expired = db.scalars(
        select(Manuscript)
        .join(DataRetentionSetting, DataRetentionSetting.organisation_id == Manuscript.organisation_id)
        .where(
            Manuscript.deleted_at.is_(None),
            DataRetentionSetting.manuscript_retention_days.is_not(None),
            Manuscript.updated_at
            < now - func.make_interval(0, 0, 0, DataRetentionSetting.manuscript_retention_days),
        )
        .with_for_update(of=Manuscript, skip_locked=True)
    ).all()
    for manuscript in expired:
        db.add(
            Notification(
                user_id=manuscript.owner_id,
                kind="retention",
                title="A manuscript was deleted",
                body=f"“{manuscript.title[:200]}” reached the end of its workspace's retention period.",
            )
        )
        mark_deleted(db, manuscript, reason="retention_policy", actor_id=None)
    db.commit()

    # Anything deleted whose files still exist: just expired, or an earlier purge never ran.
    pending = db.scalars(
        select(Manuscript.id)
        .join(ManuscriptVersion)
        .where(Manuscript.deleted_at.is_not(None), ManuscriptVersion.storage_key.is_not(None))
        .distinct()
    ).all()
    for manuscript_id in pending:
        try:
            purge(db, manuscript_id)
        except Exception:
            db.rollback()
            log.exception("purge failed for manuscript %s; will retry on the next sweep", manuscript_id)


def delete_expired_credentials(db: Session) -> None:
    cutoff = utcnow() - timedelta(days=30)
    db.execute(delete(UserSession).where(UserSession.expires_at < cutoff))
    db.execute(delete(UserToken).where(UserToken.expires_at < cutoff))
    db.commit()
