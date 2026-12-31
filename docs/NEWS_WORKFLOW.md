# Initial News CMS and Editorial Workflow

## Scope

This document describes the first implemented news-management slice. It is not the final newsroom workflow required by the product master prompt. The API is implemented in backend/app/news.py; persistence is defined in backend/app/models.py; request/response contracts are in backend/app/schemas.py.

## Data model

- NewsCategory — category slug, display order and active state.
- NewsArticle — stable article identity, current content snapshot, workflow status, author and published-version pointer.
- NewsVersion — a persisted content snapshot with a monotonically increasing version number and editor note.
- NewsSource — source URL, type, title, note and the user who recorded it.
- NewsApproval — editorial decision tied to both article ID and exact version number.

Alembic revision 0002_newsroom_cms creates these tables and their key indexes and constraints.

## Implemented state transitions

~~~text
Draft
  |
  | submit (requires at least one source record)
  v
Submitted
  |---------------------|
  | approve             | request revision / reject
  v                     v
Approved          Revision Required / Rejected
  |                     |
  | publish             | edit creates a new version
  v                     v
Published             Draft (version + 1)
~~~

The public API returns only records whose status is published and whose published_version_number points to a stored version. The publish endpoint requires an approval record for the article's current version. An edit creates a new NewsVersion and increments current_version_number; an approval for an earlier version does not authorize publication of the new version. Published articles cannot be edited through the draft update endpoint.

## API endpoints

| Method | Path | Access / effect |
|---|---|---|
| GET | /api/news | Public; published items only, pagination and optional category filter |
| GET | /api/news/{slug} | Public; published detail only |
| GET | /api/news/categories | Public; active categories |
| POST | /api/news/categories | super_admin; create category |
| GET | /api/news/drafts/mine | Authenticated; own newsroom records |
| POST | /api/news/drafts | reporter, section_editor, editor_in_chief, super_admin |
| PATCH | /api/news/{id} | Author or super_admin; editable draft states only |
| POST | /api/news/{id}/sources | Author or super_admin; record a source URL |
| POST | /api/news/{id}/submit | Author or super_admin; at least one source record required |
| POST | /api/news/{id}/decision | section_editor, editor_in_chief, super_admin |
| POST | /api/news/{id}/publish | editor_in_chief, super_admin; current version must be approved |
| GET | /api/news/{id}/versions | Author or super_admin; version history |

All authorization checks run in the API. Public routes do not accept a status override from the client.

## Evidence and editorial caveats

- A source record proves only that a URL and attribution were recorded. It does not prove that the linked material supports the article or that the article is accurate.
- Automatic evidence collection, independent Fact Checking, image/video verification, legal review and privacy review are not implemented yet.
- The current role field is a starter single-role guard. Trusted operators can set reader, reporter, section_editor or editor_in_chief through the local role command. Full role registry, multi-role assignments, scoped permissions and complete separation-of-duty policies remain open.
- Workflow definitions are currently fixed in code. The configurable Workflow Engine in the master prompt is not implemented yet.
- Scheduling, correction, retraction, immutable audit logs and post-publication review remain planned.
- Editorial content is stored as plain text in this first slice; a full rich-text editor and media handling are planned.
- The frontend public list and detail pages are wired to the public API. The internal newsroom authoring/review interface is not yet implemented.

## Automated checks

backend/tests/test_news_workflow.py covers public visibility, source requirement, version creation, revision loops, approval-to-version binding, publishing, and reader-role denial. GitHub Actions also runs Alembic upgrade/downgrade and frontend type/build checks.
