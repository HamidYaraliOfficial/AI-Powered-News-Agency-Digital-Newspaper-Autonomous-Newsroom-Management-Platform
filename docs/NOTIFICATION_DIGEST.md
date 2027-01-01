# Daily notification email digest

## User preference and schedule

The daily digest is an optional email summary of unread in-app notifications. It is independent of the per-category in-app preferences.

- `notification_preferences.daily_digest_notifications` defaults to `false`.
- Users opt in or out at `/account/notifications`.
- The worker runs continuously and begins preparing the previous UTC calendar day's digest after `NOTIFICATION_DIGEST_HOUR_UTC` (default: `8`, valid range 0–23).
- One digest period is identified by the ISO UTC date (for example `2027-01-01`). A unique `(user_id, period_key)` constraint prevents duplicate daily deliveries across worker replicas.
- Only active users with verified email addresses and the explicit digest preference enabled are eligible.
- The email includes only unread notifications belonging to the previous UTC calendar day. The newest 50 are shown; the total unread count is retained in the delivery ledger and email header.
- Links are restricted to same-origin application paths and lead back to the relevant in-app workspace.

Opting out before a pending digest is claimed cancels it. The preference is checked again after the delivery lease is claimed and immediately before SMTP submission, so a user who opts out while the job is queued is not emailed.

## Delivery ledger and idempotency

Migration: `0046_notification_digest`.

The `notification_digest_deliveries` table tracks one row per user and UTC day:
- `pending`: queued for first delivery.
- `sending`: claimed with a five-minute lease.
- `sent`: SMTP completed successfully.
- `failed`: SMTP failed before submission; a bounded retry may be scheduled.
- `delivery_unknown`: SMTP may have accepted the message, or a worker died with an active lease. This state is deliberately not retried automatically.
- `cancelled`: the recipient opted out/became ineligible, or no unread notifications remained at send time.

A known pre-submission failure uses exponential backoff (60 seconds, 120 seconds, 240 seconds, then capped at one hour) and at most five attempts. A post-submission ambiguous result is moved to `delivery_unknown` and is never automatically retried, to prevent duplicate email. Expired `sending` leases are also quarantined as `delivery_unknown`.

The ledger contains user ID, UTC day, item count, status, attempt count, lease/retry timestamps and a bounded error code. It does not store notification message bodies or recipient email addresses.

## Delivery ledger retention

The worker enforces a configurable retention window for terminal digest-ledger rows:

- Setting: `NOTIFICATION_DIGEST_RETENTION_DAYS`; default `180` days, accepted range `30–3650`.
- Rows in `sent`, `failed` or `cancelled` may be removed after their `updated_at` is older than the cutoff, but a failed row with a future retry timestamp is preserved.
- `pending`, `sending` and `delivery_unknown` rows are never removed by this cleanup. In particular, ambiguous SMTP outcomes remain available until an operator resolves them.
- Audit events are stored independently and are not deleted by the digest worker; a retained audit entry can continue to refer to the ID of an expired delivery record.
- Cleanup runs in bounded batches from the digest worker. It does not delete the underlying in-app notifications or alter user notification read state.

This policy applies only to the digest delivery ledger. It is not the global retention/deletion policy for accounts, comments, reader tips, uploaded media, newsletter subscribers or security audit data.

## Manual review for ambiguous SMTP outcomes

An operator can review a `delivery_unknown` row from the super-admin Operations page at `/admin/operations`. The backend endpoint is:

`PATCH /api/admin/operations/notification-digests/{delivery_id}/review`

The action is restricted to `super_admin`, locks the delivery row, accepts one resolution exactly once, and requires a non-whitespace reason of at least 20 characters.

Two resolutions are supported:

- `confirmed_sent`: use only after the SMTP provider's message/event log confirms acceptance. The ledger becomes `sent`; no resend is scheduled.
- `confirmed_not_sent`: use only after provider evidence confirms the message was not accepted/queued. The ledger becomes `failed` with an immediate retry timestamp. The existing worker performs one retry under its normal bounded attempt budget; the retry is rejected when five attempts have already been consumed.

Every decision records the reviewer user ID, review time, resolution and operator reason in the restricted delivery ledger. An append-oriented audit event records the actor, delivery ID, period, attempt count, resolution and reason length; the note itself, email address and notification body are not copied into audit metadata. The public API never exposes review notes or reviewer identity.

Do not paste raw SMTP transcripts, recipient addresses, message bodies or other personal data into the review note. Record a concise, sanitized reference to the provider-side evidence. The UI intentionally offers no bulk action and does not permit a second review of the same ledger row.

## Worker and deployment

- Module: `python -m app.notification_digest_worker`
- Compose service: `notification-digest-worker`
- Poll setting: `NOTIFICATION_DIGEST_WORKER_POLL_SECONDS` (default 60 seconds).
- Schedule setting: `NOTIFICATION_DIGEST_HOUR_UTC` (default 8).
- Requires the existing database, Redis heartbeat service and SMTP configuration.
- Operational heartbeat is exposed via `GET /api/admin/operations/workers`; the worker name is `notification-digest-worker`.

If SMTP is not configured, sends fail before submission and enter the bounded retry policy. Production operators must configure a verified sending domain, SPF/DKIM/DMARC and a working SMTP provider. Staging deliverability and spam-folder acceptance are release checks, not claims made by the automated unit tests.

## Verification

- Chromium browser tests cover the super-admin manual review UI and reader daily-digest opt-in/out with mocked API responses; see `docs/BROWSER_ACCEPTANCE.md`.


Automated tests in `backend/tests/test_notification_digests.py` cover:
- opt-in default off and independence from other notification categories;
- previous-UTC-day filtering and bounded, idempotent delivery;
- opt-out cancellation before SMTP;
- safe bounded retry after a confirmed pre-submission failure;
- no blind retry after an ambiguous SMTP result;
- lease expiry quarantine.

`backend/tests/test_operations.py` verifies that the digest worker appears in the Redis-backed worker heartbeat registry.

## Browser acceptance

The Chromium UI contract suite is documented in `docs/BROWSER_ACCEPTANCE.md` and runs in CI after the production Next.js build. It verifies the Operations page, both manual review choices, the required review reason and the post-refresh confirmation using mocked API responses.

It does not connect to a real SMTP server or prove the backend database/audit transaction; those are covered by backend integration tests. A live authenticated browser run against the API and a staging SMTP provider remain release acceptance items.

## Remaining operational work

- Browser-driven notification preference acceptance on supported browsers.
- Staging SMTP integration, deliverability and bounce monitoring.
- Browser-driven end-to-end acceptance of the super-admin manual review workflow and verification against real provider message/event logs in staging.
- User-facing timezone selection; the current digest calendar and send hour are UTC.
