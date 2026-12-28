# 4. System architecture

## Overview

```mermaid
flowchart LR
  U[Browser] -->|HTTPS, one origin| W[Web app<br/>Next.js]
  W -->|/api proxied| A[API<br/>FastAPI]
  A --> PG[(PostgreSQL<br/>pgvector)]
  A --> R[(Redis<br/>queue, rate limits)]
  A -->|encrypted objects| S[(Private storage<br/>disk or S3)]
  A -->|scan| C[ClamAV]
  R --> K[Workers<br/>Celery]
  B[Scheduler] --> R
  K --> PG
  K --> S
  K --> M[Email]
  subgraph later [Phases 2 to 5]
    X[Extraction worker<br/>no network access]
    E[Analysis engines]
    P[Report builder]
  end
  R -.-> X -.-> E -.-> P
  E -.->|only with consent| V[External services]
```

Solid lines exist and are tested. Dotted lines are planned.

It is a **modular monolith with separate workers**, not microservices. One codebase and one database keep transactions and permissions simple, while slow work already runs in processes that scale separately. An engine can move to its own service later without changing its callers.

## Components

| Component | Responsibility | Scales by |
|---|---|---|
| Web app | Pages; passes `/api` to the API so the browser sees one origin and the sign-in cookie can be `SameSite=Strict` | Copies |
| API | Authentication, authorisation, validation, transactions. No slow work | Copies |
| Workers | Email, file destruction, retention; later extraction and analysis | Copies, one queue per kind of work |
| Scheduler | Hourly retention sweep, daily housekeeping | **Exactly one** |
| PostgreSQL | All records, including results and the audit log | Size, then read replicas |
| Redis | Queue and rate-limit counters. No permanent data | Size |
| Storage | Encrypted manuscripts | n/a |

## How a request is authorised

1. The access token (15 minutes) is verified, then its session is checked in the database, so ending a session or suspending a user takes effect at once.
2. `X-Organisation-Id` selects the workspace. The caller must be a member, otherwise 404.
3. The endpoint declares the permission it needs.
4. Queries take the organisation from the verified workspace, never from the request body.
5. One function, `visible_to`, decides which manuscripts a person can see. Hidden ones return 404, so their existence is not revealed.

## Upload

Received → size limit while streaming → type determined from content → malware scan if configured → encrypted with a new key → stored → recorded in one transaction with its audit entry. The API never writes readable manuscript text to disk.

## Analysis (Phases 2 to 5)

```mermaid
stateDiagram-v2
  [*] --> uploaded
  uploaded --> validating
  validating --> extracting
  extracting --> analysing
  analysing --> generating_report
  generating_report --> completed
  validating --> failed
  extracting --> failed
  analysing --> failed
  analysing --> cancelled
  failed --> uploaded: retry
```

`analysing` stands for a separate status per engine. The full list is `JobStatus` in `backend/app/models/enums.py`.

Every engine follows one contract:

```python
class Engine(Protocol):
    name: str
    version: str

    def run(self, document: ExtractedDocument, options: Options, cancelled: Callable[[], bool]) -> EngineResult: ...

# EngineResult: outcome (conclusive | inconclusive | unavailable), summary, findings with positions,
#               coverage (sources searched), limitations
```

- Engines read a document and return a result. They do not touch the database, so they can be tested, compared and replaced alone.
- One job per engine: a failure in one does not lose the others.
- Jobs carry an idempotency key and can safely run twice. Credits are reserved at the start and returned on failure.
- An engine that calls an outside service checks `external_processing` consent first and returns `unavailable` without it.

### Similarity pipeline (Phase 2)

| Step | Method |
|---|---|
| Prepare | Normalise text while keeping original positions; split into sections, paragraphs, sentences; mark quotes, citations and references |
| Find candidates | PostgreSQL full-text search, word n-gram fingerprints with MinHash and LSH, then vectors in pgvector |
| Compare | Exact runs, alignment, fuzzy matching, embeddings at passage level |
| Classify | The nine match classes in `MatchClassification` |
| Rank | Strength, length, source reliability, publication order, citation status |
| Score | `words covered by at least one included match ÷ words in scope` |

The score uses the **union** of matched ranges, so a sentence found in five sources counts once. Semantic-only matches are listed but left out of the headline percentage.

## Decisions

| Decision | Reason | Trade-off |
|---|---|---|
| PostgreSQL for search and vectors; no OpenSearch yet | One system to secure, back up and delete from | Revisit when search latency or index size on the real corpus requires it |
| Encrypt files in the application as well as in storage | A leaked bucket or disk is unreadable | Losing the master key loses every file |
| Downloads go through the API, not directly from S3 | Files must be decrypted, and every download is logged | API bandwidth |
| Short access token plus a database session check | Immediate revocation | One indexed query per request |
| Queue tasks after the transaction commits | Workers never see half-saved data | If queueing fails the hourly sweep finishes deletions; a lost email must be requested again |
| Rate limiter allows requests if Redis is down | An outage should not lock everyone out | Limits are off during that outage; it is logged |
| Platform staff and institution admins cannot open manuscripts | Matches the confidentiality promise | Support works from IDs and logs |

## Observability

Built: JSON access logs with request IDs and no manuscript titles, tokens or query strings; liveness and readiness checks; an admin page that tests the database, queue, storage and workers.

Needed before launch: metrics, alerts (queue age, failed purges, error rate, disk, certificate expiry) and error tracking with request bodies removed.
