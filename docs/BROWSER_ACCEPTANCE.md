# Browser acceptance tests

## Scope

The frontend browser suite uses Playwright Test with Chromium. CI runs it against the built Next.js application after type-check and production build.

The current suite covers the super-admin Operations page and the daily-digest manual-review interaction:

- A super-admin can open the Operations page and see worker/digest status.
- The operator can record `confirmed_sent` with a meaningful review reason; the UI retains a success confirmation after refreshing the dashboard.
- The operator can record `confirmed_not_sent` with a meaningful review reason; the UI indicates that a bounded retry has been queued.
- A reader can opt in and out of the daily digest from `/account/notifications`; the test verifies that in-app assignment/message preferences remain unchanged.
- An editor-in-chief can change the homepage theme, edit a section title/visibility and save the layout from `/admin/homepage`.
- The homepage composer rejects an invalid section key without issuing a write request, and can add/persist a new custom section.
- Both review controls remain disabled until a non-whitespace reason of at least 20 characters is entered.
- Browser tests intercept the API with deterministic fixtures. They validate browser rendering, accessible labels, disabled states and request payloads, not the live backend's database transaction or real SMTP provider.

## Homepage composer coverage

The suite verifies that the editor-in-chief workflow can change the global theme, edit a section title, hide a section from public display, submit the layout and observe the saved confirmation. It also checks client-side rejection of an invalid section key before any PUT request and creation/persistence of a custom section. These tests use a deterministic API contract fixture and do not replace backend permission/audit integration tests or public rendering acceptance against PostgreSQL.

## Run locally

From the repository root:

```bash
cd frontend
npm install
npm install --no-save --package-lock=false @playwright/test@1.66.1
npx playwright install --with-deps chromium
npm run build
npx playwright test
```

Playwright is installed ephemerally in CI; it is not a production dependency and does not change the frontend lockfile. The Playwright config starts the production Next.js server with `next start` and uses Chromium only.

## CI

The frontend job runs:
1. npm dependency installation;
2. existing authentication-refresh concurrency test;
3. TypeScript type-check;
4. Next.js production build;
5. ephemeral Playwright Test runner installation and Chromium setup;
6. browser acceptance tests in headless mode.

On failure, Playwright retains screenshots and traces under `frontend/test-results`; generated reports are ignored by Git.

## Acceptance gaps still open

- Live authenticated browser flows against a running API and PostgreSQL test database.
- Live-backend authenticated browser coverage for notification preference changes, reader signup/bookmarks, newsletter confirmation/unsubscribe, comment moderation/appeals, staff messaging and @mentions.
- Responsive layout and accessibility checks across Firefox/WebKit and mobile viewports.
- Staging SMTP integration, deliverability, bounce/unsubscribe validation and provider event-log reconciliation.

A passing mocked-API browser test is not a claim that those live integration and operational checks have passed.
