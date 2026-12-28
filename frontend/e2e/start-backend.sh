#!/usr/bin/env bash
# Fresh database, one worker and the API, for the end-to-end tests only.
set -euo pipefail
[[ "$DATABASE_URL" == *_e2e ]] || { echo "refusing to reset a database not named *_e2e" >&2; exit 1; }
uv run python - <<'PY'
import os
from sqlalchemy import create_engine, text
base, _, name = os.environ["DATABASE_URL"].rpartition("/")
with create_engine(f"{base}/postgres", isolation_level="AUTOCOMMIT").connect() as c:
    c.execute(text(f'DROP DATABASE IF EXISTS "{name}" WITH (FORCE)'))
    c.execute(text(f'CREATE DATABASE "{name}"'))
import redis
redis.Redis.from_url(os.environ["REDIS_URL"]).flushdb()
PY
rm -f -- "$EMAIL_FILE_PATH"/*.json  # mail from an earlier run holds dead links
uv run alembic upgrade head
uv run python -m app.cli sync-rbac
uv run python -m app.cli create-admin --email root@example.org --name "Root Admin"
PYTHONPATH=. uv run python ../frontend/e2e/seed_library.py
uv run python -m app.integrations.model var/models
uv run python -m app.cli index-meaning
uv run celery -A app.workers.celery_app worker -c 2 -Q celery,analysis -l WARNING &
trap 'kill $(jobs -p) 2>/dev/null' EXIT
uv run uvicorn app.main:app --port 8100 --no-access-log --proxy-headers
