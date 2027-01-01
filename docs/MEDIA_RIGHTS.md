# Media Rights and Asset Registry

## Purpose

This registry separates a media file from the article version that uses it. It records provenance, creator and rights holder, licence, permitted contexts, restrictions, attribution, evidence, expiry and independent review history.

## API

| Method | Path | Permission | Purpose |
|---|---|---|---|
| GET | `/api/media-assets` | `media.read` | List assets and filter by rights status/type. |
| POST | `/api/media-assets` | `media.manage` | Register a new asset; optionally attach it to the current editable article version. |
| POST | `/api/media-assets/upload` | `media.manage` | Upload JPEG/PNG/WebP/MP4/MP3/WAV/PDF with size/signature validation and ClamAV scanning. |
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

All supplied source, evidence, licence and external storage URLs must be HTTPS. The backend does not fetch caller-provided URLs, avoiding URL-based SSRF through this workflow. External HTTPS references are registered as metadata and are not fetched, scanned or hash-verified by this service.

Binary uploads support JPEG, PNG, WebP, MP4, MP3, WAV and PDF only. Uploads use bounded streaming (the configured default ceiling is 20 MiB), safe filenames, an extension/binary-signature allow-list, a private quarantine directory and a private object directory outside the web root. Images are decoded and re-encoded as WebP without carrying their original EXIF metadata. PDFs must have a matching `.pdf` suffix, a recognized `%PDF-` header and a trailing `%%EOF` marker; they are served only as `application/pdf` attachments, never inline. All uploaded formats are scanned through ClamAV, and upload fails closed when the scanner is unavailable or returns an invalid response. A SHA-256 digest and scan record are stored with the asset. Until rights are independently cleared and the exact asset is attached to the published story version, the content endpoint returns 404.

Microsoft Office/Word documents and arbitrary archives are not in the upload allow-list; register only externally hosted HTTPS references for unsupported formats until a dedicated document conversion/sandbox pipeline is available. Production S3-compatible storage, server-side encryption, backup/restore, malware-signature freshness monitoring and upload load testing remain deployment tasks.

The rights reviewer must verify the actual licence/evidence and the named rights holder. Automated validation enforces metadata completeness and policy rules; it cannot determine whether a source's legal claims are truthful or whether a particular use is lawful in every jurisdiction. Legal approval remains a human decision.
