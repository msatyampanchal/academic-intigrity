"""Peer review (used from Phase 5)."""

import uuid
from datetime import datetime

from sqlalchemy import ForeignKey, ForeignKeyConstraint, String, Text, UniqueConstraint, text
from sqlalchemy.dialects.postgresql import JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, str_enum
from app.models.enums import (
    AssignmentStatus,
    CommentVisibility,
    Recommendation,
    ReviewStatus,
    SuggestionState,
)


class ReviewerAssignment(IdMixin, TimestampMixin, Base):
    __tablename__ = "reviewer_assignments"

    organisation_id: Mapped[uuid.UUID]
    manuscript_id: Mapped[uuid.UUID]
    reviewer_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    assigned_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    status: Mapped[AssignmentStatus] = mapped_column(str_enum(AssignmentStatus, "assignment_status"))
    due_at: Mapped[datetime | None]

    __table_args__ = (
        ForeignKeyConstraint(
            ["manuscript_id", "organisation_id"],
            ["manuscripts.id", "manuscripts.organisation_id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("manuscript_id", "reviewer_id"),
    )


class PeerReview(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "peer_reviews"

    assignment_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("reviewer_assignments.id", ondelete="CASCADE"), unique=True
    )
    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("manuscript_versions.id", ondelete="CASCADE"), index=True
    )
    status: Mapped[ReviewStatus] = mapped_column(str_enum(ReviewStatus, "review_status"))
    # Set only by a person: no engine writes to this column.
    recommendation: Mapped[Recommendation | None] = mapped_column(str_enum(Recommendation, "recommendation"))
    sections: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    submitted_at: Mapped[datetime | None]


class ReviewerComment(IdMixin, TenantMixin, TimestampMixin, Base):
    __tablename__ = "reviewer_comments"

    review_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("peer_reviews.id", ondelete="CASCADE"), index=True)
    author_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    category: Mapped[str] = mapped_column(String(60))
    body: Mapped[str] = mapped_column(Text)
    visibility: Mapped[CommentVisibility] = mapped_column(str_enum(CommentVisibility, "comment_visibility"))
    state: Mapped[SuggestionState] = mapped_column(str_enum(SuggestionState, "suggestion_state"))
    char_start: Mapped[int | None]
    char_end: Mapped[int | None]
    resolved_at: Mapped[datetime | None]
