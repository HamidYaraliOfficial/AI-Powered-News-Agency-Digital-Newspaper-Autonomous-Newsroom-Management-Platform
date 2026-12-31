# Advanced News Archive and Search

## Overview

The platform now separates public discovery from internal newsroom search. This distinction is a security boundary: public endpoints search only a story's currently published version, while internal status-aware search requires an editorial role.

Implementation migration: `backend/migrations/versions/0024_news_search_facets.py`.

## Versioned content metadata

Each `news_versions` row carries:
- `content_type`: `news`, `report`, `analysis`, `opinion`, `interview`, `feature`, `investigative`, `photo_gallery`, `video`, `podcast`, `announcement` or `newsletter`.
- Version-scoped tags through `news_tags` and `news_version_tags`.

A tag has a unique lowercase URL slug and a display name. Draft revisions copy the previous content type and tags unless the editor explicitly changes them. Correction drafts copy the published version's metadata; public search continues to use the published-version pointer until a correction is approved and published. This prevents a pending correction from prematurely changing public archive facets.

## Public endpoints

All endpoints are under `/api/news`.

| Endpoint | Parameters / behavior |
|---|---|
| `GET /search` | `q`, `category`, `author_slug` or legacy `author_id`, `tag`, `content_type`, `from_date`, `to_date`, `year`, `month`, `sort_by`, `sort_order`, `page`, `page_size` |
| `GET /search/suggestions` | `q`; returns up to six matching published titles for autocomplete |
| `GET /tags` | Lists tags used by currently published versions |

Search supports title, subtitle, summary and body text. Date range values are ISO calendar dates and are interpreted as UTC boundaries. Existing year/month archive filters remain supported. Sorting supports publication date, title and relevance; pagination is bounded to 50 records per page.

The public response includes content type and tag names/slugs but deliberately does not expose a staff user ID or email. Public clients should use `author_slug`, which resolves only an active, publicly published reporter profile and returns 404 for private/non-existent profiles. The legacy `author_id` filter remains for API compatibility but the public UI never asks readers to supply a staff UUID. Supplying both filters is rejected.

### Suggestions and typo correction

Autocomplete returns partial-title matches from the public published-version query. If the main search returns no results, bounded typo correction compares query terms against the vocabulary of up to 400 recent published titles and returns a suggested corrected query. The suggestion mechanism never reads drafts, private sources or internal newsroom records.

### Public visibility invariant

Public search, autocomplete and tag discovery must use the article's current published-version pointer and a public article state. A draft, submitted revision, suspended record or retracted story is not made public by being assigned to a category, tag or homepage section.

## Internal newsroom endpoint

`GET /api/news/search/manage` is protected by Backend role authorization for `section_editor`, `editor_in_chief` and `super_admin`.

It supports text, workflow status, category, author ID, content type, tag and updated-date filters. The status filter is validated against the known newsroom lifecycle states. It returns internal identifiers, workflow state, version counters and update timestamps for authorized newsroom staff only.

The internal interface is `/admin/news-search`; it is linked from the newsroom dashboard for eligible roles. Hiding a link is not an authorization control—the API enforces the role check.

## Frontend

- Public archive: `/search` and category-specific search pages.
- Internal archive: `/admin/news-search`.
- Public archive supports category, tag, content type, public reporter profile, date range, year/month, sorting, page navigation, title suggestions and typo-correction suggestions.
- Internal archive supports text, workflow status, category, tag, content type, author ID and last-updated date filters.

## Current limitations and next work

- Author filtering currently uses an author UUID because the public reporter profile directory is tracked separately in requirement 36.4. Public staff emails are not exposed as a shortcut.
- Text matching currently uses case-insensitive SQL substring matching; a dedicated full-text/trigram index and relevance benchmark remain possible performance improvements for larger corpora.
- Search pages still require browser-level accessibility, keyboard-navigation, responsive-layout and screen-reader acceptance in addition to the automated backend and frontend CI checks.
