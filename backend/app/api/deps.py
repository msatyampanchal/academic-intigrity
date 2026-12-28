"""Authentication and authorisation dependencies.

Every organisation-scoped endpoint takes a `Workspace` from `require(...)`. It proves the caller is
an active member of the organisation and holds the permission; services take their organisation id
from it and never from the request body.
"""

import uuid
from collections.abc import Callable
from dataclasses import dataclass
from typing import Annotated

from fastapi import Depends, Header, Request
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core import ratelimit
from app.core.config import get_settings
from app.core.db import get_db
from app.core.errors import AppError, forbidden, not_found
from app.core.permissions import P
from app.core.security import read_token, utcnow
from app.models import Organisation, OrganisationMember, Role, User, UserSession
from app.models.enums import OrganisationKind
from app.services.auth import Client

Db = Annotated[Session, Depends(get_db)]
bearer = HTTPBearer(auto_error=False, description="Access token from /auth/login")


def client_info(request: Request) -> Client:
    return Client(request.client.host if request.client else None, request.headers.get("user-agent"))


ClientInfo = Annotated[Client, Depends(client_info)]


def limit_ip(name: str, limit: int, window: int) -> Callable:
    def dependency(client: ClientInfo) -> None:
        ratelimit.hit(f"{name}:ip:{client.ip}", limit, window)

    return dependency


@dataclass(frozen=True)
class Principal:
    user: User
    session: UserSession
    ip: str | None


def get_principal(
    db: Db, client: ClientInfo, credentials: Annotated[HTTPAuthorizationCredentials | None, Depends(bearer)]
) -> Principal:
    unauthenticated = AppError(
        401, "unauthenticated", "Sign in to continue.", headers={"WWW-Authenticate": "Bearer"}
    )
    claims = read_token("access", credentials.credentials) if credentials else None
    if claims is None:
        raise unauthenticated
    # Checked on every request so that revoking a session or suspending a user is immediate.
    row = db.execute(
        select(User, UserSession)
        .join(UserSession, UserSession.user_id == User.id)
        .where(
            UserSession.id == uuid.UUID(claims["sid"]),
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > utcnow(),
            User.suspended_at.is_(None),
            User.deleted_at.is_(None),
        )
        .options(selectinload(User.platform_role).selectinload(Role.permissions))
    ).one_or_none()
    if row is None:
        raise unauthenticated
    ratelimit.hit(f"api:{row.User.id}", 600, 60)
    return Principal(row.User, row.UserSession, client.ip)


Auth = Annotated[Principal, Depends(get_principal)]


@dataclass(frozen=True)
class Workspace:
    user: User
    organisation: Organisation
    member: OrganisationMember
    permissions: frozenset[str]
    role_keys: frozenset[str]
    ip: str | None

    def can(self, permission: P) -> bool:
        return permission in self.permissions


def memberships(db: Session, user_id: uuid.UUID) -> list[OrganisationMember]:
    """Active memberships, personal workspace first."""
    return list(
        db.scalars(
            select(OrganisationMember)
            .join(Organisation)
            .where(
                OrganisationMember.user_id == user_id,
                Organisation.deleted_at.is_(None),
                Organisation.suspended_at.is_(None),
            )
            .order_by((Organisation.kind != OrganisationKind.personal), Organisation.name, Organisation.id)
            .options(
                selectinload(OrganisationMember.organisation),
                selectinload(OrganisationMember.roles).selectinload(Role.permissions),
            )
        )
    )


def member_permissions(member: OrganisationMember) -> frozenset[str]:
    return frozenset(p.key for role in member.roles for p in role.permissions)


def get_workspace(
    db: Db,
    auth: Auth,
    x_organisation_id: Annotated[
        uuid.UUID | None, Header(description="Active organisation. Defaults to your personal workspace.")
    ] = None,
) -> Workspace:
    mine = memberships(db, auth.user.id)
    member = next((m for m in mine if x_organisation_id in (None, m.organisation_id)), None)
    if member is None:
        raise not_found("Organisation")  # not 403: do not confirm that it exists
    return Workspace(
        auth.user,
        member.organisation,
        member,
        member_permissions(member),
        frozenset(r.key for r in member.roles),
        auth.ip,
    )


AnyWorkspace = Annotated[Workspace, Depends(get_workspace)]


def require(*any_of: P) -> Callable[..., Workspace]:
    """The caller must hold at least one of the permissions in the active organisation."""

    def dependency(ws: AnyWorkspace) -> Workspace:
        if not any(ws.can(p) for p in any_of):
            raise forbidden()
        return ws

    return dependency


def require_platform(permission: P) -> Callable[..., Principal]:
    def dependency(auth: Auth) -> Principal:
        role = auth.user.platform_role
        if role is None or permission not in {p.key for p in role.permissions}:
            raise forbidden()
        if get_settings().require_admin_mfa and not auth.session.mfa_verified:
            raise AppError(
                403, "mfa_required", "Turn on two-step verification and sign in again to use administration."
            )
        return auth

    return dependency
