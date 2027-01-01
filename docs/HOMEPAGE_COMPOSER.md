# Homepage Composer

## Overview and routes

The homepage layout is persisted in PostgreSQL and can be managed without code changes.

- Public output: `GET /api/homepage/public`
- Administrative read: `GET /api/homepage/layout`
- Administrative update: `PUT /api/homepage/layout`
- UI: `/admin/homepage`
- Migration: `backend/migrations/versions/0023_homepage_composer.py`

The initial migration creates the singleton homepage theme setting and four default sections: breaking news (hidden by default), lead story, featured stories and latest news.

## Data model

`homepage_settings` stores the global theme and last editor. `homepage_sections` stores:

- Stable section key and display title.
- Section type: `lead`, `breaking`, `featured`, `latest`, `category` or `custom`.
- Optional active category for category sections.
- Curated article IDs, stored in editorial order.
- Display order, story limit (1–30) and visibility.
- Optional timezone-aware start/end timestamps.
- Per-section visual treatment and breaking-news priority.
- Creator/updater and timestamps.

The global theme options are `editorial`, `classic`, `minimal` and `magazine`. Per-section visual options are `editorial`, `compact` and `image-led`. Breaking priority is `normal`, `important`, `urgent` or `critical`.

## Authorization and validation

Layout read/write requires the editor-in-chief or super-admin role, checked in the API. Every successful update creates an audit event. The public endpoint intentionally omits hidden and out-of-window sections.

The update endpoint rejects duplicate keys, invalid date windows, naive timestamps, duplicate selected article IDs, selections exceeding the section story limit, inactive/missing categories and any selected story that lacks a currently published version.

The public response is built from the article's published version pointer, not its latest draft. Unpublished, retracted or otherwise non-public records never become public merely because they are selected in the layout.

A breaking-news section with no explicitly selected story returns no stories. It must not promote the newest ordinary article into a breaking headline simply because the toggle is enabled.

## Frontend behavior

The manager supports:
- Global theme selection.
- Adding/removing sections and moving them up/down.
- Editing title, stable key, type, category, story limit and per-section theme.
- Curating published articles through the public search endpoint.
- Visibility toggles and display start/end times.
- Breaking-news priority selection.

The public homepage uses the saved layout when the API is available. If the homepage layout service is temporarily unavailable, it falls back to the existing published-news feed rather than making the entire public site dependent on the composer.

## Verification

- Chromium browser coverage in `frontend/e2e/homepage-composer.spec.cjs` exercises theme selection, section title/visibility edits, layout save, invalid section-key rejection before PUT, and creation/persistence of a custom section. These tests use deterministic API mocks; live-backend role/session and end-to-end public rendering checks remain separate.


Automated coverage in `backend/tests/test_homepage.py` checks authorization, layout persistence, ordering, scheduling, category filtering, curated article selection, rejection of unpublished stories and the empty-breaking-selection rule. CI also runs migration upgrade/downgrade checks against SQLite and PostgreSQL and Frontend type-check/build. Chromium acceptance in `frontend/e2e/homepage-composer.spec.cjs` covers global theme changes, section title/visibility edits, saving the layout, invalid section-key rejection before PUT, and adding a custom section. These browser tests use deterministic API mocks; live-backend role/session and end-to-end public rendering checks remain separate acceptance work.
