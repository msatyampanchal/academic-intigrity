import uuid
from typing import Annotated

from fastapi import APIRouter, Depends, Header, Query, Response
from pydantic import Field

from app.api.deps import ClientInfo, Db, limit_ip
from app.api.v1.manuscripts import CanRead
from app.engines.similarity.score import Exclusions
from app.schemas.analysis import (
    DocumentOut,
    JobOut,
    LibraryOut,
    ReportIn,
    ReportOut,
    SimilarityIn,
    SimilarityOut,
    VerificationOut,
)
from app.schemas.common import Page, PageParams
from app.schemas.manuscripts import DownloadLink
from app.services import analysis as service
from app.services import reports as report_service
from app.services import sources

router = APIRouter(prefix="/analysis", tags=["Analysis"])
manuscript_router = APIRouter(prefix="/manuscripts", tags=["Analysis"])
reports_router = APIRouter(prefix="/reports", tags=["Reports"])
report_files_router = APIRouter(prefix="/files/reports", tags=["Reports"])
verify_router = APIRouter(prefix="/verify", tags=["Reports"])

IdempotencyKey = Annotated[
    str, Header(min_length=8, max_length=64, description="Any unique value. Repeating it returns the same job.")
]


@router.get("/similarity/library")
def similarity_library(ws: CanRead, db: Db) -> list[LibraryOut]:
    """What a similarity check compares with. Empty until an operator adds sources."""
    return [LibraryOut(**row) for row in sources.library(db)]


@router.post("/similarity", status_code=202)
def start_similarity(body: SimilarityIn, ws: CanRead, db: Db, idempotency_key: IdempotencyKey) -> JobOut:
    return service.start_similarity(db, ws, body.version_id, body.compare_own, idempotency_key)


@router.get("/{job_id}")
def get_analysis(job_id: uuid.UUID, ws: CanRead, db: Db) -> JobOut:
    return service.job_out(db, service.get_job(db, ws, job_id))


@router.post("/{job_id}/cancel")
def cancel_analysis(job_id: uuid.UUID, ws: CanRead, db: Db) -> JobOut:
    return service.cancel(db, ws, job_id)


@router.post("/{job_id}/retry", status_code=202)
def retry_analysis(job_id: uuid.UUID, ws: CanRead, db: Db) -> JobOut:
    return service.retry(db, ws, job_id)


@router.get("/{job_id}/similarity")
def read_similarity(
    job_id: uuid.UUID,
    ws: CanRead,
    db: Db,
    references: Annotated[bool, Query(description="Leave out the reference list")] = True,
    front_matter: Annotated[bool, Query(description="Leave out everything before the first heading")] = False,
    quoted: Annotated[bool, Query(description="Leave out matches in quotation marks")] = False,
    cited: Annotated[bool, Query(description="Leave out matches with a citation nearby")] = False,
    common: Annotated[bool, Query(description="Leave out phrases found in many sources")] = False,
    min_words: Annotated[int, Query(ge=0, le=100, description="Leave out shorter matches")] = 0,
    sources: Annotated[list[str], Field(max_length=300), Query(description="Sources to leave out")] = [],  # noqa: B006
) -> SimilarityOut:
    """The result, recalculated for these exclusions. The stored result does not change."""
    return service.similarity(
        db, ws, job_id, Exclusions(references, front_matter, quoted, cited, common, min_words, frozenset(sources))
    )


@manuscript_router.get("/{manuscript_id}/analyses")
def list_analyses(manuscript_id: uuid.UUID, ws: CanRead, db: Db) -> list[JobOut]:
    return service.list_jobs(db, ws, manuscript_id)


@manuscript_router.get("/{manuscript_id}/versions/{version_id}/text")
def read_text(manuscript_id: uuid.UUID, version_id: uuid.UUID, ws: CanRead, db: Db) -> DocumentOut:
    """The extracted text. Positions in every result refer to it."""
    return DocumentOut.model_validate(service.read_text(db, ws, version_id, manuscript_id))


@reports_router.post("", status_code=201)
def create_report(body: ReportIn, ws: CanRead, db: Db) -> ReportOut:
    return report_service.create(db, ws, body)


@reports_router.get("")
def list_reports(ws: CanRead, db: Db, page: PageParams, manuscript_id: uuid.UUID | None = None) -> Page[ReportOut]:
    items, total = report_service.search(db, ws, page, manuscript_id)
    return Page(items=items, total=total, limit=page.limit, offset=page.offset)


@reports_router.get("/{report_id}")
def get_report(report_id: uuid.UUID, ws: CanRead, db: Db) -> ReportOut:
    return report_service.get(db, ws, report_id)


@reports_router.post("/{report_id}/export")
def export_report(report_id: uuid.UUID, ws: CanRead, db: Db) -> DownloadLink:
    url, expires = report_service.export_link(db, ws, report_id)
    return DownloadLink(url=url, expires_at=expires)


@report_files_router.get(
    "/{token}",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {}}}},
    dependencies=[Depends(limit_ip("file", 120, 60))],
)
def download_report(token: str, db: Db, client: ClientInfo) -> Response:
    report, data = report_service.read_file(db, token, client.ip)
    name = f"similarity-report-{report.verification_code}.pdf"
    return Response(
        data, media_type="application/pdf", headers={"Content-Disposition": f'attachment; filename="{name}"'}
    )


@verify_router.get("/{code}", dependencies=[Depends(limit_ip("verify", 30, 60))])
def verify_report(code: Annotated[str, Field(max_length=40)], db: Db) -> VerificationOut:
    """Public: confirms that a report is genuine without revealing anything about the manuscript."""
    return report_service.verify(db, code)
