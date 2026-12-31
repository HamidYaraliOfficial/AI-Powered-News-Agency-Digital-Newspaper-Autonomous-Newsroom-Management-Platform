# AI-Powered News Agency & Autonomous Newsroom

A modular platform for a professional digital newspaper, newsroom operations, and a supervised AI newsroom. The three product surfaces share an API, domain model, authorization system, content platform and workflow engine.

**Current delivery status:** this repository started as an empty scaffold. The foundation and first authentication slice are being established; this is not yet a production-ready news platform. See docs/ROADMAP.md.

## Product areas

1. Digital Newspaper & Magazine — premium editorial publishing, Persian-first RTL, responsive reading, archives, search, long-form stories, audio and video.
2. Newsroom Management — staff, roles, assignments, sources, media, news versions, editorial workflow, reviews, corrections, publishing and analytics.
3. Autonomous AI Newsroom — provider/model gateway, governed agents, task orchestration, evidence-aware research, approvals, budget controls and emergency stop.

## Repository layout

- frontend/ — Next.js App Router application.
- backend/ — FastAPI modular API and authentication foundation.
- docs/ — architecture, security, roadmap and the original master prompt.
- .github/workflows/ — continuous integration.

## Local development

Requirements: Python 3.12+, Node.js 20+, Docker Compose (recommended).

~~~bash
cp .env.example .env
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

For the frontend:

~~~bash
cd frontend
npm install
npm run dev
~~~

## Authentication endpoints currently implemented

- POST /api/auth/register
- POST /api/auth/login
- POST /api/auth/refresh
- POST /api/auth/logout
- GET /api/auth/me

The access JWT is returned in the response body and should be held in application memory by the browser client. The opaque refresh token is only set as an HttpOnly cookie. Refresh sessions are stored as SHA-256 token digests and rotated on use. See docs/AUTHENTICATION.md.

## Security notes

- Never commit .env, provider credentials, signing keys or production secrets.
- Set APP_ENV=production, a unique high-entropy JWT_SECRET_KEY, COOKIE_SECURE=true, and HTTPS before deployment.
- The current implementation is a foundation, not a complete security certification. MFA, verified-email flows, password reset, rate limiting, migrations, observability and operational hardening remain explicitly tracked in the roadmap.
- AI output must remain distinguishable from verified reporting. No AI agent may fabricate sources, quotes or evidence, and editorial publication gates remain enforced by the workflow layer.

## Project governance

The Persian master prompt supplied for this project is preserved at docs/MASTER_PROMPT_FA.md. The implementation sequence and acceptance criteria are tracked in docs/ROADMAP.md. Update those documents as features are implemented; mark a feature complete only after tests and documented acceptance checks pass.

## License

See LICENSE.
