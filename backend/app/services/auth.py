"""Accounts, sign-in, sessions and multi-factor authentication."""

import base64
import re
import secrets
import uuid
from datetime import timedelta
from typing import NamedTuple

import pyotp
from sqlalchemy import select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core import ratelimit
from app.core.audit import audit
from app.core.config import get_settings
from app.core.crypto import decrypt, encrypt
from app.core.errors import AppError
from app.core.permissions import SCHOLAR, WORKSPACE_OWNER
from app.core.security import (
    hash_password,
    hash_secret,
    new_secret,
    read_token,
    same_secret,
    sign_token,
    utcnow,
    verify_password,
)
from app.models import (
    ConsentRecord,
    Organisation,
    OrganisationMember,
    Role,
    User,
    UserSession,
    UserToken,
)
from app.models.enums import ConsentType, OrganisationKind, TokenPurpose
from app.workers.tasks import dispatch, send_email

POLICY_VERSION = "2026-12-draft"
REFRESH_GRACE = timedelta(seconds=20)
TOKEN_TTL = {TokenPurpose.verify_email: timedelta(hours=24), TokenPurpose.reset_password: timedelta(hours=1)}


class Client(NamedTuple):
    ip: str | None
    user_agent: str | None


class Tokens(NamedTuple):
    access: str
    refresh: str | None  # None: keep the cookie the browser already has


def active_user_by_email(db: Session, email: str) -> User | None:
    return db.scalar(select(User).where(User.email == email.lower(), User.deleted_at.is_(None)))


def roles_by_key(db: Session, *keys: str) -> list[Role]:
    roles = list(db.scalars(select(Role).where(Role.key.in_(keys))))
    if len(roles) != len(set(keys)):
        raise RuntimeError("Role catalogue is missing; run `python -m app.cli sync-rbac`.")
    return roles


# --- registration and email tokens ---------------------------------------------------------------


def create_user(db: Session, *, email: str, password: str, full_name: str, affiliation: str | None) -> User:
    """Create a user and their personal workspace. The caller commits."""
    user = User(
        email=email.lower(),
        password_hash=hash_password(password),
        full_name=full_name,
        affiliation=affiliation,
    )
    workspace = Organisation(name="Personal workspace", kind=OrganisationKind.personal)
    db.add_all([user, workspace])
    db.flush()
    db.add(
        OrganisationMember(
            user_id=user.id, organisation_id=workspace.id, roles=roles_by_key(db, SCHOLAR, WORKSPACE_OWNER)
        )
    )
    return user


def register(
    db: Session, *, email: str, password: str, full_name: str, affiliation: str | None, client: Client
) -> None:
    """Behaves identically whether or not the address is taken; only the inbox owner learns which."""
    ratelimit.hit(f"register-email:{email.lower()}", 5, 3600)
    existing = active_user_by_email(db, email)
    if existing is None:
        try:
            user = create_user(db, email=email, password=password, full_name=full_name, affiliation=affiliation)
            for consent in (ConsentType.terms_of_service, ConsentType.privacy_policy):
                db.add(
                    ConsentRecord(
                        user_id=user.id,
                        consent_type=consent,
                        granted=True,
                        document_version=POLICY_VERSION,
                        ip_address=client.ip,
                    )
                )
            token = _issue_token(db, user, TokenPurpose.verify_email)
            audit(db, "user.registered", actor_id=user.id, target=("user", user.id), ip=client.ip)
            db.commit()
        except IntegrityError:  # two registrations raced; the other one sent the email
            db.rollback()
            return
        dispatch(send_email, user.email, "verify_email", {"name": user.full_name, "token": token})
        return
    hash_password(password)  # keep timing comparable
    if existing.email_verified_at:
        dispatch(send_email, existing.email, "already_registered", {"name": existing.full_name})
    else:
        _send_token(db, existing, TokenPurpose.verify_email)


def _issue_token(db: Session, user: User, purpose: TokenPurpose) -> str:
    """Issue a single-use token, invalidating earlier ones for the same purpose."""
    db.execute(
        update(UserToken)
        .where(UserToken.user_id == user.id, UserToken.purpose == purpose, UserToken.used_at.is_(None))
        .values(used_at=utcnow())
    )
    token = new_secret()
    db.add(
        UserToken(
            user_id=user.id,
            purpose=purpose,
            token_hash=hash_secret(token),
            expires_at=utcnow() + TOKEN_TTL[purpose],
        )
    )
    return token


def _send_token(db: Session, user: User, purpose: TokenPurpose) -> None:
    token = _issue_token(db, user, purpose)
    db.commit()
    dispatch(send_email, user.email, purpose.value, {"name": user.full_name, "token": token})


def _redeem(db: Session, token: str, purpose: TokenPurpose) -> User:
    row = db.scalar(
        select(UserToken)
        .where(UserToken.token_hash == hash_secret(token), UserToken.purpose == purpose)
        .with_for_update()
    )
    if row is None or row.used_at or row.expires_at < utcnow():
        raise AppError(400, "invalid_token", "This link is invalid or has expired. Request a new one.")
    row.used_at = utcnow()
    return db.get_one(User, row.user_id)


def verify_email(db: Session, token: str) -> None:
    user = _redeem(db, token, TokenPurpose.verify_email)
    user.email_verified_at = user.email_verified_at or utcnow()
    audit(db, "user.email_verified", actor_id=user.id, target=("user", user.id))
    db.commit()


def resend_verification(db: Session, email: str) -> None:
    ratelimit.hit(f"token-email:{email.lower()}", 5, 3600)
    user = active_user_by_email(db, email)
    if user and not user.email_verified_at:
        _send_token(db, user, TokenPurpose.verify_email)


def forgot_password(db: Session, email: str) -> None:
    ratelimit.hit(f"token-email:{email.lower()}", 5, 3600)
    user = active_user_by_email(db, email)
    if user and not user.suspended_at:
        _send_token(db, user, TokenPurpose.reset_password)


def reset_password(db: Session, token: str, password: str, client: Client) -> None:
    user = _redeem(db, token, TokenPurpose.reset_password)
    user.password_hash = hash_password(password)
    user.email_verified_at = user.email_verified_at or utcnow()  # the link proved control of the inbox
    revoke_sessions(db, user.id)
    audit(db, "user.password_reset", actor_id=user.id, target=("user", user.id), ip=client.ip)
    db.commit()
    _notify_security(user, "Your password was reset and every device was signed out.")


# --- sign-in -------------------------------------------------------------------------------------


def login(db: Session, email: str, password: str, client: Client) -> Tokens | str:
    """Returns tokens, or a short-lived MFA ticket (str) when a second factor is needed."""
    bucket = f"login-fail:{email.lower()}"
    ratelimit.check(bucket, 20)
    user = active_user_by_email(db, email)
    if not verify_password(password, user.password_hash if user else None) or user is None:
        ratelimit.hit(bucket, 20, 900)
        audit(db, "user.login_failed", target=("user", user.id) if user else None, ip=client.ip)
        db.commit()
        raise AppError(401, "invalid_credentials", "Email or password is incorrect.")
    # Account state is only revealed to someone who knows the password.
    if user.suspended_at:
        raise AppError(403, "account_suspended", "This account is suspended. Contact support.")
    if not user.email_verified_at:
        raise AppError(403, "email_not_verified", "Confirm your email address before signing in.")
    if user.mfa_enabled_at:
        return sign_token("mfa", {"sub": str(user.id)}, timedelta(minutes=5))
    return _start_session(db, user, client, mfa=False)


def login_mfa(db: Session, ticket: str, code: str, client: Client) -> Tokens:
    claims = read_token("mfa", ticket)
    if claims is None:
        raise AppError(401, "mfa_expired", "Sign in again: the verification step timed out.")
    ratelimit.hit(f"mfa:{claims['sub']}", 10, 900)
    user = db.scalar(
        select(User)
        .where(User.id == uuid.UUID(claims["sub"]), User.deleted_at.is_(None), User.suspended_at.is_(None))
        .with_for_update()
    )
    if user is None or not user.mfa_enabled_at or not _check_second_factor(user, code):
        audit(db, "user.mfa_failed", target=("user", user.id) if user else None, ip=client.ip)
        db.commit()
        raise AppError(401, "invalid_code", "That code is not correct.")
    return _start_session(db, user, client, mfa=True)


def _start_session(db: Session, user: User, client: Client, *, mfa: bool) -> Tokens:
    secret = new_secret()
    session = UserSession(
        user_id=user.id,
        refresh_hash=hash_secret(secret),
        mfa_verified=mfa,
        ip_address=client.ip,
        user_agent=(client.user_agent or "")[:400] or None,
        expires_at=utcnow() + timedelta(days=get_settings().refresh_token_days),
    )
    user.last_login_at = utcnow()
    db.add(session)
    db.flush()
    audit(db, "user.login", actor_id=user.id, target=("session", session.id), ip=client.ip)
    db.commit()
    return Tokens(_access_token(session), f"{session.id}.{secret}")


def _access_token(session: UserSession) -> str:
    return sign_token(
        "access",
        {"sub": str(session.user_id), "sid": str(session.id)},
        timedelta(minutes=get_settings().access_token_minutes),
    )


def refresh(db: Session, cookie: str | None, client: Client) -> Tokens:
    invalid = AppError(401, "session_expired", "Your session has ended. Sign in again.")
    session_id, _, secret = (cookie or "").partition(".")
    try:
        sid = uuid.UUID(session_id)
    except ValueError:
        raise invalid from None
    session = db.scalar(select(UserSession).where(UserSession.id == sid).with_for_update())
    now = utcnow()
    if session is None or session.revoked_at or session.expires_at < now:
        raise invalid
    user = db.get_one(User, session.user_id)
    if user.suspended_at or user.deleted_at:
        raise invalid

    if same_secret(secret, session.refresh_hash):
        new = new_secret()
        session.previous_refresh_hash, session.refresh_hash = session.refresh_hash, hash_secret(new)
        session.rotated_at = now
        db.commit()
        return Tokens(_access_token(session), f"{session.id}.{new}")
    if same_secret(secret, session.previous_refresh_hash) and now - session.rotated_at < REFRESH_GRACE:
        # Two tabs refreshed together. The browser already received the newer cookie.
        return Tokens(_access_token(session), None)

    # A rotated-out token came back: assume it was stolen and end the session for both parties.
    session.revoked_at = now
    audit(db, "session.refresh_reuse_detected", actor_id=user.id, target=("session", session.id), ip=client.ip)
    db.commit()
    raise invalid


def logout(db: Session, cookie: str | None) -> None:
    session_id, _, secret = (cookie or "").partition(".")
    try:
        session = db.get(UserSession, uuid.UUID(session_id))
    except ValueError:
        return
    if (
        session
        and not session.revoked_at
        and (same_secret(secret, session.refresh_hash) or same_secret(secret, session.previous_refresh_hash))
    ):
        session.revoked_at = utcnow()
        audit(db, "user.logout", actor_id=session.user_id, target=("session", session.id))
        db.commit()


def revoke_sessions(db: Session, user_id: uuid.UUID, *, keep: uuid.UUID | None = None) -> None:
    stmt = update(UserSession).where(UserSession.user_id == user_id, UserSession.revoked_at.is_(None))
    if keep:
        stmt = stmt.where(UserSession.id != keep)
    db.execute(stmt.values(revoked_at=utcnow()))


def change_password(db: Session, user: User, session: UserSession, current: str, new: str, ip: str | None) -> None:
    ratelimit.hit(f"reauth:{user.id}", 10, 900)
    if not verify_password(current, user.password_hash):
        raise AppError(400, "invalid_credentials", "Your current password is not correct.")
    user.password_hash = hash_password(new)
    revoke_sessions(db, user.id, keep=session.id)
    audit(db, "user.password_changed", actor_id=user.id, target=("user", user.id), ip=ip)
    db.commit()
    _notify_security(user, "Your password was changed and your other devices were signed out.")


def _notify_security(user: User, event: str) -> None:
    dispatch(send_email, user.email, "security_notice", {"name": user.full_name, "event": event})


# --- multi-factor authentication -----------------------------------------------------------------


def mfa_begin(db: Session, user: User) -> str:
    """Store a pending secret and return its otpauth:// URI."""
    if user.mfa_enabled_at:
        raise AppError(409, "mfa_already_enabled", "Two-step verification is already on.")
    secret = pyotp.random_base32()
    user.mfa_secret_encrypted = encrypt(secret.encode(), context=f"mfa:{user.id}")
    db.commit()
    return pyotp.TOTP(secret).provisioning_uri(user.email, issuer_name=get_settings().platform_name)


def mfa_enable(db: Session, user: User, session: UserSession, code: str, ip: str | None) -> list[str]:
    ratelimit.hit(f"mfa:{user.id}", 10, 900)
    if user.mfa_enabled_at or not user.mfa_secret_encrypted:
        raise AppError(409, "mfa_not_started", "Start two-step verification set-up again.")
    if not _check_totp(user, code):
        raise AppError(400, "invalid_code", "That code is not correct. Check your device's clock.")
    raw = [base64.b32encode(secrets.token_bytes(10)).decode().lower() for _ in range(10)]
    codes = [f"{c[:8]}-{c[8:]}" for c in raw]
    user.mfa_recovery_hashes = [hash_secret(c) for c in codes]
    user.mfa_enabled_at = utcnow()
    session.mfa_verified = True
    revoke_sessions(db, user.id, keep=session.id)  # the others never passed a second factor
    audit(db, "user.mfa_enabled", actor_id=user.id, target=("user", user.id), ip=ip)
    db.commit()
    _notify_security(user, "Two-step verification was turned on.")
    return codes


def mfa_disable(db: Session, user: User, password: str, code: str, ip: str | None) -> None:
    ratelimit.hit(f"mfa:{user.id}", 10, 900)
    if not user.mfa_enabled_at:
        raise AppError(409, "mfa_not_enabled", "Two-step verification is not on.")
    if not verify_password(password, user.password_hash) or not _check_second_factor(user, code):
        raise AppError(400, "invalid_credentials", "The password or code is not correct.")
    user.mfa_enabled_at = user.mfa_secret_encrypted = user.mfa_last_timestep = None
    user.mfa_recovery_hashes = []
    audit(db, "user.mfa_disabled", actor_id=user.id, target=("user", user.id), ip=ip)
    db.commit()
    _notify_security(user, "Two-step verification was turned off.")


def _check_totp(user: User, code: str) -> bool:
    if not user.mfa_secret_encrypted or not re.fullmatch(r"\d{6}", code):
        return False
    totp = pyotp.TOTP(decrypt(user.mfa_secret_encrypted, context=f"mfa:{user.id}").decode())
    now = utcnow()
    for offset in (0, -1, 1):
        step = totp.timecode(now) + offset
        if pyotp.utils.strings_equal(totp.generate_otp(step), code):
            if user.mfa_last_timestep is not None and step <= user.mfa_last_timestep:
                return False  # each code works once
            user.mfa_last_timestep = step
            return True
    return False


def _check_second_factor(user: User, code: str) -> bool:
    code = code.strip().lower().replace(" ", "")
    if _check_totp(user, code):
        return True
    digest = hash_secret(code)
    if digest in user.mfa_recovery_hashes:
        user.mfa_recovery_hashes = [h for h in user.mfa_recovery_hashes if h != digest]
        return True
    return False
