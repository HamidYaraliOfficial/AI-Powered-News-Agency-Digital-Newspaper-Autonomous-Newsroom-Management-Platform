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
| section_editor | View the editorial queue and record editorial decisions after the fact-check gate passes |
| fact_checker | View the fact-check queue, inspect the reviewer dossier, and record claim/evidence findings |
| legal_reviewer | View sensitive/high-risk items after fact-check, inspect the dossier and record a legal clearance/hold/revision decision |
| editor_in_chief | Section-editor capabilities, set risk classification, and publish after all applicable gates pass |
| super_admin | Administrative access to all review queues and audit records; separation-of-duty checks still apply |

Role provisioning is deliberately not exposed through public registration. The first super administrator is created through the backend CLI command python -m app.admin_cli. A trusted operator can assign an existing account one of the supported staff roles using python -m app.role_cli. Supported roles include reporter, section_editor, editor_in_chief, fact_checker and legal_reviewer.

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

The reviewer dossier exposes the current story, version history, recorded source links, fact-check evidence, legal reviews and prior approval decisions. Fact-checkers use a dedicated queue and form to record a claim, evidence URL, source title and finding for the current version. Legal reviewers use a separate queue for sensitive/high-risk stories and record the legal area, written rationale and one of three decisions: cleared, revision required or hold. Super administrators also see the recent audit-event feed, including action, actor, resource, outcome, timestamp and non-sensitive metadata. Assignments are now available at /newsroom/assignments: section editors can search for stories and staff members qualified for a selected assignment type; individual staff members can view their own queue, update progress and inspect the append-oriented event history. Kanban/calendar layouts, full reassignments and a complete cross-domain audit timeline remain planned.

## Publishing flow

Only editor_in_chief and super_admin can use the initial publish operation. The server requires an approved state, an approval record and a verified fact-check tied to the current version. Sensitive/high-risk items also require a latest legal clearance. Author, fact-checker, legal reviewer (when required), editorial approver and publisher must be different identities. The public website resolves the published version pointer and never returns drafts through public news endpoints.

## Known limitations

- The workspace uses fixed workflow states, not configurable workflow definitions.
- The current role field is a single string; it is not the final multi-role RBAC/permission system.
- The API rejects author self-review, fact-checker self-approval, legal-reviewer self-approval and publisher identity reuse. These are initial single-role checks; configurable organization-specific dual-control policies and a full multi-role RBAC system remain required.
- Source records are attribution metadata only. Fact-check and legal review are implemented as independent version-bound human records. Automated evidence-quality scoring, image/video verification and automatic legal assessment are not implemented.
- News body content is plain text; media upload and rich-text content blocks remain planned.
- The draft editor/revision experience remains basic. Newsroom notifications, full staff directory/profile management and Kanban/calendar workload views remain planned.
- No production go-live should occur until PostgreSQL concurrency testing, full RBAC, configurable workflows, production runbooks, key rotation and operational security review are complete.


## Publication lifecycle controls

Editors and publishers can open the lifecycle list in the newsroom workspace to inspect published, scheduled, corrected, unpublished and retracted articles. The editor dossier shows the version-bound lifecycle timeline.

- An approved, not-yet-published version can be scheduled with a timezone-aware local datetime. The backend stores UTC.
- A scheduled article can be cancelled before the scheduler consumes it.
- A published article can be temporarily unpublished with a required reason.
- A correction starts a new version while the old public version remains visible. The new version must go through source attribution, fact-check, any required legal review, editorial approval and separate publication.
- A published article can be formally retracted with a required reason; it becomes unavailable to public list/detail routes and the event remains in the dossier.
- The scheduler is a separate Docker Compose service. It rechecks all current-version gates immediately before publishing.

The UI does not offer a bypass for the backend state machine. Role checks and publication constraints remain server-side.
