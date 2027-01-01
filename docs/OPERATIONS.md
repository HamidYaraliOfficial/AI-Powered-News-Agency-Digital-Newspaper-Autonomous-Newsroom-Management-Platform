# Production Operations, Backup and Recovery Runbook

## Deployment boundary

The checked-in Compose stack is a deployable application foundation, not a complete internet-facing production edge. It does not configure TLS certificates, a reverse proxy, WAF, CDN, DNS, a production secret manager or external log/metric storage.

For a single-host deployment:
1. Set a unique production .env outside version control.
2. Use APP_ENV=production, COOKIE_SECURE=true, an HTTPS PUBLIC_APP_URL, exact HTTPS CORS_ORIGINS, SMTP verification and five independent Fernet keys.
3. Put a TLS reverse proxy on the host. Set API_BIND_ADDRESS=127.0.0.1 and WEB_BIND_ADDRESS=127.0.0.1 so the published API/web ports are not exposed on public interfaces. Configure the proxy to forward the public web host to 127.0.0.1:3000 and /api plus /health to 127.0.0.1:8000.
4. Keep PostgreSQL and Redis on the internal Compose network; do not publish their ports publicly.
5. Restrict SSH and administrative routes at the network layer. The app's role checks do not replace network segmentation.
6. Use a single API instance while it performs startup Alembic migrations. Do not scale multiple API replicas that concurrently execute startup migrations. For a multi-replica deployment, split migration into a controlled one-off release job before starting new API replicas.
7. Set all provider/model records disabled initially. AI remains off by default. Review provider data-processing terms, pricing, retention and regions before enabling any model.

docker compose config --quiet is part of CI. Production deployments should additionally render and review the resolved Compose config before applying it; resolved configuration may contain secrets, so do not upload it as a build artifact.

## Production environment checklist

Required production settings:
- APP_ENV=production
- JWT_SECRET_KEY: a unique high-entropy secret, at least 48 characters.
- COOKIE_SECURE=true; HTTPS for all public traffic.
- Exact CORS_ORIGINS, not *.
- REDIS_URL for distributed rate limiting, worker heartbeats and production readiness.
- AUTH_LOGIN_LOCKOUT_THRESHOLD (default 5) and AUTH_LOGIN_FAILURE_RESET_MINUTES (default 30) for persistent progressive account lockout.
- REQUIRE_EMAIL_VERIFICATION=true, SMTP_HOST, SMTP_FROM_EMAIL, and valid SMTP credentials as needed.
- HTTPS PUBLIC_APP_URL.
- Separate, valid Fernet keys: TIP_PII_ENCRYPTION_KEY, MFA_ENCRYPTION_KEY, AI_PROVIDER_ENCRYPTION_KEY, AI_TASK_ENCRYPTION_KEY and NEWSLETTER_PII_ENCRYPTION_KEY.
- Database credentials unique to the deployment; do not retain sample development credentials.
- API_BIND_ADDRESS=127.0.0.1 and WEB_BIND_ADDRESS=127.0.0.1 when the TLS reverse proxy is on the same host.

The example .env is for local development. It contains deliberately weak sample credentials and must never be copied unchanged into production.

## Health and worker monitoring

- /health/live checks that the API process responds.
- /health/ready checks PostgreSQL. In production, it also pings Redis and returns HTTP 503 when Redis is missing or unavailable.
- The super-admin-only GET /api/admin/operations/workers endpoint reads Redis heartbeat keys for ai-worker and news-publisher.
- Each worker emits starting, idle, busy or error heartbeats with a 90-second TTL. A heartbeat older than 75 seconds is reported as stale; a never-seen worker is unknown.
- The AI Control Center at /admin/ai shows worker state and age. A green/idle heartbeat means the process is polling; it does not prove that a provider is configured or a task can complete.
- Public news reading must remain available when AI providers are offline. Worker status and AI readiness must not be used as a gate for public article retrieval.

For a quick check:
~~~bash
curl -fsS https://YOUR_PUBLIC_HOST/health/live
curl -fsS https://YOUR_PUBLIC_HOST/health/ready
~~~

## PostgreSQL backup

The repository includes scripts/backup-postgres.sh. It:
- runs pg_dump in PostgreSQL's own Compose container using custom format;
- uses a restrictive umask and directory/file permissions;
- writes to a partial file, validates the dump with pg_restore --list, then atomically renames it;
- prints a SHA-256 digest for the backup inventory.

Run it from the repository root:
~~~bash
./scripts/backup-postgres.sh
~~~

Override the destination without committing the backup:
~~~bash
BACKUP_DIR=/mnt/encrypted-backups/newsroom ./scripts/backup-postgres.sh
~~~

Backups may contain personal data, tip records, source details, editorial notes, accounts, provider metadata, and AI task inputs/outputs. The dump is not encrypted by pg_dump; store it only on an encrypted filesystem or encrypted backup target, restrict access, retain it according to an approved policy, and keep an off-host copy. The backups/ directory and *.dump are git-ignored.

A database backup alone is not sufficient for a full recovery. Securely escrow all five Fernet keys and the JWT signing secret in an access-controlled secret manager, with recovery procedures. Never place those secrets next to the dump in a public or unencrypted location.

Recommended schedule is an operator decision based on RPO/RTO. A daily full backup is a baseline, not a substitute for WAL archiving/PITR when the business requires a low recovery point objective. Verify the backup job's digest and alert on missed runs.

## Restore drill

Perform restore drills in an isolated environment, never against the only live production database.

1. Provision a separate PostgreSQL 16 target and a separate isolated Compose project/network.
2. Retrieve a validated backup and verify its recorded SHA-256 digest.
3. Restore the database using the matching database owner/role. For a clean disposable target:
~~~bash
cat backups/newsroom-YYYYMMDDTHHMMSSZ.dump | \
  docker compose exec -T db pg_restore \
    --no-owner --no-acl --clean --if-exists \
    --username="$POSTGRES_USER" --dbname="$POSTGRES_DB" -
~~~
4. Apply only migrations newer than the restored schema, using the release's Alembic revision. Never downgrade a live database as a routine deployment mechanism.
5. Restore the matching secret set. Without the matching Fernet keys, encrypted tips, MFA secrets, provider credentials, AI task data and newsletter subscriber addresses cannot be decrypted.
6. Start the API and workers in the isolated environment. Verify migration status, /health/ready, worker heartbeat, login, article public-read, editorial queues and AI disabled defaults.
7. Record the restore duration, restored revision, dump digest and any data loss against the target RPO/RTO.

The restore command above is destructive to objects in the target database because it uses --clean --if-exists; it must only be run against the intended empty/disposable recovery target. No automated production restore or scheduled backup service is enabled by this repository.

## Incident response

- **PostgreSQL unavailable:** readiness fails. Preserve database volume, inspect PostgreSQL logs and disk, and restore only after incident lead approval.
- **Redis unavailable in production:** readiness fails and Redis-backed rate-limited endpoints fail closed. Restore Redis service; rate-limit counters and heartbeat keys are ephemeral and are not restored from the database backup.
- **AI provider outage:** disable the provider or global AI policy; public news delivery and human editorial operations should continue. Do not auto-retry ambiguous timeouts because the upstream provider may already have processed/charged the request.
- **Worker stale:** inspect container state/logs and Redis connectivity. An expired AI task lease is marked failed rather than blindly re-executed, avoiding duplicate provider charges. Reconcile task output/usage manually before creating a replacement task.
- **Scheduled publication blocked:** inspect the article lifecycle timeline and version-bound approval, fact-check, legal review, publisher account and role. Re-schedule only after required gates are valid again.
- **Credential exposure:** disable the provider, rotate its key at the provider, rotate the stored encrypted key through the admin UI, inspect audit events, and follow the provider's incident procedure.
- **Repeated login failures/account lockout:** inspect protected audit events `auth.login_failed`, `auth.login_locked` and `auth.login_blocked_lockout`. Correlate HMAC account/client fingerprints and request IDs; audit metadata intentionally contains no raw email, password or IP address. Do not clear the user lockout fields directly in SQL as an operational shortcut. Confirm the account owner through the normal identity-recovery procedure and use a successful password reset to clear the lock and revoke existing sessions. The super-admin dashboard is available at `/admin/security` and reports active lockouts, failures, lockouts and blocked attempts over a selected 24-hour/72-hour/7-day window. It displays masked email addresses and HMAC prefixes only. External alert routing, bot/challenge controls and lockout-rate SLOs remain open.

## Open production acceptance

The repository does not yet include automated backup scheduling, WAL/PITR configuration, restore drills executed against a real production-like environment, external observability/alerting, TLS proxy configuration, secret-manager integration or formal RPO/RTO approval. Those remain release gates, not completed features.


## Newsletter double opt-in

- Public page: /newsletter; the homepage also embeds the consent form.
- POST /api/newsletter/subscribe accepts an email address and explicit consent. It always responds generically and does not disclose whether the address is already subscribed.
- A confirmation email is sent only after rate limits and SMTP configuration checks. The subscription remains pending until the recipient opens /newsletter/confirm?token=... and explicitly confirms.
- Confirmation token and unsubscribe token are random bearer values; the database stores only SHA-256 digests. Both are one-time-use.
- POST /api/newsletter/confirm activates the subscription. POST /api/newsletter/unsubscribe cancels pending or active subscriptions.
- Subscriber email is stored only as Fernet ciphertext; lookup uses an HMAC digest with NEWSLETTER_PII_ENCRYPTION_KEY. The raw email is not returned by any public endpoint or written to audit metadata.
- NEWSLETTER_PII_ENCRYPTION_KEY is a separate production secret. Rotating it requires re-encrypting email ciphertext and recomputing every HMAC digest as a controlled data migration; do not rotate it by replacing the environment value alone.
- The campaign manager supports daily digests and selected-story campaigns through a separate leased worker. SMTP failures before submission use bounded retries; ambiguous post-submission outcomes and expired worker leases move to `delivery_unknown` and require audited manager resolution before retry. The system does not claim exactly-once SMTP delivery.
- Provider-side idempotency, external deliverability validation, bounce/complaint processing, automated suppression reconciliation, retention automation and PostgreSQL concurrency/load tests remain open.
