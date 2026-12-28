"""Password hashing, signed tokens and opaque secrets."""

import hashlib
import hmac
import secrets
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError

from app.core.config import get_settings

_hasher = PasswordHasher()
# Verified when an account does not exist, so response time does not reveal that.
_DUMMY_HASH = _hasher.hash(secrets.token_urlsafe(16))


def utcnow() -> datetime:
    return datetime.now(UTC)


def hash_password(password: str) -> str:
    return _hasher.hash(password)


def verify_password(password: str, password_hash: str | None) -> bool:
    try:
        ok = _hasher.verify(password_hash or _DUMMY_HASH, password)
    except (VerificationError, InvalidHashError):
        return False
    return ok and password_hash is not None


def new_secret() -> str:
    return secrets.token_urlsafe(32)


def hash_secret(secret: str) -> str:
    """For high-entropy random tokens only; passwords use Argon2."""
    return hashlib.sha256(secret.encode()).hexdigest()


def same_secret(secret: str, digest: str | None) -> bool:
    return digest is not None and hmac.compare_digest(hash_secret(secret), digest)


def sign_token(kind: str, claims: dict[str, Any], ttl: timedelta) -> str:
    now = utcnow()
    return jwt.encode(
        {**claims, "kind": kind, "iat": now, "exp": now + ttl},
        get_settings().jwt_secret.get_secret_value(),
        algorithm="HS256",
    )


def read_token(kind: str, token: str) -> dict[str, Any] | None:
    """Claims, or None if the token is invalid, expired or was issued for another purpose."""
    try:
        claims = jwt.decode(
            token,
            get_settings().jwt_secret.get_secret_value(),
            algorithms=["HS256"],
            options={"require": ["exp", "kind"]},
        )
    except jwt.PyJWTError:
        return None
    return claims if claims["kind"] == kind else None
