# 1. Product requirements

## Problem

Researchers, reviewers and editors need to check a manuscript for overlapping text, unreliable references and other integrity concerns before it is published. Existing tools tend to reduce this to one percentage, which readers then treat as a verdict. That harms honest authors, most of all non-native English speakers and people in fields with formulaic prose.

## Product

A subscription service that finds evidence, shows where it came from, states how sure it is and what it did not check, and leaves the judgement to a person.

**It supports decisions. It does not decide whether anyone committed misconduct.**

## Rules every feature must follow

These come before feature requests. A feature that breaks one does not ship.

| # | Rule | How it is enforced |
|---|---|---|
| R1 | No result without evidence. Nothing is simulated, estimated or filled in. | Results record the engine, its version, the sources searched and its limitations. There are no placeholder scores in the product. |
| R2 | An engine that cannot reach a sound result says so. | `inconclusive` and `unavailable` are normal outcomes. The database rejects an AI score attached to an inconclusive result. |
| R3 | Similarity is not plagiarism, and semantic similarity alone is never evidence of it. | Match classes are separate, and wording is reviewed against the policy page. |
| R4 | No combined misconduct score. | Metrics are stored and shown separately. No table or endpoint holds a total. |
| R5 | AI detection is probabilistic and only validated models are used. | [Release gate](13-detection-evaluation.md). An LLM's opinion is never a detector. |
| R6 | People make the editorial recommendation. | No engine writes that column. AI-drafted text stays `proposed` until a reviewer acts. |
| R7 | Manuscripts are confidential. | They are never indexed, sent to a third party or used for training unless the relevant consent, off by default, is given. |
| R8 | No feature helps disguise AI text or evade detection. | Out of scope permanently, including "humanise" and "lower my score" tools. |

## Users

| User | Main job | What they must be able to trust |
|---|---|---|
| Research scholar, PhD candidate, postdoc | Check my own manuscript before submission and fix real problems | It stays private and is not added to a database |
| Professor or academic | The same, plus reviewing others' work | Findings can be traced to a source |
| Peer reviewer | Assess an assigned manuscript confidentially | They see only what is assigned to them; their words stay theirs |
| Journal editor | Run submissions, reviewers and decisions | Evidence they can defend to an author |
| Institutional administrator | Manage people, policy, usage and spending | Oversight without reading researchers' unpublished work |
| Platform operator | Keep the service running and safe | Full audit trail, no access to manuscripts |

## Functional requirements

Status: **Built** (Phase 1, tested) or the phase that delivers it. The original brief lists every item; this table groups them into requirements that can be tested.

| ID | Requirement | Status |
|---|---|---|
| A1 | Register, verify email, sign in, reset password, two-step verification, view and end sessions | Built |
| A2 | Six roles with server-side permission checks; users can belong to several organisations | Built |
| A3 | Invite, change and remove members; departments | Built |
| A4 | Institutional single sign-on | Phase 7 |
| D1 | Upload PDF, DOCX, ODT, RTF, TXT, LaTeX or pasted text. Files are checked by content, not by name | Built |
| D2 | Versions, duplicate warning, download by short-lived link, deletion that destroys the file | Built |
| D3 | Text extraction with page and paragraph positions, sections, language, OCR | **Built.** Scans are read in English only |
| S1 | Exact, near-exact, paraphrase and semantic matching with a source shown for every match | **Built.** Paraphrase and semantic matching are one feature, listed apart from the percentage |
| S2 | Exclusions (bibliography, quotes, cited text, small matches and others) with a recalculated score | **Built** |
| S3 | Side-by-side comparison with highlights; every report lists what was and was not searched | **Built** |
| S4 | Comparison with the user's own authorised documents | **Built** |
| I1 | AI-writing indicators by document, paragraph and sentence, with model version and limitations | Phase 3, behind the release gate |
| C1 | Extract references, verify DOI and metadata, flag missing, duplicate, uncited and retracted | Phase 4 |
| C2 | Claim support shown separately from metadata, and only where the source can be read | Phase 4 |
| G1 | Integrity observations, each tied to a manuscript location | Phase 4 |
| W1 | Writing-quality suggestions that keep the scientific meaning | Phase 4 |
| V1 | Compare versions: text, references, numbers, reviewer comments addressed | Phase 5 |
| P1 | Assign reviewers, annotate, draft and submit structured reviews, record a decision | Phase 5 |
| P2 | AI-drafted review text that the reviewer must approve, edit or reject | Phase 5 |
| O1 | PDF reports with an ID and a verification page that reveals no manuscript content | First report **built**, others with their module |
| B1 | Plans, credits, payments through Razorpay and Stripe, invoices | Phase 6 |
| T1 | Institutional analytics, publisher integrations, API keys | Phase 7 |

## Quality requirements

Performance figures are targets to be confirmed by load testing in Phase 8. They have not been measured at scale.

| Area | Requirement |
|---|---|
| Security | Encrypted in transit and at rest; every request authorised on the server; cross-organisation access returns 404 |
| Privacy | Consent is specific, off by default and recorded; deletion destroys files, not only the listing |
| Accessibility | WCAG 2.2 AA; checked automatically on every page plus manual review before launch |
| Performance | API p95 under 500 ms excluding uploads; similarity result for 8,000 words within 5 minutes at p95 |
| Availability | 99.5% monthly at launch |
| Recovery | Lose at most 15 minutes of data; restore within 4 hours |
| Traceability | A result can be reproduced from its stored engine version, options and source list |

## How we will know it works

| Measure | Why |
|---|---|
| Share of findings users mark as wrong, per engine | The most direct signal of accuracy |
| Share of AI-indicator results returned as inconclusive | Too low suggests overclaiming; too high means the feature is not useful |
| Scholars who upload a revised version after a report | Shows that reports lead to better manuscripts |
| Cost per completed analysis | Decides plan limits |
| Cross-tenant access incidents | Must be zero |

## Out of scope

Misconduct verdicts, author risk rankings, detection evasion, comparison with proprietary databases we have no licence for, and training on customer manuscripts.

## Decisions needed from the business

1. Legal entity, jurisdiction and grievance contact, required by the privacy policy.
2. Legal review of the four policy pages, which are drafts.
3. Whether to buy access to a licensed full-text corpus. Without one, coverage is limited to open material and every report must say so.
4. Final product name and domain.
