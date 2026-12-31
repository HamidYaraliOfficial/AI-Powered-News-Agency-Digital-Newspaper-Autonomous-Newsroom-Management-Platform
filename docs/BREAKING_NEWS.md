# Breaking-news desk

The breaking-news desk is a newsroom control surface over already-published article versions. It does not publish a draft or bypass the editorial workflow.

## Priorities and public display

The supported priorities are:

- `normal` — ordinary breaking item;
- `important` — elevated prominence;
- `urgent` — urgent ticker treatment;
- `critical` — critical visual treatment.

The public homepage reads only active items inside their configured start/end window and links to the already-published article slug. The public response contains the article title, slug, priority and timing, but not the internal editorial note or event history.

## Management API

- `GET /api/breaking-news/manage` — list scheduled, active and inactive items for authorized newsroom managers.
- `POST /api/breaking-news` — create a ticker item linked to a published article/version.
- `PATCH /api/breaking-news/{id}` — change priority, active state, start/end window or internal note.
- `DELETE /api/breaking-news/{id}` — soft-deactivate the ticker item; it is not physically deleted.
- `GET /api/breaking-news/{id}/history` — inspect up to the latest 100 internal change events.

All management/history endpoints require the configured breaking-news administrative roles. The handler for PATCH is explicitly registered separately from the UTC normalization helper.

## Immutable change history

Creation, edit and deactivation append a `BreakingNewsEvent` with actor, timestamp, before/after snapshots and optional reason. The ordinary manager API has no update/delete operation for events. The history view is private to authorized newsroom managers and excludes no data from the public ticker because the event table is never used by the public response.

The event table stores only the metadata needed to reconstruct the breaking-banner configuration; it does not duplicate the article body or copy confidential source material.

## Internal alerts and preferences

When an item is created, edited or deactivated, active `super_admin`, `editor_in_chief`, `deputy_editor`, `newsroom_manager` and `section_editor` accounts receive an in-app notification. The actor is not notified about their own change. Delivery is filtered by the recipient's `breaking_news_notifications` preference. Notifications are stored in the database with the associated event transaction; they do not depend on AI providers or Redis.

Preference fields are exposed through `GET/PUT /api/notifications/preferences`. The user can disable breaking-news alerts without changing permissions or hiding the public ticker.

## Rapid editorial assignment

The manager can hand off the linked article to the existing editorial assignment board. The link opens `/newsroom/assignments?article_slug=...`; the board searches and preselects that exact article, then continues through the normal permission-checked assignment flow. The manager still selects the assignment type, eligible staff member, priority and due time. Breaking-news status does not itself grant assignment permission.

## Verification

The integration tests cover the PATCH handler, priority transitions, before/after event history, deactivation, recipient preference suppression and public/private separation. Database migration checks are part of the CI migration-upgrade/downgrade jobs.

## Boundaries

- Breaking-news items only reference articles that have a published version.
- Priority controls ticker prominence; it does not change the article's publication state.
- Internal notes, event history and staff alert recipients are not exposed by the public endpoint.
- Internal notifications are in-app only in this implementation; email, SMS and browser push require separately configured delivery adapters.
