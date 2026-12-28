# 9. Infrastructure costs and business model

All figures are **estimates**. Prices are AWS list prices for Mumbai (`ap-south-1`), on demand, from the AWS price list in December 2026, using 730 hours a month. They leave out tax, support plans, staff, monitoring tools, backup storage beyond the free allowance, payment fees and any licensed corpus. Processing times are assumptions until Phase 2 measures them.

## Monthly infrastructure

| Item | Pilot | US$ | Launch | US$ |
|---|---|---|---|---|
| Containers (Fargate, ARM) | 2.5 vCPU, 5 GB | 53 | 9 vCPU, 22 GB, including extraction and engines | 198 |
| Malware scanner | 0.5 vCPU, 4 GB | 16 | same | 16 |
| PostgreSQL | db.t4g.medium, one zone, 50 GB | 68 | db.r7g.large, two zones, 300 GB | 476 |
| Redis-compatible cache | Valkey t4g.small | 24 | 2 × t4g.medium | 95 |
| Load balancer | 1 unit | 23 | 2 units | 29 |
| NAT gateway | 50 GB | 44 | 300 GB | 58 |
| Storage | 100 GB | 3 | 500 GB | 13 |
| Keys and email | 10,000 emails | 2 | 100,000 emails | 11 |
| **Total** | | **≈ $235** | | **≈ $895** |

Possible additions:

- **GPU** (g4dn.xlarge) for embeddings or a self-hosted detector: about $423 running all month, about $102 for 8 hours on 22 working days. Try CPU first.
- **Larger source index.** Database size follows the corpus, not the number of users. As a planning figure, 10 million passages need tens of GB for text and vectors, and the vector index should fit in memory. Benchmark before choosing a size.

The pilot also runs on a single virtual machine with Docker Compose for less, without failover. That suits a trial, not paying customers.

## Cost of one analysis

An 8,000-word, 25-page manuscript:

| Step | Assumption | US$ |
|---|---|---|
| Extraction | 60 CPU-seconds | 0.0005 |
| OCR, if scanned | 5 CPU-seconds per page (measured: about 3) | 0.0010 |
| Matching and embeddings | 300 CPU-seconds | 0.0024 |
| Report | 20 CPU-seconds | 0.0002 |
| Storage for a year | 10 MB | 0.0030 |
| Source and citation lookups | Crossref is free. OpenAlex gives about $1 of free use a day and is prepaid after that | Not used yet: the library is held locally |
| **AI detection by a vendor** | Sapling, $5 per million characters | **0.26** |
| | Pangram, $0.05 per 1,000 words | **0.40** |
| | Pangram, if a reported tenfold increase applies | **4.00** |

Measured in Phase 2 on one development machine, for six real papers of 3,300 to 15,600 words against 1,939 sources: extraction about 0.6 seconds, comparison 1.6 to 3.3 seconds, report up to 1.1 seconds. That is far below the assumptions above, which stay in place because a larger library, OCR and embeddings will add to them.

Two conclusions:

1. **Computing is almost free. Vendor AI detection costs at least 35 times more than all the computing and storage together.** It needs its own credit weight, and never belongs in an unlimited plan.
2. **Fixed cost dominates early on.** At launch size, 500 manuscripts a month carry $1.79 each in fixed cost; 10,000 carry $0.09.

Confirm vendor prices in writing. The figures come from public pages, and one [third-party article](https://www.eesel.ai/blog/pangram-4-pricing) contradicts Pangram's own [price page](https://pangram.com/pricing).

## Credits

One credit covers 1,000 words of similarity or citation checking. Weights keep the cost of a credit at or below **$0.01**:

| Analysis | Credits per 1,000 words |
|---|---|
| Similarity | 1 |
| Citations | 1 |
| Writing quality, integrity | 1, reviewed once measured |
| AI indicators through a vendor at $0.05 per 1,000 words | 5 |
| AI indicators, if that vendor charges ten times more | 50, which is why a second vendor or an own model matters |
| OCR | 1 extra per 10 pages |

Credits are reserved when a job starts and returned if it fails or is cancelled. Price the work before the user confirms it.

## Proposed plans

These are starting points to test with users, not final prices. The **price floor** is the most a user could cost us in credits, divided by 0.3, which leaves a 70% gross margin before fixed costs, tax and payment fees.

| Plan | Credits a month | Highest cost | Price floor | Main features |
|---|---|---|---|---|
| Free | 10 | $0.10 | n/a | One short manuscript, summary report |
| Research Scholar | 150 | $1.50 | $5 | Detailed reports, citations, versions |
| Academic Professional | 500 | $5 | $17 | Comparison, review assistant, priority |
| Journal Editor | 2,000 shared | $20 | $67 | Reviewer management, editorial workspace |
| Institutional | By contract | n/a | n/a | Departments, SSO, retention policy, analytics |
| Enterprise Publishing | By contract | n/a | n/a | API, integrations, service levels |
| Credit pack | 50 | $0.50 | $2 | Payment fees may justify a larger minimum |

**Break-even:** at the floor price a Scholar contributes at least $3.50 a month, so about 256 paying Scholars cover the launch infrastructure. Salaries, licensing and support are much larger costs and are not included.

**No unlimited plans** until three months of measured usage exist. Every external call is designed to be recorded in `api_usage` with its cost, so real margins can be checked per customer.

India: Razorpay in rupees, with GST invoices. Elsewhere: Stripe. Provider fees and tax rules were not researched here and must be added before prices are set.
