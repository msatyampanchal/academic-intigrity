# 5. Database design

PostgreSQL 16 with pgvector available. 40 tables, created by one Alembic migration. The full diagram is in [erd.md](erd.md), generated from the code.

## Core relationships

```mermaid
erDiagram
  users ||--o{ organisation_members : "belongs through"
  organisations ||--o{ organisation_members : has
  organisation_members ||--o{ organisation_member_roles : holds
  roles ||--o{ organisation_member_roles : ""
  roles }o--o{ permissions : grants
  organisations ||--o{ manuscripts : owns
  manuscripts ||--|{ manuscript_versions : has
  manuscript_versions ||--o{ document_chunks : "split into"
  manuscript_versions ||--o{ analysis_jobs : "analysed by"
  analysis_jobs ||--o| analysis_results : produces
  analysis_results ||--o{ similarity_matches : lists
  source_documents ||--|{ source_passages : contains
  source_passages ||--o{ similarity_matches : "matched in"
  manuscripts ||--o{ reviewer_assignments : "assigned through"
  reviewer_assignments ||--o| peer_reviews : results_in
```

## Rules built into the schema

| Rule | Mechanism |
|---|---|
| Customer data names its organisation | `organisation_id` is required on manuscript, analysis, review, report and billing tables |
| A version, job or assignment cannot point at another organisation's manuscript | Composite foreign keys on `(id, organisation_id)` |
| Everyone has a workspace | Each user gets a "personal" organisation, so there is no special case for individuals |
| No AI score without a real result | CHECK: score is NULL exactly when the level is `inconclusive` or `insufficient_evidence` |
| "The reference exists" and "the source supports the claim" are different statements | Two columns, `metadata_status` and `claim_support` |
| AI-written review text is identifiable | `reviewer_comments.state` starts as `proposed`; human text is `human` |
| Audit records cannot be edited | A trigger rejects UPDATE and DELETE |
| Money is exact | Integers in paise or cents |
| Credit balance cannot drift | An append-only ledger; the balance is its sum, and each entry has a unique idempotency key |
| A payment event is counted once | Unique `(provider, provider_payment_id)` |
| A match names exactly one source | CHECK: either a library source or one of the author's other versions |
| Deleted means gone | Title, filename and hash are blanked at once, then the file, its extracted text, results and reports are destroyed. An empty row remains so the audit trail makes sense |

## Conventions

- UUID keys, created by the application, so IDs reveal nothing and can be known before insert.
- All times are stored with a time zone, in UTC.
- Fixed lists are text with a CHECK constraint, which is easier to extend than a native enum.
- Multi-column indexes match real queries, for example active manuscripts by organisation and date.
- Schema changes only through Alembic. CI runs `alembic check`, which fails if the models and migration disagree.

## Differences from the brief

- `references` is named `manuscript_references`, because `REFERENCES` is a reserved SQL word.
- Five tables were added: `role_permissions`, `organisation_member_roles`, `user_sessions`, `user_tokens`, `organisation_invitations`.

## Text and positions

Extracted manuscript text is an encrypted file in storage, not a table. `similarity_matches` holds positions only, so the database never contains a manuscript's words. `document_sections` and `document_chunks` exist, as the brief asked, but are unused.

`source_passages` holds the text of openly licensed sources and their fingerprints. Measured with 1,939 articles: 55,622 passages, 187 MB in total, of which the fingerprint index is 112 MB. That is about 100 MB per 1,000 articles.

`source_sentences` holds one vector (`halfvec(384)`, pgvector 0.7 or later) for each library sentence, with an HNSW index. Measured with about 50,000 sentences from 300 articles: 102 MB, so allow about 350 MB per 1,000 articles. Manuscript vectors are never stored.

## Planned

| Change | When | Why not now |
|---|---|---|
| Row-level security | Before institutional customers | Isolation is enforced and tested in the API today. RLS adds a second barrier inside the database, and needs a restricted database role |
| Partitioning of `audit_logs`, `api_usage` and `source_passages` | When size requires it | Adds complexity with no benefit at the current size |
