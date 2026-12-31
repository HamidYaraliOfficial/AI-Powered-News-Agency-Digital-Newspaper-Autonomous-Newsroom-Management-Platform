# In-App Notifications

## Scope

Notifications are database-backed, private to the recipient account. They remain available if Redis or AI providers are offline. Redis is used for rate limiting, not as the durable notification store.

Assignment creation notifies the assignee. An assignee's progress transition notifies the assignment creator. Manager cancellation notifies the assignee. Reader-feedback assignment can notify the receiving manager. A new staff-message notification points to the relevant private thread. Creation, update and deactivation of a breaking-news item alert active newsroom leadership and section editors.

Notifications are created in the same SQLAlchemy transaction as the associated assignment, feedback or message event, so the state change and alert commit or roll back together.

## API

- GET `/api/notifications?unread_only=false&limit=50&offset=0` — list notifications owned by the authenticated user plus an unread_count.
- PATCH `/api/notifications/{notification_id}/read` — mark one of the authenticated user's notifications as read.
- POST `/api/notifications/read-all` — mark all unread notifications belonging to the authenticated user as read.
- GET `/api/notifications/preferences` — return the caller's delivery preferences.
- PUT `/api/notifications/preferences` — update assignment, feedback, staff-message and breaking-news notification preferences.

All endpoints require a valid authenticated session. The recipient_user_id predicate is applied in every read and update query. A notification owned by another user returns 404 rather than revealing its existence.

## Persistence and availability

Notifications are stored in the `user_notifications` table. They survive Redis and AI-provider outages. Database indexes support recipient/unread/time listing and resource lookup.

Types include assignment_created, assignment_status_changed, assignment_cancelled, feedback_assigned, staff_message_received, breaking_news_created and breaking_news_updated. Preferences suppress selected in-app notifications without changing thread membership, editorial assignments or access to the public ticker. Defaults are enabled. Breaking-news alerts use the recipient's `breaking_news_notifications` preference.

The account inbox is `/account/notifications`. It supports all/unread filtering, per-item read state and mark-all-read. Preference controls are in the same account page.

## Security boundaries

- No endpoint accepts a recipient user ID from the browser; the authenticated principal determines ownership.
- Every list/read/update query is constrained by recipient_user_id.
- Staff-message notifications only reference a thread; the thread API separately checks membership.
- Notification text is an advisory pointer and never grants access to the underlying assignment, feedback case or message thread.
- The inbox is bounded to 100 records per request. There is no deletion endpoint in this slice.
- Notification text and actor metadata are bounded; rate-limits apply to the underlying staff-message operations.

## Remaining work

- Email/push notification adapters, retention/archive policy and notification deletion/export.
- Direct mentions, group thread moderation and attachment scanning.
- Scheduled reminders for approaching/overdue assignment deadlines.
