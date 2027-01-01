# Browser acceptance tests

## Scope

The frontend browser suite uses Playwright Test with Chromium. CI runs it against the built Next.js application after type-check and production build.

The current suite covers the super-admin Operations page and the daily-digest manual-review interaction:

- A super-admin can open the Operations page and see worker/digest status.
- The operator can record `confirmed_sent` with a meaningful review reason; the UI retains a success confirmation after refreshing the dashboard.
- The operator can record `confirmed_not_sent` with a meaningful review reason; the UI indicates that a bounded retry has been queued.
- A reader can opt in and out of the daily digest from `/account/notifications`; the test verifies that in-app assignment/message preferences remain unchanged.
- A new reader can register at `/login`, sees the email-verification requirement, requests a verification email again, and completes the verification-token screen.
- A signed-in reader can add a published story to the private reading list from its article page, open `/account/saved`, and remove that bookmark.
- The newsletter page requires an explicit consent checkbox before the signup request is sent.
- The newsletter confirmation and unsubscribe pages submit their one-time tokens only after the reader presses the respective confirmation action; the action controls disappear after success.
- A super-admin can create a staff invitation with an allowlisted role and expiry, inspect its delivery state, and revoke the pending invitation with a reason.
- The invitation-management browser test verifies that the raw invitation token is absent from the API response rendered in the admin panel.
- A reader can submit a correction request, provide contact consent when an email is supplied, receive a one-time tracking code and query a public status/history response.
- A reader cannot submit contact details without explicit consent; invalid tracking codes receive a generic not-found message.
- An authorized editor can assign a correction/complaint case, move it through review and resolution, and record separate public messages, internal notes and a required public resolution.

- A recipient can open `/staff-invite?token=...`, receives a client-side password-mismatch error before any API request, and then submits a matching password to accept the invitation and reach the normal login link.
- The public journalist directory and an approved journalist profile page render a safe display name, role, expertise, biography and only published stories; browser assertions reject staff email, internal user ID and draft-only data.


- An editor-in-chief can change the homepage theme, edit a section title/visibility and save the layout from `/admin/homepage`.
- The homepage composer rejects an invalid section key without issuing a write request, and can add/persist a new custom section.
- Both review controls remain disabled until a non-whitespace reason of at least 20 characters is entered.
- Browser tests intercept the API with deterministic fixtures. They validate browser rendering, accessible labels, disabled states and request payloads, not the live backend's database transaction or real SMTP provider.

## Reader corrections and complaints

`frontend/e2e/reader-feedback.spec.cjs` covers:
- Public correction intake with an optional article reference and a required explicit contact-consent checkbox when contact email is provided.
- One-time tracking-code display and public tracking of status/history without returning contact email or confidential internal notes.
- Generic rejection of invalid tracking codes.
- Permissioned editor workflow: case inbox, owner assignment, transition to in-review, public response, encrypted/internal note field and resolution with a required public outcome.

The browser API is fixture-backed. Backend tests separately cover token digest storage, dedicated-key encryption, fail-closed behaviour, owner permission checks, state transitions, audit history and public/private response separation. This suite is not a live PostgreSQL browser test or a manual accessibility review.

## Breaking-news desk browser coverage

`frontend/e2e/breaking-news.spec.cjs` covers:
- A newsroom editor searches only published stories and selects a published article for a breaking alert.
- The editor chooses one of four priorities, sets a start/end window and enters an internal editorial note.
- The desk creates the item, updates its priority, opens the event history (creation and update snapshots) and deactivates the public ticker item.
- The public homepage renders the scheduled critical alert with the correct priority and article link.
- The public ticker response does not contain internal notes, actor identities or event-history fields.

The E2E uses deterministic API fixtures. Backend integration tests separately cover public-version eligibility, start/end expiry, priority ordering, authorization, in-app leadership notifications and preference suppression. External email/SMS/push delivery is not part of this implementation.

## Reporter profile browser coverage

`frontend/e2e/reporter-profiles.spec.cjs` covers:
- Public `/journalists` directory rendering of approved public profile fields and the link to the profile slug.
- Public `/journalists/{slug}` rendering of profile biography, expertise and the latest published story.
- Privacy assertions that the directory/profile pages do not expose account email, internal user ID, password hashes or draft-only story fields.

The test uses the Next.js public API fixture. Backend tests separately verify that profiles default to private, only active journalist-role accounts appear, only editor-in-chief/super-admin can change visibility, public article data is sourced from the current published version, and private account fields are omitted. Live PostgreSQL browser verification and manual responsive/accessibility checks remain release gates.

## Staff invitation browser coverage

`frontend/e2e/staff-invitations.spec.cjs` covers:
- A super-admin opening `/admin/staff-invitations`, selecting an allowed newsroom role and expiry, creating an invitation and seeing the sent state.
- Revocation of the pending invitation with an auditable reason.
- Assurance that the raw one-time invitation token is not present in the admin response/page.
- Public acceptance at `/staff-invite?token=...`, client-side password confirmation validation, successful acceptance request and explicit hand-off to `/login` rather than automatic session creation.

The browser API is mocked. The backend integration suite separately verifies token digest storage, role allowlists, expiry, revocation, replay rejection, SMTP delivery certainty, database constraints and PostgreSQL concurrency. Actual email delivery and the end-to-end journey from the received SMTP link remain staging acceptance items.

## Reader identity, bookmarks and newsletter coverage

`frontend/e2e/reader-newsletter-bookmarks.spec.cjs` covers:
- Public reader registration followed by an unverified-login response, the resend-verification control, and the `/verify-email?token=...` flow.
- Bookmark creation on a published article, private reading-list display, and removal from `/account/saved`.
- Newsletter signup with a required explicit-consent checkbox.
- Newsletter token confirmation and unsubscribe actions, including single-action UI state after a successful response.

The browser suite uses deterministic API fixtures. It proves the browser workflow and request contract, but it does not prove that the configured SMTP provider delivered an email or that a real backend persisted a transaction. The backend integration suite separately covers token hashing, expiry, double opt-in, replay rejection, unsubscribe and account ownership.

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

- Live authenticated browser flows against a running API and PostgreSQL test database, including staff invitation issuance/acceptance, reporter-profile approval and breaking-news management.
- Live-backend authenticated browser coverage against PostgreSQL for notification preferences, reader signup/bookmarks, newsletter confirmation/unsubscribe, reader feedback, reporter profiles, comment moderation/appeals, staff messaging and @mentions.
- Responsive layout and accessibility checks across Firefox/WebKit and mobile viewports.
- Staging SMTP integration, deliverability, bounce/unsubscribe validation and provider event-log reconciliation.

A passing mocked-API browser test is not a claim that those live integration and operational checks have passed.
