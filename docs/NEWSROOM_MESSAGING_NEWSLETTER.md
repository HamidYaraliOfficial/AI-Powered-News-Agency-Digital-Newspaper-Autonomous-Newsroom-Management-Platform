# Staff Messaging and Newsletter Campaigns

## Internal newsroom messaging

The feature is a bounded, database-backed, text-only staff conversation service. It supports direct staff threads and story-linked threads. It is not a public comment system and is not exposed to reader accounts.

### API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/staff-messages/staff` | Find active eligible staff accounts for a conversation. |
| GET | `/api/staff-messages/threads` | List only threads where the authenticated user is a member. |
| POST | `/api/staff-messages/threads` | Create a direct or story-linked thread and set its membership. |
| GET | `/api/staff-messages/threads/{id}/messages` | Read messages, mark the user's membership as read. |
| POST | `/api/staff-messages/threads/{id}/messages` | Send a text message to the thread. |
| POST | `/api/staff-messages/threads/{id}/read` | Update the caller's last-read timestamp. |

The browser workspace is `/newsroom/messages`. A thread's membership is checked on every operation in the backend. A non-member receives the same 404 response as an unknown thread; knowing a thread ID is not sufficient. Every participant must be active and have an eligible newsroom role. Story-linked threads do not disclose the draft body; private-story thread creation is limited to the story author or an editor with the required scope.

Messages are plain text and limited to 5,000 characters. React renders the body as text, never as HTML. Notifications are persisted in the same transaction as the message. Audit events record message ID and body length, not the message body. The API rate-limits directory, thread creation, message listing, read-state changes and send operations. The underlying permission is `staff_messages.use`.

### Notification preferences

- GET `/api/notifications/preferences`
- PUT `/api/notifications/preferences`

Each account can independently enable or mute assignment, feedback-assignment and new-message notifications. Preferences suppress in-app alerts only; they do not remove membership or hide the underlying thread. The private inbox remains at `/account/notifications`.

## Newsletter subscription and campaigns

The existing public subscriber flow remains double opt-in. A subscription becomes eligible for campaign delivery only after successful email confirmation (status `active`). The subscriber's address is encrypted with `NEWSLETTER_PII_ENCRYPTION_KEY`; a keyed digest is used for lookup. Verification and unsubscribe tokens are stored as SHA-256 digests. The unsubscribe token is also stored encrypted so the worker can include a working unsubscribe URL in a later campaign without storing the bearer token in plaintext.

### Campaign API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/newsletter/campaigns` | List campaigns (newsletter.manage). |
| POST | `/api/newsletter/campaigns` | Create a draft campaign (newsletter.manage). |
| PATCH | `/api/newsletter/campaigns/{id}` | Edit a draft only. |
| POST | `/api/newsletter/campaigns/{id}/schedule` | Schedule a one-off or daily campaign. |
| POST | `/api/newsletter/campaigns/{id}/cancel` | Cancel a draft or scheduled campaign. |

The management page is `/admin/newsletter-campaigns`, restricted in the UI to editors-in-chief and super administrators. The backend independently enforces the `newsletter.manage` permission. Supported types are daily digest (the latest 24 hours of currently published stories), selected stories (validated against the current published pointer) and custom introduction. Cadence is once or daily.

A separate `newsletter-worker` service performs delivery. The worker:
- Enqueues only subscriptions with status `active`.
- Uses a unique `(campaign_id, subscription_id, period_key)` key to prevent duplicate database delivery records for a campaign period.
- Claims work with a database lease, retries temporary failures with bounded exponential delay, and stores only an exception class as the last error code.
- Rechecks the subscription status at delivery time and builds content from the current public version only.
- Adds the subscriber's unsubscribe URL to each message.

The worker never creates or activates subscriptions. The public subscribe route still requires explicit consent and an email confirmation. Production must configure SMTP and the dedicated newsletter encryption key. Do not copy production keys into repository files.

### Delivery semantics and limitations

The database queue is idempotent for a campaign/subscriber/period. SMTP delivery is an external side effect outside the database transaction; an ambiguous network timeout can occur after the provider accepted a message but before the worker records success. Therefore exactly-once email delivery cannot be guaranteed by SMTP alone. The worker uses leases and bounded retries, giving recoverable at-least-once delivery with a small duplicate risk under ambiguous provider failures. A provider with idempotency support or a transactional email outbox adapter is a future hardening step.

This slice is text-only. It does not implement file attachments, end-to-end encryption, retention/export UI, group moderation, read receipts beyond last-read time, or real-provider deliverability testing.
