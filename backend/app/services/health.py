import uuid
from collections.abc import Callable

from sqlalchemy import text

from app.core.db import get_engine
from app.core.ratelimit import get_redis
from app.integrations.storage import get_storage
from app.schemas.organisations import ComponentHealth
from app.workers.celery_app import celery_app


def database() -> str:
    with get_engine().connect() as conn:
        return f"PostgreSQL {conn.scalar(text('SHOW server_version'))}"


def redis() -> str:
    get_redis().ping()
    waiting = {name: get_redis().llen(name) for name in ("celery", "analysis")}
    return f"{waiting['celery']} tasks and {waiting['analysis']} analyses waiting"


def storage() -> str:
    key = f"_health/{uuid.uuid4()}"
    get_storage().put(key, b"ok")
    try:
        if get_storage().get(key) != b"ok":
            raise RuntimeError("read back different bytes")
    finally:
        get_storage().delete(key)
    return "Encrypted write, read and delete succeeded"


def workers() -> str:
    replies = celery_app.control.inspect(timeout=1).ping() or {}
    if not replies:
        raise RuntimeError("no worker answered")
    return f"{len(replies)} running"


def check(name: str, probe: Callable[[], str]) -> ComponentHealth:
    try:
        return ComponentHealth(name=name, ok=True, detail=probe())
    except Exception as exc:
        return ComponentHealth(name=name, ok=False, detail=f"Unavailable ({type(exc).__name__})")


def check_all() -> list[ComponentHealth]:
    return [
        check("Database", database),
        check("Queue and rate limiter", redis),
        check("Document storage", storage),
        check("Background workers", workers),
    ]
