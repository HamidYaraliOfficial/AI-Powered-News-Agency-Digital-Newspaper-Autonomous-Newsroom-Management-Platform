# In-App Notifications

## Scope

The first notification slice is database-backed and private to a recipient account. It is not a chat/messaging system and does not send email or push notifications.

Assignment creation sends a notification to the assignee. An assignee's progress transition sends a notification to the assignment creator. Manager cancellation notifies the assignee. Notifications are created inside the same SQLAlchemy transaction as the assignment event, so an assignment state change and its notification commit or roll back together.

## API

- GET /api/notifications?unread_only=false&limit=50&offset=0 — list the authenticated user's notifications plus an unread_count.
- PATCH /api/notifications/{notification_id}/read — mark one of the authenticated user's notifications as read.
- POST /api/notifications/read-all — mark all unread notifications belonging to the authenticated user as read.

All endpoints require a valid authenticated session. The recipient_user_id predicate is applied in every read and update query. A notification owned by another user returns 404 rather than revealing its existence.

## Persistence and availability

Notifications are stored in the user_notifications PostgreSQL table. They remain available if Redis or AI providers are offline. Redis is not used as the durable notification store. Database indexes support recipient/unread/time listing and resource lookup.

Fields include recipient, optional actor, type, title, message, resource type/ID, application-local action path, read_at and created_at. The initial type allowlist includes assignment_created, assignment_status_changed and assignment_cancelled.

The account inbox is /account/notifications and is linked from the public navigation and newsroom workspace. It supports all/unread filtering, per-item read state and mark-all-read.

## Security boundaries

- No endpoint accepts a recipient user ID from the browser; the current authenticated principal determines ownership.
- Only app-generated internal action paths are stored for the current notification types.
- The list response contains only notifications owned by the current user, with actor email supplied for in-context accountability.
- Notification text is an advisory pointer to a task. It does not grant authorization to read the underlying assignment; the target API continues to enforce assignee/manager access.
- The inbox is bounded to 100 records per request. There is no deletion endpoint in this initial slice.

## Remaining work

- Delivery preferences, email/push adapters, rate limiting, retention/archive policy and notification deletion/export.
- Internal direct messages, mentions, group threads, attachment scanning and moderation.
- Scheduled reminders for approaching/overdue assignment deadlines.