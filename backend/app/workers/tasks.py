"""Background work. Every task is safe to run twice."""

import contextlib
import logging
import uuid
from typing import Any

from app.core.db import new_session
from app.engines.extraction import ExtractionFailed
from app.integrations import email
from app.services import pipeline, retention
from app.workers.celery_app import celery_app

log = logging.getLogger(__name__)


def dispatch(task: Any, *args: Any) -> None:
    """Queue a task after commit. A broker outage is logged, never surfaced as a failed request."""
    try:
        task.delay(*args)
    except Exception:
        log.exception("could not queue %s", task.name)


@celery_app.task(autoretry_for=(OSError,), retry_backoff=30, retry_backoff_max=1800, max_retries=8)
def send_email(to: str, template: str, context: dict[str, str]) -> None:
    email.send(to, template, context)


@celery_app.task(autoretry_for=(Exception,), retry_backoff=30, max_retries=5)
def purge_manuscript(manuscript_id: str) -> None:
    with new_session() as db:
        retention.purge(db, uuid.UUID(manuscript_id))


@celery_app.task(autoretry_for=(OSError,), retry_backoff=30, max_retries=5)
def extract_text(version_id: str) -> None:
    with new_session() as db, contextlib.suppress(pipeline.Gone, ExtractionFailed):
        pipeline.ensure_extracted(db, uuid.UUID(version_id))


@celery_app.task(soft_time_limit=1800)
def run_analysis(job_id: str) -> None:
    with new_session() as db:
        pipeline.run_analysis(db, uuid.UUID(job_id))


@celery_app.task
def resume_stalled() -> None:
    """Queue again whatever was lost with a worker or a broker. Running one twice is harmless."""
    with new_session() as db:
        versions, jobs = pipeline.stalled(db)
    for version_id in versions:
        dispatch(extract_text, str(version_id))
    for job_id in jobs:
        dispatch(run_analysis, str(job_id))


@celery_app.task
def retention_sweep() -> None:
    with new_session() as db:
        retention.sweep(db)


@celery_app.task
def housekeeping() -> None:
    with new_session() as db:
        retention.delete_expired_credentials(db)
