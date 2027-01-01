# Reader Comments, Reports, Appeals and Moderation

## Scope and operating model

The comment system is a human-moderated reader feature attached to published news articles. It is not a separate publishing channel: comments never change article content or editorial status.

The current implementation is deliberately conservative:
- New comments start as `pending`; they are not public until a moderator approves them.
- Public comment responses contain only approved comments attached to a currently published article.
- Replies are limited to one level and can only target an approved top-level comment on the same article.
- Editing an approved comment returns it to `pending` so material edits cannot bypass review.
- Reports do not automatically delete content. Three unique reporter accounts cause a temporary `reported` state that hides the comment until a moderator reviews it.
- Moderator decisions require a reason for rejection, hiding or spam classification and are written to the comment event history and audit log. A moderator cannot decide on their own comment or review an appeal against a decision they personally made; an appeal requires a different active moderator.
- An accepted appeal returns the comment to `pending`; an appeal does not publish it.
- Comment-only user suspensions block new comments without disabling the account or its ability to read the newspaper. Suspensions may be permanent or expire at a specified timezone-aware timestamp. Lifting a suspension retains its history and requires a reason.
- The built-in `comment-moderator` Agent is available only to section editors, editors-in-chief and super administrators. It can classify supplied comment text and suggest a human review path, but its output remains a normal encrypted task requiring human review. It has no tools or direct database/moderation API access. No AI model automatically approves, rejects, hides or blocks a comment.

## Data model

Migrations:
- `0041_news_comments`: comments, unique per-user reports, single appeal per user/comment, append-oriented comment events and RBAC permission grants.
- `0042_news_comment_user_blocks`: auditable comment-only user posting suspensions.
- `0043_comment_moderation_notifications`: private moderation notification type and per-user comment notification preference.

| Table | Responsibility |
|---|---|
| `news_comments` | Article-linked comment, author, optional reply parent, moderation state, report count and current moderation metadata |
| `news_comment_reports` | Unique report by one user for a comment, reason, optional details and review status |
| `news_comment_appeals` | One appeal by the author for a moderated comment, reviewer decision and rationale |
| `news_comment_events` | Append-oriented lifecycle record for creation, editing, report threshold, moderation and appeal decisions |
| `news_comment_user_blocks` | Comment-only suspension, moderator, reason, optional expiry, lifting actor and lifting reason |

The public response never includes author email, account ID, report details, internal moderation notes or appeal metadata. The public author label uses an approved public reporter name where available; otherwise it is the generic label `خواننده`.

## Permissions

Migration 0041 adds these permissions:

- `comments.create`: create and edit the caller's own comments.
- `comments.report`: report another user's comment.
- `comments.appeal`: appeal a moderation decision on the caller's own comment.
- `comments.moderate`: inspect private queues, reports and appeals; decide moderation; suspend or restore comment-posting privileges.

The current role grants are:
- `reader`, `reporter`, `fact_checker`, `legal_reviewer`: create, report and appeal.
- `section_editor`, `editor_in_chief`, `super_admin`: the reader permissions plus moderation.

Every endpoint enforces the permission in the backend. Hiding a link in the frontend is not an authorization control.

## Public and reader endpoints

| Method | Path | Access | Purpose |
|---|---|---|---|
| GET | `/api/news/{slug}/comments` | Public | Paginated approved comments for a currently published article |
| POST | `/api/news/{slug}/comments` | `comments.create` | Submit a pending comment or one-level reply |
| GET | `/api/comments/mine` | `comments.create` | List the caller's own comments |
| PATCH | `/api/comments/{comment_id}` | Owner + `comments.create` | Edit own pending/approved comment; approved edits return to pending |
| POST | `/api/comments/{comment_id}/reports` | `comments.report` | Report a comment with a structured reason |
| POST | `/api/comments/{comment_id}/appeals` | Owner + `comments.appeal` | Appeal a rejected/hidden/reported/spam comment |

Rate limits in addition to authentication:
- Create: 5 requests per 15 minutes per caller/client fingerprint.
- Edit: 10 requests per 15 minutes per caller/client fingerprint.
- Report: 10 requests per hour per caller/client fingerprint.
- Appeal: 5 requests per hour per caller/client fingerprint.

Production rate limiting uses Redis and fails closed if Redis is unavailable.

## Moderator endpoints

All moderator endpoints require `comments.moderate`.

| Method | Path | Purpose |
|---|---|---|
| GET | `/api/comments/manage?status=pending` | Queue by moderation status |
| GET | `/api/comments/manage/{comment_id}` | Open any comment by ID, including comments outside the currently selected queue |
| PATCH | `/api/comments/manage/{comment_id}` | Approve, reject, hide or mark spam |
| GET | `/api/comments/manage/reports?status=open` | List open/dismissed/actioned reports |
| GET | `/api/comments/manage/appeals?status=pending` | List pending/accepted/rejected appeals |
| PATCH | `/api/comments/manage/appeals/{appeal_id}` | Accept or reject an appeal with a reviewer note |
| GET | `/api/comments/manage/users/{user_id}/blocks` | Inspect comment-only suspension history for one account |
| POST | `/api/comments/manage/users/{user_id}/blocks` | Suspend comment posting with a reason and optional expiry |
| POST | `/api/comments/manage/blocks/{block_id}/lift` | Lift a suspension with an audited reason |

When a moderator approves a comment, its open reports are marked dismissed. When a moderator rejects, hides or marks it as spam, open reports are marked actioned. The report rows are retained; they are not deleted.

A user can have only one active comment-only suspension at a time. The backend locks the target account row before checking and creating a suspension. Expiry must be timezone-aware and in the future. A lifted suspension is immutable historical evidence and cannot be lifted twice.

## Frontend

- Public comment component: `frontend/components/news-comments.tsx`, embedded in the article page.
- Reader self-service: `/account/comments`, backed by `frontend/components/my-news-comments.tsx`.
- Moderator desk: `/admin/comments`, backed by `frontend/components/comment-moderation-manager.tsx`.
- API client: `frontend/lib/api.ts`.
- Responsive styles: `frontend/app/globals.css`.

The moderator desk displays the selected queue, open reports and pending appeals. It can open a reported comment directly even if that comment has not reached the automatic report threshold or remains in another moderation status. It also exposes a comment-only suspension control and its lift history.

## Private moderation notifications

Migration `0043_comment_notifs` adds:
- `user_notifications.notification_type = comment_moderation_update`.
- `notification_preferences.comment_notifications`, defaulting to enabled and independent of assignment, feedback, staff-message and breaking-news preferences.

The system creates an in-app notification for the comment author when:
- A comment reaches the unique-user report threshold and is temporarily hidden for review.
- A moderator changes the comment state (approved, rejected, hidden or spam).
- An appeal is accepted or rejected.
- A moderator creates or lifts a comment-only posting suspension.

Notifications are added in the same database transaction as the moderation change. The existing notification service checks the recipient's `comment_notifications` preference before inserting. A disabled preference produces no new comment-moderation notification; it does not affect other notification types.

Each notification is recipient-scoped by the existing inbox API and links to `/account/comments`. The notification payload does not include raw report details or moderation internals beyond the decision message intended for the author. Moderators cannot decide on their own comments or review their own appeals; the author is also never notified of their own action.

Frontend:
- `frontend/components/notification-preferences.tsx` includes the independent comment-notification toggle.
- `frontend/components/notifications-inbox.tsx` gives comment notifications a specific action label.
- `frontend/lib/api.ts` models the new preference and notification type.

## Verification

Automated tests: `backend/tests/test_comments.py`.

The test suite covers:
- Pending comments remain private; approval makes them public.
- Editing an approved comment returns it to pending.
- Report threshold requires three unique accounts; duplicate reports are rejected.
- Public endpoints do not expose pending/private comment data.
- Authors can appeal their own moderated comments; accepted appeals return to pending.
- Moderator endpoints are permission-gated.
- Moderator-only detail lookup is independent of queue filter.
- Comment-only suspension prevents new comments and lifting it restores posting without deleting the suspension record.

CI runs backend integration tests, SQLite and PostgreSQL migration upgrade/downgrade checks, frontend type-check/build, Bandit, dependency audits and CodeQL.

## Remaining acceptance and limitations

- Browser-driven keyboard/accessibility and responsive acceptance across supported browsers is still required.
- Independent moderation-policy review and abuse testing are not complete.
- The report threshold is a temporary visibility safeguard, not a truth/abuse classifier; brigading resistance, account reputation and appeals SLAs need product-policy decisions.
- The current system does not implement a global account ban, IP ban, automated spam classifier or automatic AI moderation.
- Private in-app notifications for moderation decisions, report-threshold hiding, appeal outcomes and comment-only suspension/lift are implemented with a separate user preference and recipient isolation. Email/push delivery, browser acceptance and notification-retention policy remain open.
- The recommendation-only AI triage workflow is implemented; browser acceptance, provider data-processing review and prompt-injection red-team tests remain release gates.
