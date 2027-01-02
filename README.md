<!-- PROJECT-PROGRESS:START -->
<div align="center">

**پیشرفت کل پروژه: 68%**

`[██████████████░░░░░░] 228/333 معیار پذیرش نقشهٔ راه`

</div>

> این درصد نسبت معیارهای چک‌لیست‌شده به کل معیارهای نقشهٔ راه است؛ به‌تنهایی به معنی آماده‌بودن برای استقرار یا تأیید امنیتی نیست.

<!-- PROJECT-PROGRESS:END -->

# AI-Powered News Agency & Autonomous Newsroom

A modular platform for a professional digital newspaper, newsroom operations, and a supervised AI newsroom. The three product surfaces share an API, domain model, authorization system, content platform and workflow engine.

**Current delivery status:** the repository includes a Persian RTL newspaper, identity and RBAC, version-bound editorial workflow, publishing/corrections, advanced search/archive, newsroom management, public reporter profiles, breaking-news priorities/ticker with internal alerts, audit history and rapid assignment, reader feedback, a media-rights gate, private media upload with content validation and malware scanning, editorial/AI performance reporting, the AI Control Center with task-level run/cancel/stop/retry controls, per-agent model assignments, pinned task routing, independent request/token/monthly budgets, multi-agent workflows, a global AI emergency-stop latch, internal staff conversations and queued newsletter campaigns with ambiguous-SMTP quarantine and audited manual delivery resolution. The project is still **not production-ready**: staging SMTP and deliverability, production object storage/retention, full agent registry and scoped tool governance, workflow crash recovery and reassignment, comprehensive BOLA/BFLA coverage, key rotation, browser accessibility/performance acceptance and independent penetration testing remain open in the roadmap.

## Product areas

1. Digital Newspaper & Magazine — premium editorial publishing, Persian-first RTL, responsive reading, archives, search, long-form stories, audio and video.
2. Newsroom Management — staff, roles, assignments, sources, media, news versions, editorial workflow, reviews, corrections, publishing and analytics.
3. Autonomous AI Newsroom — provider/model gateway, governed agents, task orchestration, evidence-aware research, approvals, budget controls and emergency stop.

## Security baseline

Security work is tracked against [OWASP Top 10:2025](https://owasp.org/Top10/2025/), [OWASP ASVS 5.0.0](https://asvs.owasp.org/) and [OWASP API Security Top 10:2023](https://api-security.owasp.org/). This project does not claim OWASP certification; see [the security baseline and open verification gaps](docs/SECURITY_BASELINE.md).

## Repository layout

- frontend/ — Next.js App Router application.
- backend/ — FastAPI modular API, identity, CMS and editorial workflow foundation.
- docs/ — architecture, API workflow, security, roadmap and original Persian master prompt.
- .github/workflows/ — continuous integration.

## Local development

Requirements: Python 3.12+, Node.js 20+, Docker Compose (recommended).

~~~bash
cp .env.example .env
# Generate six independent Fernet keys. Store each value in .env and never reuse keys.
python -c "from cryptography.fernet import Fernet; print('TIP_PII_ENCRYPTION_KEY=' + Fernet.generate_key().decode()); print('MFA_ENCRYPTION_KEY=' + Fernet.generate_key().decode()); print('AI_PROVIDER_ENCRYPTION_KEY=' + Fernet.generate_key().decode()); print('AI_TASK_ENCRYPTION_KEY=' + Fernet.generate_key().decode()); print('NEWSLETTER_PII_ENCRYPTION_KEY=' + Fernet.generate_key().decode()); print('FEEDBACK_PII_ENCRYPTION_KEY=' + Fernet.generate_key().decode())"
# Store all generated values in .env.
docker compose up --build
~~~

The API is available at http://localhost:8000; OpenAPI docs at http://localhost:8000/docs; the web application at http://localhost:3000. Compose also runs separate AI and scheduled-publication workers; their Redis heartbeat is shown at /admin/ai. Docker Compose also starts a separate AI worker after the API has applied migrations and passed /health/ready. The worker consumes queued AI tasks; AI remains disabled until configured by a super administrator.

For a backend-only run:

~~~bash
python -m venv .venv
source .venv/bin/activate
pip install -r backend/requirements.txt
PYTHONPATH=backend alembic -c backend/alembic.ini upgrade head
PYTHONPATH=backend pytest backend/tests -q
PYTHONPATH=backend uvicorn app.main:app --reload --app-dir backend
~~~

Create the first administrator interactively after applying the database migration:

~~~bash
PYTHONPATH=backend python -m app.admin_cli
~~~

The command prompts for an email and password; it does not use a built-in default account or password.

Assign a newsroom role to an already registered user from a trusted server shell:

~~~bash
PYTHONPATH=backend python -m app.role_cli
~~~

The local role command supports reader, reporter, section_editor, editor_in_chief, fact_checker and legal_reviewer. It cannot grant or modify super_admin.

For the frontend:

~~~bash
cd frontend
npm install
npm run dev
~~~

## Current API surface

### Staff invitation browser acceptance

- Chromium E2E covers super-admin invite creation/revocation, delivery-state rendering, raw-token non-disclosure and recipient password confirmation/acceptance.
- The recipient is handed to the normal login flow after acceptance; no browser session is minted by the invite-accept endpoint.
- API mock E2E does not replace live-backend/SMTP staging acceptance. See `docs/BROWSER_ACCEPTANCE.md`.

### Reader correction and complaint lifecycle

- Public `/feedback` intake and private `/admin/feedback` management are covered by Chromium E2E for consent, one-time tracking, public status/history, assignment, review, resolution and private-note separation.
- Backend integration tests cover encryption, token-digest storage, rate limits, permission checks, allowed status transitions and response data minimization.
- Live PostgreSQL browser acceptance, manual accessibility review and production encryption-key recovery remain open.
- See `docs/READER_FEEDBACK.md` and `docs/BROWSER_ACCEPTANCE.md`.

### Breaking-news desk

- Four priority levels, scheduling windows, published-only selection, private event history and rapid assignment are covered by Backend integration tests and Chromium E2E.
- The public homepage ticker exposes only the published article headline, priority and timing; internal notes and event history remain private.
- External email/SMS/push delivery is not configured by this implementation; provider adapters and operational delivery acceptance remain separate.
- See `docs/BREAKING_NEWS.md` and `docs/BROWSER_ACCEPTANCE.md`.

### Public reporter identity and bylines

- Public `/journalists` directory and `/journalists/{slug}` profiles render only approved profile data and current published bylines.
- Chromium E2E verifies public profile fields and rejects account email, internal user ID and draft-only data.
- Journalist self-service cannot publish its own edits; editor-in-chief/super-admin controls public visibility.
- Live PostgreSQL browser verification and manual responsive/accessibility acceptance remain open.
- See `docs/REPORTER_PROFILES.md` and `docs/BROWSER_ACCEPTANCE.md`.

### Reader journeys and audience services

- Chromium browser coverage: reader registration and email-verification resend, verification-token screen, private bookmark add/remove and saved-reading-list, newsletter explicit-consent signup, one-time confirmation and unsubscribe.
- The browser suite uses deterministic API fixtures; backend token/ownership/consent behavior remains separately verified by integration tests.
- See `docs/BROWSER_ACCEPTANCE.md`. Live API/PostgreSQL browser runs and actual SMTP provider delivery remain release gates.

### Authentication

- POST /api/auth/register and POST /api/auth/login
- POST /api/auth/login/mfa — finish an MFA challenge with TOTP or a one-time recovery code
- POST /api/auth/verify-email and POST /api/auth/verification/resend
- POST /api/auth/password/forgot and POST /api/auth/password/reset
- POST /api/auth/refresh, POST /api/auth/logout and GET /api/auth/me
- GET /api/auth/sessions, DELETE /api/auth/sessions/{id}, POST /api/auth/sessions/revoke-all
- POST /api/auth/mfa/setup, POST /api/auth/mfa/enable, GET /api/auth/mfa/status
- POST /api/auth/mfa/recovery-codes and POST /api/auth/mfa/disable
- GET /api/audit/auth-security — super-admin dashboard for lockouts, failed logins and HMAC-only abuse fingerprints (`/admin/security`).

The access JWT is returned in the response body and should be held in application memory by the browser client. The opaque refresh token is only set as an HttpOnly cookie. Refresh sessions are stored as SHA-256 token digests and rotated on use. Email verification and one-time password-reset flows use expiring, digest-only tokens delivered through SMTP. Users can inspect and revoke their own sessions. Optional TOTP MFA stores the authenticator secret encrypted, issues one-time recovery codes as digests, requires a short-lived single-use login challenge, and rejects replayed TOTP counters. Account pages are available at /account/security and /account/mfa. See docs/AUTHENTICATION.md.


### Staff identity invitations

- Super-admin issuance/list/revoke: `POST/GET /api/admin/staff-invitations`, `POST /api/admin/staff-invitations/{id}/revoke`.
- Public one-time acceptance: `POST /api/auth/staff-invitations/accept`; browser page: `/staff-invite?token=...`.
- Admin UI: `/admin/staff-invitations`.
- Allowed roles: reporter, section editor, fact checker, legal reviewer and editor-in-chief. Invitations cannot grant `super_admin`.
- Public registration remains reader-only. Invitations to existing accounts are rejected; existing users receive roles through RBAC after signing in.
- Invitation tokens are random and single-use; only SHA-256 digests are stored. Acceptance creates the account and normalized role assignment but does not create an authenticated session.
- SMTP delivery is recorded as sent/failed/unknown. An ambiguous delivery is not automatically retried, preventing duplicate emails.
- See `docs/AUTHENTICATION.md` and `docs/RBAC.md` for lifecycle and threat-boundary details.

### News and editorial workflow

- GET /api/news — published stories only.
- GET /api/news/{slug} — published article detail with a public correction banner when applicable.
- GET /api/news/{slug}/related — bounded, deterministic published-only related stories ranked by shared tags, category and content type; returns public-safe metadata only.
- GET /api/news/{slug}/timeline — public lifecycle milestones for publication, correction, withdrawal and retraction; fixed public copy only, no internal notes or actor identities.
- GET /api/news/public-notice/{slug} — safe public correction/withdrawal/retraction notice; internal notes are not disclosed.
- GET /api/news/search — public-only search across the published version by text, category, author ID, tag, content type, date range/year/month, sort order and pagination; returns only public-safe metadata.
- GET /api/news/search/suggestions — title autocomplete from published stories, with bounded typo-correction suggestions when the main search has no matches.
- GET /api/news/tags — tags used by currently published versions only.
- Public topic routes: `/tags` lists those tags, `/tag/{slug}` shows published-only results, and tag links appear on article/search cards; topic pages are included in sitemap.xml and allowed by robots.txt.
- GET /api/news/search/manage — status-aware internal newsroom search (including drafts and review states), restricted to section-editor, editor-in-chief and super-admin roles. Internal UI: /admin/news-search.
- GET /api/news/archive — published article counts grouped by year/month.
- GET /api/account/saved-news, GET /api/account/saved-news/{slug}/status, POST/DELETE /api/account/saved-news/{slug} — private per-user reading list.
- GET /api/news/feed — compact RSS source for the latest published stories.
- GET /api/news/sitemap — compact paginated slugs and publication dates for sitemap generation.
- Public SEO routes: /sitemap.xml, /robots.txt and /rss.xml.
- GET /api/news/categories — active public category catalogue, including parent links, image URL and SEO metadata.
- GET /api/news/categories/staff — editor-in-chief/super-admin search for eligible section editors and newsroom administrators.
- GET /api/homepage/public — scheduled public homepage layout and published stories only.
- GET /api/homepage/layout, PUT /api/homepage/layout — authorized editorial homepage layout read/update, including section order, visibility, time windows, theme, categories, curated published stories and breaking priority. Admin UI: /admin/homepage. See docs/HOMEPAGE_COMPOSER.md.
- GET /api/breaking-news, GET /api/breaking-news/manage, POST/PATCH/DELETE /api/breaking-news, GET /api/breaking-news/{id}/history — published-only public ticker, four priority levels, private change history, configurable in-app newsroom alerts and prefilled handoff to editorial assignment. Admin UI: /admin/breaking-news. See docs/BREAKING_NEWS.md.
- GET /api/news/categories/manage — full category catalogue for editor-in-chief/super-admin.
- POST /api/news/categories, PATCH /api/news/categories/{id}, DELETE /api/news/categories/{id} — create, update and soft-deactivate categories; supports parent/child hierarchy, image URL, section owner and SEO fields. Parent cycles and deactivation with active children are rejected. The admin interface is /admin/categories. See docs/CATEGORY_MANAGEMENT.md.
- POST/GET /api/news/{id}/assignments — create/list assignments for a story (requires news.assign).
- GET /api/assignments/mine, GET /api/assignments/articles, GET /api/assignments/staff, GET /api/assignments/capabilities, PATCH /api/assignments/{id}, GET /api/assignments/{id}/events — personal task list, manager searches, status transitions and event history.
- GET /api/news/drafts/mine — current user's drafts and editorial items.
- POST /api/news/drafts — create a draft for newsroom roles.
- PATCH /api/news/{id} — create a new draft version.
- POST /api/news/{id}/sources — attach a traceable source record.
- PATCH /api/news/{id}/risk — editor-in-chief/super-admin risk classification while the draft is editable.
- POST /api/news/{id}/submit — submit only after at least one source is attached.
- GET /api/news/fact-check/queue and POST /api/news/{id}/fact-check — independent fact-check evidence and decision.
- GET /api/news/legal-review/queue and POST /api/news/{id}/legal-review — independent legal-area review and clearance/hold.
- POST /api/news/{id}/decision — approve only after version-bound fact-check and, for sensitive/high-risk stories, legal clearance.
- POST /api/news/{id}/publish — publish only the currently approved version after all gates pass.
- GET /api/news/{id}/versions — inspect version history with authorization.

Fact-check and legal-review records are bound to an exact article version. A recorded source URL is not the same as a successful fact-check; sensitive and high-risk stories cannot pass editorial approval or publication without independent legal clearance. See docs/NEWS_WORKFLOW.md for the state machine, roles and limitations. Public reader/search/archive/SEO contracts are documented in docs/NEWSPAPER_READER.md. The role-aware web workspace is available at /newsroom; see docs/NEWSROOM_UI.md for role-based use and operational setup. Tip privacy, encryption key handling and public tracking boundaries are documented in docs/TIPS_PRIVACY.md. Editorial task assignment rules and lifecycle are documented in docs/ASSIGNMENTS.md.

## Security notes

- Never commit .env, provider credentials, signing keys or production secrets.
- Production requires REDIS_URL for distributed limits on public tip submission and tracking. If Redis is unavailable in production, those endpoints fail closed.
- Keep TIP_PII_ENCRYPTION_KEY, MFA_ENCRYPTION_KEY, AI_PROVIDER_ENCRYPTION_KEY, AI_TASK_ENCRYPTION_KEY, NEWSLETTER_PII_ENCRYPTION_KEY and FEEDBACK_PII_ENCRYPTION_KEY separate and outside GitHub. They respectively encrypt confidential tip fields, authenticator secrets, provider credentials, AI prompts/task inputs/outputs and newsletter subscriber emails, and reader correction/complaint content plus contact details. Losing a key without a recovery/rotation plan makes its protected data unreadable.
- Set APP_ENV=production, a unique high-entropy JWT_SECRET_KEY, COOKIE_SECURE=true, HTTPS, REDIS_URL, SMTP_HOST, SMTP_FROM_EMAIL, REQUIRE_EMAIL_VERIFICATION=true, the six independent Fernet keys, and an HTTPS PUBLIC_APP_URL before deployment.
- MFA, email verification, password reset, distributed rate limiting, persistent progressive account lockout, HMAC-correlated abuse audit, the super-admin `/admin/security` monitoring dashboard, session controls and normalized multi-role RBAC are implemented. Endpoint-by-endpoint permission migration, object-level/organization scopes, broad audit coverage, external abuse alerts, key rotation and production operational hardening remain open.
- A source URL being recorded does not prove that its content is accurate. Fact-check and legal-review workflows record human evidence and decisions; they do not automatically authenticate sources, verify pages or provide legal advice.
- AI Gateway and provider adapters are available at /admin/ai; the supervised agent task workspace is /newsroom/ai; normalized role administration is /admin/rbac. AI is off by default, unknown-license models are blocked and no agent can publish. See docs/AI_GATEWAY_AND_AGENTS.md and docs/RBAC.md.
- AI output must remain distinguishable from verified reporting. No AI agent may fabricate sources, quotes or evidence, and editorial publication gates remain enforced by the workflow layer.
- Production backup, restore, readiness and worker-monitoring guidance is in docs/OPERATIONS.md; a validated PostgreSQL backup script is in scripts/backup-postgres.sh.
- Newsletter uses double opt-in at /newsletter with one-click confirmation and unsubscribe pages; subscriber emails are encrypted at rest. The campaign manager supports daily digests and selected-story campaigns, leased delivery with bounded retries, and audited manual review of ambiguous SMTP outcomes. One-off campaigns move to `needs_review` until every unknown delivery is resolved; see `docs/NEWSROOM_MESSAGING_NEWSLETTER.md`.
- Logged-in readers can bookmark public articles from the reader and manage their private list at /account/saved.

## Project governance

The Persian master prompt supplied for this project is preserved in docs/MASTER_PROMPT_FA.md. The implementation sequence and acceptance criteria are tracked in docs/ROADMAP.md. Update those documents as features are implemented; mark a feature complete only after tests and documented acceptance checks pass.

## License

See LICENSE.


## Reporter profiles

The reporter directory and public bylines use a separate `reporter_profiles` record rather than exposing the staff account model.

- Public directory: `GET /api/reporters`
- Public profile: `GET /api/reporters/{slug}`
- Journalist self-service: `GET /api/reporters/me`, `PUT /api/reporters/me`
- Editorial administration: `GET /api/reporters/manage`, `PUT /api/reporters/manage/{user_id}`
- Public pages: `/journalists` and `/journalists/{slug}`
- Staff page: `/newsroom/reporter-profile`
- Approval page: `/admin/reporters`

A newly created profile is private. Only an active account with a journalist role can own a profile; editor-in-chief or super-admin approval is required before publication. Public JSON contains only the approved display name, title, expertise, biography, portrait, and currently published articles. It never includes staff email, user ID, authentication state, MFA data, or session information. See [docs/REPORTER_PROFILES.md](docs/REPORTER_PROFILES.md).


## Reader correction and complaint intake

- Public intake and tracking: `POST /api/reader-feedback`, `POST /api/reader-feedback/track`.
- Authorized newsroom inbox: `GET /api/reader-feedback`, staff picker `GET /api/reader-feedback/staff`, update `PATCH /api/reader-feedback/{id}`.
- Reader pages: `/feedback`; newsroom case management: `/admin/feedback`.
- A tracking code is shown only once and stored as a SHA-256 digest. The case title, description, optional contact email and internal notes use a dedicated Fernet key. Public tracking exposes only status, public messages and resolution. A separate `feedback.manage` permission gates the inbox.
- Configure `FEEDBACK_PII_ENCRYPTION_KEY` with its own Fernet key; do not reuse the newsletter, tip, MFA or AI keys.


## Digest delivery operations

- Browser acceptance: `frontend/playwright.config.cjs` and `frontend/e2e/` (Chromium; mocked API contract for Operations digest review, reader digest preferences and homepage composer). Full scope and remaining gaps: `docs/BROWSER_ACCEPTANCE.md`.


- Super-admin workspace: `/admin/operations`; API: `GET /api/admin/operations/notification-digests`.
- Ambiguous outcomes can be reviewed once through `PATCH /api/admin/operations/notification-digests/{delivery_id}/review`.
- The operator must inspect provider-side evidence and choose either `confirmed_sent` (close without retry) or `confirmed_not_sent` (schedule one bounded retry if attempts remain).
- The decision is recorded against the reviewer and in the append-oriented audit log. No bulk resend exists; see `docs/NOTIFICATION_DIGEST.md`.
- Retention: terminal digest ledger rows are deleted after 180 days by default; pending, sending and delivery-unknown rows are protected, and audit history remains separate. Configure `NOTIFICATION_DIGEST_RETENTION_DAYS`.

## Daily notification email digest

- Opt-in only: `daily_digest_notifications` defaults to disabled and is managed at `/account/notifications`.
- The worker sends a digest of unread in-app notifications from the previous UTC calendar day after `NOTIFICATION_DIGEST_HOUR_UTC` (default 08:00 UTC).
- Worker service: `notification-digest-worker`; module: `python -m app.notification_digest_worker`.
- Migrations: `0046_notification_digest` and `0047_digest_review`; unique user/day delivery ledger, five-minute leases, bounded retries for confirmed pre-submission failures and `delivery_unknown` quarantine for ambiguous SMTP outcomes or expired leases.
- Only active users with verified email and explicit opt-in are eligible. Opt-out is checked again immediately before SMTP.
- Super-admin manual resolution: `PATCH /api/admin/operations/notification-digests/{delivery_id}/review`; requires a 20-character audit reason, permits one review only, confirms prior delivery or queues a bounded retry only after provider-confirmed non-delivery. The `/admin/operations` page exposes no blind resend.
- Chromium acceptance covers both manual-review outcomes and reason validation; live authenticated browser and staging SMTP/provider-event-log verification remain release gates.
- See `docs/NOTIFICATION_DIGEST.md` for schedule, SMTP certainty, retention, manual review, idempotency, ledger states and release acceptance.

## Internal newsroom messaging

- Workspace: `/newsroom/messages`; direct and story-linked conversations are membership-scoped in the backend.
- `GET /api/staff-messages/threads/{id}/members` returns active members only to another member of that thread; it powers the mention picker.
- Type `@email` to mention a colleague. Only active members of the current thread may be mentioned; an out-of-thread address is rejected with HTTP 422 and no message, mention or alert is committed.
- Mention records are stored in `staff_message_mentions`; mentioned members receive a dedicated `staff_message_mention` inbox alert, subject to their existing `message_notifications` preference and per-thread mute setting. Other members receive the normal message alert.
- Message audit records contain body length and mention count only, not message content or mention addresses. The feature does not send email/push notifications or digest alerts.
- See `docs/NEWSROOM_MESSAGING_NEWSLETTER.md` for conversation membership, rate limits and data boundaries.

## Reader comments, reports and appeals

- Public reader comments: `GET/POST /api/news/{slug}/comments`; public results include only approved comments on currently published stories.
- Reader self-service: `GET /api/comments/mine`, `PATCH /api/comments/{id}`, `POST /api/comments/{id}/appeals`; page: `/account/comments`.
- Report a comment: `POST /api/comments/{id}/reports`; a unique-user threshold temporarily hides the comment for moderator review.
- Moderator desk: `/admin/comments`; queue/detail, report and appeal APIs are under `/api/comments/manage`.
- Comment-only account suspension: `POST /api/comments/manage/users/{user_id}/blocks`; lift with `POST /api/comments/manage/blocks/{block_id}/lift`. This does not disable the user's general account or reading access.
- New comments and edited approved comments require human moderation. No AI agent is allowed to auto-approve, reject, hide or suspend a reader.
- The `comment-moderator` Agent can prepare a risk/category recommendation for authorized moderators; it has no moderation or suspension API access and every result requires independent human review.
- Permissions: `comments.create`, `comments.report`, `comments.appeal`, `comments.moderate`. Backend permissions are authoritative.
- Private in-app `comment_moderation_update` notifications are created for report-threshold hiding, moderation decisions, appeal outcomes and comment-only suspension/lift. Readers can independently disable these in `/account/notifications`; the preference does not affect other notification categories.
- See [docs/NEWS_COMMENTS.md](docs/NEWS_COMMENTS.md) for states, data model, API contracts, rate limits and known limitations.


## Media rights and asset registry

- Administration: `/admin/media-rights`.
- API: `GET/POST /api/media-assets`, `POST /api/media-assets/{id}/attachments`, `PATCH /api/media-assets/{id}`, `POST /api/media-assets/{id}/review`, `DELETE /api/media-assets/{id}`.
- Separate `media.manage` and `media.review` permissions; metadata edits invalidate previous clearance.
- Publication is blocked unless every attached asset has active, current rights for its exact usage context. Public news responses expose only approved web assets and basic attribution.
- Binary upload, ClamAV scanning, SHA-256 content hashing and publication-gated content delivery are implemented; production S3-compatible object storage, server-side encryption, backup/retention and load testing remain deployment work.



Binary upload accepts JPEG/PNG/WebP/MP4/MP3/WAV/PDF through private quarantine, signature validation and fail-closed ClamAV scanning. Images are re-encoded without EXIF; PDFs are downloaded as attachments only after independent rights clearance and publication. See `docs/MEDIA_RIGHTS.md` for supported formats and deployment limitations.
## Autonomous AI Emergency Kill Switch

- `POST /api/ai/admin/emergency-stop` latches the global stop, cancels queued tasks and marks running tasks for cooperative stop.
- `POST /api/ai/admin/emergency-stop/recover` requires explicit confirmation and leaves AI disabled at autonomy level 0.
- The control applies in backend policy, queue claim, reservation and execution; it does not affect human editorial/publishing workflows.
- An already-started provider HTTP request may finish; its returned output is discarded, and observed cost/token usage is retained as a failed usage record.
- See `docs/AI_EMERGENCY_KILL_SWITCH.md` for operations and recovery.


## Editorial and AI Performance Reporting

- Private dashboard: `/admin/performance` (editor-in-chief and super-admin).
- Live API: `GET /api/performance/summary?days=30` (accepted range 7–90 days).
- Immutable report snapshots: `POST /api/performance/snapshots?days=30`, `GET /api/performance/snapshots` and `GET /api/performance/snapshots/{id}`; snapshots preserve the full report JSON and verify its SHA-256 digest on retrieval.
- Historical KPI comparison: `GET /api/performance/snapshots/compare?baseline_id=...&comparison_id=...`; only same-window verified snapshots can be compared, and zero baselines return a null percentage delta.
- Snapshot CSV: `GET /api/performance/snapshots/{id}/export.csv`; downloads digest-verified numeric KPI paths and metadata without reporter/agent row arrays or personal data.
- The admin dashboard can save and reopen historical report versions; snapshots are append-only and do not change when live newsroom data changes.
- Reports editorial publication flow, reporter throughput, category activity, assignment performance and AI task/provider usage.
- Department reporting currently uses category as a section proxy because no standalone department entity exists.
- Metrics are operational indicators, not a validated content-quality score. Automatic snapshot scheduling, retention/export and period-over-period comparison remain future work. See `docs/EDITORIAL_PERFORMANCE.md` for definitions and caveats.


## Secure binary media upload

- Direct upload: `POST /api/media-assets/upload` (requires `media.manage`).
- Supported files: JPEG, PNG, WebP, MP4, MP3, WAV and PDF; default per-file limit: 20 MiB. PDFs require a valid header and EOF marker and are served only as downloads, never inline.
- Uploads are stored outside the web root, assigned random object keys, hashed with SHA-256 and scanned using ClamAV. Scanner failure blocks upload.
- Public file delivery: `GET /api/media-assets/{id}/content`; it returns data only for a clean, active asset with cleared, current rights and an attachment to the article's current published version.
- Docker Compose starts ClamAV on the private service network. Configure `CLAMD_HOST`, `MEDIA_STORAGE_ROOT`, `MEDIA_UPLOAD_MAX_BYTES` and `CLAMD_TIMEOUT_SECONDS` through the deployment environment.
- SVG, Office/Word documents and archives remain outside the upload allow-list until a separate CDR/security review exists. External URLs are never fetched server-side.
- See [docs/MEDIA_UPLOAD_SECURITY.md](docs/MEDIA_UPLOAD_SECURITY.md) and [docs/SECURITY_BASELINE.md](docs/SECURITY_BASELINE.md).


## Multi-agent AI workflow governance

The AI Model Control Center includes a DAG workflow editor and run monitor at `/admin/ai`. Definitions are limited to 12 nodes and validated for missing dependencies/cycles. Runs use encrypted inputs and requester-scoped idempotency keys; node execution still goes through the normal AI gateway, role checks, policy, budget and emergency kill switch. Nodes marked for approval block dependent work until an independent reviewer approves the exact output digest in `/admin/ai/reviews`.

Approval permits use of output as draft input only. It does not submit, fact-check, legally clear or publish a news story. Automatic workflow retries, supervisor reassignment and provider-side exactly-once behaviour remain unimplemented. See [docs/AI_AGENT_WORKFLOWS.md](docs/AI_AGENT_WORKFLOWS.md).

