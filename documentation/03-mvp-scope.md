# 3. MVP scope

The MVP is the smallest product a scholar would pay for and we could defend: **"Check my manuscript for overlapping text and unreliable references, privately, with sources I can open."**

## In the MVP

| Area | Included | Phase |
|---|---|---|
| Foundation | Accounts, roles, organisations, encrypted uploads, versions, deletion, audit log, dashboard | 1, **built** |
| Documents | Text, sections, references and positions from all six formats, and scanned PDFs in English | 2, **built** |
| Similarity | Exact and near-exact matching, and possible paraphrases listed apart, against open-access sources and the user's own authorised documents; exclusions; side-by-side view | 2, **built** |
| Citations | Reference extraction, DOI and metadata checks, duplicates, retractions | 4, brought forward |
| Report | One PDF: similarity, coverage, limitations, verification code. Citations join it with their engine | 2, **built** |
| Billing | Free and Research Scholar plans, credit packs, one provider | 6, brought forward |

## Not in the MVP

AI indicators, peer review, journal workflow, writing quality, integrity observations, institutional billing and SSO. The interface does not advertise them as available.

## Release criteria

- [ ] Similarity engine meets agreed precision and recall on a labelled test set. Detection is [measured](15-similarity-evaluation.md) on planted passages; targets are not agreed and no human-labelled set exists
- [x] Every match opens a real source with title, DOI or URL and retrieval date
- [x] Every report states which sources were searched
- [ ] Citation checker measured against a hand-verified set of real, altered and invented references
- [ ] Actual cost per manuscript measured, and plan limits set from it
- [ ] Payment webhooks tested for replay, reordering and failure
- [ ] Restore from backup rehearsed
- [ ] Independent security test completed and serious findings fixed
- [ ] Policies reviewed by a lawyer

## Phase 1 against the brief

| Brief item | State |
|---|---|
| Project architecture | Built. Monorepo, API, worker, scheduler, web app, Docker, CI |
| Design system | Built. Brief palette and fonts, light and dark modes, accessible components |
| Authentication | Built, including two-step verification |
| User roles | Built, enforced in the API and tested |
| Database | Built. All 35 requested tables plus 5 needed for access control |
| Dashboard | Built, from real data. Each analysis count appears with its engine |
| Document upload | Built, with content validation and optional malware scanning |
| Private storage | Built. Each file encrypted with its own key; local disk or S3 |

Known gaps in Phase 1:

- **Account deletion and data export are not self-service.** The privacy page tells users to contact the operator. Needed before public launch.
- **Reviewer assignment has rules and tests but no screen.** It arrives with the reviewer workspace in Phase 5.
- **Marketing pages** (About, Pricing, FAQ, Contact, feature pages, Blog) are not built. They would describe features that do not exist yet.
- **Manuscript preview** shows the extracted text with highlights. The original page layout is not shown.
