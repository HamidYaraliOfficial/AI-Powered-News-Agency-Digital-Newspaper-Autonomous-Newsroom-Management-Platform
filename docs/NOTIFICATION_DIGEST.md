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

## Worker and deployment

- Module: `python -m app.notification_digest_worker`
- Compose service: `notification-digest-worker`
- Poll setting: `NOTIFICATION_DIGEST_WORKER_POLL_SECONDS` (default 60 seconds).
- Schedule setting: `NOTIFICATION_DIGEST_HOUR_UTC` (default 8).
- Requires the existing database, Redis heartbeat service and SMTP configuration.
- Operational heartbeat is exposed via `GET /api/admin/operations/workers`; the worker name is `notification-digest-worker`.

If SMTP is not configured, sends fail before submission and enter the bounded retry policy. Production operators must configure a verified sending domain, SPF/DKIM/DMARC and a working SMTP provider. Staging deliverability and spam-folder acceptance are release checks, not claims made by the automated unit tests.

## Verification

Automated tests in `backend/tests/test_notification_digests.py` cover:
- opt-in default off and independence from other notification categories;
- previous-UTC-day filtering and bounded, idempotent delivery;
- opt-out cancellation before SMTP;
- safe bounded retry after a confirmed pre-submission failure;
- no blind retry after an ambiguous SMTP result;
- lease expiry quarantine.

`backend/tests/test_operations.py` verifies that the digest worker appears in the Redis-backed worker heartbeat registry.

## Remaining operational work

- Browser-driven notification preference acceptance on supported browsers.
- Staging SMTP integration, deliverability and bounce monitoring.
- Operator runbook for manual investigation of `delivery_unknown` ledger rows. The worker deliberately does not provide an unsafe resend operation.
- Retention and deletion policy for delivery ledger records.
- User-facing timezone selection; the current digest calendar and send hour are UTC.
