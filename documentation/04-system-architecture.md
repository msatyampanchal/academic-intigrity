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
  R --> X[Analysis workers<br/>extraction, similarity]
  X --> PG
  X --> S
  A --> P[PDF reports]
  subgraph later [Phases 3 to 5]
    E[Other engines]
  end
  R -.-> E
  E -.->|only with consent| V[External services]
```

Solid lines exist and are tested. Dotted lines are planned.

It is a **modular monolith with separate workers**, not microservices. One codebase and one database keep transactions and permissions simple, while slow work already runs in processes that scale separately. An engine can move to its own service later without changing its callers.

## Components

| Component | Responsibility | Scales by |
|---|---|---|
| Web app | Pages; passes `/api` to the API so the browser sees one origin and the sign-in cookie can be `SameSite=Strict` | Copies |
| API | Authentication, authorisation, validation, transactions. No slow work | Copies |
| Workers | Email, file destruction, retention (`celery` queue) | Copies |
| Analysis workers | Text extraction and similarity checks (`analysis` queue), kept apart so they never delay email | Copies |
| Scheduler | Hourly retention sweep, daily housekeeping, restart of stalled checks every 5 minutes | **Exactly one** |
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

## Text extraction

Runs after each upload, on the analysis queue. The parser is a separate process with no environment variables (so no keys), limits on memory and time, and no permission to write files. It receives the file on standard input and returns text on standard output. **It does not block network access itself.** In production, give analysis workers a network rule that allows only the database, Redis and storage.

The text is stored encrypted beside the file, never in the database. Every finding points to character positions in it.

## Analysis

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

Every engine follows one contract. Similarity implements the same idea in `engines/similarity/engine.py`, with candidate sources passed in:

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
- Jobs carry an idempotency key and can safely run twice. Credits will be reserved at the start and returned on failure (Phase 6).
- An engine that calls an outside service checks `external_processing` consent first and returns `unavailable` without it.

### Similarity

| Step | Method |
|---|---|
| Prepare | Split into words, keeping positions; mark sections, quotations and sentences with a citation |
| Find candidates | Five-word fingerprints chosen by winnowing, looked up in a PostgreSQL GIN index. Any identical run of 8 words inside one source paragraph is certain to share a fingerprint |
| Rank | Rare shared wording first, so boilerplate cannot crowd out a real source. The best 300 are compared; if more exist, the result says so |
| Compare | Identical runs of 4 or more words, joined across edits of up to 6 words. Reported when at least 8 words, and 60% of the passage, are identical |
| Divide | A match is split where a quotation, a cited sentence or a section ends, so one citation cannot excuse a whole copied page |
| Score | `distinct words in at least one included match ÷ words in scope` |

- A word found in five sources counts once. Changed words are never counted.
- Leaving out the reference list or front matter removes those words from both sides of the division. Leaving out quoted, cited, common, short or chosen-source matches removes only the match.
- Exclusions apply when the result is read. The stored result never changes.
- With nothing to compare against the outcome is `unavailable`; under 100 words it is `inconclusive`. Neither has a percentage.
- Comparing with the author's other manuscripts is optional and stays in the workspace. A reader who cannot open one of them sees only that a match was hidden.

### Possible paraphrases

A small language model turns each sentence into a vector; sentences with similar meaning get similar vectors. It runs inside the worker, so no text leaves the platform. Closeness alone would flag every routine sentence, so one of these must hold:

| Rule | Closeness | Also required |
|---|---|---|
| Alone | At least 0.80 | At most 2 sources come within 0.70 |
| Together | At least 0.70, for two sentences at most 2 apart | They resemble two different sentences of one source, at most 3 apart, and at least one of them resembles at most 3 sources |

- **These passages never enter the percentage.** They are stored without identical words, and the score counts only identical words.
- Passages already found by shared wording are not listed again. References and declarations (funding, ethics and similar) are skipped.
- Only the source library is searched, not the author's other manuscripts, and only for English text.
- Library vectors are stored. A manuscript's vectors stay in memory and are discarded, because a vector can reveal part of its text.
- Without the model, or before the library is indexed, the check still runs and says that reworded passages were not looked for.

### Scanned pages

Pages without usable text are drawn at 300 dpi and read by Tesseract, inside the same restricted process as every other parser. Pictures pass through memory only, never to disk.

- A page counts as a scan if it has almost no text, or if one picture covers it and it has under 300 characters. Other pages keep their own text.
- A page read with less than 60% confidence is reported as not read. If no page can be read, the check stops without a figure.
- The result says when text came from a scan, when the scan was poor, and when a scan already carried text from other software.
- The first 200 scanned pages are read. The rest are reported as not checked.
- If a check starts while a file is still being read, it waits for that result instead of reading the file twice.

Measured accuracy is in [document 15](15-similarity-evaluation.md).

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
