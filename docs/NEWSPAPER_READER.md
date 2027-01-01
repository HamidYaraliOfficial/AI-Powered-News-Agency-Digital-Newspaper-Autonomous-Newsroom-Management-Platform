# Public Newspaper Reader: Search, Categories and Archive

## Public routes

- / is the editorial homepage and server-renders the latest published stories from the compact public feed. It shows an explicit empty state when no stories are available; it never substitutes draft/demo headlines.
- /search provides full-text search, category filtering, year/month filtering and pagination.
- /archive provides monthly archive navigation.
- /tags lists tags currently attached to published article versions; /tag/{slug} provides an SEO-friendly topic landing page with published-only filtered results.
- /news/{slug} renders only the version currently selected by the article's published_version_number.
- /rss.xml provides RSS 2.0 for the latest published articles.
- /sitemap.xml is assembled from public slugs, active categories, published-version tags and stable public pages.
- /robots.txt disallows administrative, authentication and private newsroom routes.

## Public API

### GET /api/news

Compatibility endpoint for latest published stories. Supports offset, limit (1–100) and category_id. It returns a JSON array of public article records.

### GET /api/news/categories

Returns active public categories in display order. Inactive categories are not exposed.

### GET /api/news/search

Query parameters:
- q: optional text query, 1–120 characters.
- category: optional active category slug.
- author_slug: optional slug of an active, publicly visible reporter profile; private profiles return 404.
- tag: optional tag slug used by a currently published version.
- content_type: optional published content type.
- from_date / to_date: optional UTC calendar-date boundaries.
- author_id: legacy compatibility filter; the public reader UI uses author_slug instead.
- year: optional calendar year (1900–2200).
- month: optional month (1–12); requires year.
- page: 1-based page number, default 1.
- page_size: 1–50, default 20.

The result includes items, total, page, page_size and page_count. Search is applied to the published version title, subtitle, summary and body, but the result payload intentionally returns only title/subtitle/summary metadata, not body text or internal author IDs. Sorting is newest first, with article ID as a deterministic secondary ordering key.

### GET /api/news/archive

Returns grouped year/month buckets and article_count. An optional year query limits the returned buckets.

### GET /api/news/feed

Returns up to 100 lightweight feed items: id, slug, title, subtitle, summary, category_id, published_at and version_number. It does not return article body text or internal author IDs. RSS generation uses this route.

### GET /api/news/sitemap

Returns up to 1,000 lightweight slug/published_at records per page, with offset pagination. It does not return article text or internal author IDs. The Next.js sitemap route reads these records and combines them with static public pages and active category URLs.

## Publication visibility invariant

Public list, search, archive and detail routes read the version referenced by published_version_number. A correction draft can increase current_version_number and change the mutable working fields without changing the public version pointer. The public reader therefore continues to see the last published version until the replacement clears the editorial gates and is explicitly published.

Unpublished and retracted article bodies are excluded. Their old slugs can return a safe public notice at /api/news/public-notice/{slug}; the notice contains no internal reason or reviewer notes. Drafts, submitted items, scheduled-but-not-yet-published stories and rejected corrections do not appear in search or archive counts. A correction that has been published exposes a standard correction notice with a timestamp on the article page.

## Public tags and topic discovery

The tag directory is built from `GET /api/news/tags`. The API joins tags to article versions and returns a tag only when it is attached to the version currently selected by `NewsArticle.published_version_number` for a public article state with a publication timestamp. A tag used only by a draft, an unpublished article or a superseded version is not exposed by the public directory.

- `/tags` renders the server-fetched public tag directory.
- `/tag/{slug}` resolves a public tag, emits canonical/Open Graph/Twitter metadata and uses the existing public search browser with the tag filter preselected.
- Article pages and public search results link each tag to its topic page.
- The primary navigation links to `/tags`.
- `sitemap.xml` includes the directory and all tag landing pages returned by the public tag API; `robots.txt` permits these public routes.
- The search API returns the tags attached to each matched published version. Draft and historical versions are not used to construct public tag pages.

The directory does not currently expose hit counts or a popularity ranking; tags are listed alphabetically by the API.

## Public reporting timeline

`GET /api/news/{slug}/timeline` provides a reader-facing sequence of selected publication lifecycle milestones:
- `published`: initial public release or a later republication.
- `correction_published`: a reviewed correction version became the current public version.
- `unpublished`: the story was removed from public access.
- `retracted`: the newsroom formally withdrew the story.

The API returns only a fixed public event label, a generic public message and the event timestamp. It intentionally does not serialize the event's internal `note`, `details_json`, actor IDs, reviewer identities or internal evidence. The endpoint is independent of the current article visibility so a withdrawn/retracted story can retain a public accountability timeline. It returns 404 when no public lifecycle events exist.

The reader renders the timeline on both a published article page and a public correction/withdrawal/retraction notice page. The timeline is not a full editorial audit log and does not expose draft creation, review decisions, source evidence, legal notes or scheduled publishing details.

## Related published stories

`GET /api/news/{slug}/related?limit=6` returns up to 12 related stories for a currently public article. The endpoint:
- Resolves the source article and its exact `published_version_number`; a draft, withdrawn or non-public source returns 404.
- Considers only public article states with a non-null current published-version pointer and publication timestamp.
- Joins each candidate to its exact current published version; superseded draft/review versions are never candidates.
- Uses shared tags as the strongest signal, followed by shared category and content type. The ranking is deterministic and uses publication date and article ID as tie-breakers.
- Excludes the source article and returns only public-safe search metadata (title, subtitle, summary, category, content type, current public tags, publication date and version number). Author email, staff IDs, sources and editorial notes are not returned.
- Is independent of AI providers and uses a bounded candidate set so reader pages remain available when AI is offline.

The news reader server-renders the related section only when the endpoint returns results. The cards link to published news pages and their public tag topics.

## UI behaviour

The search/browser component loads active categories, archive buckets, tags and the public reporter directory, then fetches paginated published results from the public API. Readers choose a journalist by display name/job title; the client submits only the public profile slug and never asks for an internal employee UUID. Private or inactive profiles cannot be used as author filters. The category name is resolved from the active category list using category_id. Month filtering remains disabled until a year is selected because the API requires the pair.

Search and archive are public and do not require a login. Administrative and draft routes remain behind the newsroom role guards. The public UI intentionally does not display author private contact details, tip data, sources marked private, reviewer identity or editorial notes.

## Current limitations

- Search uses case-insensitive SQL substring matching rather than a dedicated full-text index. Bounded typo suggestions are available for zero-result queries using a small vocabulary from recent published titles; they are suggestions only and never run an implicit corrected search. Language-aware stemming, transliteration, synonym expansion and multilingual morphology are not included.
- The RSS feed currently exposes the latest 100 published items. Sitemap reads compact public metadata in batches of 1,000.
- View counts, personalized feeds, subscriptions and paywalls are not implemented. Related stories, private bookmarks, moderated reader comments, reader notifications and the public tag directory are implemented.
- Advanced podcast/video playback, multilingual alternate links, social share images, popularity metrics and accessible long-form reading acceptance remain open. Canonical URLs, Open Graph metadata, NewsArticle JSON-LD, sitemap.xml, robots.txt and RSS 2.0 are implemented.
- Archive buckets are based on published_at in the database timezone (UTC); localized presentation is handled by the browser.


## Personal saved stories

Authenticated readers can save a currently public story to a private reading list:
- GET /api/account/saved-news lists the caller's saved public stories.
- GET /api/account/saved-news/{slug}/status returns whether the caller saved the story.
- POST /api/account/saved-news/{slug} saves the current public version (idempotent).
- DELETE /api/account/saved-news/{slug} removes the bookmark.

The storage key is the pair (user_id, article_id); the database enforces uniqueness. Saved rows are not public feed entries and are not exposed in search or sitemap. List responses resolve the article's published_version_number and return only public metadata; article body, author private details, tip data, editorial notes and review identities are not included.

A correction in review continues to resolve to the previous public version in the reader library. If a story is unpublished or retracted, it disappears from the public saved list even though the user's bookmark row can remain. The reader can remove the stale bookmark. User deletion cascades the saved rows. Every save/remove action creates an audit event.

The UI is available at /account/saved. The story reader shows a save control; guests are directed to sign in, and authenticated readers can save/unsave without exposing another user's list.
