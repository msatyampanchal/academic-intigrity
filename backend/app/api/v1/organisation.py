"""The active organisation (chosen with the X-Organisation-Id header)."""

import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import func, select

from app.api.deps import AnyWorkspace, Auth, Db, Workspace, limit_ip, require
from app.core import ratelimit
from app.core.permissions import ROLES, P
from app.models import AuditLog, User
from app.schemas.auth import TokenIn
from app.schemas.common import Message, Page, PageParams
from app.schemas.organisations import (
    AuditOut,
    DepartmentIn,
    DepartmentOut,
    InvitationIn,
    InvitationOut,
    InvitationPreview,
    MemberOut,
    MemberPatch,
    RetentionIn,
    RetentionOut,
    RoleOut,
)
from app.services import organisations as orgs

router = APIRouter(prefix="/organisation", tags=["Organisation"])
invitations = APIRouter(prefix="/invitations", tags=["Organisation"])

MembersRead = Annotated[Workspace, Depends(require(P.members_read))]
MembersManage = Annotated[Workspace, Depends(require(P.members_manage))]
DepartmentsManage = Annotated[Workspace, Depends(require(P.departments_manage))]
RetentionManage = Annotated[Workspace, Depends(require(P.retention_manage))]
OrgAudit = Annotated[Workspace, Depends(require(P.org_audit_read))]


@router.get("/members")
def members(
    ws: MembersRead, db: Db, page: PageParams, q: Annotated[str | None, Query(max_length=100)] = None
) -> Page[MemberOut]:
    rows, total = orgs.list_members(db, ws, page, q)
    return Page(
        items=[MemberOut.model_validate(r) for r in rows], total=total, limit=page.limit, offset=page.offset
    )


@router.patch("/members/{member_id}")
def update_member(member_id: uuid.UUID, body: MemberPatch, ws: MembersManage, db: Db) -> MemberOut:
    return MemberOut.model_validate(
        orgs.update_member(
            db,
            ws,
            member_id,
            role_keys=body.roles,
            department_id=body.department_id,
            set_department="department_id" in body.model_fields_set,
        )
    )


@router.delete("/members/{member_id}", status_code=204)
def remove_member(member_id: uuid.UUID, ws: MembersManage, db: Db) -> None:
    orgs.remove_member(db, ws, member_id)


@router.get("/grantable-roles")
def grantable_roles(ws: MembersManage) -> list[RoleOut]:
    keys = orgs.grantable_roles(ws)
    return [RoleOut(key=k, name=v[0]) for k, v in ROLES.items() if k in keys]


@router.get("/invitations")
def list_invitations(ws: MembersManage, db: Db) -> list[InvitationOut]:
    return [InvitationOut.model_validate(i) for i in orgs.list_invitations(db, ws)]


@router.post("/invitations", status_code=201)
def invite(body: InvitationIn, ws: MembersManage, db: Db) -> InvitationOut:
    """Invite by email. A new invitation to the same address replaces the open one."""
    ratelimit.hit(f"invite:{ws.organisation.id}", 200, 3600)
    return InvitationOut.model_validate(orgs.invite(db, ws, body.email, body.role, body.department_id))


@router.delete("/invitations/{invitation_id}", status_code=204)
def revoke_invitation(invitation_id: uuid.UUID, ws: MembersManage, db: Db) -> None:
    orgs.revoke_invitation(db, ws, invitation_id)


@router.get("/departments")
def departments(ws: MembersRead, db: Db) -> list[DepartmentOut]:
    return [DepartmentOut(id=d.id, name=d.name, members=n) for d, n in orgs.list_departments(db, ws)]


@router.post("/departments", status_code=201)
def create_department(body: DepartmentIn, ws: DepartmentsManage, db: Db) -> DepartmentOut:
    row = orgs.save_department(db, ws, body.name)
    return DepartmentOut(id=row.id, name=row.name, members=0)


@router.patch("/departments/{department_id}")
def rename_department(department_id: uuid.UUID, body: DepartmentIn, ws: DepartmentsManage, db: Db) -> Message:
    orgs.save_department(db, ws, body.name, department_id)
    return Message(message="Department renamed.")


@router.delete("/departments/{department_id}", status_code=204)
def delete_department(department_id: uuid.UUID, ws: DepartmentsManage, db: Db) -> None:
    orgs.delete_department(db, ws, department_id)


@router.get("/retention")
def retention(ws: AnyWorkspace, db: Db) -> RetentionOut:
    """Any member may see how long the organisation keeps manuscripts."""
    return RetentionOut(manuscript_retention_days=orgs.get_retention_days(db, ws.organisation.id))


@router.put("/retention")
def set_retention(body: RetentionIn, ws: RetentionManage, db: Db) -> RetentionOut:
    orgs.set_retention_days(db, ws, body.manuscript_retention_days)
    return RetentionOut(manuscript_retention_days=body.manuscript_retention_days)


def audit_page(db: Db, page: PageParams, *where) -> Page[AuditOut]:
    total = db.scalar(select(func.count(AuditLog.id)).where(*where)) or 0
    rows = db.execute(
        select(AuditLog, User.full_name)
        .outerjoin(User, User.id == AuditLog.actor_id)
        .where(*where)
        .order_by(AuditLog.created_at.desc(), AuditLog.id)
        .limit(page.limit)
        .offset(page.offset)
    )
    items = []
    for row, name in rows:
        item = AuditOut.model_validate(row)
        item.actor_name = name
        items.append(item)
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)


@router.get("/audit-log")
def audit_log(ws: OrgAudit, db: Db, page: PageParams) -> Page[AuditOut]:
    return audit_page(db, page, AuditLog.organisation_id == ws.organisation.id)


@invitations.post("/preview", dependencies=[Depends(limit_ip("token", 30, 600))])
def preview_invitation(body: TokenIn, db: Db) -> InvitationPreview:
    row = orgs.open_invitation(db, body.token)
    return InvitationPreview(organisation=row.organisation.name, email=row.email, role=row.role.name)


@invitations.post("/accept")
def accept_invitation(body: TokenIn, auth: Auth, db: Db) -> Message:
    organisation = orgs.accept_invitation(db, auth.user, body.token, auth.ip)
    return Message(message=f"You joined {organisation.name}.")
