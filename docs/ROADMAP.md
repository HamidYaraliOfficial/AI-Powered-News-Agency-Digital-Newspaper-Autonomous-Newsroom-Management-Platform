# Product Roadmap & Implementation Ledger

This is the live execution plan for the repository. The original, full Persian requirements are preserved in MASTER_PROMPT_FA.md. A phase is not complete because files were added: it is complete only when its acceptance checks pass.

## Delivery rules

- Work on main in small, reviewable increments unless a feature requires an isolated branch.
- Every coherent implementation increment must be committed and pushed immediately after its checks pass.
- Each commit must describe the actual change; do not claim tests passed unless they were run.
- Keep this ledger synchronized with code. Record blockers and incomplete acceptance criteria honestly.
- README completion percentage is generated from the checklist below the actual `## Phases` Markdown heading; update it in every implementation commit and verify it in CI.
- Never commit credentials, real API keys, personal data, generated database files or production secrets.
- Keep public publishing, human newsroom work and AI execution isolated by authorization boundaries.
- An AI-generated draft is not verified reporting. Source references and evidence must be traceable.
- Automatic publication is disabled by default; high-risk, breaking, legal, privacy-sensitive or weakly evidenced items require human approval.

## Status legend

- [x] Implemented and covered by automated checks in this repository.
- [ ] Planned, partially implemented, or not yet verified.

## Phases

### Phase 1 — Discovery, product architecture and design foundations
- [x] Preserve the original master requirements in the repository.
- [x] Define the modular-monolith boundary and the three integrated product areas.
- [x] Establish the phase ledger and acceptance discipline.
- [ ] Complete entity relationship diagrams and data-retention decisions.
- [ ] Complete the full editorial design system and page prototypes.
- [ ] Complete threat modelling and privacy impact assessment.

### Phase 2 — Platform foundation, identity and access control
- [x] Add FastAPI application foundation and health endpoints.
- [x] Add SQLAlchemy persistence foundation.
- [x] Add account registration and password hashing with Argon2.
- [x] Add short-lived signed access JWTs.
- [x] Add opaque refresh tokens in HttpOnly cookies.
- [x] Store refresh-token digests, rotate tokens, and revoke session families on replay.
- [x] Add CSRF double-submit validation for refresh and logout.
- [x] Add active-session checks and initial role guard dependency.
- [x] Add current-user session listing, single-session revocation and revoke-all controls.
- [x] Add registration/login request throttling using Redis in Production.
- [x] Add interactive first-super-admin provisioning without a built-in password.
- [x] Add Alembic migrations for the identity/session and initial CMS schemas.
- [x] Run migration upgrade/downgrade checks and API tests in GitHub Actions.
- [x] Implement expiring one-time email-verification tokens and SMTP delivery.
- [x] Implement secure staff invitations with single-use digest-only tokens, role allowlists, expiry, revocation, SMTP delivery certainty, invitation acceptance, admin controls and race-safe single-active-invitation enforcement.
  - [x] Add Chromium E2E for super-admin staff-invitation creation/revocation, token non-disclosure in the admin UI, recipient password-mismatch validation and invitation acceptance hand-off to normal login.
  - [ ] Complete live-backend authenticated browser acceptance for invitation issuance/acceptance and production/staging SMTP delivery verification from a received email link.
- [x] Implement generic password-reset request responses and one-time reset tokens.
- [x] Revoke all active sessions after a password reset.
- [x] Add per-IP and per-account login rate limiting in Production.
- [x] Add device/session listing and user-initiated session revocation.
- [x] Implement TOTP MFA enrollment with encrypted pending/active secrets.
- [x] Add short-lived, single-use MFA login challenges and replay-protected TOTP counters.
- [x] Add single-use digest-only recovery codes and recovery-code regeneration.
- [x] Add MFA disable with password plus TOTP proof and revoke all sessions.
- [x] Add account MFA settings and MFA challenge form to the frontend.
- [x] Add Redis-backed distributed rate limiting for registration, login, verification, password reset and public tip flows.
- [x] Add persistent progressive account lockout and privacy-preserving abuse audit for failed authentication.
  - [x] Persist failed-attempt count, last-failure time and lock expiry in the user record with a database constraint and migration `0040_account_login_lockout`.
  - [x] Apply 5/15/60-minute escalating lock windows after each block of five failures; reset after successful login or a 30-minute quiet period.
  - [x] Preserve a generic authentication response and record HMAC account/client fingerprints without raw email, password or IP values.
  - [x] Add integration tests for lockout, escalation, blocked correct-password attempts, audit minimization and successful recovery.
  - [x] Add a super-admin authentication abuse dashboard at `/admin/security` with active lockouts, bounded time-window totals and top HMAC account/client prefixes; account identifiers and IP addresses are masked.
  - [ ] Add external alert routing, bot/challenge controls, lockout-rate SLOs and incident-response automation.
- [x] Add normalized role, permission, role-permission and user-role tables with migration backfill.
- [x] Support multiple role assignments, primary-role compatibility, expiry and soft revocation.
- [x] Add built-in role/permission catalog and database-backed role permission evaluation.
- [x] Add administrator APIs and /admin/rbac UI for role assignment and expiry.
- [x] Assign reader on public registration and synchronize trusted CLI/bootstrap role creation.
- [x] Protect last active super administrator from removal.
- [ ] Migrate every domain endpoint to fine-grained permission and object-level scope checks.
- [x] Add audit events for key authentication, session, MFA, editorial and tip actions.
- [ ] Expand audit coverage to every security-sensitive action and administrative role change.
- [ ] Complete production secret management, key rotation and session concurrency tests on PostgreSQL.

### Phase 3 — Public digital newspaper
- [x] Add the Persian-first, RTL editorial home-page shell.
- [x] Connect the latest-news section to the published-news API.
- [x] Add a public news detail page that reads only published content.
- [x] Add an initial role-aware newsroom workspace for draft submission, editorial queue and publication.
- [x] Add category API, monthly archive API and public search/archive UI.
- [x] Add an administrator-controlled homepage composer with persisted theme, ordered sections, visibility windows, category filters, curated published-story selection and breaking priority; guard editorial edits by role and audit every saved layout.

- [x] Add public full-text search over published versions with category/year/month filters and pagination.
- [x] Add monthly/year archive facets and public category discovery.
- [x] Add public category landing routes driven by active database categories.
- [x] Add per-article canonical/Open Graph metadata, NewsArticle JSON-LD, sitemap, robots.txt and RSS 2.0.
- [x] Restrict public search/archive/detail to the published-version pointer; unapproved corrections never replace public text.
- [x] Add private per-user saved-story bookmarks and reading-list UI with ownership isolation.
- [x] Add public correction and withdrawal/retraction notices without exposing internal editorial/legal notes.
- [x] Add a public tag directory and SEO-friendly tag landing pages based only on tags attached to current published versions; expose tag links in article/search results and sitemap.
- [x] Add deterministic related-story recommendations using current published-version tags, category and content type; expose only public-safe metadata on news pages.
- [x] Add a public reporting timeline that exposes only fixed publication, correction-publication, withdrawal and retraction milestones without internal notes, actor identities or editorial evidence.
- [ ] Add long-form storytelling, media player, galleries, podcast and video surfaces.
- [x] Add dynamic article metadata, canonical URLs and NewsArticle structured data.
- [x] Add sitemap.xml, robots.txt and RSS 2.0 for published stories.
- [ ] Add social share images, multilingual alternate links, metadata preview QA and search-engine submission/monitoring.
- [ ] Complete responsive, accessibility, performance and browser testing.

### Phase 4 — Newsroom management and CMS
- [x] Add initial news article, category, author, source and version data models.
- [x] Add draft creation and editing endpoints with role checks.
- [x] Add category listing and initial super-admin category creation.
- [x] Add source records with validated HTTP(S) URLs.
- [x] Add a first web workspace for reporters and editors to manage the initial CMS workflow.
- [ ] Add tags, editorial sections and newsroom staff directory.
- [x] Add permission-gated editorial assignments with qualified staff search, due dates, priorities, status transitions and append-oriented events.
- [x] Add personal assignment list and manager creation UI at /newsroom/assignments.
- [ ] Add Kanban/calendar workload views, reassignments, bulk operations and manager-wide workload reporting.
- [ ] Add source confidentiality, source lifecycle and evidence quality review.
- [ ] Implement media library, upload validation, rights and deduplication.
- [ ] Implement dashboards driven by persisted data and configurable roles.

### Phase 5 — Editorial workflow and publishing controls
- [x] Add initial Draft → Submitted → Approved/Revision Required/Rejected → Published transitions.
- [x] Bind editorial decisions to a specific article version.
- [x] Expose version, source and approval history through an editor-only review dossier.
- [x] Reject author self-approval; require a distinct reviewer identity.
- [x] Create a new version on material draft edits; old-version approval cannot publish the new version.
- [x] Require at least one source record before submission.
- [ ] Implement configurable workflow definitions and workflow instances.
- [x] Add independent fact-check evidence and version-bound decisions.
- [x] Add independent legal review areas, rationale and version-bound clearance/hold decisions.
- [x] Require verified fact-check before editorial approval and publication.
- [x] Require legal clearance for sensitive/high-risk stories.
- [x] Enforce author/fact-checker/legal-reviewer/editor/publisher separation of duties.
- [x] Add dedicated reviewer queues and dashboard forms for fact-check and legal review.
- [x] Add timezone-aware scheduling and a dedicated due-publication worker with gate revalidation.
- [x] Add schedule cancellation, unpublish and append-recorded retraction.
- [x] Add versioned corrections that preserve the prior public version until re-review and publication.
- [ ] Add public correction/retraction notices, post-publication review and legal/regulator notification workflows.
- [x] Add lifecycle event timeline for scheduling, correction, unpublish and retraction.
- [ ] Complete immutable correction/redaction policy, public notices and post-publication review.
- [x] Enforce initial author/fact-checker/legal/editor/publisher separation for all publication gates.
- [ ] Expand to configurable organization-specific dual-control and multi-role permission policies.

### Phase 6 — Audience and reader services
- [x] Implement reader accounts, private bookmarks and double-opt-in newsletter subscriptions with encrypted subscriber data and one-time digest tokens.
  - [x] Add Chromium browser E2E for reader registration, resend/verification UI, published-story bookmark add/remove/private reading-list and newsletter signup/consent/confirm/unsubscribe using deterministic API fixtures.
  - [ ] Complete live-backend authenticated browser acceptance for reader signup/bookmark and staging SMTP delivery/confirmation/unsubscribe with provider event-log evidence.
- [x] Add public reader-submitted tips with one-time random tracking codes and digest-only tracking storage.
- [x] Encrypt tip identity and content fields with a dedicated Fernet key; fail closed when it is missing.
- [x] Separate public tracking responses from internal notes and private detail access.
- [x] Add Redis-backed distributed rate limiting for tip intake and public tracking; fail closed on Redis outage in Production.
- [x] Add an append-oriented audit event table, protected reader API and request-ID correlation.
- [x] Add a super-admin audit feed to the newsroom workspace.
- [x] Enforce a configurable 180-day retention window for terminal notification-digest delivery ledger rows while preserving unresolved/in-flight rows and independent audit history.
- [ ] Add rate limiting, retention/deletion policy for reader tips/comments/media, attachment scanning and encryption-key rotation/re-encryption.
- [x] Implement human-moderated reader comments, unique-user reports, author appeals, moderation history, comment-only suspensions, and create/edit/report/appeal rate limits.
- [x] Add private in-app notifications for comment moderation decisions, report-threshold hiding, appeal outcomes and comment-only suspension/lift, with an independent per-user preference and recipient isolation.
- [ ] Complete browser-driven moderation/appeal acceptance, abuse/brigading resistance review, notification-retention policy and email/push delivery.
- [x] Add database-backed private in-app notifications for assignments, feedback, staff messages, breaking news and comment moderation, with independent per-user preferences, recipient isolation and read state.
- [x] Add member-scoped internal newsroom direct/story conversations, private message notifications and per-user assignment/feedback/message alert preferences.
  - [x] Add membership-scoped `@email` mentions, durable mention records, dedicated private in-app alerts and member-only mention suggestions; reject mentions outside the current thread.
  - [x] Add opt-in daily email digests for previous-UTC-day unread alerts, with a unique user/day ledger, bounded retries for confirmed pre-submission failures and no blind retry after ambiguous SMTP outcomes.
  - [x] Add a super-admin-only manual review path for ambiguous SMTP outcomes, with one-time audited resolution and bounded retry only after provider-confirmed non-delivery.
  - [x] Add Chromium browser UI acceptance for super-admin digest review and reader daily-digest opt-in/out; verify both review outcomes, reason validation and independence from in-app alert preferences with deterministic API mocks.
  - [ ] Complete live-backend authenticated browser acceptance for notification preferences/manual review and staging SMTP deliverability verification against provider event logs.

### Phase 7 — AI Model Gateway and governance
- [x] Implement encrypted provider credential storage and encrypted model registry.
- [x] Add OpenAI-compatible, Anthropic, Gemini and Ollama adapter contracts with endpoint allowlists.
- [x] Implement task-aware model routing and bounded fallback.
- [x] Add daily request/token budgets, monthly cost guard, free-only and local-only policy checks.
- [x] Add usage ledger and admin usage summary.
- [x] Require explicit billing-tier and commercial-use permission before model execution.
- [ ] Add provider connection health checks, real-provider contract verification and reproducible model benchmarks.
- [ ] Verify provider terms, commercial permissions and current free-tier conditions before labelling any model free.

### Phase 8 — AI newsroom agents
- [x] Add versioned built-in agent registry, encrypted instructions and role/task scopes.
- [x] Add Reporter Assistant, Copy Editor, Summarizer, Headline, Claim Extractor and SEO agents.
- [x] Persist encrypted inputs/outputs, digests, attempts, token usage, costs and execution states.
- [x] Keep each agent tool-less; no shell, browser, web search, source-secret or direct DB access.
- [x] Add human-review-required state and manual draft-only hand-off to CMS.
- [ ] Add scoped memory/RAG and evidence-retrieval agents with source integrity controls.
- [ ] Implement multimedia, social, audience and comment-moderation agents.
- [ ] Expand prompt-injection red-team tests and production privacy/data-isolation review.

### Phase 9 — Autonomous newsroom orchestration
- [x] Add durable AI task queue, execution attempts, worker service and expiring leases.
- [x] Add correlation IDs, bounded provider timeouts, budget reservation and stale-lease failure recovery.
- [x] Add global AI off switch, autonomy level 0–5 policy and per-agent enable/disable.
- [x] Keep all AI output in human-review drafts; agents cannot approve or publish.
- [ ] Implement agent-to-agent messages with schema validation and workflow dependency graphs.
- [ ] Implement retries, idempotency keys, cycle detection and multi-step recovery.
- [ ] Implement Human, AI and Hybrid newsroom modes with configurable human hand-off.
- [ ] Add dedicated human review inbox for AI-generated drafts and evidence.
- [ ] Complete production queue scaling, monitoring and PostgreSQL concurrency/load tests.

### Phase 10 — Security, quality, performance and resilience
- [ ] Complete threat model and abuse cases, including IDOR, SSRF, XSS, CSRF and prompt injection.
- [x] Add transactional audit records for key authentication, editorial and tip-submission actions.
- [x] Add normalized multi-role assignments, role/permission catalog, expiry/revocation state, admin manager and last-super-admin protection.
- [x] Add tests for normalized role resolution, expiry/revocation and privilege assignment paths.
- [ ] Migrate every domain endpoint from role lists to explicit permission checks; complete object/tenant/section scope tests.
- [ ] Add security scanning, dependency checks and secret scanning.
- [x] Add backend API/integration tests, PostgreSQL migration upgrade/downgrade and concurrent queue claiming tests.
- [ ] Add browser end-to-end coverage, sustained load tests and production throughput validation.
- [ ] Add observability, alerting, backup/restore drills and disaster recovery.
- [ ] Add privacy/data-retention controls and operational audit review.
- [ ] Verify that news delivery remains functional while AI services are offline.

### Phase 11 — Deployment and operations
- [x] Add production readiness checks for PostgreSQL and Redis.
- [x] Add Redis TTL heartbeat monitoring for AI and scheduled-publication workers, surfaced in the admin UI.
- [x] Add PostgreSQL backup script with custom-format validation and restrictive file permissions.
- [x] Document production environment, reverse-proxy boundary, backup, restore drill and incident runbooks.
- [ ] Complete production Docker image hardening, reverse proxy and TLS deployment.
- [ ] Add deployment environments and secret manager integration.
- [ ] Add scheduled backup automation, WAL/PITR, restore verification and approved retention policy.
- [ ] Add external monitoring, alerting, metrics and tracing.
- [ ] Complete administrator, editor, reporter, fact-checker, AI-manager and developer manuals.
- [ ] Complete end-to-end acceptance review against the original master prompt.


### Phase 12 — OWASP-aligned secure development and verification
- [ ] Map application controls and test evidence to OWASP Top 10:2025.
- [ ] Establish an ASVS 5.0.0 verification baseline (Level 2) for the web app, API, identity and sensitive newsroom data.
- [ ] Map API endpoints to OWASP API Security Top 10:2023, including object-, property- and function-level authorization.
- [ ] Complete threat modelling, data-flow diagrams and privacy-impact review for newsroom, media and AI provider data.
- [ ] Add security headers, production TLS/reverse-proxy validation and hardened CORS/cookie policies.
- [ ] Enforce object-level authorization and explicit property allowlists on every write/read endpoint; add negative tests.
- [ ] Add continuous SAST, dependency vulnerability scanning, CodeQL and secret scanning to CI.
- [ ] Add upload/media validation, SSRF controls and safe handling of third-party provider responses.
- [ ] Complete key rotation, secret-manager integration, least-privilege deployment identities and backup encryption.
- [ ] Add DAST/OWASP ZAP baseline and documented manual penetration-test acceptance.
- [ ] Add security logging, alerting, retention/redaction controls and incident-response exercises.
- [ ] Complete a documented ASVS evidence review; do not claim certification or compliance without independent verification.

## Supplemental requirements — sections 36–38

These requirements were appended to MASTER_PROMPT_FA.md on 2026-12-31. They extend the original delivery scope; they do not replace or simplify any earlier newsroom, CMS, security, SEO, editorial or AI requirements.

### Section 36 — Complete newsroom operations
- [x] 36.1 Build an unlimited hierarchical category manager with image, description, section owner, URL/slug and SEO metadata.
  - [x] Backend model and migration: arbitrary parent/child depth, image URL, active section owner, SEO title/description, create/list/update/soft-deactivate API, cycle guards, audit events and 19 seeded Persian categories.
  - [x] Management page at /admin/categories with create/edit/reorder metadata/deactivate controls, eligible staff search and backend-enforced role validation.
  - [x] Restore soft-deactivated categories from the admin UI; active-child guards remain enforced server-side and image/owner/SEO metadata are visible in the management list.
  - [x] Public category pages consume SEO title/description, Open Graph/Twitter image metadata and child-category navigation.
  - [x] API and migration checks passed on CI, including the partial-update regression test.
- [ ] 36.2 Build a database-driven homepage composer: lead story, breaking banner, featured stories, reorderable/hidden sections, per-section story limits, display windows and theme selection.
  - [x] Relational settings/sections model, migration, seeded layout, role-protected read/update API, date/visibility/story validation, audit event and published-only public response.
  - [x] Management page at /admin/homepage supports layout theme, section creation/removal/reordering, visibility, story limits, category, curated story search, time windows and breaking priority.
  - [x] Public homepage renders the configured lead/featured/content sections and theme; breaking ticker requires an explicitly selected published story.
  - [ ] Complete current CI run and browser-level responsive/accessibility acceptance.
- [ ] 36.3 Extend archive/search to title, body, author, category, tag, date, content type and publication status, with suggestions, typo tolerance, pagination and sorting.
  - [x] Migration 0024 adds version-scoped content type and normalized editorial tags, preserving metadata across draft revisions and corrections.
  - [x] Public search filters by author ID, category, tag, content type, date/year/month and supports date/title/relevance sorting, pagination and autocomplete.
  - [x] Add public reporter-slug filtering resolved only through active, publicly visible reporter profiles; update the public reader UI to select a reporter by display name instead of asking for a private UUID.
  - [x] Bounded typo suggestions are generated from recent published titles; public tag discovery only returns tags from the currently published version.
  - [x] Separate role-protected newsroom search supports internal publication/review statuses without exposing drafts through public endpoints.
  - [x] Public archive and internal newsroom search UIs are connected to their respective APIs.
  - [ ] Complete CI verification for the final search commits and browser-level accessibility/usability acceptance.
- [x] 36.4 Build public reporter profiles while enforcing separate private staff-data permissions; include journalist self-service, editor-controlled visibility and published-only bylines.
- [x] 36.5 Add breaking-news priorities (normal, important, urgent, critical), public ticker, internal alerts, rapid assignment and update history.
  - [x] Keep the public ticker linked only to active, in-window items backed by published article versions; preserve normal/important/urgent/critical presentation.
  - [x] Fix the PATCH handler registration so priority/window/note updates reach the intended endpoint.
  - [x] Add append-only event records with actor, timestamp, before/after snapshots and an authorized history API/UI.
  - [x] Notify active newsroom leadership and section editors on create/update/deactivation; expose a per-user breaking-news alert preference.
  - [x] Add a rapid assignment handoff that preselects the exact article in the permission-checked editorial assignment board.
  - [ ] Complete CI for migration 0036 and the latest backend/frontend changes; run browser-level responsive/accessibility acceptance.
- [ ] 36.6 Complete newsletter subscription and campaign delivery (daily digest and selected stories), staff messaging, story-linked conversations and notification preferences.
  - [x] Preserve the public double-opt-in subscription flow; encrypt addresses and keep verification/unsubscribe bearer tokens out of plaintext storage.
  - [x] Add role-protected campaign drafts, current-published-version story validation, one-off/daily scheduling, cancellation and delivery counters.
  - [x] Add a separate newsletter worker with database leases, bounded retries, active-subscriber rechecks and per-period uniqueness.
  - [x] Stop automatic retries after SMTP submission becomes ambiguous or a sending lease expires; quarantine the delivery and require explicit, audited manager resolution.
  - [x] Add a needs-review campaign state, protected delivery inspection and manual mark-sent / confirm-not-sent-and-retry controls.
  - [x] Keep subscriber PII out of delivery-review responses and require a reason for every manual decision.
  - [x] Add private direct/story-linked staff threads, per-request membership checks, non-enumerating 404s and same-transaction message notifications.
  - [x] Add user-controlled in-app preferences for assignments, feedback routing, staff messages and breaking-news alerts.
  - [x] Add the Persian RTL messaging workspace, campaign manager, notification preferences UI and API integration.
  - [ ] Complete CI on the latest messaging/newsletter commit and test actual concurrency/worker recovery on PostgreSQL.
  - [ ] Run browser-level responsive/accessibility acceptance and deliverability tests against a staging SMTP provider.
  - [ ] Complete CI on the latest migration and newsletter-resolution commits; run concurrency/worker crash-recovery tests on PostgreSQL.
  - [ ] Run browser-level responsive/accessibility acceptance and deliverability tests against a staging SMTP provider.
  - [ ] Add provider-side idempotency keys or a durable transactional email outbox for stronger duplicate prevention after ambiguous SMTP timeouts.
- [x] 36.7 Add reader correction/complaint intake with tracking code, assigned owner, status, event history and resolution; encrypt private data and expose only a minimized public tracking history.
- [x] 36.8 Implement the media/content rights registry: creator/owner, origin/evidence, licence, permitted usage scopes, publication restrictions, attribution, expiry and independent rights review; enforce clearance at publication and public-delivery boundaries.
  - [ ] Complete live-backend rights workflow and legal-document review; verify PDF/quarantine workflow and production-like malware scanner/object-storage load.
  - [ ] Add production S3-compatible storage, server-side encryption, lifecycle/retention policies, backup/restore and malware-signature freshness monitoring.
- [ ] 36.9 Add persisted newsroom performance metrics for human teams and separate agent metrics; measure production volume, workflow quality, delays, revisions and handling time.

### Section 37 — Autonomous Newsroom Control Center
- [ ] Add a dedicated Autonomous Newsroom Control Center for the complete AI staff registry and operations.
- [ ] Support agent create/update/delete/deactivate, role/task permissions, model assignment, tool and internet policies, budget limits and supervisor/approval policy.
  - [x] Implement optional per-agent model assignment with provider/model/billing/commercial-use/task-compatibility validation; unset assignments inherit the global task route.
  - [x] Persist the resolved model ID on queued tasks, retries and DAG workflow nodes so later Agent edits do not silently reroute existing work.
  - [x] Add per-agent daily request, daily token and monthly USD ceilings; all are enforced in the worker reservation path alongside global gateway limits.
  - [x] Expose assigned model and budget ceilings in Autonomous Newsroom Control Center with empty values inheriting global policy.
  - [ ] Add full browser-driven admin control tests, concurrent PostgreSQL budget-reservation stress tests and cost reconciliation checks against real provider usage.
- [ ] Show agent status, task history, execution reports, permitted work conversations, performance, token/cost usage and failure metrics.
- [ ] Support stop, retry, reassign, replace and multi-agent task assignment with idempotency and audit history.
- [ ] Implement an Emergency Kill Switch that blocks new autonomous work and external/tool actions, records in-flight task state, and requires a controlled, audited recovery procedure.
- [ ] Add backend authorization and tests for every control; UI visibility alone is not a security boundary.

### Section 38 — Delivery and preservation rules
- [ ] Complete the full system analysis, ERD/data-retention model, design system, architecture and workflow before declaring the product production-ready.
- [ ] Preserve every existing human newsroom, editorial, audience, security, API, SEO, correction, analytics and CMS capability when extending AI.
- [ ] Deliver Human and Hybrid newsroom operations as a complete usable baseline before enabling higher autonomy.
- [ ] Keep provider integrations honest: no fabricated keys/accounts/free access; show configuration and connection state when a provider requires credentials.
- [ ] Keep public publishing, search, archive and newsroom operations available when all AI providers/workers are unavailable.
- [ ] Mark acceptance items complete only after implementation, automated tests, security checks and documented operational validation.

### Required implementation order for sections 36–38
1. Complete missing Human/Hybrid editorial and reader workflows, permissions and persistence.
2. Complete category, homepage, archive/search, reporter, breaking-news and media-rights management.
3. Complete messaging, newsletter campaigns, complaints/corrections and performance reporting.
4. Harden AI governance and implement the full Control Center and Emergency Kill Switch.
5. Run end-to-end, abuse, permission, failure-mode and deployment acceptance checks.

## Current implementation snapshot

The repository now has a FastAPI API, SQLAlchemy models, versioned Alembic migrations, Argon2 authentication, rotating opaque refresh sessions, CSRF checks, email verification and password recovery, account session management, TOTP MFA with encrypted secrets, one-time recovery codes and TOTP replay protection, a Persian RTL Next.js frontend, version-bound editorial approval, independent fact-check/legal-review gates, scheduled publication, correction versioning, unpublish/retract lifecycle records, encrypted tips, Redis rate limiting, audit events, an encrypted AI provider/model registry, four provider adapter families, policy/budget enforcement, supervised agents and separate leased AI/news-publisher workers. CI checks Compose configuration, migrations on SQLite/PostgreSQL, backend tests including concurrency and lifecycle, frontend type-checking and production build.

This is still not the complete requested newsroom. Full RBAC, staff invitations, broader audit coverage, source-page archival verification, configurable newsroom workflows, assignments, media, reader services, RAG/memory, multi-agent orchestration, production observability, key rotation and complete end-to-end/real-provider acceptance remain open.

## Change log

| Date (UTC) | Change |
|---|---|
| 2026-12-31 | Preserved the original 2,069-line Persian master prompt; added architecture and phased roadmap. |
| 2026-12-31 | Added API/authentication foundation, rotating refresh sessions, Persian RTL frontend, CI and container setup. |
| 2026-12-31 | Added Alembic identity/CMS migrations, interactive initial super-admin provisioning, news versions, sources and initial editorial approval/publishing flow. |
| 2026-12-31 | Added TOTP MFA, one-time recovery codes, replay protection, account enrollment UI, fact-check/legal review gates and risk-aware publication. |
| 2026-12-31 | Added encrypted AI Gateway, model/provider policy, four adapter contracts, supervised agent tasks, durable queue worker, execution leases and draft-only CMS hand-off. |
| 2026-12-31 | Appended requirements 36–38 to the full Persian master prompt and added explicit acceptance tracking for newsroom completeness and the Autonomous Newsroom Control Center. |


### Requirement 36.7 — reader corrections and complaints (implementation record)

- [x] Public correction/complaint intake supports article slug, optional contact email and explicit follow-up consent.
- [x] Return a 256-bit random tracking code once and persist only its SHA-256 digest.
- [x] Encrypt submitted title, description, contact details and internal notes with a dedicated feedback Fernet key; Production fails closed without it.
- [x] Public tracking uses non-enumerating responses, rate limits and data minimization; it never exposes PII, owner IDs, internal notes or the tracking digest.
- [x] Provide a paginated, permission-protected management inbox, role-eligible assignee lookup, explicit lifecycle transitions, reopen flow and required public resolution.
- [x] Preserve public and private event history, assignment notifications and audit events without placing raw PII/tracking codes in audit metadata.
- [x] Add automated tests for encryption, public disclosure boundaries, tracking, unauthorized access, transitions, notifications and missing-key fail-closed behaviour.
- [x] Add Chromium E2E for public correction/complaint intake, explicit contact consent, one-time tracking code, public tracking minimization, authorized assignment/status workflow and public-resolution/internal-note separation using deterministic API fixtures.
- [ ] Complete live-backend authenticated browser acceptance against PostgreSQL, manual responsive/accessibility review and production key-rotation/recovery exercise.

### Requirement 36.5 — breaking-news desk (implementation record)

- [x] Preserve four priority levels and a published-only public ticker with start/end windows.
- [x] Correct the update-route decorator placement; priority, timing and internal-note edits reach the intended PATCH handler.
- [x] Persist create/update/deactivate events in `breaking_news_events`, with actor attribution and before/after snapshots.
- [x] Keep event history private behind newsroom administrative roles and expose the last 100 events in the breaking-news manager.
- [x] Send database-backed in-app alerts to active newsroom leadership and section editors, respecting per-user alert preferences.
- [x] Provide a rapid assignment handoff that preselects the linked story on the existing permission-checked assignment board.
- [x] Confirm migration 0036 and latest Backend tests, SQLite/PostgreSQL migration checks, TypeScript, Next.js build and Security/CodeQL pipeline.
- [x] Add Chromium E2E for published-story selection, priority/time-window configuration, creation, priority update, event history, deactivation and public ticker privacy.
- [ ] Complete live-backend authenticated browser acceptance, keyboard/screen-reader review and external email/SMS/push delivery adapters where required.

### Requirement 36.4 — reporter profiles (implementation record)

- [x] Separate reporter profile persistence from private staff account data.
- [x] Journalist self-service profile creation and editing; new profiles default to private.
- [x] Admin-only public visibility approval and unpublishing, with audit events.
- [x] Public reporter directory and profile API, including published-story count and latest published stories.
- [x] Public article response uses a safe reporter summary instead of exposing an internal user identifier.
- [x] Next.js public directory/profile pages and newsroom/admin profile management pages added.
- [x] Pass CI backend, SQLite/PostgreSQL migration, TypeScript, Next.js build and Chromium E2E for the public journalist directory/profile privacy boundary.
- [ ] Complete live-backend authenticated browser verification, manual responsive/keyboard/screen-reader review and independent editorial profile approval acceptance.


### Requirement 36.8 — media rights and asset registry (implementation record)

- [x] Separate media asset, version-bound attachment and rights-event persistence with migration `0028_media_rights`.
- [x] Record creator, rights holder, source/evidence URLs, licence, permitted uses, restrictions, attribution and expiry.
- [x] Separate `media.manage` from independent `media.review` authorization.
- [x] Revoke prior clearance when rights-relevant metadata changes.
- [x] Block publishing when any attached asset is inactive, pending, expired or not permitted for its usage context.
- [x] Expose only cleared, active, unexpired web assets with a minimal public attribution DTO.
- [x] Add test coverage for pending/cleared, expiry, usage scope, non-commercial licence, attribution, evidence and HTTPS enforcement.
- [x] Add Chromium E2E for the rights manager: register provenance/licence, submit an independent clearance decision, enforce missing-review permission denial and deactivate an asset; latest CI #1011 passed.
- [ ] Complete live-backend authenticated browser acceptance, manual keyboard/screen-reader review and independent legal review of actual rights documents.
- [ ] Verify PDF upload/quarantine and safe attachment delivery through the browser; complete upload load testing against production-like ClamAV/object storage.
- [x] Implement private binary upload for JPEG/PNG/WebP/MP4/MP3/WAV/PDF, bounded streaming, extension/signature validation, PDF header/EOF sanity checks, safe image re-encoding, SHA-256, ClamAV fail-closed scanning and publication-gated content delivery; PDFs are served as attachments, never inline.
- [ ] Verify the PDF upload and safe attachment workflow through the browser and complete upload load testing against production-like ClamAV/object storage.
- [ ] Integrate production S3-compatible object storage, server-side encryption, lifecycle/retention policies, backup/restore, malware-signature freshness monitoring and upload load testing.



### Requirement 37 — Autonomous Newsroom Control Center and Emergency Kill Switch (implementation record)

- [x] Add an independent, persistent emergency-stop latch with mandatory activation reason, actor and timestamps.
- [x] Cancel queued AI tasks and mark in-flight tasks for cooperative stop; discard provider output after an emergency request.
- [x] Block new task creation, model resolution, provider reservation and worker queue claims while the latch is active.
- [x] Audit activation, task cancellation and recovery; require explicit recovery confirmation.
- [x] Keep AI disabled at autonomy level 0 after recovery; require a separate policy update before reactivation.
- [x] Add tests for authorization, queue handling, new-task denial, recovery and output discard.
- [ ] Verify emergency behaviour with a real in-flight provider call and validate provider cancellation/billing behaviour.
- [ ] Complete full dynamic agent registry CRUD, model assignment, scoped tool permissions, supervisor policy and task reassignment.
- [x] Add multi-agent DAG workflow definitions and a Control Center UI with cycle/dependency validation, idempotent run keys, encrypted workflow input, output SHA-256 integrity checks, node-level independent approval gates, run cancellation and emergency-stop enforcement; CI and integration tests pass.
- [x] Add bounded, audited manual retry for failed standalone AI tasks using immutable linked task records, owner/agent/policy/input-digest revalidation and human-review enforcement.
- [x] Add individual cooperative stop requests for running tasks, distinct audit provenance from Workflow cancellation and output discard on late provider completion.
- [x] Add an admin task-operations panel to run/cancel queued tasks, stop running tasks and retry failed standalone tasks.
- [ ] Add bounded automatic retry/backoff policies and tested crash recovery for workflow runs, including provider-side idempotency and partial completion reconciliation.
- [ ] Add supervisor reassignment/delegation, reviewer reassignment and safe run resumption after a revision request; every override must be separately audited.
- [ ] Complete sustained concurrency, queue scale, monitoring and incident-response exercise.



### Requirement 36.9 — editorial performance reporting (implementation record)

- [x] Add an access-controlled 7/30/90-day performance summary endpoint.
- [x] Report created/published/retracted/corrected article counts, version volume, publication lead time and scheduled-publication timeliness.
- [x] Report reporter throughput and workload from article authorship and assignment records.
- [x] Report category-level section activity using existing category IDs; do not infer a department entity that is not modelled.
- [x] Report assignment completion, cancellation, overdue backlog and completion time.
- [x] Report AI task status/success/retries/human-review counts plus provider attempts, tokens, estimated cost and latency by agent/task type.
- [x] Attribute provider usage to agents through task correlation IDs rather than guessed relationships.
- [x] Add a private management dashboard, empty-state/null handling and integration tests.
- [ ] Define and validate quality-of-process indicators with editorial stakeholders; current metrics are operational, not a content-quality score.
- [x] Add immutable, digest-verified historical performance snapshots with actor attribution, audit events and read-only retrieval; later changes to live newsroom records do not rewrite saved reports.
- [x] Add same-window historical Snapshot comparison with SHA-256 verification, numeric KPI deltas and safe null percentage when the baseline is zero; reject mismatched reporting windows.
- [x] Add authenticated, digest-verified CSV export of numeric KPI paths and snapshot metadata; do not export reporter/agent row arrays or PII.
- [ ] Add automated scheduled snapshots, retention policy and period-over-period comparison for variable-length windows with cohort-aware trend deltas.
- [ ] Introduce explicit department/team ownership before claiming department-level reporting.



### Requirement 36.6 — staff messaging, notification preferences and newsletter campaigns (implementation record)

- [x] Retain explicit consent and double opt-in; newly activated subscribers are the only campaign recipients.
- [x] Keep subscriber email encrypted, use digest-only lookup and store unsubscribe bearer tokens encrypted for later campaign links.
- [x] Add draft, edit, schedule and cancel campaign endpoints guarded by `newsletter.manage`.
- [x] Validate selected stories against their current published version and use current published versions in campaign content.
- [x] Add a separate newsletter worker with leases, bounded retries and unique campaign/subscriber/period delivery records.
- [x] Classify definitely-not-sent SMTP failures separately from ambiguous post-submission outcomes; move uncertain deliveries and expired sending leases to manual review instead of retrying automatically.
- [x] Add an audited manager workflow to inspect uncertain deliveries, mark a confirmed delivery as sent, or explicitly confirm non-delivery before retry.
- [x] Test ambiguous SMTP outcomes, expired worker leases, no-automatic-resend behaviour, data minimization and both manual resolution decisions.
- [x] Add the campaign manager review panel with a required reason and explicit confirmation for uncertain-delivery retry.
- [x] Add daily digest and selected-story campaign types, and a campaign manager page.
- [x] Add internal staff direct and story-linked threads with membership checks on every operation.
- [x] Use same-transaction persisted in-app notifications and allow per-user preferences for assignment, feedback and message notifications.
- [x] Add rate limits on thread listing/creation, message reads/sends and campaign management.
- [x] Add automated tests for membership isolation, permission denial, notification preferences, active-subscriber filtering, selected-story validation and delivery-period idempotency.
- [ ] Confirm latest CI result on SQLite and PostgreSQL and run a concurrency/worker crash-recovery test against PostgreSQL.
- [ ] Validate SMTP deliverability, unsubscribe behaviour and provider response semantics in a staging environment.
- [ ] Add provider-side idempotency keys or a durable transactional email outbox for stronger duplicate prevention.
- [ ] Add attachment scanning/moderation, retention/export, email notification preferences and a provider-idempotency/outbox strategy.

The queue remains at-least-once at the provider boundary. The worker now fails closed on ambiguous outcomes and prevents automatic duplicate retries, but a manager can still make an incorrect resolution and SMTP itself does not provide a universal idempotency key. A provider adapter with durable idempotency support remains future hardening.
