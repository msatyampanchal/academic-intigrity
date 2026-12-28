# 10. Project structure

*(planned)* marks folders that arrive with their phase. They are not created empty.

```
├── backend/
│   ├── app/
│   │   ├── main.py            application, middleware, routes
│   │   ├── cli.py             sync-rbac, create-admin, ingest-pmc, openapi
│   │   ├── api/
│   │   │   ├── deps.py        who is calling, in which workspace, with which permission
│   │   │   └── v1/            endpoints: parse, authorise, call a service
│   │   ├── core/              settings, database, security, encryption, permissions, audit, errors
│   │   ├── models/            tables, grouped by domain
│   │   ├── schemas/           request and response shapes
│   │   ├── services/          business rules; the only place that changes data
│   │   ├── integrations/      storage, malware scanner, email, PubMed Central
│   │   ├── workers/           Celery app and tasks
│   │   ├── engines/           extraction, similarity; (planned) ai_detection, citations, integrity, writing_quality
│   │   └── reports/           PDF builder and its fonts
│   ├── migrations/            Alembic
│   ├── scripts/               ERD generator, extraction and similarity evaluations
│   └── tests/
├── frontend/
│   ├── app/
│   │   ├── (public)/          home and policies
│   │   ├── (auth)/            sign-in pages
│   │   └── (app)/             signed-in pages, including admin
│   ├── components/ui/         design system
│   ├── components/app/        product components
│   ├── hooks/  services/      session, API client
│   ├── types/                 generated from the API specification
│   └── e2e/                   browser tests against the real stack
├── infrastructure/            init-env.sh; (planned) cloud definitions
├── datasets/                  rules for data; the data itself is not in git
├── documentation/
├── .github/workflows/ci.yml
├── docker-compose.yml
└── .env.example
```

## Where code goes

| Change | Place |
|---|---|
| New endpoint | `api/v1`, with logic in `services` and shapes in `schemas`. Then regenerate the API types |
| New permission | `core/permissions.py`, then `python -m app.cli sync-rbac` |
| New table or column | `models`, then `alembic revision --autogenerate`, review it, and regenerate the ERD |
| New detection engine | `engines/<name>`, following the [engine contract](04-system-architecture.md#analysis) |
| New outside service | `integrations`, with a consent check, usage record and an entry in [document 12](12-external-services-and-licences.md) |

Dependencies point one way: `api → services → models and integrations`. Engines import none of these.
