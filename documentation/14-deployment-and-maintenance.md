# 14. Deployment and maintenance

## Run it locally

Needs Docker with Compose.

```bash
./infrastructure/init-env.sh
```

```bash
docker compose up --build
```

| Address | What |
|---|---|
| http://localhost:3000 | Web app |
| http://localhost:3000/api/docs | API documentation |
| http://localhost:8025 | Every email the system sends |

Create the first administrator (you are asked for a password):

```bash
docker compose exec api python -m app.cli create-admin --email admin@example.org --name "Site Admin"
```

Fill the source library. Until you do, similarity checks report that there is nothing to compare with. This looks at 700 archive entries and keeps those with a suitable licence:

```bash
docker compose exec api python -m app.cli ingest-pmc --start-after PMC10100 --limit 700
```

It is safe to repeat. Then prepare the articles for paraphrase detection. Run this after every import; it continues where it stopped, and you can run several at once:

```bash
docker compose exec analysis python -m app.cli index-meaning
```

Allow about 450 MB of database space per 1,000 articles in total. The language model is downloaded when the image is built and checked against a fixed checksum, so running containers need no internet access for it.

Administrators must turn on two-step verification under Settings → Security before the admin pages open.

## Production

Nothing has been deployed to a cloud yet. This is the setup the software is designed for.

| Part | Setting |
|---|---|
| Web app | Public behind an HTTPS load balancer. Build it with `BACKEND_URL` set to the API's private address: the value is fixed at build time |
| API | Private. Only the web app may reach it |
| Workers | At least two copies |
| Analysis workers | Same image with `-Q analysis`; network access only to the database, Redis and storage |
| Analysis capacity | A 100-page scan keeps four processors busy for about 70 seconds. Two long scans at once occupy both workers of one container, so add containers if people upload many scans |
| Scheduler | Exactly one |
| Database | Managed PostgreSQL 16, encrypted, point-in-time recovery on |
| Redis | Private, persistent; `noeviction` so queued work is never dropped |
| Storage | Private bucket, public access blocked, `STORAGE_BACKEND=s3`. Give credentials through the instance or task role |
| Malware scanning | Set `CLAMAV_HOST` |

Required settings:

```
ENVIRONMENT=production
PUBLIC_URL=https://…
COOKIE_SECURE=true
EMAIL_BACKEND=smtp
STORAGE_BACKEND=s3
FORWARDED_ALLOW_IPS=<private network range>
```

The API refuses to start in production with an unsafe value for the cookie, URL, email, rate-limit or queue settings.

> **`FORWARDED_ALLOW_IPS` must be your private network range, never `*`.** It decides whose word is trusted about a visitor's address. With `*`, an attacker can pretend to come from any address and avoid the sign-in limits. If it is missing, all visitors share one limit. The load balancer must append to `X-Forwarded-For`.

Other request size limits, at the load balancer or a proxy, must allow at least 26 MB. If you raise `MAX_UPLOAD_MB`, also raise `proxyClientMaxBodySize` in `frontend/next.config.ts`.

## Releasing

1. CI passes.
2. Back up the database if the migration changes or removes data.
3. Run `alembic upgrade head`, then `python -m app.cli sync-rbac`, once.
4. Update workers and scheduler, then the API, then the web app.
5. Check `/api/health/ready` and the admin System page.

Migrations should work with the previous version of the code: add first, remove in a later release. That allows a rollback without touching the database.

## Backups

| What | How |
|---|---|
| Database | Daily snapshot and point-in-time recovery, 35 days |
| Files | Bucket versioning with old versions expiring after 35 days, so deletion becomes final |
| `MASTER_KEYS` | Stored separately, in two places. **Without it no manuscript can be read** |

A backup that includes both files and keys removes the benefit of encryption. Rehearse a restore every three months.

After restoring an older database, manuscripts deleted since then reappear in the list. Compare with the audit log and delete them again.

## Keys

- **`MASTER_KEYS`**: put a new `id:key` first and keep the old ones after it. New files use the first key; old files still open. Removing an old key makes its files unreadable. A command to re-encrypt old files does not exist yet.
- **`JWT_SECRET`**: changing it signs everyone out and invalidates download links in use.

## Regular work

| When | Task |
|---|---|
| Daily | System page; failed file deletions in the worker log |
| Weekly | Dependency and image security updates |
| Monthly | Review administrators and audit log; cost per analysis |
| Quarterly | Restore rehearsal, access review |

## Troubleshooting

| Symptom | Likely cause |
|---|---|
| No email arrives | Worker not running, or SMTP settings. See the worker log |
| "Background workers: Unavailable" on the System page | Worker stopped or cannot reach Redis |
| Pages load but every action fails | Web app was built with the wrong `BACKEND_URL` |
| Uploads refused with 503 | Malware scanner is unreachable. Uploads are refused on purpose rather than accepted unscanned |
| Everyone is rate limited together | `FORWARDED_ALLOW_IPS` is not set |
| Cannot open old files after changing keys | The old master key was removed |
