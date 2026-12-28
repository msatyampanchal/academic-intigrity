"""Analysis jobs, engine results, similarity evidence, AI indicators and citations (used from Phase 2)."""

import uuid
from datetime import date, datetime

from pgvector.sqlalchemy import HALFVEC
from sqlalchemy import (
    BigInteger,
    CheckConstraint,
    ForeignKey,
    ForeignKeyConstraint,
    Index,
    Numeric,
    String,
    Text,
    UniqueConstraint,
    func,
    text,
)
from sqlalchemy.dialects.postgresql import ARRAY, JSONB
from sqlalchemy.orm import Mapped, mapped_column

from app.models.base import Base, IdMixin, TenantMixin, TimestampMixin, str_enum
from app.models.enums import (
    AiIndicatorLevel,
    AnalysisType,
    ClaimSupport,
    JobStatus,
    MatchClassification,
    ResultOutcome,
    VerificationStatus,
)


class AnalysisJob(IdMixin, TimestampMixin, Base):
    __tablename__ = "analysis_jobs"

    organisation_id: Mapped[uuid.UUID]
    version_id: Mapped[uuid.UUID]
    requested_by_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"))
    analysis_type: Mapped[AnalysisType] = mapped_column(str_enum(AnalysisType, "analysis_type"))
    status: Mapped[JobStatus] = mapped_column(str_enum(JobStatus, "job_status"))
    options: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    attempts: Mapped[int] = mapped_column(server_default=text("0"))
    error_code: Mapped[str | None] = mapped_column(String(80))
    idempotency_key: Mapped[str] = mapped_column(String(120))
    cancel_requested_at: Mapped[datetime | None]
    started_at: Mapped[datetime | None]
    finished_at: Mapped[datetime | None]

    __table_args__ = (
        ForeignKeyConstraint(
            ["version_id", "organisation_id"],
            ["manuscript_versions.id", "manuscript_versions.organisation_id"],
            ondelete="CASCADE",
        ),
        UniqueConstraint("organisation_id", "idempotency_key"),
        Index(None, "version_id"),
        Index(None, "status", "created_at"),
    )


class AnalysisResult(IdMixin, TenantMixin, Base):
    __tablename__ = "analysis_results"

    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("analysis_jobs.id", ondelete="CASCADE"), unique=True)
    outcome: Mapped[ResultOutcome] = mapped_column(str_enum(ResultOutcome, "result_outcome"))
    engine: Mapped[str] = mapped_column(String(80))
    engine_version: Mapped[str] = mapped_column(String(80))
    summary: Mapped[dict] = mapped_column(JSONB)
    limitations: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    # Which sources were actually searched, so a low score is never read as "checked everywhere".
    coverage: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    created_at: Mapped[datetime] = mapped_column(server_default=func.now())


class SourceDocument(IdMixin, TimestampMixin, Base):
    """A comparison source. organisation_id is NULL only for public/open or licensed material."""

    __tablename__ = "source_documents"

    organisation_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("organisations.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(80))
    external_id: Mapped[str] = mapped_column(String(300))
    title: Mapped[str] = mapped_column(Text)
    authors: Mapped[list] = mapped_column(JSONB, server_default=text("'[]'::jsonb"))
    published_on: Mapped[date | None]
    doi: Mapped[str | None] = mapped_column(String(300), index=True)
    url: Mapped[str | None] = mapped_column(Text)
    licence: Mapped[str | None] = mapped_column(String(120))
    retrieved_at: Mapped[datetime]
    is_retracted: Mapped[bool] = mapped_column(server_default=text("false"))
    embedding_model: Mapped[str | None] = mapped_column(String(80))  # set once its sentences are stored

    __table_args__ = (
        UniqueConstraint("organisation_id", "provider", "external_id", postgresql_nulls_not_distinct=True),
    )


class SourcePassage(IdMixin, Base):
    __tablename__ = "source_passages"

    source_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("source_documents.id", ondelete="CASCADE"))
    position: Mapped[int]
    content: Mapped[str] = mapped_column(Text)
    fingerprints: Mapped[list[int]] = mapped_column(ARRAY(BigInteger))

    __table_args__ = (
        UniqueConstraint("source_id", "position"),
        Index(None, "fingerprints", postgresql_using="gin"),
    )


class SourceSentence(Base):
    """Where a library sentence is in its source's text, and a vector for its meaning."""

    __tablename__ = "source_sentences"

    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("source_documents.id", ondelete="CASCADE"), primary_key=True
    )
    position: Mapped[int] = mapped_column(primary_key=True)
    char_start: Mapped[int]
    char_end: Mapped[int]
    embedding: Mapped[list[float]] = mapped_column(HALFVEC(384))

    __table_args__ = (
        Index(None, "embedding", postgresql_using="hnsw", postgresql_ops={"embedding": "halfvec_cosine_ops"}),
    )


class SimilarityMatch(IdMixin, TenantMixin, Base):
    """Positions only. The wording is read from the encrypted manuscript when someone views it."""

    __tablename__ = "similarity_matches"

    result_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("analysis_results.id", ondelete="CASCADE"), index=True)
    # Exactly one of the two: a library source, or another manuscript by the same author.
    source_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("source_documents.id"), index=True)
    source_version_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("manuscript_versions.id", ondelete="CASCADE"), index=True
    )
    classification: Mapped[MatchClassification] = mapped_column(
        str_enum(MatchClassification, "match_classification")
    )
    char_start: Mapped[int]
    char_end: Mapped[int]
    source_char_start: Mapped[int]
    source_char_end: Mapped[int]
    # [[word in manuscript, word in source, length], ...] for each identical run. Empty for a paraphrase, which
    # is why it can never add to the percentage. `strength` is then closeness in meaning.
    runs: Mapped[list[list[int]]] = mapped_column(JSONB)
    matched_words: Mapped[int]
    strength: Mapped[float] = mapped_column(Numeric(5, 4))
    is_cited: Mapped[bool]
    is_quoted: Mapped[bool]
    is_common: Mapped[bool]

    __table_args__ = (
        CheckConstraint(
            "strength BETWEEN 0 AND 1 AND char_end > char_start AND source_char_end > source_char_start",
            name="valid",
        ),
        CheckConstraint("num_nonnulls(source_id, source_version_id) = 1", name="one_source"),
    )


class AiDetectionResult(IdMixin, TenantMixin, Base):
    __tablename__ = "ai_detection_results"

    result_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("analysis_results.id", ondelete="CASCADE"), unique=True
    )
    level: Mapped[AiIndicatorLevel] = mapped_column(str_enum(AiIndicatorLevel, "ai_indicator_level"))
    score: Mapped[float | None] = mapped_column(Numeric(5, 4))
    confidence_low: Mapped[float | None] = mapped_column(Numeric(5, 4))
    confidence_high: Mapped[float | None] = mapped_column(Numeric(5, 4))
    model_name: Mapped[str] = mapped_column(String(120))
    model_version: Mapped[str] = mapped_column(String(80))
    validation_report_ref: Mapped[str] = mapped_column(String(200))

    __table_args__ = (
        # The database itself refuses a score attached to a non-result.
        CheckConstraint(
            "(level IN ('insufficient_evidence','inconclusive')) = (score IS NULL)",
            name="score_iff_conclusive",
        ),
    )


class SentenceAnalysis(IdMixin, TenantMixin, Base):
    __tablename__ = "sentence_analysis"

    result_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("analysis_results.id", ondelete="CASCADE"))
    chunk_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("document_chunks.id", ondelete="CASCADE"), index=True)
    signals: Mapped[dict] = mapped_column(JSONB)

    __table_args__ = (UniqueConstraint("result_id", "chunk_id"),)


class ManuscriptReference(IdMixin, TenantMixin, Base):
    """The brief's `references` table; REFERENCES is a reserved SQL word."""

    __tablename__ = "manuscript_references"

    version_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("manuscript_versions.id", ondelete="CASCADE"))
    position: Mapped[int]
    raw_text: Mapped[str] = mapped_column(Text)
    parsed: Mapped[dict] = mapped_column(JSONB, server_default=text("'{}'::jsonb"))
    doi: Mapped[str | None] = mapped_column(String(300))

    __table_args__ = (UniqueConstraint("version_id", "position"),)


class Citation(IdMixin, TenantMixin, Base):
    __tablename__ = "citations"

    version_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("manuscript_versions.id", ondelete="CASCADE"), index=True
    )
    reference_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("manuscript_references.id", ondelete="SET NULL"), index=True
    )
    raw_text: Mapped[str] = mapped_column(String(500))
    char_start: Mapped[int]
    char_end: Mapped[int]


class CitationVerification(IdMixin, TenantMixin, Base):
    """Metadata verification and claim support are separate columns because they are separate claims."""

    __tablename__ = "citation_verifications"

    result_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("analysis_results.id", ondelete="CASCADE"), index=True)
    reference_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("manuscript_references.id", ondelete="CASCADE"), index=True
    )
    provider: Mapped[str] = mapped_column(String(80))
    metadata_status: Mapped[VerificationStatus] = mapped_column(
        str_enum(VerificationStatus, "verification_status")
    )
    claim_support: Mapped[ClaimSupport] = mapped_column(str_enum(ClaimSupport, "claim_support"))
    evidence: Mapped[dict] = mapped_column(JSONB)
    checked_at: Mapped[datetime]
