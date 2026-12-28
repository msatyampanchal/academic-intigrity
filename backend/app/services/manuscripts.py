"""Manuscript upload, versioning, visibility and download."""

import hashlib
import uuid
from datetime import datetime, timedelta

from sqlalchemy import ColumnElement, false, func, or_, select
from sqlalchemy.orm import Session, selectinload

from app.api.deps import Workspace
from app.core.audit import audit
from app.core.config import get_settings
from app.core.errors import AppError, forbidden, not_found
from app.core.permissions import P
from app.core.security import read_token, sign_token, utcnow
from app.integrations import clamav
from app.integrations.storage import ObjectMissing, get_storage
from app.models import Manuscript, ManuscriptVersion, ReviewerAssignment, User
from app.models.enums import AssignmentStatus
from app.schemas.common import Paging
from app.services import files, retention
from app.workers.tasks import dispatch, extract_text, purge_manuscript


def visible_to(ws: Workspace) -> ColumnElement[bool]:
    """The one place that decides which manuscripts a caller can see. Always includes the tenant."""
    allowed: list[ColumnElement[bool]] = []
    if ws.can(P.manuscripts_read_all):
        allowed.append(Manuscript.organisation_id == ws.organisation.id)
    if ws.can(P.manuscripts_read_own):
        allowed.append(Manuscript.owner_id == ws.user.id)
    if ws.can(P.manuscripts_read_assigned):
        allowed.append(
            Manuscript.id.in_(
                select(ReviewerAssignment.manuscript_id).where(
                    ReviewerAssignment.reviewer_id == ws.user.id,
                    ReviewerAssignment.organisation_id == ws.organisation.id,
                    ReviewerAssignment.status == AssignmentStatus.accepted,
                )
            )
        )
    return (
        (Manuscript.organisation_id == ws.organisation.id)
        & Manuscript.deleted_at.is_(None)
        & or_(false(), *allowed)
    )


def get(db: Session, ws: Workspace, manuscript_id: uuid.UUID, *, lock: bool = False) -> Manuscript:
    stmt = select(Manuscript).where(Manuscript.id == manuscript_id, visible_to(ws))
    row = db.scalar(
        stmt.with_for_update()
        if lock
        else stmt.options(selectinload(Manuscript.owner), selectinload(Manuscript.versions))
    )
    if row is None:
        raise not_found("Manuscript")  # also when it exists but is not visible to the caller
    return row


def search(db: Session, ws: Workspace, page: Paging, q: str | None) -> tuple[list[Manuscript], int]:
    where = [visible_to(ws)]
    if q:
        where.append(Manuscript.title.icontains(q, autoescape=True))
    total = db.scalar(select(func.count(Manuscript.id)).where(*where)) or 0
    rows = db.scalars(
        select(Manuscript)
        .where(*where)
        .order_by(Manuscript.updated_at.desc(), Manuscript.id)
        .limit(page.limit)
        .offset(page.offset)
        .options(selectinload(Manuscript.owner), selectinload(Manuscript.versions))
    )
    return list(rows), total


def create(
    db: Session,
    ws: Workspace,
    *,
    title: str,
    discipline: str | None,
    filename: str,
    data: bytes,
    allow_duplicate: bool,
) -> Manuscript:
    manuscript = Manuscript(
        id=uuid.uuid4(),
        organisation_id=ws.organisation.id,
        owner_id=ws.user.id,
        title=title,
        discipline=discipline,
    )
    version = _prepare(db, ws, manuscript, 1, filename, data, None, allow_duplicate)
    db.add(manuscript)
    db.flush()
    _store(db, ws, version, data, "manuscript.uploaded")
    return get(db, ws, manuscript.id)


def add_version(
    db: Session,
    ws: Workspace,
    manuscript_id: uuid.UUID,
    *,
    filename: str,
    data: bytes,
    note: str | None,
    allow_duplicate: bool,
) -> Manuscript:
    manuscript = get(db, ws, manuscript_id, lock=True)  # serialises version numbers
    if manuscript.owner_id != ws.user.id:
        raise forbidden("Only the person who uploaded a manuscript can add versions.")
    latest = (
        db.scalar(
            select(func.max(ManuscriptVersion.version_number)).where(
                ManuscriptVersion.manuscript_id == manuscript.id
            )
        )
        or 0
    )
    version = _prepare(db, ws, manuscript, latest + 1, filename, data, note, allow_duplicate)
    manuscript.updated_at = utcnow()
    _store(db, ws, version, data, "manuscript.version_added")
    db.expire_all()
    return get(db, ws, manuscript_id)


def _prepare(
    db: Session,
    ws: Workspace,
    manuscript: Manuscript,
    number: int,
    filename: str,
    data: bytes,
    note: str | None,
    allow_duplicate: bool,
) -> ManuscriptVersion:
    checked = files.validate(filename, data)
    digest = hashlib.sha256(data).hexdigest()
    if not allow_duplicate:
        # Only looks at what the caller can already see, so it cannot reveal a colleague's upload.
        match = db.execute(
            select(Manuscript.id, Manuscript.title, ManuscriptVersion.version_number)
            .join(ManuscriptVersion, ManuscriptVersion.manuscript_id == Manuscript.id)
            .where(visible_to(ws), ManuscriptVersion.sha256 == digest)
            .limit(1)
        ).first()
        if match:
            raise AppError(
                409,
                "duplicate_document",
                f"You already uploaded this exact file as version {match.version_number} of “{match.title}”.",
                {"manuscript_id": str(match.id)},
            )
    version_id = uuid.uuid4()
    return ManuscriptVersion(
        id=version_id,
        manuscript_id=manuscript.id,
        organisation_id=manuscript.organisation_id,
        version_number=number,
        uploaded_by_id=ws.user.id,
        original_filename=checked.filename,
        format=checked.format,
        size_bytes=len(data),
        sha256=digest,
        storage_key=f"{manuscript.organisation_id}/{manuscript.id}/{version_id}",
        scan_status=clamav.scan(data),
        page_count=checked.page_count,
        word_count=checked.word_count,
        note=note,
    )


def _store(db: Session, ws: Workspace, version: ManuscriptVersion, data: bytes, action: str) -> None:
    assert version.storage_key  # noqa: S101 - set by _prepare
    storage = get_storage()
    storage.put(version.storage_key, data)
    try:
        db.add(version)
        audit(
            db,
            action,
            actor_id=ws.user.id,
            organisation_id=ws.organisation.id,
            target=("manuscript", version.manuscript_id),
            ip=ws.ip,
            version=version.version_number,
        )
        db.commit()
    except Exception:
        db.rollback()
        storage.delete(version.storage_key)
        raise
    dispatch(extract_text, str(version.id))


def delete(db: Session, ws: Workspace, manuscript_id: uuid.UUID) -> None:
    manuscript = get(db, ws, manuscript_id, lock=True)
    if manuscript.owner_id != ws.user.id:
        raise forbidden("Only the person who uploaded a manuscript can delete it.")
    retention.mark_deleted(db, manuscript, reason="owner_request", actor_id=ws.user.id, ip=ws.ip)
    db.commit()
    dispatch(purge_manuscript, str(manuscript_id))


def expires_at(manuscript: Manuscript, retention_days: int | None) -> datetime | None:
    return manuscript.updated_at + timedelta(days=retention_days) if retention_days else None


# --- downloads -----------------------------------------------------------------------------------


def download_link(
    db: Session, ws: Workspace, manuscript_id: uuid.UUID, version_id: uuid.UUID
) -> tuple[str, datetime]:
    manuscript = get(db, ws, manuscript_id)
    if version_id not in {v.id for v in manuscript.versions}:
        raise not_found("Version")
    ttl = timedelta(seconds=get_settings().download_url_seconds)
    token = sign_token("download", {"ver": str(version_id), "sub": str(ws.user.id)}, ttl)
    audit(
        db,
        "manuscript.download_link_issued",
        actor_id=ws.user.id,
        organisation_id=ws.organisation.id,
        target=("manuscript", manuscript.id),
        ip=ws.ip,
    )
    db.commit()
    return f"/api/v1/files/{token}", utcnow() + ttl


def read_download(db: Session, token: str, ip: str | None) -> tuple[ManuscriptVersion, bytes]:
    invalid = AppError(410, "link_expired", "This download link has expired. Request a new one.")
    claims = read_token("download", token)
    if claims is None:
        raise invalid
    version = db.scalar(
        select(ManuscriptVersion)
        .join(Manuscript)
        .where(ManuscriptVersion.id == uuid.UUID(claims["ver"]), Manuscript.deleted_at.is_(None))
    )
    user = db.get(User, uuid.UUID(claims["sub"]))
    if version is None or not version.storage_key or user is None or user.suspended_at:
        raise invalid
    try:
        data = get_storage().get(version.storage_key)
    except ObjectMissing:
        raise invalid from None
    audit(
        db,
        "manuscript.downloaded",
        actor_id=user.id,
        organisation_id=version.organisation_id,
        target=("manuscript", version.manuscript_id),
        ip=ip,
        version=version.version_number,
    )
    db.commit()
    return version, data
