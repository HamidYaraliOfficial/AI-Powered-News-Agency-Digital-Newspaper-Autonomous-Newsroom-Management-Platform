# Media Rights and Asset Registry

## Purpose

This registry separates a media file from the article version that uses it. It records provenance, creator and rights holder, licence, permitted contexts, restrictions, attribution, evidence, expiry and independent review history.

## API

| Method | Path | Permission | Purpose |
|---|---|---|---|
| GET | `/api/media-assets` | `media.read` | List assets and filter by rights status/type. |
| POST | `/api/media-assets` | `media.manage` | Register a new asset; optionally attach it to the current editable article version. |
| POST | `/api/media-assets/{id}/attachments` | `media.manage` | Attach an existing asset to a specific editable news version. |
| PATCH | `/api/media-assets/{id}` | `media.manage` | Update metadata. Rights-relevant changes reset review status to pending. |
| POST | `/api/media-assets/{id}/review` | `media.review` | Clear, restrict, dispute or reject the licence. |
| DELETE | `/api/media-assets/{id}` | `media.manage` | Soft-deactivate an asset and suppress public display. |

The browser administration page is `/admin/media-rights`. A separate `media.review` permission is held by legal reviewers, editors-in-chief and super administrators; section editors can register and attach but cannot clear rights.

## Publication rules

- Every attachment is bound to the exact `news_versions(article_id, version_number)` tuple.
- The publication gate checks the current version's attachments. All attached items must be active, cleared, within their rights term and permitted for the exact usage context.
- Unknown and all-rights-reserved licences cannot be marked cleared.
- CC BY variants requiring attribution must include attribution text; custom licences require a licence URL.
- CC BY-NC and CC BY-NC-SA assets are blocked for web/print/social/newsletter/broadcast use.
- The public DTO emits only cleared, active, unexpired `web` assets, with a limited attribution/display shape. Evidence URLs and internal review notes are not exposed.
- Editing rights-relevant metadata invalidates the previous clearance. The asset must be reviewed again.
- Visual assets attached to a story require alternative text.

## Security and operations

All supplied source, evidence, licence and storage URLs must be HTTPS. The backend does not fetch caller-provided URLs, avoiding URL-based SSRF through this workflow. The feature registers a URL; it does not yet upload, transcode, malware-scan, hash-verify or probe the referenced file. Those storage/ingestion controls remain a deployment integration requirement.

The rights reviewer must verify the actual licence/evidence and the named rights holder. Automated validation enforces metadata completeness and policy rules; it cannot determine whether a source's legal claims are truthful or whether a particular use is lawful in every jurisdiction. Legal approval remains a human decision.
