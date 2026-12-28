"""Reports, audit trail, API usage and support."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, Index, Numeric, String, Text, func, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, str_enum
from app.models.enums import ReportType, TicketStatus


class Report(IdMixin, TenantMixin, Base):
    __tablename__ = "reports"

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("manuscript_versions.id", ondelete="CASCADE"), index=True
    )
    created_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    report_type: Mapped[ReportType] = mapped_column(str_enum(ReportType, "report_type"))
    # Public verification exposes only this code, the hash and the issue date.
    verification_code: Mapped[str] = mapped_column(String(40), unique=True)
    content_sha256: Mapped[str] = mapped_column(String(64))
    result_ids: Mapped[list] = mapped_column(JSONB)
    options: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    storage_key: Mapped[str] = mapped_column(String(300), unique=True)
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    revoked_at: Mapped[datetime | None]


class ReportExport(IdMixin, TenantMixin, Base):
    __tablename__ = "report_exports"

    report_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("reports.id", ondelete="CASCADE"), index=True)
    requested_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    format: Mapped[str] = mapped_column(String(10))
    storage_key: Mapped[str | None] = mapped_column(String(300))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())
    expires_at: Mapped[datetime]


class AuditLog(IdMixin, Base):
    """Append-only, enforced by a database trigger.

    Ids are plain columns, not foreign keys: the trail must outlive what it describes, and a cascade
    would be an update.
    """

    __tablename__ = "audit_logs"

    organisation_id: Mapped[uuid.UUID | None]
    actor_id: Mapped[uuid.UUID | None]
    action: Mapped[str] = mapped_column(String(80))
    target_type: Mapped[str | None] = mapped_column(String(60))
    target_id: Mapped[uuid.UUID | None]
    ip_address: Mapped[str | None] = mapped_column(String(45))
    # Never manuscript titles or text.
    details: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.clock_timestamp())

    __table_args__ = (
        Index(None, "organisation_id", "created_at"),
        Index(None, "actor_id", "created_at"),
        Index(None, "created_at"),
    )


class ApiUsage(IdMixin, Base):
    """Metered calls to external providers and customer API calls: the basis for cost accounting."""

    __tablename__ = "api_usage"

    organisation_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("organisations.id", ondelete="SET NULL"))
    analysis_job_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("analysis_jobs.id", ondelete="SET NULL"), index=True
    )
    provider: Mapped[str] = mapped_column(String(80))
    operation: Mapped[str] = mapped_column(String(80))
    units: Mapped[int]
    cost_usd: Mapped[float] = mapped_column(Numeric(12, 6), server_default=text("0"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    __table_args__ = (Index(None, "organisation_id", "created_at"),)


class SupportTicket(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "support_tickets"

    requester_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    assignee_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"))
    subject: Mapped[str] = mapped_column(String(200))
    body: Mapped[str] = mapped_column(Text)
    status: Mapped[TicketStatus] = mapped_column(str_enum(TicketStatus, "ticket_status"))
