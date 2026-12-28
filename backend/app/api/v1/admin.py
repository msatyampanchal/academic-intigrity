"""Platform administration. None of these endpoints exposes manuscript titles or content."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, or_, select

from app.api.deps import Db, Principal, require_platform
from app.api.v1.organisation import audit_page
from app.core.audit import audit
from app.core.errors import AppError, not_found
from app.core.permissions import P
from app.core.security import utcnow
from app.models import AuditLog, Manuscript, ManuscriptVersion, Organisation, OrganisationMember, User
from app.models.enums import OrganisationKind
from app.schemas.common import Page, PageParams
from app.schemas.organisations import (
    AdminUserOut,
    AuditOut,
    OrganisationIn,
    OrganisationOut,
    SuspensionIn,
    SystemOut,
)
from app.services import health, organisations
from app.services.auth import revoke_sessions

router = APIRouter(prefix="/admin", tags=["Platform administration"])

Users = Annotated[Principal, Depends(require_platform(P.platform_users))]
Orgs = Annotated[Principal, Depends(require_platform(P.platform_organisations))]
Audit = Annotated[Principal, Depends(require_platform(P.platform_audit))]
System = Annotated[Principal, Depends(require_platform(P.platform_system))]
Search = Annotated[str | None, Query(max_length=100)]


def _user(u: User) -> AdminUserOut:
    return AdminUserOut(
        id=u.id,
        email=u.email,
        full_name=u.full_name,
        created_at=u.created_at,
        last_login_at=u.last_login_at,
        email_verified_at=u.email_verified_at,
        suspended_at=u.suspended_at,
        mfa_enabled=u.mfa_enabled_at is not None,
        platform_role=u.platform_role.key if u.platform_role else None,
    )


@router.get("/users")
def users(_: Users, db: Db, page: PageParams, q: Search = None) -> Page[AdminUserOut]:
    where = [User.deleted_at.is_(None)]
    if q:
        where.append(or_(User.email.icontains(q, autoescape=True), User.full_name.icontains(q, autoescape=True)))
    total = db.scalar(select(func.count(User.id)).where(*where)) or 0
    rows = db.scalars(
        select(User).where(*where).order_by(User.created_at.desc(), User.id).limit(page.limit).offset(page.offset)
    )
    return Page(items=[_user(u) for u in rows], total=total, limit=page.limit, offset=page.offset)


@router.patch("/users/{user_id}")
def suspend_user(user_id: uuid.UUID, body: SuspensionIn, admin: Users, db: Db) -> AdminUserOut:
    user = db.get(User, user_id)
    if user is None or user.deleted_at:
        raise not_found("User")
    if user.id == admin.user.id:
        raise AppError(409, "own_account", "You cannot suspend your own account.")
    user.suspended_at = (user.suspended_at or utcnow()) if body.suspended else None
    if body.suspended:
        revoke_sessions(db, user.id)
    audit(
        db,
        "user.suspended" if body.suspended else "user.reinstated",
        actor_id=admin.user.id,
        target=("user", user.id),
        ip=admin.ip,
    )
    db.commit()
    return _user(user)


def _org(o: Organisation, members: int) -> OrganisationOut:
    return OrganisationOut(
        id=o.id,
        name=o.name,
        kind=o.kind,
        members=members,
        created_at=o.created_at,
        suspended_at=o.suspended_at,
    )


@router.get("/organisations")
def list_organisations(_: Orgs, db: Db, page: PageParams, q: Search = None) -> Page[OrganisationOut]:
    """Institutions, journals and publishers. Personal workspaces are not listed."""
    where = [Organisation.deleted_at.is_(None), Organisation.kind != OrganisationKind.personal]
    if q:
        where.append(Organisation.name.icontains(q, autoescape=True))
    total = db.scalar(select(func.count(Organisation.id)).where(*where)) or 0
    rows = db.execute(
        select(Organisation, func.count(OrganisationMember.id))
        .outerjoin(OrganisationMember)
        .where(*where)
        .group_by(Organisation.id)
        .order_by(Organisation.name, Organisation.id)
        .limit(page.limit)
        .offset(page.offset)
    )
    return Page(items=[_org(o, n) for o, n in rows], total=total, limit=page.limit, offset=page.offset)


@router.post("/organisations", status_code=201)
def create_organisation(body: OrganisationIn, admin: Orgs, db: Db) -> OrganisationOut:
    """Create an organisation and invite its first administrator."""
    return _org(
        organisations.create_organisation(
            db, name=body.name, kind=body.kind, admin_email=body.admin_email, creator=admin.user, ip=admin.ip
        ),
        0,
    )


@router.patch("/organisations/{organisation_id}")
def suspend_organisation(organisation_id: uuid.UUID, body: SuspensionIn, admin: Orgs, db: Db) -> OrganisationOut:
    row = db.get(Organisation, organisation_id)
    if row is None or row.deleted_at or row.kind is OrganisationKind.personal:
        raise not_found("Organisation")
    row.suspended_at = (row.suspended_at or utcnow()) if body.suspended else None
    audit(
        db,
        "organisation.suspended" if body.suspended else "organisation.reinstated",
        actor_id=admin.user.id,
        organisation_id=row.id,
        target=("organisation", row.id),
        ip=admin.ip,
    )
    db.commit()
    members = (
        db.scalar(select(func.count(OrganisationMember.id)).where(OrganisationMember.organisation_id == row.id))
        or 0
    )
    return _org(row, members)


@router.get("/audit-log")
def platform_audit_log(
    _: Audit,
    db: Db,
    page: PageParams,
    action: Annotated[str | None, Query(max_length=80, description="Action prefix")] = None,
) -> Page[AuditOut]:
    return audit_page(db, page, *([AuditLog.action.startswith(action, autoescape=True)] if action else []))


@router.get("/system")
def system(_: System, db: Db) -> SystemOut:
    def count(column, *where) -> int:
        return db.scalar(select(func.count(column)).where(*where)) or 0

    return SystemOut(
        components=health.check_all(),
        users=count(User.id, User.deleted_at.is_(None)),
        organisations=count(
            Organisation.id, Organisation.deleted_at.is_(None), Organisation.kind != OrganisationKind.personal
        ),
        manuscripts=count(Manuscript.id, Manuscript.deleted_at.is_(None)),
        files_awaiting_destruction=db.scalar(
            select(func.count(ManuscriptVersion.id))
            .join(Manuscript)
            .where(Manuscript.deleted_at.is_not(None), ManuscriptVersion.storage_key.is_not(None))
        )
        or 0,
    )
