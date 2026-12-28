import uuid
from datetime import date, datetime
from typing import Literal

from app.models.enums import AnalysisType, DocumentFormat, ExtractionStatus, ScanStatus
from app.schemas.common import Out


class VersionOut(Out):
    id: uuid.UUID
    version_number: int
    original_filename: str
    format: DocumentFormat
    size_bytes: int
    sha256: str
    scan_status: ScanStatus
    page_count: int | None
    word_count: int | None
    language: str | None
    extraction_status: ExtractionStatus
    extraction_error: str | None
    note: str | None
    created_at: datetime


class OwnerOut(Out):
    id: uuid.UUID
    full_name: str


class ManuscriptSummary(Out):
    id: uuid.UUID
    title: str
    discipline: str | None
    owner: OwnerOut
    latest_version: VersionOut
    version_count: int
    created_at: datetime
    updated_at: datetime


class ManuscriptDetail(ManuscriptSummary):
    versions: list[VersionOut]
    can_edit: bool
    expires_at: datetime | None


class DownloadLink(Out):
    url: str
    expires_at: datetime


class AnalysisCount(Out):
    type: AnalysisType
    completed: int
    pending: int


class MonthlyUploads(Out):
    month: date
    uploads: int


class ActivityOut(Out):
    id: uuid.UUID
    action: str
    target_type: str | None
    target_id: uuid.UUID | None
    created_at: datetime


class DashboardOut(Out):
    scope: Literal["own", "organisation"]
    manuscripts: int
    versions: int
    storage_bytes: int
    credits: int
    reports: int
    analyses: list[AnalysisCount]
    monthly_uploads: list[MonthlyUploads]
    recent_manuscripts: list[ManuscriptSummary]
    recent_activity: list[ActivityOut]
