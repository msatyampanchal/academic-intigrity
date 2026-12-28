from celery import Celery

from app.core.config import get_settings

settings = get_settings()
celery_app = Celery("aip", broker=settings.redis_url, include=["app.workers.tasks"])
celery_app.conf.update(
    task_always_eager=settings.celery_eager,
    task_ignore_result=True,  # results belong in PostgreSQL, not the broker
    task_acks_late=True,  # a crashed worker's task is redelivered; tasks must be idempotent
    task_reject_on_worker_lost=True,
    worker_prefetch_multiplier=1,
    task_time_limit=1860,
    task_publish_retry=False,
    broker_connection_retry_on_startup=True,
    broker_transport_options={"visibility_timeout": 3600, "socket_connect_timeout": 2},
    # Kept apart so that a queue of long analyses cannot hold up a password-reset email.
    task_routes={
        "app.workers.tasks.extract_text": {"queue": "analysis"},
        "app.workers.tasks.run_analysis": {"queue": "analysis"},
    },
    timezone="UTC",
    beat_schedule={
        "resume-stalled": {"task": "app.workers.tasks.resume_stalled", "schedule": 300.0},
        "retention-sweep": {"task": "app.workers.tasks.retention_sweep", "schedule": 3600.0},
        "housekeeping": {"task": "app.workers.tasks.housekeeping", "schedule": 86400.0},
    },
)
