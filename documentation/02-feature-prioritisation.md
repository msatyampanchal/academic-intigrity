# 2. Feature prioritisation

Order is set by three questions: does anyone get value without it, what depends on it, and how much harm does it cause if it is wrong?

## Must have for the first paid release

| Feature | Value | Effort | Harm if wrong | Note |
|---|---|---|---|---|
| Accounts, roles, isolation, private storage | High | Large | Severe | **Built** |
| Text extraction with positions | High | Large | High | Everything else depends on it |
| Exact and near-exact similarity with sources | High | Large | High | The main reason people pay |
| Exclusions and recalculated score | High | Medium | High | Without it the number misleads |
| Coverage statement on every result | High | Small | High | Stops "0%" being read as "original" |
| Reference metadata, DOI and retraction checks | High | Medium | Medium | Objective, cheap and useful from day one |
| Similarity and citation report (PDF) | High | Medium | Medium | What users hand to supervisors |
| Credits, plans, one payment provider | High | Medium | Medium | Needed to charge and to cap cost |

## Should have, soon after

| Feature | Value | Effort | Harm if wrong | Note |
|---|---|---|---|---|
| Semantic similarity and paraphrase | High | Large | High | Shown as leads to check, never as proof |
| OCR | Medium | Medium | Medium | Needed for older and scanned work |
| Version comparison | Medium | Medium | Low | Strong reason to come back |
| Reviewer assignment and review workspace | High for journals | Large | High | Opens the journal market |
| Writing quality | Medium | Medium | Low | Many alternatives exist |
| Integrity observations | Medium | Large | High | Start with checkable items: missing ethics, funding, conflict and data statements |

## Only when the evidence supports it

| Feature | Condition |
|---|---|
| AI-writing indicators | Passes the [release gate](13-detection-evaluation.md), whether built or bought |
| AI-drafted review text | Reviewer and journal consent, plus a contract with the model provider |
| Claim-support checks | Source text is accessible and accuracy has been measured |

## Later

Single sign-on, institutional analytics, custom branding, publisher integrations, public API, dedicated hosting, blog and resources.

## Will not do

Universal misconduct score, detection evasion, automatic editorial decisions, unlimited plans before real costs are known.

## A recommended change to the brief's order

The brief puts AI detection (Phase 3) before citation checking (Phase 4). I suggest **releasing citation checking first**. It is objective, inexpensive and hard to get harmfully wrong. AI detection carries the highest risk of harming an innocent author, costs the most per word, and cannot ship until an evaluation dataset exists.

Collecting that dataset takes the longest, so it should start during Phase 2. The work of Phase 3 therefore starts on schedule; only its release waits for the gate.
