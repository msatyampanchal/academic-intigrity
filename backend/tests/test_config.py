import pytest
from pydantic import ValidationError

from app.core.config import Settings, get_settings
from app.integrations import email
from app.main import app
from tests.conftest import outbox

PROD = dict(
    environment="production",
    public_url="https://x.example",
    cookie_secure=True,
    email_backend="smtp",
    celery_eager=False,
    rate_limit_enabled=True,
)


def test_production_refuses_unsafe_settings():
    Settings(**PROD)
    for bad in (
        {"cookie_secure": False},
        {"public_url": "http://x"},
        {"email_backend": "file"},
        {"celery_eager": True},
        {"jwt_secret": "short"},
        {"master_keys": "k1:abc"},
    ):
        with pytest.raises(ValidationError):
            Settings(**PROD | bad)


def test_names_cannot_inject_email_headers():
    email.send(
        "a@example.org",
        "invitation",
        {"inviter": "Eve\r\nBcc: all@example.org", "organisation": "X", "role": "R", "token": "t" * 20},
    )
    assert "\n" not in outbox()[-1]["subject"]


def test_error_shape_and_headers(client):
    r = client.get("/api/v1/nothing")
    assert r.status_code == 404 and r.json()["error"]["code"] == "not_found"
    assert r.headers["x-request-id"] == r.json()["error"]["request_id"]
    assert r.headers["cache-control"] == "no-store"


def test_health(client):
    assert client.get("/api/health/live").status_code == 200
    assert client.get("/api/health/ready").status_code == 200


def test_openapi_operation_ids_are_unique():
    ids = [op["operationId"] for p in app.openapi()["paths"].values() for op in p.values()]
    assert len(ids) == len(set(ids))


def test_api_works_without_redis(client, monkeypatch):
    import redis

    from app.core import ratelimit

    dead = redis.Redis(port=1, socket_connect_timeout=0.1)
    monkeypatch.setattr(ratelimit, "get_redis", lambda: dead)
    assert client.post("/api/v1/auth/login", json={"email": "a@example.org", "password": "x"}).status_code == 401
    assert get_settings().rate_limit_enabled


def test_migrations_match_models():
    from alembic.autogenerate import compare_metadata
    from alembic.migration import MigrationContext

    from app.core.db import get_engine
    from app.models import Base

    with get_engine().connect() as conn:
        assert compare_metadata(MigrationContext.configure(conn), Base.metadata) == []
