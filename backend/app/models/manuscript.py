"""Manuscripts, immutable versions, and the extracted structure findings point back to."""

import uuid
from datetime import datetime

from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, str_enum
from app.models.enums import DocumentFormat, ExtractionStatus, ScanStatus
from app.models.identity import User


class Manuscript(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "manuscripts"

    owner_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    title: Mapped[str] = mapped_column(String(500))  # blanked on deletion
    discipline: Mapped[str | None] = mapped_column(String(120))
    deleted_at: Mapped[datetime | None]
    deletion_reason: Mapped[str | None] = mapped_column(String(40))

    owner: Mapped[User] = relationship()
    versions: Mapped[list["ManuscriptVersion"]] = relationship(
        back_populates="manuscript", order_by="ManuscriptVersion.version_number"
    )

    __table_args__ = (
        # Target of composite foreign keys: a child row cannot name a different organisation.
        UniqueConstraint("id", "organisation_id"),
        Index(
            "ix_manuscripts_org_active",
            "organisation_id",
            "created_at",
            postgresql_where=text("deleted_at IS NULL"),
        ),
    )


class ManuscriptVersion(IdMixin, Base):
    __tablename__ = "manuscript_versions"

    manuscript_id: Mapped[uuid.UUID]
    organisation_id: Mapped[uuid.UUID]
    version_number: Mapped[int]
    uploaded_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    original_filename: Mapped[str] = mapped_column(String(255))
    format: Mapped[DocumentFormat] = mapped_column(str_enum(DocumentFormat, "document_format"))
    size_bytes: Mapped[int] = mapped_column(BigInteger)
    sha256: Mapped[str] = mapped_column(String(64))
    # NULL once the encrypted object has been destroyed.
    storage_key: Mapped[str | None] = mapped_column(String(300), unique=True)
    scan_status: Mapped[ScanStatus] = mapped_column(str_enum(ScanStatus, "scan_status"))
    page_count: Mapped[int | None]
    word_count: Mapped[int | None]  # filled by text extraction (Phase 2) for binary formats
    language: Mapped[str | None] = mapped_column(String(12))
    # The extracted text itself is an encrypted object beside the file, never a database column.
    extraction_status: Mapped[ExtractionStatus] = mapped_column(
        str_enum(ExtractionStatus, "extraction_status"), server_default="pending"
    )
    extraction_error: Mapped[str | None] = mapped_column(String(40))
    extraction_warnings: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    note: Mapped[str | None] = mapped_column(String(1000))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())

    manuscript: Mapped[Manuscript] = relationship(back_populates="versions")

    __table_args__ = (
        ForeignKeyConstraint(
            ["manuscript_id", "organisation_id"],
            ["manuscripts.id", "manuscripts.organisation_id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("manuscript_id", "version_number"),
        UniqueConstraint("id", "organisation_id"),
        Index(None, "organisation_id", "sha256"),
        CheckConstraint("size_bytes > 0 AND version_number > 0", name="positive"),
    )


class DocumentSection(IdMixin, TenantMixin, Base):
    __tablename__ = "document_sections"

    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("manuscript_versions.id", ondelete="CASCADE"))
    position: Mapped[int]
    kind: Mapped[str] = mapped_column(String(60))
    heading: Mapped[str | None] = mapped_column(String(500))
    char_start: Mapped[int]
    char_end: Mapped[int]
    page_start: Mapped[int | None]
    page_end: Mapped[int | None]

    __table_args__ = (UniqueConstraint("version_id", "position"),)


class DocumentChunk(IdMixin, TenantMixin, Base):
    """Sentence/paragraph with offsets into the extracted text.

    The pgvector embedding column is added in Phase 2, once an embedding model (and so a
    dimension) has been chosen by benchmark.
    """

    __tablename__ = "document_chunks"

    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("manuscript_versions.id", ondelete="CASCADE"))
    section_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("document_sections.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int]
    paragraph_index: Mapped[int]
    char_start: Mapped[int]
    char_end: Mapped[int]
    page: Mapped[int | None]
    content: Mapped[str] = mapped_column(Text)
    attributes: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))

    __table_args__ = (UniqueConstraint("version_id", "position"),)
