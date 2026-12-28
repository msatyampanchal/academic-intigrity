# Academic Integrity Platform

A confidential workspace that helps researchers, reviewers and editors check manuscripts. It gathers evidence and leaves the judgement to people. **It does not decide whether anyone committed misconduct.**

## Status

**Phase 1 (foundation) is complete:** accounts, roles, organisations, encrypted manuscript storage, versions, retention, consent, audit log, dashboard and administration.

**Phase 2 (similarity) is built:** text extraction, including scanned pages in English, a library of openly licensed articles, exact and lightly edited matching, possible paraphrases (listed separately, never counted), exclusions, a side-by-side view, and PDF reports that can be verified. Still open: accuracy targets agreed with an academic adviser, and a test set labelled by people. See the [measured accuracy](documentation/15-similarity-evaluation.md) and the [roadmap](documentation/08-roadmap.md).

There are no AI-writing or citation results yet, and the product says so instead of showing sample figures.

## Run it

Needs Docker with Compose.

```bash
./infrastructure/init-env.sh
```

```bash
docker compose up --build
```

Open http://localhost:3000. Emails, including the one that confirms your account, appear at http://localhost:8025. To create an administrator and fill the source library, see [deployment](documentation/14-deployment-and-maintenance.md).

## Develop without containers

Needs Python 3.12+ with [uv](https://docs.astral.sh/uv/), Node 22, PostgreSQL 16 with pgvector 0.7 or later, and Redis. Adjust `.env` if yours are not on the default ports.

To read scanned pages, install Tesseract (`apt install tesseract-ocr`, or `brew install tesseract`). Without it, scans are refused.

For paraphrase detection, download the language model once (83 MB), in `backend/`. Without it, checks run and say that reworded passages were not looked for:

```bash
uv run python -m app.integrations.model var/models
```

Terminal 1, in `backend/`:

```bash
uv sync && uv run alembic upgrade head && uv run python -m app.cli sync-rbac && uv run uvicorn app.main:app --reload
```

Terminal 2, in `backend/`:

```bash
uv run celery -A app.workers.celery_app worker -B -Q celery,analysis -l INFO
```

Terminal 3, in `frontend/`:

```bash
npm ci && npm run dev
```

With the default settings, emails are written to `backend/var/outbox`.

## Test

In `backend/`:

```bash
uv run ruff check . && uv run pytest -n auto
```

In `frontend/`. The browser tests start their own API and worker:

```bash
npm run lint && npm run typecheck && BACKEND_URL=http://localhost:8100 npm run build && npm run e2e
```

After changing the API or the tables, regenerate the specification, types and diagram:

```bash
(cd backend && uv run python -m app.cli openapi > ../documentation/openapi.json && uv run python scripts/generate_erd.py) && (cd frontend && npm run types:generate)
```

## Documentation

Start with the [index](documentation/README.md): requirements, architecture, database, API, costs, security and deployment.
