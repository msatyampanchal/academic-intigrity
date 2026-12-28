# 6. API architecture

REST and JSON under `/api/v1`. The running API serves interactive documentation at `/api/docs`; the same specification is saved in [openapi.json](openapi.json), and the web app's types are generated from it.

## Conventions

| Topic | Rule |
|---|---|
| Authentication | `Authorization: Bearer <access token>`. The refresh token is an httpOnly cookie limited to `/api/v1/auth` |
| Workspace | `X-Organisation-Id`; defaults to the personal workspace |
| Lists | `?limit=20&offset=0` (limit up to 100) → `{ "items": [], "total": 0, "limit": 20, "offset": 0 }` |
| Errors | `{ "error": { "code", "message", "details", "request_id" } }`. `code` is stable; `message` is for people |
| Hidden items | 404, never 403, so nobody learns that they exist |
| Versioning | Additions stay in v1; breaking changes need v2 |

| Status | Meaning |
|---|---|
| 400 / 422 | The request or file is not acceptable; `details` lists the fields |
| 401 | Sign in again |
| 403 | Signed in but not permitted, or two-step verification is needed |
| 409 | Conflicts with current state, such as a duplicate upload |
| 410 | Download link expired |
| 413 | Too large |
| 429 | Rate limited; see `Retry-After` |
| 503 | A required service, such as the malware scanner, is down |

## Rate limits

| Action | Limit |
|---|---|
| All signed-in requests | 600 per minute per user |
| Sign in | 30 per minute per address; 20 failures per 15 minutes per account |
| Two-step code | 10 per 15 minutes per user |
| Register, or request an email | 20 per hour per address; 5 per hour per email |
| Upload | 60 per hour per user |
| Invitations | 200 per hour per organisation |

## Built in Phase 1

| Area | Endpoints |
|---|---|
| Auth | `register`, `verify-email`, `resend-verification`, `login`, `login/mfa`, `refresh`, `logout`, `forgot-password`, `reset-password` |
| Me | Profile, password, two-step verification, sessions, consents, notifications |
| Manuscripts | Create, list, read, delete, add version, create download link; `GET /files/{token}` |
| Similarity | `POST /analysis/similarity` → `202` with a job; `GET /analysis/{job_id}`; `POST …/cancel`; `POST …/retry`; `GET …/similarity` with exclusions as query parameters; `GET /analysis/similarity/library`; `GET /manuscripts/{id}/analyses`; `GET /manuscripts/{id}/versions/{id}/text` |
| Reports | `POST /reports`, `GET /reports`, `GET /reports/{id}`, `POST /reports/{id}/export`; public `GET /verify/{code}` |
| Organisation | Members, invitations, roles that can be granted, departments, retention, audit log |
| Dashboard | `GET /dashboard` |
| Admin | Users, organisations, audit log, system checks |
| Health | `/api/health/live`, `/api/health/ready` |

## Planned

These are **not** in the API yet. Endpoints are added with the engine behind them, never as stubs that return made-up data.

| Phase | Endpoints |
|---|---|
| 3 to 4 | `POST /analysis/{ai-detection,citations,integrity,writing-quality}`, sharing the job endpoints above |
| 5 | `POST /manuscripts/{id}/assignments`; `POST /reviews`, `GET` and `PATCH /reviews/{id}`, `POST /reviews/{id}/submit` |
| 6 | `GET /plans`, `POST /subscriptions`, `GET /credits`, `POST /payments/webhook` |

**Starting an analysis** takes a version ID, options and an `Idempotency-Key` header, so a repeated click runs once.

**Job progress** is read by polling. Server-sent events can replace it if polling proves too heavy.

**Payment webhooks** verify the provider's signature on the raw body, record the event ID once, and then update the ledger in the same transaction.

**Public report verification** returns only whether the code is valid, the issue date and the report's hash. It shows no title, author or result.
