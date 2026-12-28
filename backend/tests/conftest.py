import base64
import json
import os
import tempfile
from pathlib import Path

# Each xdist worker gets its own database, Redis database and storage directory.
_worker = os.environ.get("PYTEST_XDIST_WORKER", "gw0")
_base_url = os.environ.get("TEST_DATABASE_URL", "postgresql+psycopg://aip:aip@localhost:5432/aip_test")
_redis_base = os.environ.get("TEST_REDIS_URL", "redis://localhost:6379")
_tmp = Path(tempfile.mkdtemp(prefix="aip-tests-"))
os.environ.update(
    ENVIRONMENT="test",
    DATABASE_URL=f"{_base_url}_{_worker}",
    REDIS_URL=f"{_redis_base}/{1 + int(_worker[2:]) % 15}",
    JWT_SECRET="test-secret-" + "x" * 32,
    MASTER_KEYS="k1:" + base64.b64encode(b"1" * 32).decode(),
    CELERY_EAGER="true",
    STORAGE_BACKEND="local",
    STORAGE_LOCAL_PATH=str(_tmp / "storage"),
    EMAIL_BACKEND="file",
    EMAIL_FILE_PATH=str(_tmp / "outbox"),
    COOKIE_SECURE="false",
    MAX_UPLOAD_MB="2",
    EMBEDDING_MODEL_PATH=str(_tmp / "no-model"),  # tests that need meaning supply their own vectors
)

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text

from app.cli import sync_rbac
from app.core.db import get_engine, new_session
from app.core.ratelimit import get_redis
from app.main import app
from app.models import Base

PASSWORD = "correct horse battery"


@pytest.fixture(scope="session", autouse=True)
def schema():
    server = create_engine(_base_url.rpartition("/")[0] + "/postgres", isolation_level="AUTOCOMMIT")
    name = get_engine().url.database
    with server.connect() as conn:
        if not conn.scalar(text("SELECT 1 FROM pg_database WHERE datname = :n"), {"n": name}):
            conn.execute(text(f'CREATE DATABASE "{name}"'))
    with get_engine().begin() as conn:
        conn.execute(text("DROP SCHEMA public CASCADE; CREATE SCHEMA public"))
    command.upgrade(Config("alembic.ini"), "head")


@pytest.fixture(autouse=True)
def clean(schema):
    tables = ", ".join(t.name for t in Base.metadata.sorted_tables)
    with get_engine().begin() as conn:
        conn.execute(text(f"TRUNCATE {tables} CASCADE"))
    get_redis().flushdb()
    for mail in (_tmp / "outbox").glob("*.json"):
        mail.unlink()
    with new_session() as db:
        sync_rbac(db)


@pytest.fixture
def db():
    with new_session() as session:
        yield session


@pytest.fixture
def client():
    with TestClient(app) as c:
        yield c


def outbox(to: str | None = None) -> list[dict]:
    mails = [json.loads(p.read_text()) for p in sorted((_tmp / "outbox").glob("*.json"))]
    return [m for m in mails if to in (None, m["to"])]


def mail_token(to: str) -> str:
    return outbox(to)[-1]["body"].split("#token=")[1].split()[0]


def stored_files() -> list[Path]:
    return [p for p in (_tmp / "storage").rglob("*") if p.is_file()]


class Actor:
    """A signed-in user with their own cookie jar."""

    def __init__(self, email: str, name: str = "Test User", password: str = PASSWORD):
        self.http = TestClient(app)
        self.email, self.password = email, password
        r = self.http.post(
            "/api/v1/auth/register",
            json={"email": email, "password": password, "full_name": name, "accept_terms": True},
        )
        assert r.status_code == 202, r.text
        r = self.http.post("/api/v1/auth/verify-email", json={"token": mail_token(email)})
        assert r.status_code == 200, r.text
        self.login()
        self.org: str | None = None

    def login(self) -> None:
        r = self.http.post("/api/v1/auth/login", json={"email": self.email, "password": self.password})
        assert r.status_code == 200, r.text
        self.token = r.json()["session"]["access_token"]

    def call(self, method: str, path: str, **kw):
        headers = {"Authorization": f"Bearer {self.token}", **kw.pop("headers", {})}
        if self.org:
            headers["X-Organisation-Id"] = self.org
        return self.http.request(method, f"/api/v1{path}", headers=headers, **kw)

    def get(self, path, **kw):
        return self.call("GET", path, **kw)

    def post(self, path, **kw):
        return self.call("POST", path, **kw)

    def upload(self, title="A study", content=b"Hello scholarly world.", filename="paper.txt", **data):
        return self.post("/manuscripts", data={"title": title, **data}, files={"file": (filename, content)})

    @property
    def id(self) -> str:
        return self.get("/me").json()["id"]

    def join(self, other_admin: "Actor", role: str) -> "Actor":
        """Be invited to the organisation `other_admin` is acting in, accept, and switch to it."""
        r = other_admin.post("/organisation/invitations", json={"email": self.email, "role": role})
        assert r.status_code == 201, r.text
        r = self.post("/invitations/accept", json={"token": mail_token(self.email)})
        assert r.status_code == 200, r.text
        self.org = other_admin.org
        return self


@pytest.fixture
def user():
    return lambda email="scholar@example.org", **kw: Actor(email, **kw)


@pytest.fixture
def institution(user, db):
    """An organisation plus its administrator, created directly rather than through the admin API."""
    from app.models import Organisation, User
    from app.models.enums import OrganisationKind
    from app.services.organisations import create_organisation

    def make(name="Example University", admin="admin@example.org", kind=OrganisationKind.institution):
        actor = user(admin)
        creator = db.query(User).filter_by(email=admin).one()
        org: Organisation = create_organisation(
            db, name=name, kind=kind, admin_email=admin, creator=creator, ip=None
        )
        assert actor.post("/invitations/accept", json={"token": mail_token(admin)}).status_code == 200
        actor.org = str(org.id)
        return actor

    return make
