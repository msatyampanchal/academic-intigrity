import uuid
from typing import Annotated
from urllib.parse import quote

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile
from pydantic import BeforeValidator, Field

from app.api.deps import AnyWorkspace, ClientInfo, Db, Workspace, limit_ip, require
from app.core import ratelimit
from app.core.errors import AppError
from app.core.permissions import P
from app.models import Manuscript
from app.schemas.common import Page, PageParams, blank_to_none
from app.schemas.manuscripts import (
    DashboardOut,
    DownloadLink,
    ManuscriptDetail,
    ManuscriptSummary,
    OwnerOut,
    VersionOut,
)
from app.services import dashboard as dashboard_service
from app.services import manuscripts as service
from app.services.files import MEDIA_TYPES
from app.services.organisations import get_retention_days

router = APIRouter(prefix="/manuscripts", tags=["Manuscripts"])
files_router = APIRouter(prefix="/files", tags=["Manuscripts"])
dashboard_router = APIRouter(tags=["Dashboard"])

CanRead = Annotated[
    Workspace, Depends(require(P.manuscripts_read_own, P.manuscripts_read_all, P.manuscripts_read_assigned))
]
CanCreate = Annotated[Workspace, Depends(require(P.manuscripts_create))]
# The length limits sit on the inner str: a blank becomes None before they are checked.
Discipline = Annotated[Annotated[str, Field(max_length=120)] | None, BeforeValidator(blank_to_none), Form()]
Note = Annotated[Annotated[str, Field(max_length=1000)] | None, BeforeValidator(blank_to_none), Form()]


def _summary(m: Manuscript) -> dict:
    return dict(
        id=m.id,
        title=m.title,
        discipline=m.discipline,
        owner=OwnerOut.model_validate(m.owner),
        latest_version=VersionOut.model_validate(m.versions[-1]),
        version_count=len(m.versions),
        created_at=m.created_at,
        updated_at=m.updated_at,
    )


def _detail(db: Db, ws: Workspace, m: Manuscript) -> ManuscriptDetail:
    days = get_retention_days(db, m.organisation_id)
    return ManuscriptDetail(
        **_summary(m),
        versions=[VersionOut.model_validate(v) for v in reversed(m.versions)],
        can_edit=m.owner_id == ws.user.id and ws.can(P.manuscripts_create),
        expires_at=service.expires_at(m, days),
    )


def _read(file: UploadFile | None, text: str | None) -> tuple[str, bytes]:
    if (file is None) == (text is None):
        raise AppError(
            422,
            "validation_error",
            "Provide either a file or pasted text.",
            [{"field": "file", "message": "Provide either a file or pasted text."}],
        )
    if file is not None:
        return file.filename or "manuscript", file.file.read()
    assert text is not None  # noqa: S101 - exactly one is set
    return "pasted-text.txt", text.encode()


@router.post("", status_code=201)
def create(
    ws: CanCreate,
    db: Db,
    title: Annotated[str, Form(min_length=1, max_length=500)],
    discipline: Discipline = None,
    file: Annotated[UploadFile | None, File(description="PDF, DOCX, ODT, RTF, TXT or TEX")] = None,
    text: Annotated[str | None, BeforeValidator(blank_to_none), Form()] = None,
    allow_duplicate: Annotated[bool, Form()] = False,
) -> ManuscriptDetail:
    """Upload a manuscript as a file or as pasted text. It is encrypted before it is stored."""
    ratelimit.hit(f"upload:{ws.user.id}", 60, 3600)
    if not title.strip():
        raise AppError(
            422,
            "validation_error",
            "Some fields are not valid.",
            [{"field": "title", "message": "Enter a title."}],
        )
    name, data = _read(file, text)
    m = service.create(
        db,
        ws,
        title=title.strip(),
        discipline=discipline,
        filename=name,
        data=data,
        allow_duplicate=allow_duplicate,
    )
    return _detail(db, ws, m)


@router.get("")
def index(
    ws: CanRead,
    db: Db,
    page: PageParams,
    q: Annotated[str | None, Query(max_length=200, description="Title contains")] = None,
) -> Page[ManuscriptSummary]:
    rows, total = service.search(db, ws, page, q)
    return Page(
        items=[ManuscriptSummary(**_summary(m)) for m in rows],
        total=total,
        limit=page.limit,
        offset=page.offset,
    )


@router.get("/{manuscript_id}")
def detail(manuscript_id: uuid.UUID, ws: CanRead, db: Db) -> ManuscriptDetail:
    return _detail(db, ws, service.get(db, ws, manuscript_id))


@router.delete("/{manuscript_id}", status_code=204)
def delete(manuscript_id: uuid.UUID, ws: CanCreate, db: Db) -> None:
    """Permanently delete a manuscript and all of its versions. There is no undo."""
    service.delete(db, ws, manuscript_id)


@router.post("/{manuscript_id}/versions", status_code=201)
def add_version(
    manuscript_id: uuid.UUID,
    ws: CanCreate,
    db: Db,
    file: Annotated[UploadFile | None, File()] = None,
    text: Annotated[str | None, BeforeValidator(blank_to_none), Form()] = None,
    note: Note = None,
    allow_duplicate: Annotated[bool, Form()] = False,
) -> ManuscriptDetail:
    ratelimit.hit(f"upload:{ws.user.id}", 60, 3600)
    name, data = _read(file, text)
    m = service.add_version(
        db, ws, manuscript_id, filename=name, data=data, note=note, allow_duplicate=allow_duplicate
    )
    return _detail(db, ws, m)


@router.post("/{manuscript_id}/versions/{version_id}/download-link")
def download_link(manuscript_id: uuid.UUID, version_id: uuid.UUID, ws: CanRead, db: Db) -> DownloadLink:
    """A signed URL that works for a short time without further authentication."""
    url, expires = service.download_link(db, ws, manuscript_id, version_id)
    return DownloadLink(url=url, expires_at=expires)


@files_router.get(
    "/{token}",
    response_class=Response,
    dependencies=[Depends(limit_ip("file", 120, 60))],
    responses={200: {"content": {"application/octet-stream": {}}}},
)
def download(token: str, db: Db, client: ClientInfo) -> Response:
    version, data = service.read_download(db, token, client.ip)
    # Always an attachment: an uploaded file is never rendered on our origin.
    return Response(
        data,
        media_type=MEDIA_TYPES[version.format],
        headers={
            "Content-Disposition": f"attachment; filename*=UTF-8''{quote(version.original_filename)}",
            "Content-Security-Policy": "sandbox; default-src 'none'",
        },
    )


@dashboard_router.get("/dashboard")
def dashboard(ws: AnyWorkspace, db: Db) -> DashboardOut:
    data = dashboard_service.overview(db, ws)
    data["recent_manuscripts"] = [ManuscriptSummary(**_summary(m)) for m in data["recent_manuscripts"]]
    return DashboardOut.model_validate(data)
