# 8. Development roadmap

Each phase ends when its exit criteria are met, not on a date. No dates are given because they depend on team size, which is not known yet.

| Phase | Delivers | Exit criteria |
|---|---|---|
| **1 Foundation** ✅ | Accounts, roles, database, dashboard, uploads, private storage | Isolation, auth and upload tests pass; the full stack starts in Docker |
| **2 Similarity** | Extraction, source ingestion, exact and near-exact matching, then semantic; comparison view; first report | Extraction accuracy measured per format; matching meets its targets on a labelled set; no overlap counted twice |
| **3 AI indicators** | Evaluation dataset and harness, then a model or vendor | [Release gate](13-detection-evaluation.md) passed on held-out data, or the feature stays off |
| **4 Academic intelligence** | Citations, reference validation, integrity observations, writing quality | Every observation links to a location; false-alarm rate measured per check |
| **5 Peer review** | Assignments, workspace, annotations, version comparison, editorial decisions | A reviewer cannot see anything unassigned; no AI text is submitted without the reviewer's action |
| **6 Monetisation** | Plans, credits, Razorpay and Stripe, invoices | Ledger always reconciles with provider records; webhook replay is harmless |
| **7 Institutions** | SSO, analytics, publisher integrations, API keys | Row-level security in place; an institution completes a pilot |
| **8 Launch** | Performance, privacy assessment, accessibility review, monitoring | Load, restore and security tests passed |

The [recommended release order](02-feature-prioritisation.md#a-recommended-change-to-the-briefs-order) brings citations and basic billing forward and lets AI indicators wait for their gate.

## Phase 2 in order

1. Choose extraction tools by testing PDF options on openly licensed papers. PyMuPDF needs a commercial licence for this product ([details](12-external-services-and-licences.md)).
2. Extraction worker with job status, retry and cancel. Parsing runs in a separate container with no network access.
3. Document view with highlighted positions, before any engine, so engines have something accurate to point at.
4. Source ingestion for open-access text, recording licence and retrieval date.
5. Fingerprint matching and unique-coverage scoring, with a labelled test set.
6. Exclusions, side-by-side view, report.
7. Embedding benchmark, then semantic matching and the pgvector column.

## Start now, because they take longest

| Item | Needed for |
|---|---|
| Consent and licensing for AI-evaluation texts, including non-native English authors | Phase 3 |
| Conversations with licensed-corpus providers | Coverage beyond open access |
| Commercial terms with Semantic Scholar, if wanted | Phase 4 |
| Legal review of policies and data-protection duties | Launch |
| Payment provider account verification | Phase 6 |

## Main risks

| Risk | Response |
|---|---|
| Open-access coverage is too thin for users to trust a low score | Always show coverage; budget for a licensed corpus |
| No AI detector passes the gate | Launch without it; the rest of the product stands alone |
| A detection result harms an innocent author | Gate, inconclusive results, limitations on every result, no combined score |
| Vendor price rises | Engines are replaceable; credits are weighted by cost |
| A confidential manuscript leaks | Encryption, isolation tests, no staff access, no third-party use without consent |
