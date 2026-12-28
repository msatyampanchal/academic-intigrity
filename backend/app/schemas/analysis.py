import uuid
from datetime import date, datetime

from pydantic import Field

from app.models.enums import AnalysisType, JobStatus, MatchClassification, ReportType, ResultOutcome
from app.schemas.common import In, Out


class SimilarityIn(In):
    version_id: uuid.UUID
    compare_own: bool = Field(False, description="Also compare with the author's other manuscripts here.")


class JobOut(Out):
    id: uuid.UUID
    version_id: uuid.UUID
    analysis_type: AnalysisType
    status: JobStatus
    error_code: str | None
    attempts: int
    compare_own: bool
    outcome: ResultOutcome | None
    created_at: datetime
    finished_at: datetime | None


class LibraryOut(Out):
    provider: str
    documents: int
    updated_at: datetime


class ParaphraseCoverageOut(Out):
    documents: int
    model: str
    engine_version: str


class CoverageOut(Out):
    library: list[LibraryOut]
    library_compared: int
    own_requested: bool
    own_compared: int
    paraphrase: ParaphraseCoverageOut | None = Field(None, description="Null if paraphrases were not looked for")


class LimitationOut(Out):
    code: str
    text: str


class SourceOut(Out):
    id: str
    kind: str = Field(description="library or own")
    title: str
    authors: list[str]
    published_on: date | None
    doi: str | None
    url: str | None
    licence: str | None
    provider: str | None
    retrieved_at: datetime | None
    is_retracted: bool
    manuscript_id: uuid.UUID | None
    matches: int
    paraphrases: int
    words: int = Field(description="Words covered by this source's included matches")
    percent: float
    excluded: bool


class ExcerptOut(Out):
    before: str
    text: str
    after: str
    identical: list[tuple[int, int]] = Field(description="Identical runs, as positions in `text`")


class MatchOut(Out):
    id: uuid.UUID
    source_id: str
    classification: MatchClassification
    char_start: int
    char_end: int
    identical: list[tuple[int, int]] = Field(description="Identical runs, as positions in the document text")
    words: int
    strength: float
    section: str
    page: int | None
    quoted: bool
    cited: bool
    common: bool
    included: bool
    source: ExcerptOut


class ParaphraseOut(Out):
    """A passage close in meaning to a source. Never part of the percentage."""

    id: uuid.UUID
    source_id: str
    char_start: int
    char_end: int
    words: int
    similarity: float = Field(description="Closeness in meaning from a model, 0 to 1. Not a probability.")
    section: str
    page: int | None
    quoted: bool
    cited: bool
    included: bool
    source: ExcerptOut


class SectionOut(Out):
    kind: str
    words: int
    matched_words: int
    percent: float


class SimilarityOut(Out):
    job: JobOut
    outcome: ResultOutcome
    engine: str
    engine_version: str
    percent: float | None = Field(description="Null unless the outcome is conclusive")
    percent_before_exclusions: float | None
    matched_words: int
    words_in_scope: int
    total_words: int
    sources: list[SourceOut]
    matches: list[MatchOut]
    paraphrases: list[ParaphraseOut] = Field(description="Listed for reading. Not part of the percentage.")
    hidden_matches: int = Field(description="Matches with manuscripts you may not open. Not counted here.")
    sections: list[SectionOut]
    coverage: CoverageOut
    limitations: list[LimitationOut]


class SectionMark(Out):
    kind: str
    heading: str | None
    start: int
    end: int


class DocumentOut(Out):
    text: str
    paragraphs: list[tuple[int, int]]
    sections: list[SectionMark]
    page_starts: list[int]
    language: str | None
    word_count: int
    warnings: list[str]


class ExclusionsIn(In):
    references: bool = True
    front_matter: bool = False
    quoted: bool = False
    cited: bool = False
    common: bool = False
    min_words: int = Field(0, ge=0, le=100)
    sources: list[str] = Field(default_factory=list, max_length=300)


class ReportIn(In):
    job_id: uuid.UUID
    exclusions: ExclusionsIn = ExclusionsIn()
    include_author: bool = True


class ReportOut(Out):
    id: uuid.UUID
    manuscript_id: uuid.UUID
    manuscript_title: str
    version_number: int
    report_type: ReportType
    verification_code: str
    content_sha256: str
    percent: float
    created_at: datetime


class VerificationOut(Out):
    valid: bool
    issued_at: datetime | None
    content_sha256: str | None
