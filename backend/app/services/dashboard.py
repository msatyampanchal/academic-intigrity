"""Dashboard figures. Every number is a live count; nothing is estimated or simulated."""

from datetime import datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.api.deps import Workspace
from app.core.permissions import P
from app.core.security import utcnow
from app.models import AnalysisJob, AuditLog, CreditTransaction, Manuscript, ManuscriptVersion, Report
from app.models.enums import AnalysisType, JobStatus
from app.schemas.common import Paging
from app.services import manuscripts

ACTIVITY = ("manuscript", "analysis", "report", "member", "retention")


def month_starts(now: datetime, count: int = 12) -> list[datetime]:
    first = now.replace(day=1, hour=0, minute=0, second=0, microsecond=0)
    index = first.year * 12 + first.month - 1
    return [first.replace(year=i // 12, month=i % 12 + 1) for i in range(index - count + 1, index + 1)]


def overview(db: Session, ws: Workspace) -> dict:
    org_wide = ws.can(P.analytics_read)
    # Aggregates may cover the organisation; the list of titles below never exceeds what is visible.
    scope = (
        (Manuscript.organisation_id == ws.organisation.id) & Manuscript.deleted_at.is_(None)
        if org_wide
        else manuscripts.visible_to(ws)
    )
    versions = select(ManuscriptVersion.id).join(Manuscript).where(scope)
    count = db.scalar(select(func.count(Manuscript.id)).where(scope)) or 0
    n_versions, size = db.execute(
        select(func.count(ManuscriptVersion.id), func.coalesce(func.sum(ManuscriptVersion.size_bytes), 0))
        .join(Manuscript)
        .where(scope)
    ).one()

    jobs: dict[AnalysisType, dict[str, int]] = {t: {"completed": 0, "pending": 0} for t in AnalysisType}
    for kind, status, n in db.execute(
        select(AnalysisJob.analysis_type, AnalysisJob.status, func.count())
        .where(AnalysisJob.version_id.in_(versions))
        .group_by(AnalysisJob.analysis_type, AnalysisJob.status)
    ):
        if status is JobStatus.completed:
            jobs[kind]["completed"] += n
        elif status not in (JobStatus.failed, JobStatus.cancelled):
            jobs[kind]["pending"] += n

    months = month_starts(utcnow())
    month = func.date_trunc("month", ManuscriptVersion.created_at, "UTC")
    monthly = db.execute(
        select(month, func.count())
        .join(Manuscript)
        .where(scope, ManuscriptVersion.created_at >= months[0])
        .group_by(month)
    )
    uploads = {start: n for start, n in monthly}
    recent, _ = manuscripts.search(db, ws, Paging(limit=5, offset=0), None)
    activity = db.scalars(
        select(AuditLog)
        .where(
            AuditLog.organisation_id == ws.organisation.id,
            AuditLog.actor_id == ws.user.id,
            func.split_part(AuditLog.action, ".", 1).in_(ACTIVITY),
        )
        .order_by(AuditLog.created_at.desc())
        .limit(8)
    )
    return {
        "scope": "organisation" if org_wide else "own",
        "manuscripts": count,
        "versions": n_versions,
        "storage_bytes": int(size),
        "credits": db.scalar(
            select(func.coalesce(func.sum(CreditTransaction.amount), 0)).where(
                CreditTransaction.organisation_id == ws.organisation.id
            )
        )
        or 0,
        "reports": db.scalar(select(func.count(Report.id)).where(Report.version_id.in_(versions))) or 0,
        "analyses": [{"type": t, **n} for t, n in jobs.items()],
        "monthly_uploads": [{"month": m.date(), "uploads": uploads.get(m, 0)} for m in months],
        "recent_manuscripts": recent,
        "recent_activity": list(activity),
    }
