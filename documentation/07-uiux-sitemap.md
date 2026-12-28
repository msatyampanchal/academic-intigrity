# 7. UI/UX sitemap

✅ built · number = phase that adds it

## Public

```
/                              ✅ Home
/how-it-works                  ✅
/academic-integrity-policy     ✅ draft, needs legal review
/privacy  /terms               ✅ draft, needs legal review
/data-retention                ✅ draft, needs legal review
/similarity-checker            2
/citation-checker              4
/ai-content-indicators         3  only if the release gate is passed
/peer-review                   5
/research-integrity            4
/institutions                  7
/pricing                       6
/about  /contact  /faq         before launch
/resources  /blog              8
/verify/{code}                 2  report verification
```

A feature page is published when the feature exists.

## Sign-in

```
/register → /verify-email → /login → two-step code   ✅
/forgot-password → /reset-password                   ✅
/accept-invite                                       ✅
Institutional sign-in                                7
```

## App

```
/dashboard            ✅ totals, uploads per month, recent activity
/manuscripts          ✅ list, search
  /new                ✅ file or pasted text
  /{id}               ✅ versions, download, delete
      Document        2  text with highlighted findings
      Similarity      2  sources, exclusions, side by side
      Citations       4
      AI indicators   3
      Integrity       4
      Writing         4
      Compare         5
/reports              2
/reviews              5  assigned to me; workspace
/submissions          5  editor's view, assignments, decisions
/organisation         ✅ members, invitations, departments, retention, audit log
/billing              6
/settings             ✅ profile, security, privacy and consent
/support              6
```

## Administration

```
/admin/users  /organisations  /audit-log  /system    ✅
/admin/plans  /payments  /support                    6
/admin/providers  /queue                             2
/admin/analytics                                     7
```

The brief lists each checker as a separate page. The plan puts them as tabs on the manuscript, because people work on one manuscript at a time, and separate pages would mean choosing the file again for each tool. The public feature pages still give each tool its own landing page.

## Main journeys

| Person | Path |
|---|---|
| Scholar | Upload → watch progress → read findings in the document → exclude what is legitimate → revise → upload a new version → compare |
| Reviewer | Invitation → assigned manuscript → findings beside the text → write; accept or reject suggestions → recommend → submit |
| Editor | Submission → assign → evidence and reviews side by side → decide → export |
| Institution admin | Invite people → set policy → see totals, never titles |

## Design system

| Element | Choice |
|---|---|
| Colours | Navy `#102A43`, blue `#2563EB`, teal `#0D9488`, slate `#475569`, background `#F8FAFC`; amber `#D97706` and red `#DC2626` only for warnings and errors |
| Type | Inter for the interface, Source Serif 4 for manuscript text |
| Modes | Light and dark, each with its own checked colours |
| Layout | Collapsible sidebar, top bar with search, notifications and profile; usable from 360 px |
| Code | Tokens in `frontend/app/globals.css`, components in `frontend/components/ui` |

Rules for showing findings:

- Colour is never the only signal; every highlight has a label.
- Red is for system errors, not for authors. A high similarity figure is not shown in red.
- Any score sits next to what was searched and what was left out.
- Wording describes text ("overlaps with"), not people ("copied").
- Every page has loading, empty, error and success states.
