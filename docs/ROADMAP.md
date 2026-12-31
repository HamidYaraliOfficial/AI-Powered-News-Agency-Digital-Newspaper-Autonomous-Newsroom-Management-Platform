# Product Roadmap & Implementation Ledger

This is the live execution plan for the repository. The original, full Persian requirements are preserved in MASTER_PROMPT_FA.md. A phase is not complete because files were added: it is complete only when its acceptance checks pass.

## Delivery rules

- Work on main in small, reviewable increments unless a feature requires an isolated branch.
- Every coherent implementation increment must be committed and pushed immediately after its checks pass.
- Each commit must describe the actual change; do not claim tests passed unless they were run.
- Keep this ledger synchronized with code. Record blockers and incomplete acceptance criteria honestly.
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
- [x] Add automated authentication tests and CI workflow.
- [ ] Implement Alembic migrations and production deployment migration policy.
- [ ] Implement email verification, password reset, MFA, device/session management and login history.
- [ ] Add distributed rate limiting, account lockout policy and abuse monitoring.
- [ ] Replace the starter single-role field with full RBAC/permission and resource-level authorization.
- [ ] Add audit events for all security-sensitive actions.

### Phase 3 — Public digital newspaper
- [x] Add the initial Persian-first, RTL editorial home-page shell.
- [ ] Add API-backed homepage sections and administrator-controlled layout.
- [ ] Add news detail, category, archive, journalist and long-form story pages.
- [ ] Add search, tags, related stories, timeline and correction displays.
- [ ] Add media player, galleries, podcast and video surfaces.
- [ ] Add SEO metadata, structured data, sitemap, RSS and canonical URLs.
- [ ] Complete responsive, accessibility, performance and browser testing.

### Phase 4 — Newsroom management and CMS
- [ ] Implement news, categories, tags, authors and editorial sections.
- [ ] Implement assignments and Kanban/calendar views.
- [ ] Implement sources, evidence records and source confidentiality.
- [ ] Implement media library, upload validation, rights and deduplication.
- [ ] Implement dashboards driven by persisted data.
- [ ] Implement newsroom staff directory and configurable roles.

### Phase 5 — Editorial workflow and publishing controls
- [ ] Implement configurable workflow definitions and workflow instances.
- [ ] Implement review, copy editing, fact-check and legal review records.
- [ ] Bind approvals to immutable news-version identifiers.
- [ ] Invalidate approvals when a material content version changes.
- [ ] Implement scheduling, publish/unpublish and post-publication review.
- [ ] Implement correction, retraction and append-only editorial history.

### Phase 6 — Audience and reader services
- [ ] Implement reader accounts, bookmarks and newsletter subscriptions.
- [ ] Implement reader-submitted tips with tracking codes and confidentiality controls.
- [ ] Implement comment moderation, user reports, appeals and rate limits.
- [ ] Implement notifications and internal newsroom messaging.

### Phase 7 — AI Model Gateway and governance
- [ ] Implement provider adapters and encrypted provider credential storage.
- [ ] Implement model registry, capability metadata and connection health checks.
- [ ] Implement task-aware model routing and bounded failover.
- [ ] Implement token/cost budgets, free-only policy and local-only mode.
- [ ] Implement usage telemetry and reproducible model benchmarks.
- [ ] Verify provider terms, commercial permissions and current free-tier conditions before labelling any model free.

### Phase 8 — AI newsroom agents
- [ ] Implement agent registry, versioned instructions, scoped memory and tool permissions.
- [ ] Implement Research, Reporter, Section Editor and Copy Editor agents.
- [ ] Implement Fact Checker, Legal Review and Chief Editor agents.
- [ ] Implement SEO, Social, Multimedia and Comment Moderation agents.
- [ ] Persist all inputs, outputs, evidence references, costs and execution states.
- [ ] Test prompt-injection boundaries and data-isolation rules.

### Phase 9 — Autonomous newsroom orchestration
- [ ] Implement durable task queue and workflow orchestrator.
- [ ] Implement agent-to-agent messages with correlation IDs and schema validation.
- [ ] Implement retries, timeouts, idempotency, cycle detection and recovery.
- [ ] Implement Human, AI and Hybrid newsroom modes.
- [ ] Implement autonomy levels and approval gates.
- [ ] Implement global and per-agent kill switches.
- [ ] Keep publication disabled unless explicit policy and permissions permit it.

### Phase 10 — Security, quality, performance and resilience
- [ ] Complete threat model and abuse cases, including IDOR, SSRF, XSS, CSRF and prompt injection.
- [ ] Complete authorization matrix and object-level access tests.
- [ ] Add security scanning, dependency checks and secret scanning.
- [ ] Add API, UI, integration, concurrency and load tests.
- [ ] Add observability, alerting, backup/restore drills and disaster recovery.
- [ ] Add privacy/data-retention controls and operational audit review.
- [ ] Verify that news delivery remains functional while AI services are offline.

### Phase 11 — Deployment and operations
- [ ] Complete production Docker images, reverse proxy and TLS.
- [ ] Add deployment environments, secret manager integration and migration jobs.
- [ ] Add monitoring, logs, metrics, tracing and incident runbooks.
- [ ] Add scheduled backup, restore verification and retention policy.
- [ ] Complete administrator, editor, reporter, fact-checker, AI-manager and developer manuals.
- [ ] Complete end-to-end acceptance review against the original master prompt.

## Current implementation snapshot

The initial repository slice provides a FastAPI backend, a Persian RTL homepage shell, Docker Compose, a CI workflow and an authentication foundation. It does not yet provide a complete CMS, newsroom workflow, AI provider gateway, autonomous agents, production-grade RBAC, MFA, email verification or deployment hardening.

## Change log

| Date (UTC) | Change |
|---|---|
| 2026-12-31 | Initial architecture, roadmap, frontend shell, API foundation, authentication slice and CI baseline. |
