# Public Newspaper Reader: Search, Categories and Archive

## Public routes

- / is the editorial homepage and displays the latest published stories.
- /search provides full-text search, category filtering, year/month filtering and pagination.
- /archive provides monthly archive navigation.
- /news/{slug} renders only the version currently selected by the article's published_version_number.

## Public API

### GET /api/news

Compatibility endpoint for latest published stories. Supports offset, limit (1–100) and category_id. It returns a JSON array of public article records.

### GET /api/news/categories

Returns active public categories in display order. Inactive categories are not exposed.

### GET /api/news/search

Query parameters:
- q: optional text query, 1–120 characters.
- category: optional active category slug.
- year: optional calendar year (1900–2200).
- month: optional month (1–12); requires year.
- page: 1-based page number, default 1.
- page_size: 1–50, default 20.

The result includes items, total, page, page_size and page_count. Search is applied to the published version title, subtitle, summary and body. Sorting is newest first, with article ID as a deterministic secondary ordering key.

### GET /api/news/archive

Returns grouped year/month buckets and article_count. An optional year query limits the returned buckets.

## Publication visibility invariant

Public list, search, archive and detail routes read the version referenced by published_version_number. A correction draft can increase current_version_number and change the mutable working fields without changing the public version pointer. The public reader therefore continues to see the last published version until the replacement clears the editorial gates and is explicitly published.

Unpublished and retracted articles are excluded. Drafts, submitted items, scheduled-but-not-yet-published stories and rejected corrections do not appear in search or archive counts.

## UI behaviour

The search/browser component loads active categories and archive buckets, then fetches paginated published results from the public API. The category name is resolved from the active category list using category_id. Month filtering remains disabled until a year is selected because the API requires the pair.

Search and archive are public and do not require a login. Administrative and draft routes remain behind the newsroom role guards. The public UI intentionally does not display author private contact details, tip data, sources marked private, reviewer identity or editorial notes.

## Current limitations

- Search uses case-insensitive SQL LIKE matching rather than a dedicated full-text index. Relevance ranking, stemming, typo tolerance and multilingual morphology are not included.
- Related stories, tags, view counts, personalized feeds, bookmarks, comments, newsletters, subscriptions and paywalls are not implemented.
- SEO structured data, sitemap, RSS, canonical URLs, media galleries, video/audio player and accessible long-form reading controls remain open roadmap items.
- Archive buckets are based on published_at in the database timezone (UTC); localized presentation is handled by the browser.
