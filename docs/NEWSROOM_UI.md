# Newsroom Web Workspace

## Route and access

The account-session manager is available at /account/security. Users can inspect active sessions and revoke a single session or all sessions; revocation is enforced by the API on subsequent authenticated requests.

The internal workspace is served at /newsroom. The public tip intake form and tracking page are available at /submit-tip. It uses the same FastAPI authentication and news APIs as the public newspaper. The browser attempts to restore the session using the HttpOnly refresh cookie and CSRF double-submit header. The access JWT remains in frontend module memory and is not written to localStorage or sessionStorage.

The route checks the authenticated account's role before showing operations. Backend authorization remains authoritative; hiding a button does not grant or replace permission.

## Role capabilities in the initial slice

| Role | Workspace capabilities |
|---|---|
| reader | Cannot enter newsroom operations |
| reporter | Create a news draft, add a source record, submit it, and view own records |
| section_editor | Reporter capabilities plus view Submitted/Approved queues and record editorial decisions |
| editor_in_chief | Section editor capabilities plus publish approved current versions |
| super_admin | All capabilities in the initial slice |

Role provisioning is deliberately not exposed through public registration. The first super administrator is created through the backend CLI command python -m app.admin_cli. A trusted operator can assign an existing account one of the supported staff roles using python -m app.role_cli.

## Reporter flow

1. Open /newsroom and authenticate at /login.
2. Select the new-story action.
3. Enter a lowercase ASCII slug, headline, optional subtitle, summary and story body.
4. Add a source title and HTTP(S) URL.
5. Submit the form. The browser creates the draft, records the source, then submits the story.
6. Review the story status in the My Workspace list.

The server requires at least one source record before the submission transition. If source creation or submission fails after the draft is created, the draft remains visible in My Workspace and can be investigated. A recorded source URL is not itself proof of factual accuracy.

## Editor flow

1. An account with section_editor, editor_in_chief or super_admin opens the editorial queue.
2. The editor reviews the available headline and summary.
3. The editor can approve, request revision, or reject.
4. The decision is stored against the exact current version.

The reviewer dossier now exposes the current story, version history, recorded source links and prior approval decisions to editor roles. Super administrators also see the recent audit-event feed, including action, actor, resource, outcome, timestamp and non-sensitive metadata. The first version still does not include a full rich-text editing experience, inline comments, independent fact-checking form, legal review interface, review assignment, or a full audit timeline.

## Publishing flow

Only editor_in_chief and super_admin can use the initial publish operation. The server requires an approved state and an approval record tied to the current version. The public website resolves the published version pointer and never returns drafts through public news endpoints.

## Known limitations

- The workspace uses fixed workflow states, not configurable workflow definitions.
- The current role field is a single string; it is not the final multi-role RBAC/permission system.
- The API rejects self-approval even when the author has an editor role. A distinct section-editor identity must record the approval; an editor-in-chief or super-admin identity publishes. Broader dual-control policies and risk-specific approval matrices are still required before production.
- Source records are attribution metadata only. Independent fact-checking, evidence quality scoring, image/video verification and legal/privacy review are not implemented.
- News body content is plain text; media upload and rich-text content blocks remain planned.
- Draft update/revision interface, newsroom notifications, assignment ownership and staff directory remain planned.
- No production go-live should occur until rate limiting, MFA, audit trails, migration runbooks, PostgreSQL concurrency testing and operational security review are complete.
