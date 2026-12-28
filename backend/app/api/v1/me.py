import uuid
from typing import Annotated

from fastapi import APIRouter, Query
from sqlalchemy import func, select, update
from sqlalchemy.dialects.postgresql import distinct_on

from app.api.deps import Auth, Db, member_permissions, memberships
from app.core.audit import audit
from app.core.errors import not_found
from app.core.security import utcnow
from app.models import ConsentRecord, Notification, UserSession
from app.models.enums import ConsentType
from app.schemas.auth import (
    ChangePasswordIn,
    ConsentIn,
    ConsentOut,
    DeviceOut,
    MembershipOut,
    MeOut,
    MfaCodeIn,
    MfaDisableIn,
    MfaSetupOut,
    NotificationOut,
    NotificationsOut,
    ProfileIn,
    RecoveryCodesOut,
)
from app.schemas.common import Message
from app.services import auth as auth_service

router = APIRouter(prefix="/me", tags=["Account"])

OPTIONAL_CONSENTS = (
    ConsentType.external_processing,
    ConsentType.shared_similarity_index,
    ConsentType.model_training,
)


@router.get("")
def me(auth: Auth, db: Db) -> MeOut:
    u = auth.user
    return MeOut(
        id=u.id,
        email=u.email,
        full_name=u.full_name,
        affiliation=u.affiliation,
        orcid=u.orcid,
        mfa_enabled=u.mfa_enabled_at is not None,
        platform_permissions=sorted(p.key for p in u.platform_role.permissions) if u.platform_role else [],
        memberships=[
            MembershipOut(
                organisation_id=m.organisation_id,
                name=m.organisation.name,
                kind=m.organisation.kind,
                roles=sorted(r.key for r in m.roles),
                permissions=sorted(member_permissions(m)),
            )
            for m in memberships(db, u.id)
        ],
    )


@router.patch("")
def update_profile(body: ProfileIn, auth: Auth, db: Db) -> MeOut:
    auth.user.full_name, auth.user.affiliation, auth.user.orcid = body.full_name, body.affiliation, body.orcid
    db.commit()
    return me(auth, db)


@router.post("/password")
def change_password(body: ChangePasswordIn, auth: Auth, db: Db) -> Message:
    auth_service.change_password(db, auth.user, auth.session, body.current_password, body.new_password, auth.ip)
    return Message(message="Password changed. Your other devices were signed out.")


@router.post("/mfa/setup")
def mfa_setup(auth: Auth, db: Db) -> MfaSetupOut:
    return MfaSetupOut(otpauth_uri=auth_service.mfa_begin(db, auth.user))


@router.post("/mfa/enable")
def mfa_enable(body: MfaCodeIn, auth: Auth, db: Db) -> RecoveryCodesOut:
    return RecoveryCodesOut(
        recovery_codes=auth_service.mfa_enable(db, auth.user, auth.session, body.code, auth.ip)
    )


@router.post("/mfa/disable")
def mfa_disable(body: MfaDisableIn, auth: Auth, db: Db) -> Message:
    auth_service.mfa_disable(db, auth.user, body.password, body.code, auth.ip)
    return Message(message="Two-step verification is off.")


@router.get("/sessions")
def sessions(auth: Auth, db: Db) -> list[DeviceOut]:
    rows = db.scalars(
        select(UserSession)
        .where(
            UserSession.user_id == auth.user.id,
            UserSession.revoked_at.is_(None),
            UserSession.expires_at > utcnow(),
        )
        .order_by(UserSession.rotated_at.desc())
    )
    return [
        DeviceOut(
            id=s.id,
            created_at=s.created_at,
            rotated_at=s.rotated_at,
            ip_address=s.ip_address,
            user_agent=s.user_agent,
            current=s.id == auth.session.id,
        )
        for s in rows
    ]


@router.delete("/sessions/{session_id}", status_code=204)
def revoke_session(session_id: uuid.UUID, auth: Auth, db: Db) -> None:
    row = db.scalar(select(UserSession).where(UserSession.id == session_id, UserSession.user_id == auth.user.id))
    if row is None:
        raise not_found("Session")
    row.revoked_at = row.revoked_at or utcnow()
    audit(db, "session.revoked", actor_id=auth.user.id, target=("session", row.id), ip=auth.ip)
    db.commit()


@router.get("/consents")
def consents(auth: Auth, db: Db) -> list[ConsentOut]:
    """Optional data uses. Each is off until you turn it on."""
    latest = {
        r.consent_type: r
        for r in db.scalars(
            select(ConsentRecord)
            .where(ConsentRecord.user_id == auth.user.id)
            .ext(distinct_on(ConsentRecord.consent_type))
            .order_by(ConsentRecord.consent_type, ConsentRecord.created_at.desc())
        )
    }
    return [
        ConsentOut(
            consent_type=t,
            granted=t in latest and latest[t].granted,
            updated_at=latest[t].created_at if t in latest else None,
        )
        for t in OPTIONAL_CONSENTS
    ]


@router.put("/consents")
def set_consent(body: ConsentIn, auth: Auth, db: Db) -> list[ConsentOut]:
    db.add(
        ConsentRecord(
            user_id=auth.user.id,
            consent_type=body.consent_type,
            granted=body.granted,
            document_version=auth_service.POLICY_VERSION,
            ip_address=auth.ip,
        )
    )
    db.commit()
    return consents(auth, db)


@router.get("/notifications")
def notifications(auth: Auth, db: Db, limit: Annotated[int, Query(ge=1, le=50)] = 20) -> NotificationsOut:
    mine = Notification.user_id == auth.user.id
    rows = db.scalars(select(Notification).where(mine).order_by(Notification.created_at.desc()).limit(limit))
    unread = db.scalar(select(func.count(Notification.id)).where(mine, Notification.read_at.is_(None))) or 0
    return NotificationsOut(items=[NotificationOut.model_validate(r) for r in rows], unread=unread)


@router.post("/notifications/read", status_code=204)
def mark_read(auth: Auth, db: Db) -> None:
    db.execute(
        update(Notification)
        .where(Notification.user_id == auth.user.id, Notification.read_at.is_(None))
        .values(read_at=utcnow())
    )
    db.commit()
