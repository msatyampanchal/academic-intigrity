from typing import Annotated

from fastapi import APIRouter, Cookie, Depends, Response

from app.api.deps import ClientInfo, Db, limit_ip
from app.core.config import get_settings
from app.core.errors import AppError
from app.schemas.auth import (
    EmailIn,
    LoginIn,
    LoginOut,
    MfaLoginIn,
    RegisterIn,
    ResetPasswordIn,
    SessionOut,
    TokenIn,
)
from app.schemas.common import Message
from app.services import auth
from app.services.auth import Tokens

router = APIRouter(prefix="/auth", tags=["Authentication"])
COOKIE = "aip_refresh"
RefreshCookie = Annotated[str | None, Cookie(alias=COOKIE)]


def _session(response: Response, tokens: Tokens) -> SessionOut:
    s = get_settings()
    if tokens.refresh:
        # Strict + a narrow path: never sent cross-site, nor to any other endpoint.
        response.set_cookie(
            COOKIE,
            tokens.refresh,
            max_age=s.refresh_token_days * 86400,
            httponly=True,
            secure=s.cookie_secure,
            samesite="strict",
            path="/api/v1/auth",
        )
    return SessionOut(access_token=tokens.access, expires_in=s.access_token_minutes * 60)


@router.post("/register", status_code=202, dependencies=[Depends(limit_ip("register", 20, 3600))])
def register(body: RegisterIn, db: Db, client: ClientInfo) -> Message:
    """Create an account. The answer is the same whether or not the address is already registered."""
    auth.register(
        db,
        email=body.email,
        password=body.password,
        full_name=body.full_name,
        affiliation=body.affiliation,
        client=client,
    )
    return Message(message="Check your email for a confirmation link.")


@router.post("/verify-email", dependencies=[Depends(limit_ip("token", 30, 600))])
def verify_email(body: TokenIn, db: Db) -> Message:
    auth.verify_email(db, body.token)
    return Message(message="Your email address is confirmed. You can sign in.")


@router.post("/resend-verification", status_code=202, dependencies=[Depends(limit_ip("email", 20, 3600))])
def resend_verification(body: EmailIn, db: Db) -> Message:
    auth.resend_verification(db, body.email)
    return Message(message="If that account needs confirming, a new link is on its way.")


@router.post("/login", dependencies=[Depends(limit_ip("login", 30, 60))])
def login(body: LoginIn, db: Db, client: ClientInfo, response: Response) -> LoginOut:
    result = auth.login(db, body.email, body.password, client)
    if isinstance(result, str):
        return LoginOut(mfa_required=True, ticket=result)
    return LoginOut(mfa_required=False, session=_session(response, result))


@router.post("/login/mfa", dependencies=[Depends(limit_ip("login", 30, 60))])
def login_mfa(body: MfaLoginIn, db: Db, client: ClientInfo, response: Response) -> SessionOut:
    return _session(response, auth.login_mfa(db, body.ticket, body.code, client))


@router.post("/refresh", dependencies=[Depends(limit_ip("refresh", 120, 60))])
def refresh(db: Db, client: ClientInfo, response: Response, cookie: RefreshCookie = None) -> SessionOut:
    """Exchange the refresh cookie for a new access token, rotating the cookie."""
    if cookie is None:
        raise AppError(401, "session_expired", "Sign in to continue.")
    return _session(response, auth.refresh(db, cookie, client))


@router.post("/logout")
def logout(db: Db, response: Response, cookie: RefreshCookie = None) -> Message:
    auth.logout(db, cookie)
    response.delete_cookie(COOKIE, path="/api/v1/auth")
    return Message(message="Signed out.")


@router.post("/forgot-password", status_code=202, dependencies=[Depends(limit_ip("email", 20, 3600))])
def forgot_password(body: EmailIn, db: Db) -> Message:
    auth.forgot_password(db, body.email)
    return Message(message="If that address has an account, a reset link is on its way.")


@router.post("/reset-password", dependencies=[Depends(limit_ip("token", 30, 600))])
def reset_password(body: ResetPasswordIn, db: Db, client: ClientInfo) -> Message:
    auth.reset_password(db, body.token, body.password, client)
    return Message(message="Your password has been changed. Sign in with the new one.")
