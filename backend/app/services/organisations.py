"""Members, invitations, departments and retention policy."""

import uuid
from datetime import timedelta

from sqlalchemy import func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, selectinload

from app.api.deps import Workspace
from app.core.audit import audit
from app.core.errors import AppError, forbidden, not_found
from app.core.permissions import GRANTABLE, INSTITUTION_ADMIN
from app.core.security import hash_secret, new_secret, utcnow
from app.models import (
    DataRetentionSetting,
    Department,
    Notification,
    Organisation,
    OrganisationInvitation,
    OrganisationMember,
    User,
)
from app.models.enums import OrganisationKind
from app.schemas.common import Paging
from app.services.auth import roles_by_key
from app.workers.tasks import dispatch, send_email

INVITE_TTL = timedelta(days=7)


def grantable_roles(ws: Workspace) -> set[str]:
    return set().union(*(GRANTABLE.get(key, set()) for key in ws.role_keys))


def _ensure_grantable(ws: Workspace, keys: set[str]) -> None:
    if not keys <= grantable_roles(ws):
        raise forbidden("You cannot assign that role.")


def _ensure_shared(ws: Workspace) -> None:
    if ws.organisation.kind is OrganisationKind.personal:
        raise AppError(409, "personal_workspace", "A personal workspace cannot have other members.")


def list_members(db: Session, ws: Workspace, page: Paging, q: str | None) -> tuple[list[OrganisationMember], int]:
    where = [OrganisationMember.organisation_id == ws.organisation.id, User.deleted_at.is_(None)]
    if q:
        where.append(or_(User.full_name.icontains(q, autoescape=True), User.email.icontains(q, autoescape=True)))
    total = db.scalar(select(func.count(OrganisationMember.id)).join(User).where(*where)) or 0
    rows = db.scalars(
        select(OrganisationMember)
        .join(User)
        .where(*where)
        .order_by(User.full_name, User.id)
        .limit(page.limit)
        .offset(page.offset)
        .options(
            selectinload(OrganisationMember.user),
            selectinload(OrganisationMember.roles),
            selectinload(OrganisationMember.department),
        )
    )
    return list(rows), total


def _member(db: Session, ws: Workspace, member_id: uuid.UUID) -> OrganisationMember:
    # Locking the organisation serialises membership changes, so two admins cannot demote each other.
    db.execute(select(Organisation.id).where(Organisation.id == ws.organisation.id).with_for_update())
    member = db.scalar(
        select(OrganisationMember)
        .where(OrganisationMember.id == member_id, OrganisationMember.organisation_id == ws.organisation.id)
        .options(selectinload(OrganisationMember.roles))
    )
    if member is None:
        raise not_found("Member")
    if member.user_id == ws.user.id:
        raise AppError(409, "own_membership", "Ask another administrator to change your own membership.")
    # You may only touch people whose current roles you could have granted.
    _ensure_grantable(ws, {r.key for r in member.roles})
    return member


def update_member(
    db: Session,
    ws: Workspace,
    member_id: uuid.UUID,
    *,
    role_keys: set[str] | None,
    department_id: uuid.UUID | None,
    set_department: bool,
) -> OrganisationMember:
    member = _member(db, ws, member_id)
    if role_keys is not None:
        _ensure_grantable(ws, role_keys)
        before = sorted(r.key for r in member.roles)
        member.roles = roles_by_key(db, *role_keys)
        audit(
            db,
            "member.roles_changed",
            actor_id=ws.user.id,
            organisation_id=ws.organisation.id,
            target=("user", member.user_id),
            ip=ws.ip,
            before=before,
            after=sorted(role_keys),
        )
    if set_department:
        if department_id:
            _department(db, ws, department_id)
        member.department_id = department_id
    db.commit()
    db.refresh(member)
    return member


def remove_member(db: Session, ws: Workspace, member_id: uuid.UUID) -> None:
    member = _member(db, ws, member_id)
    audit(
        db,
        "member.removed",
        actor_id=ws.user.id,
        organisation_id=ws.organisation.id,
        target=("user", member.user_id),
        ip=ws.ip,
    )
    db.delete(member)
    db.commit()


# --- invitations ---------------------------------------------------------------------------------


def list_invitations(db: Session, ws: Workspace) -> list[OrganisationInvitation]:
    return list(
        db.scalars(
            select(OrganisationInvitation)
            .where(
                OrganisationInvitation.organisation_id == ws.organisation.id,
                OrganisationInvitation.accepted_at.is_(None),
                OrganisationInvitation.revoked_at.is_(None),
            )
            .order_by(OrganisationInvitation.created_at.desc())
            .options(selectinload(OrganisationInvitation.role))
        )
    )


def create_invitation(
    db: Session,
    *,
    organisation: Organisation,
    inviter: User,
    email: str,
    role_key: str,
    department_id: uuid.UUID | None,
    ip: str | None,
) -> OrganisationInvitation:
    """Create or replace the open invitation for this address. Permission checks are the caller's job."""
    if db.scalar(
        select(OrganisationMember.id)
        .join(User)
        .where(
            OrganisationMember.organisation_id == organisation.id,
            User.email == email,
            User.deleted_at.is_(None),
        )
    ):
        raise AppError(409, "already_member", "That person is already a member.")
    role = roles_by_key(db, role_key)[0]
    token = new_secret()
    open_invite = db.scalar(
        select(OrganisationInvitation)
        .where(
            OrganisationInvitation.organisation_id == organisation.id,
            OrganisationInvitation.email == email,
            OrganisationInvitation.accepted_at.is_(None),
            OrganisationInvitation.revoked_at.is_(None),
        )
        .with_for_update()
    )
    if open_invite:
        open_invite.revoked_at = utcnow()
        db.flush()
    invite = OrganisationInvitation(
        organisation_id=organisation.id,
        email=email,
        role=role,
        department_id=department_id,
        invited_by_id=inviter.id,
        token_hash=hash_secret(token),
        expires_at=utcnow() + INVITE_TTL,
    )
    db.add(invite)
    db.flush()
    audit(
        db,
        "member.invited",
        actor_id=inviter.id,
        organisation_id=organisation.id,
        target=("invitation", invite.id),
        ip=ip,
        role=role_key,
    )
    db.commit()
    dispatch(
        send_email,
        email,
        "invitation",
        {"inviter": inviter.full_name, "organisation": organisation.name, "role": role.name, "token": token},
    )
    return invite


def invite(
    db: Session, ws: Workspace, email: str, role_key: str, department_id: uuid.UUID | None
) -> OrganisationInvitation:
    _ensure_shared(ws)
    _ensure_grantable(ws, {role_key})
    if department_id:
        _department(db, ws, department_id)
    return create_invitation(
        db,
        organisation=ws.organisation,
        inviter=ws.user,
        email=email,
        role_key=role_key,
        department_id=department_id,
        ip=ws.ip,
    )


def revoke_invitation(db: Session, ws: Workspace, invitation_id: uuid.UUID) -> None:
    row = db.scalar(
        select(OrganisationInvitation).where(
            OrganisationInvitation.id == invitation_id,
            OrganisationInvitation.organisation_id == ws.organisation.id,
            OrganisationInvitation.accepted_at.is_(None),
            OrganisationInvitation.revoked_at.is_(None),
        )
    )
    if row is None:
        raise not_found("Invitation")
    _ensure_grantable(ws, {row.role.key})
    row.revoked_at = utcnow()
    audit(
        db,
        "member.invitation_revoked",
        actor_id=ws.user.id,
        organisation_id=ws.organisation.id,
        target=("invitation", row.id),
        ip=ws.ip,
    )
    db.commit()


def open_invitation(db: Session, token: str, *, lock: bool = False) -> OrganisationInvitation:
    stmt = select(OrganisationInvitation).where(OrganisationInvitation.token_hash == hash_secret(token))
    row = db.scalar(stmt.with_for_update() if lock else stmt)
    if (
        row is None
        or row.accepted_at
        or row.revoked_at
        or row.expires_at < utcnow()
        or row.organisation.suspended_at
        or row.organisation.deleted_at
    ):
        raise AppError(400, "invalid_token", "This invitation is invalid or has expired.")
    return row


def accept_invitation(db: Session, user: User, token: str, ip: str | None) -> Organisation:
    row = open_invitation(db, token, lock=True)
    if row.email != user.email:
        raise AppError(
            403,
            "wrong_account",
            "This invitation was sent to a different email address. Sign in with that account.",
        )
    row.accepted_at = utcnow()
    db.add(
        OrganisationMember(
            organisation_id=row.organisation_id,
            user_id=user.id,
            department_id=row.department_id,
            roles=[row.role],
        )
    )
    db.add(
        Notification(
            user_id=row.invited_by_id,
            kind="invitation_accepted",
            title=f"{user.full_name} joined {row.organisation.name}"[:200],
            link="/organisation",
        )
    )
    audit(
        db,
        "member.joined",
        actor_id=user.id,
        organisation_id=row.organisation_id,
        target=("user", user.id),
        ip=ip,
        role=row.role.key,
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, "already_member", "You are already a member of this organisation.") from None
    return row.organisation


# --- departments and retention -------------------------------------------------------------------


def list_departments(db: Session, ws: Workspace) -> list[tuple[Department, int]]:
    rows = db.execute(
        select(Department, func.count(OrganisationMember.id))
        .outerjoin(OrganisationMember, OrganisationMember.department_id == Department.id)
        .where(Department.organisation_id == ws.organisation.id)
        .group_by(Department.id)
        .order_by(Department.name)
    )
    return [(d, n) for d, n in rows]


def _department(db: Session, ws: Workspace, department_id: uuid.UUID) -> Department:
    row = db.scalar(
        select(Department).where(Department.id == department_id, Department.organisation_id == ws.organisation.id)
    )
    if row is None:
        raise not_found("Department")
    return row


def save_department(db: Session, ws: Workspace, name: str, department_id: uuid.UUID | None = None) -> Department:
    _ensure_shared(ws)
    if department_id:
        row = _department(db, ws, department_id)
        row.name = name
    else:
        row = Department(organisation_id=ws.organisation.id, name=name)
        db.add(row)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise AppError(409, "duplicate_name", "A department with that name already exists.") from None
    return row


def delete_department(db: Session, ws: Workspace, department_id: uuid.UUID) -> None:
    db.delete(_department(db, ws, department_id))
    db.commit()


def get_retention_days(db: Session, organisation_id: uuid.UUID) -> int | None:
    return db.scalar(
        select(DataRetentionSetting.manuscript_retention_days).where(
            DataRetentionSetting.organisation_id == organisation_id
        )
    )


def set_retention_days(db: Session, ws: Workspace, days: int | None) -> None:
    row = db.scalar(
        select(DataRetentionSetting)
        .where(DataRetentionSetting.organisation_id == ws.organisation.id)
        .with_for_update()
    )
    before = row.manuscript_retention_days if row else None
    if row is None:
        row = DataRetentionSetting(organisation_id=ws.organisation.id)
        db.add(row)
    row.manuscript_retention_days, row.updated_by_id = days, ws.user.id
    audit(
        db,
        "retention.changed",
        actor_id=ws.user.id,
        organisation_id=ws.organisation.id,
        ip=ws.ip,
        before=before,
        after=days,
    )
    db.commit()


def create_organisation(
    db: Session, *, name: str, kind: OrganisationKind, admin_email: str, creator: User, ip: str | None
) -> Organisation:
    """Platform staff create the tenant; its first administrator joins by invitation."""
    organisation = Organisation(name=name, kind=kind)
    db.add(organisation)
    db.flush()
    audit(
        db,
        "organisation.created",
        actor_id=creator.id,
        organisation_id=organisation.id,
        target=("organisation", organisation.id),
        ip=ip,
    )
    create_invitation(
        db,
        organisation=organisation,
        inviter=creator,
        email=admin_email,
        role_key=INSTITUTION_ADMIN,
        department_id=None,
        ip=ip,
    )
    return organisation
