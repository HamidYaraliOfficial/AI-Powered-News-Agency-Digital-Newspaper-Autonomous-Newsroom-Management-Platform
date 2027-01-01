# Staff Messaging and Newsletter Campaigns

## Internal newsroom messaging

The feature is a bounded, database-backed, text-only staff conversation service. It supports direct staff threads and story-linked threads. It is not a public comment system and is not exposed to reader accounts.

### API

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/staff-messages/staff` | Find active eligible staff accounts for a conversation. |
| GET | `/api/staff-messages/threads` | List only threads where the authenticated user is a member. |
| GET | `/api/staff-messages/threads/{id}/members` | List active members of a thread for its current members only; used for safe mention suggestions. |
| POST | `/api/staff-messages/threads` | Create a direct or story-linked thread and set its membership. |
| GET | `/api/staff-messages/threads/{id}/messages` | Read messages, mark the user's membership as read. |
| POST | `/api/staff-messages/threads/{id}/messages` | Send a text message to the thread. |
| POST | `/api/staff-messages/threads/{id}/read` | Update the caller's last-read timestamp. |

The browser workspace is `/newsroom/messages`. A thread's membership is checked on every operation in the backend. A non-member receives the same 404 response as an unknown thread; knowing a thread ID is not sufficient. Every participant must be active and have an eligible newsroom role. Story-linked threads do not disclose the draft body; private-story thread creation is limited to the story author or an editor with the required scope.

Messages are plain text and limited to 5,000 characters. React renders the body as text, never as HTML.

### In-thread mentions

A sender can mention a colleague by typing `@email` using the exact email address of an active member of the current thread. The composer exposes a member-scoped suggestion list from `GET /api/staff-messages/threads/{id}/members`; the caller must already be a thread member to access it.

- The backend resolves mention addresses only against active members of that same thread. An address that is not a member is rejected with HTTP 422; the message, mention rows and notifications are not committed.
- Mention recipients are stored in `staff_message_mentions` with a unique (message, recipient) constraint. Duplicate mentions in the same message create one record and one alert.
- A mention creates a `staff_message_mention` notification with a dedicated title and a link back to the conversation. Other participants receive the normal `staff_message_received` notification.
- Both notification types obey the existing per-user `message_notifications` preference and per-thread mute setting. Mentioning the sender themself does not create a self-notification.
- The append-only message audit records the message ID, body length and mention count only. It never stores mention email addresses or message contents.

The syntax is deliberately limited to exact email-based mentions; it does not search for or disclose accounts outside the thread, and it does not implement external push/email notifications or digest delivery.
 Notifications are persisted in the same transaction as the message. Audit events record message ID and body length, not the message body. The API rate-limits directory, thread creation, message listing, read-state changes and send operations. The underlying permission is `staff_messages.use`.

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

### Delivery semantics, ambiguous SMTP outcomes and manager review

The database queue is idempotent for a campaign/subscriber/period, but SMTP is an external side effect outside the database transaction. A timeout or disconnect can happen after the remote server accepted the message but before the worker receives the final response or persists success. SMTP alone cannot guarantee exactly-once delivery.

The worker now distinguishes three outcomes:

- **Sent:** SMTP returned success; the delivery is marked `sent`.
- **Not sent:** failure occurred before message submission (for example connection, TLS or authentication), or the SMTP server explicitly rejected the recipient before accepting DATA. These failures use the existing bounded exponential retry policy.
- **Unknown:** a timeout/disconnect occurred after message submission began, or a worker lease expired while a delivery was in `sending`. The row is moved to `delivery_unknown`, the campaign moves to `needs_review` for one-off campaigns, and automatic retries stop.

The authorized campaign manager can inspect deliveries at `GET /api/newsletter/campaigns/{id}/deliveries` and resolve an uncertain delivery at `POST /api/newsletter/campaigns/{id}/deliveries/{delivery_id}/resolve`. The decision must include an audit reason:

- `mark_sent`: record that the message was delivered; no retry is queued.
- `confirm_not_sent_retry`: explicitly confirm that the recipient did not receive the message and return the delivery to the pending queue. The UI requires a second confirmation before this choice is submitted.

The delivery API never returns subscriber email addresses or encrypted tokens. Audit events record the actor, delivery, decision, the manager's bounded rationale and resulting state; they never store recipient email addresses or raw SMTP error text. Managers must not include subscriber names, addresses or other personal data in the resolution rationale. A delivery whose status is unknown is never automatically resent after a worker crash or ambiguous SMTP response. One-off campaigns remain held in `needs_review` while any ambiguous delivery is unresolved; queued retries resume only after all unknown deliveries in that campaign have been decided.

This reduces duplicate risk by failing closed, but it does not create exactly-once guarantees: an administrator can make an incorrect decision, and an SMTP provider does not expose a universal idempotency key. A provider API with durable idempotency keys remains the recommended path for stronger delivery guarantees.

This slice is text-only. It does not implement file attachments, end-to-end encryption, retention/export UI, group moderation, read receipts beyond last-read time, or real-provider deliverability testing.
