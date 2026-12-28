# 11. Security, privacy and retention

## Who can see a manuscript

| Person | Access |
|---|---|
| Owner | Their own |
| Reviewer | Only those assigned to them |
| Journal editor | All in that organisation |
| Institutional administrator | None. They see totals and policy |
| Platform administrator | None. They see accounts, organisations and system state |

An institutional administrator can give **someone else** the editor role, which does include access. Nobody can change their own role, and each change is recorded in the audit log.

Someone with server access and the master key can technically decrypt files. Limit who holds that key.

## Protection in place

| Threat | Protection |
|---|---|
| Stolen storage or backup | Each file has its own AES-256-GCM key, wrapped by a master key. Uploads are held in memory, not written to disk unencrypted |
| Reading another organisation's data | Verified workspace on every request, one visibility rule, composite foreign keys, isolation tests |
| Stolen password | Argon2 hashes, two-step verification (required for platform administrators), limits on attempts |
| Stolen session | 15-minute access token kept in memory; refresh token in an httpOnly cookie, replaced on each use. Reusing an old one ends the session |
| Finding out who has an account | Same response whether or not the email exists |
| Shared or leaked download link | Expires after 120 seconds, always downloaded rather than displayed, every download logged |
| Harmful files | Type checked from content; macros, encrypted files and decompression bombs refused; optional ClamAV scan. Files not scanned are labelled so |
| A file that attacks the parser | Parsing runs in a separate process with no keys, no file writes, and memory and time limits |
| A forged or altered report | Public code plus the file's hash. The page reveals no title, author or result |
| Cross-site attacks | Content security policy, `SameSite=Strict` cookie, no third-party scripts |
| Hiding actions | Append-only audit log with no titles or text |

## Known limits

- The content security policy still allows inline scripts, because Next.js needs them. Replacing this with per-request nonces is planned before launch.
- The parser process does not block network access itself. Restrict analysis workers with a network rule.
- Row-level security in the database is planned before institutional customers.
- The master key is an environment variable. Move it to a managed key service for production.
- Manuscript **titles** and reviewer text are protected by database disk encryption, not by per-file keys.
- No independent security test has been done.

## Consent

Three optional uses, all **off** by default, each asked separately and recorded with its date and version:

1. Sending text to an external service for analysis
2. Adding a manuscript to a shared comparison index
3. Using a manuscript to train or evaluate models

Consent can be withdrawn at any time. No feature uses any of them today. For work under peer review, the journal's agreement is needed as well as the user's setting.

## Retention

| Data | Kept |
|---|---|
| Manuscripts, with their text, results and reports | Until deleted, or for the workspace's period (1 to 3,650 days, restarting with each new version) |
| Deleted manuscripts | Title, filename and hash erased at once. Files destroyed within moments, with an hourly retry if that fails |
| Sessions and email links | 30 days after expiry |
| Audit log | To be set by the operator |
| Backups | 35 days recommended. A deleted file can remain in encrypted backups until they expire |

The policy pages say the same. Change both together.

## India's data protection law

The Digital Personal Data Protection Rules were notified in November 2025, and most duties apply from about 13 May 2027 ([Hogan Lovells](https://www.hoganlovells.com/en/publications/indias-digital-personal-data-protection-act-2023-brought-into-force-), [Baker Botts](https://ourtake.bakerbotts.com/post/102lund/india-notifies-final-rules-for-digital-data-protection-act), [government release](https://static.pib.gov.in/WriteReadData/specificdocs/documents/2025/nov/doc20251117695301.pdf)). This table is a planning aid, not legal advice.

| Duty | State |
|---|---|
| Clear notice, specific consent, easy withdrawal | Built; wording needs legal review |
| Correction and erasure | Profile editing and manuscript deletion built; **account deletion and data export are missing** |
| Grievance contact | Operator must name one |
| Breach notice to the Board and those affected without delay, with details within 72 hours | Needs a written procedure |
| Security safeguards and logs | Built, subject to the limits above |
| Contracts with processors | Needed before any external service is used |

Customers in the EU or UK add GDPR duties: a processing agreement, a transfer basis and a processor list.

## If something goes wrong

1. Contain: suspend the account or organisation, end sessions, replace affected keys.
2. Keep the audit log and access logs.
3. Work out whose data was affected, using the audit log.
4. Notify within the legal deadline.
5. Write down the cause and the fix.
