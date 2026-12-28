import re
import uuid
from datetime import datetime
from typing import Annotated, Literal

from pydantic import AfterValidator, BeforeValidator, Field

from app.models.enums import ConsentType, OrganisationKind
from app.schemas.common import Email, In, Name, OptionalText, Out, Password, blank_to_none

Token = Annotated[str, Field(min_length=10, max_length=200)]


class RegisterIn(In):
    email: Email
    password: Password
    full_name: Name
    affiliation: OptionalText = None
    accept_terms: Literal[True] = Field(description="Must be true: terms of service and privacy policy")


class LoginIn(In):
    email: Email
    password: Annotated[str, Field(min_length=1, max_length=200)]


class MfaLoginIn(In):
    ticket: Annotated[str, Field(max_length=2000)]
    code: Annotated[str, Field(min_length=6, max_length=20)]


class EmailIn(In):
    email: Email


class TokenIn(In):
    token: Token


class ResetPasswordIn(In):
    token: Token
    password: Password


class SessionOut(Out):
    access_token: str
    expires_in: int = Field(description="Seconds until the access token expires")


class LoginOut(Out):
    mfa_required: bool
    ticket: str | None = Field(None, description="Present when mfa_required; send to /auth/login/mfa")
    session: SessionOut | None = None


class ChangePasswordIn(In):
    current_password: Annotated[str, Field(max_length=200)]
    new_password: Password


class MfaSetupOut(Out):
    otpauth_uri: str


class MfaCodeIn(In):
    code: Annotated[str, Field(min_length=6, max_length=20)]


class MfaDisableIn(MfaCodeIn):
    password: Annotated[str, Field(max_length=200)]


class RecoveryCodesOut(Out):
    recovery_codes: list[str]


class DeviceOut(Out):
    id: uuid.UUID
    created_at: datetime
    rotated_at: datetime
    ip_address: str | None
    user_agent: str | None
    current: bool


def _orcid(value: str | None) -> str | None:
    if value is None:
        return None
    value = value.removeprefix("https://orcid.org/").upper()
    if not re.fullmatch(r"(\d{4}-){3}\d{3}[\dX]", value):
        raise ValueError("Enter an ORCID iD like 0000-0002-1825-0097.")
    total = 0
    for digit in value.replace("-", "")[:-1]:
        total = (total + int(digit)) * 2
    check = (12 - total % 11) % 11
    if value[-1] != ("X" if check == 10 else str(check)):
        raise ValueError("That ORCID iD has a typing error (its check digit does not match).")
    return value


class ProfileIn(In):
    full_name: Name
    affiliation: OptionalText = None
    orcid: Annotated[str | None, BeforeValidator(blank_to_none), AfterValidator(_orcid)] = None


class MembershipOut(Out):
    organisation_id: uuid.UUID
    name: str
    kind: OrganisationKind
    roles: list[str]
    permissions: list[str]


class MeOut(Out):
    id: uuid.UUID
    email: str
    full_name: str
    affiliation: str | None
    orcid: str | None
    mfa_enabled: bool
    platform_permissions: list[str]
    memberships: list[MembershipOut]


class ConsentOut(Out):
    consent_type: ConsentType
    granted: bool
    updated_at: datetime | None


class ConsentIn(In):
    consent_type: Literal[
        ConsentType.external_processing, ConsentType.shared_similarity_index, ConsentType.model_training
    ]
    granted: bool


class NotificationOut(Out):
    id: uuid.UUID
    kind: str
    title: str
    body: str
    link: str | None
    created_at: datetime
    read_at: datetime | None


class NotificationsOut(Out):
    items: list[NotificationOut]
    unread: int
