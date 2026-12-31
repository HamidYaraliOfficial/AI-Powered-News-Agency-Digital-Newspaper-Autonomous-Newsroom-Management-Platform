# System Architecture

## Architectural decision

Start with a modular monolith: one deployable API with explicit domain boundaries, a separate Next.js web application, PostgreSQL for durable relational state, Redis for cache/queue workloads, and object storage for media. Split services only when a measured operational or scaling need justifies it.

This keeps identity, authorization, editorial workflow, publishing and AI governance consistent while the product is still evolving.

## Product surfaces

1. Public publication — read-only public access to approved content, with search, archives, categories and rich editorial pages.
2. Newsroom workspace — authenticated staff experience for assignments, drafts, editorial reviews, fact-checking, legal review, media and publication.
3. AI newsroom control plane — provider/model configuration, agent identities, tool policies, task orchestration, budgets, audit records and human approval queues.

These surfaces share domain services and data contracts but not the same visual language or permissions.

## Initial technology choices

| Layer | Initial choice | Rationale |
|---|---|---|
| Web | Next.js App Router, React, TypeScript | Public editorial rendering and authenticated workspace in one typed web application |
| API | FastAPI, Python | Typed HTTP contracts and a mature ecosystem for AI integrations |
| Persistence | PostgreSQL, SQLAlchemy 2 | Relational newsroom data and transaction boundaries |
| Cache/queue | Redis (Compose foundation) | Later cache, rate-limit and task-queue workloads |
| AI | Provider adapter pattern, model router, tool broker | Avoid vendor lock-in and constrain agent capabilities |
| Media | S3-compatible abstraction (planned) | Separate large media objects from relational metadata |
| Delivery | Docker Compose, GitHub Actions | Reproducible development and automated checks |

## Backend domain boundaries

Planned packages/modules:

- identity: users, authentication, sessions, MFA and recovery.
- authorization: roles, permissions, scopes and resource-level policies.
- publishing: news, categories, tags, versions and public queries.
- editorial: assignments, review records, workflow definitions and approvals.
- verification: sources, claims, evidence and fact-check decisions.
- media: uploads, metadata, ownership, rights and transformations.
- audience: reader submissions, comments, reports and newsletters.
- notifications: in-app and external delivery adapters.
- analytics: persisted events and newsroom performance metrics.
- ai_gateway: providers, models, credential encryption, budgets and usage.
- ai_agents: versioned agent definitions, instructions and scoped memory.
- orchestration: durable tasks, dependencies, retries and approval gates.
- audit: append-oriented security and editorial event history.

Domain modules must not bypass authorization or mutate another module's records through unrestricted database access. Cross-module operations should be exposed through service interfaces and transactions.

## News lifecycle

A news item is versioned. Editorial decisions attach to a specific version identifier. A material edit creates a new version and invalidates prior approvals for the changed content. Publication is a server-side transition guarded by workflow state, required evidence and role permissions; it is not a direct flag update from the browser.

Expected lifecycle:

Draft -> Submitted -> Initial Review -> Editing -> Fact Check -> Legal Review (when required) -> Section Approval -> Chief Editor Review -> Final Approval -> Scheduled -> Published -> Post-publication Review

Side states include Rejected, Revision Required, On Hold, Needs Evidence, Suspended, Retracted and Archived.

## AI governance boundaries

- Model-generated text is untrusted input until reviewed.
- Agent tools are granted per agent and per task through a broker; no direct database or shell access.
- Research outputs retain source URLs, capture times and quoted claim spans.
- Multiple model agreement is not evidence that a claim is true.
- Agents cannot grant themselves roles, tools, budget or publication permissions.
- Provider credentials are encrypted server-side and never sent to the browser or model prompt.
- Free-only and local-only modes fail closed; they must never silently select a paid provider.
- Publishing remains a distinct workflow action, with human approval for high-risk, breaking, legal, privacy-sensitive or weakly evidenced stories.
- Global and per-agent kill switches are mandatory before autonomous execution is enabled.

## Operational principles

- Public reading must continue when Redis or external AI providers are unavailable.
- Use database migrations, not implicit production schema creation.
- Make background jobs idempotent and persist task state before dispatch.
- Apply resource-level authorization to private tips, confidential sources and unpublished stories.
- Keep audit and correction history append-oriented.
