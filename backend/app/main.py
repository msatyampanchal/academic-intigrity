import logging

from fastapi import APIRouter, FastAPI
from fastapi.responses import JSONResponse
from starlette.formparsers import MultiPartParser

from app.api.v1 import admin, analysis, auth, manuscripts, me, organisation
from app.core.config import get_settings
from app.core.errors import install_error_handlers
from app.core.middleware import BodyLimitMiddleware, RequestContextMiddleware
from app.schemas.common import ErrorResponse
from app.services import health

logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s %(message)s")


def create_app() -> FastAPI:
    settings = get_settings()
    errors = {code: {"model": ErrorResponse} for code in (401, 403, 404, 409, 422, 429)}
    app = FastAPI(
        title=f"{settings.platform_name} API",
        version="1.0.0",
        description=(
            "Decision support for academic integrity. Results are evidence for a person to assess, "
            "never a finding of misconduct.\n\nAuthenticate with `Authorization: Bearer <access token>`. "
            "Choose an organisation with `X-Organisation-Id`; without it, requests act in your personal "
            "workspace."
        ),
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        generate_unique_id_function=lambda route: route.name,
    )
    install_error_handlers(app)
    # Keep uploads in memory: Starlette otherwise writes files over 1 MB to disk, unencrypted.
    MultiPartParser.spool_max_size = settings.max_upload_bytes + 1024 * 1024
    # Allow 1 MB on top of the file for multipart framing and form fields.
    app.add_middleware(BodyLimitMiddleware, max_bytes=settings.max_upload_bytes + 1024 * 1024)
    app.add_middleware(RequestContextMiddleware)

    v1 = APIRouter(prefix="/api/v1", responses=errors)
    for router in (
        auth.router,
        me.router,
        organisation.router,
        organisation.invitations,
        manuscripts.router,
        manuscripts.files_router,
        manuscripts.dashboard_router,
        analysis.manuscript_router,
        analysis.router,
        analysis.reports_router,
        analysis.report_files_router,
        analysis.verify_router,
        admin.router,
    ):
        v1.include_router(router)
    app.include_router(v1)

    @app.get("/api/health/live", tags=["Health"])
    def live() -> dict[str, str]:
        return {"status": "ok"}

    @app.get("/api/health/ready", tags=["Health"])
    def ready() -> JSONResponse:
        """Ready when the database answers. Redis is excluded: the API degrades without it."""
        ok = health.check("Database", health.database).ok
        return JSONResponse({"status": "ok" if ok else "unavailable"}, status_code=200 if ok else 503)

    return app


app = create_app()
