import uuid
from datetime import datetime
from typing import Annotated, Any, Literal

from pydantic import EmailStr, Field

from app.models.enums import OrganisationKind
from app.schemas.common import Email, In, Name, Out


class RoleOut(Out):
    key: str
    name: str


class MemberUserOut(Out):
    id: uuid.UUID
    email: EmailStr
    full_name: str


class DepartmentRef(Out):
    id: uuid.UUID
    name: str


class MemberOut(Out):
    id: uuid.UUID
    user: MemberUserOut
    roles: list[RoleOut]
    department: DepartmentRef | None
    created_at: datetime


class MemberPatch(In):
    roles: Annotated[set[str], Field(min_length=1)] | None = None
    department_id: uuid.UUID | None = None


class InvitationIn(In):
    email: Email
    role: str
    department_id: uuid.UUID | None = None


class InvitationOut(Out):
    id: uuid.UUID
    email: str
    role: RoleOut
    created_at: datetime
    expires_at: datetime


class InvitationPreview(Out):
    organisation: str
    email: str
    role: str


class DepartmentIn(In):
    name: Name


class DepartmentOut(DepartmentRef):
    members: int


class RetentionIn(In):
    manuscript_retention_days: Annotated[int, Field(ge=1, le=3650)] | None


class RetentionOut(Out):
    manuscript_retention_days: int | None


class AuditOut(Out):
    id: uuid.UUID
    action: str
    actor_id: uuid.UUID | None
    actor_name: str | None = None
    organisation_id: uuid.UUID | None
    target_type: str | None
    target_id: uuid.UUID | None
    ip_address: str | None
    details: dict[str, Any]
    created_at: datetime


class OrganisationIn(In):
    name: Name
    kind: Literal[OrganisationKind.institution, OrganisationKind.journal, OrganisationKind.publisher]
    admin_email: Email


class OrganisationOut(Out):
    id: uuid.UUID
    name: str
    kind: OrganisationKind
    members: int
    created_at: datetime
    suspended_at: datetime | None


class AdminUserOut(Out):
    id: uuid.UUID
    email: str
    full_name: str
    created_at: datetime
    last_login_at: datetime | None
    email_verified_at: datetime | None
    suspended_at: datetime | None
    mfa_enabled: bool
    platform_role: str | None


class SuspensionIn(In):
    suspended: bool


class ComponentHealth(Out):
    name: str
    ok: bool
    detail: str


class SystemOut(Out):
    components: list[ComponentHealth]
    users: int
    organisations: int
    manuscripts: int
    files_awaiting_destruction: int
