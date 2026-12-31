# AI-Powered News Agency & Autonomous Newsroom

A modular platform for a professional digital newspaper, newsroom operations, and a supervised AI newsroom. The three product surfaces share an API, domain model, authorization system, content platform and workflow engine.

**Current delivery status:** the repository started as an empty scaffold and now contains a working foundation plus an initial CMS/news publishing slice. This is not yet a production-ready news platform. The implementation status and open requirements are tracked in docs/ROADMAP.md.

## Product areas

1. Digital Newspaper & Magazine — premium editorial publishing, Persian-first RTL, responsive reading, archives, search, long-form stories, audio and video.
2. Newsroom Management — staff, roles, assignments, sources, media, news versions, editorial workflow, reviews, corrections, publishing and analytics.
3. Autonomous AI Newsroom — provider/model gateway, governed agents, task orchestration, evidence-aware research, approvals, budget controls and emergency stop.

## Repository layout

- frontend/ — Next.js App Router application.
- backend/ — FastAPI modular API, identity, CMS and editorial workflow foundation.
- docs/ — architecture, API workflow, security, roadmap and original Persian master prompt.
- .github/workflows/ — continuous integration.

## Local development

Requirements: Python 3.12+, Node.js 20+, Docker Compose (recommended).

~~~bash
cp .env.example .env
# Generate a dedicated Fernet key and place it in TIP_PII_ENCRYPTION_KEY in .env
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
docker compose up --build
~~~

The API is available at http://localhost:8000; OpenAPI docs at http://localhost:8000/docs; the web application at http://localhost:3000.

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

The local role command supports reader, reporter, section_editor and editor_in_chief. It cannot grant or modify super_admin.

For the frontend:

~~~bash
cd frontend
npm install
npm run dev
~~~

## Current API surface

### Authentication

- POST /api/auth/register
- POST /api/auth/login
- POST /api/auth/refresh
- POST /api/auth/logout
- GET /api/auth/me

The access JWT is returned in the response body and should be held in application memory by the browser client. The opaque refresh token is only set as an HttpOnly cookie. Refresh sessions are stored as SHA-256 token digests and rotated on use. Email verification and one-time password-reset flows use expiring, digest-only tokens delivered through SMTP. Users can inspect and revoke their own sessions. See docs/AUTHENTICATION.md.

### News and editorial workflow

- GET /api/news — published stories only.
- GET /api/news/{slug} — published article detail.
- GET /api/news/categories — active categories.
- POST /api/news/categories — initial category creation by super_admin.
- GET /api/news/drafts/mine — current user's drafts and editorial items.
- POST /api/news/drafts — create a draft for newsroom roles.
- PATCH /api/news/{id} — create a new draft version.
- POST /api/news/{id}/sources — attach a traceable source record.
- POST /api/news/{id}/submit — submit only after at least one source is attached.
- POST /api/news/{id}/decision — approve, request revision or reject.
- POST /api/news/{id}/publish — publish only the currently approved version.
- GET /api/news/{id}/versions — inspect version history with authorization.

The initial state machine and its limitations are documented in docs/NEWS_WORKFLOW.md. The role-aware web workspace is available at /newsroom; see docs/NEWSROOM_UI.md for role-based use and operational setup. Tip privacy, encryption key handling and public tracking boundaries are documented in docs/TIPS_PRIVACY.md.

## Security notes

- Never commit .env, provider credentials, signing keys or production secrets.
- Production requires REDIS_URL for distributed limits on public tip submission and tracking. If Redis is unavailable in production, those endpoints fail closed.
- Keep TIP_PII_ENCRYPTION_KEY outside GitHub. It encrypts tip identity and content fields; losing or rotating it without a re-encryption plan makes those encrypted fields unreadable.
- Set APP_ENV=production, a unique high-entropy JWT_SECRET_KEY, COOKIE_SECURE=true, HTTPS, SMTP_HOST, SMTP_FROM_EMAIL, REQUIRE_EMAIL_VERIFICATION=true and an HTTPS PUBLIC_APP_URL before deployment.
- The current implementation is a foundation, not a complete security certification. MFA, verified-email flows, password reset, distributed rate limiting, full RBAC, audit trails and production operational hardening remain open.
- A source URL being recorded does not prove that its content is accurate. The Fact Checking workflow remains a planned subsystem.
- AI output must remain distinguishable from verified reporting. No AI agent may fabricate sources, quotes or evidence, and editorial publication gates remain enforced by the workflow layer.

## Project governance

The Persian master prompt supplied for this project is preserved in docs/MASTER_PROMPT_FA.md. The implementation sequence and acceptance criteria are tracked in docs/ROADMAP.md. Update those documents as features are implemented; mark a feature complete only after tests and documented acceptance checks pass.

## License

See LICENSE.
