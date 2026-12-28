"""Tenants, membership, departments, invitations and retention policy."""

import uuid
from datetime import datetime

from sqlalchemy import CheckConstraint, ForeignKey, Index, String, UniqueConstraint, text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, str_enum
from app.models.enums import OrganisationKind
from app.models.identity import Role, User


class Organisation(IdMixin, TimestampMixin, Base):
    """A tenant. Each user also owns one 'personal' organisation, so isolation has a single code path."""

    __tablename__ = "organisations"

    name: Mapped[str] = mapped_column(String(200))
    kind: Mapped[OrganisationKind] = mapped_column(str_enum(OrganisationKind, "organisation_kind"))
    suspended_at: Mapped[datetime | None]
    deleted_at: Mapped[datetime | None]


class Department(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "departments"

    name: Mapped[str] = mapped_column(String(200))

    __table_args__ = (UniqueConstraint("organisation_id", "name"),)


class OrganisationMember(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "organisation_members"

    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"), index=True)
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))

    user: Mapped[User] = relationship()
    organisation: Mapped[Organisation] = relationship()
    department: Mapped[Department | None] = relationship()
    roles: Mapped[list[Role]] = relationship(secondary="organisation_member_roles")

    __table_args__ = (UniqueConstraint("organisation_id", "user_id"),)


class OrganisationMemberRole(Base):
    __tablename__ = "organisation_member_roles"

    member_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organisation_members.id", ondelete="CASCADE"), primary_key=True
    )
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id"), primary_key=True, index=True)


class OrganisationInvitation(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "organisation_invitations"

    email: Mapped[str] = mapped_column(String(320))
    role_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("roles.id"))
    department_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("departments.id", ondelete="SET NULL"))
    invited_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    token_hash: Mapped[str] = mapped_column(String(64), unique=True)
    expires_at: Mapped[datetime]
    accepted_at: Mapped[datetime | None]
    revoked_at: Mapped[datetime | None]

    role: Mapped[Role] = relationship()
    organisation: Mapped[Organisation] = relationship()

    __table_args__ = (
        Index(
            "uq_organisation_invitations_open",
            "organisation_id",
            "email",
            unique=True,
            postgresql_where=text("accepted_at IS NULL AND revoked_at IS NULL"),
        ),
    )


class DataRetentionSetting(IdMixin, TimestampMixin, Base):
    __tablename__ = "data_retention_settings"

    organisation_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("organisations.id", ondelete="CASCADE"), unique=True
    )
    # NULL = keep until the owner deletes it.
    manuscript_retention_days: Mapped[int | None]
    updated_by_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"))

    __table_args__ = (CheckConstraint("manuscript_retention_days BETWEEN 1 AND 3650", name="retention_range"),)
