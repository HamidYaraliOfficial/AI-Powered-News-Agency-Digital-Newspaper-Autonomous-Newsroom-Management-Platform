# Role-Based Access Control (RBAC)

## Scope

The initial single \`users.role\` field has been retained as the user's primary-role compatibility field. The normalized RBAC schema now supports multiple active role assignments, centrally defined roles/permissions, assignment expiry and revocation timestamps.

This is a first RBAC implementation. It does not yet support tenant/organization scopes, custom role creation, conditional resource policies, delegated administration or approval workflows for privileged role grants.

## Data model

| Table | Responsibility |
|---|---|
| roles | Role catalog, slug, display name, system marker and active state |
| permissions | Permission catalog with resource/action identifiers |
| role_permissions | Many-to-many role-to-permission assignments |
| user_roles | User-to-role assignments, grant actor, expiry and revocation timestamp |

Alembic revision \`0015_normalized_rbac\` creates the tables, seeds the system role/permission catalog, maps built-in permissions to roles and backfills each existing user's legacy primary role into \`user_roles\`.

The registration endpoint assigns the \`reader\` role. It cannot grant newsroom or administrative privileges. The trusted local role CLI synchronizes the primary role and normalized assignment and emits an audit event. Initial super-admin bootstrap assigns both the legacy primary field and normalized \`super_admin\` role.

## Built-in roles

| Role | Intended responsibilities |
|---|---|
| reader | Read public stories and submit public tips |
| reporter | Create/edit own drafts, submit content and use supervised AI |
| section_editor | Review newsroom submissions and manage initial tip workflow |
| fact_checker | Record independent fact-check evidence |
| legal_reviewer | Record independent legal review decisions |
| editor_in_chief | Editorial decision, risk classification and publication lifecycle |
| super_admin | Platform administration and role management |

A user may have multiple roles. The \`primary_role\` field is retained for compatibility and display; authorization uses active normalized role assignments when present.

## Built-in permission catalog

The seeded permission slugs are:

- News: \`news.read\`, \`news.create\`, \`news.edit_own\`, \`news.edit_any\`, \`news.submit\`, \`news.review\`, \`news.publish\`, \`news.schedule\`, \`news.unpublish\`, \`news.retract\`, \`news.correct\`, \`news.risk_assess\`, \`news.fact_check\`, \`news.legal_review\`.
- Tips: \`tips.submit\`, \`tips.queue\`, \`tips.view_private\`, \`tips.manage\`.
- AI: \`ai.use\`, \`ai.manage\`.
- Administration: \`users.roles.manage\`, \`audit.read\`, \`categories.manage\`.

Role-to-permission mappings are seeded by migration and can be evaluated through \`active_permission_slugs\`. The API includes a \`require_permissions(...)\` dependency for routes that need explicit permission checks. Existing route-specific role guards remain in place while domain endpoints are migrated incrementally; object ownership, editorial version gates and separation-of-duty checks remain independently enforced.

## Assignment administration

Only an active \`super_admin\` may access the RBAC administration endpoints.

| Method | Path | Purpose |
|---|---|---|
| GET | /api/admin/rbac/roles | List role catalog and granted permissions |
| GET | /api/admin/rbac/users?query=... | Search accounts by email fragment (min 3 characters) |
| GET | /api/admin/rbac/users/{id}/roles | Inspect assignment records including expired/revoked entries |
| PUT | /api/admin/rbac/users/{id}/roles | Replace active role assignments, set primary role and optional expiry |

The \`PUT\` request requires:
- a non-empty list of unique active role slugs;
- a primary role included in that list;
- an optional timezone-aware expiry timestamp in the future.

Removed assignments are soft-revoked rather than deleted. Regranting a role reactivates its existing assignment record and updates grant metadata; audit events record the before/after role set. This preserves current assignment state, while the audit event stream is the append-oriented record of each grant/revoke cycle. The API prevents removal of the last normalized active super administrator and prevents a super administrator from demoting their own primary administrative role.

The web manager is available at \`/admin/rbac\`. A super administrator can search an account, inspect current/history assignments, select multiple roles, choose a primary role, set an optional expiry and save.


## Staff invitations

The separate invitation workflow provisions a new newsroom identity; it does not replace the RBAC manager and cannot attach privileges to an existing account.

| Method | Path | Access | Purpose |
|---|---|---|---|
| POST | `/api/admin/staff-invitations` | `super_admin` | Create and email a time-limited invitation |
| GET | `/api/admin/staff-invitations` | `super_admin` | List the latest 100 invitation records and delivery state |
| POST | `/api/admin/staff-invitations/{id}/revoke` | `super_admin` | Revoke a pending invitation with a reason |
| POST | `/api/auth/staff-invitations/accept` | Public, one-time token | Create a new staff account and normalized role assignment |

Allowed invitation roles: `reporter`, `section_editor`, `fact_checker`, `legal_reviewer`, `editor_in_chief`. The invitation API rejects `super_admin` and `reader`; the first super administrator must still be provisioned through the trusted bootstrap command.

Security properties:
- Public registration continues to assign only `reader`.
- Invitations to an email that already has an account return HTTP 409. Existing users must sign in and use the RBAC manager for role assignment.
- Raw invitation tokens are sent only by email. The database stores a SHA-256 digest, never the raw token. Tokens are random, single-use, time-limited and checked under a row lock.
- A newer invitation for the same address revokes any older active invitation.
- Acceptance creates the invited account, sets the initial primary role and creates the normalized `user_roles` assignment in the same transaction. The invited email is marked verified because the recipient must possess the email-delivered token.
- Acceptance does not issue a session or log the user in automatically. The new staff member signs in through the standard authentication flow.
- SMTP delivery certainty is recorded as `sent`, `failed` or `unknown`. An ambiguous post-submission result is never automatically retried; the administrator must inspect delivery and revoke/reissue if needed.
- Creation, supersession, delivery updates, revocation and acceptance are audit logged. Rate limits apply to issuance and public acceptance.

The administrator workspace is `/admin/staff-invitations`; recipients accept invitations at `/staff-invite`. Backend authorization remains authoritative.


## Authorization behaviour

- \`active_role_slugs\` returns active, non-expired and non-revoked role assignments, limited to active roles.
- During migration compatibility, the legacy primary role is used as fallback only when no normalized assignment exists for that exact role. An expired/revoked normalized assignment cannot be re-enabled by the legacy column.
- \`require_roles(...)\` checks the active role set.
- \`active_permission_slugs\` resolves the permissions granted by active roles.
- \`require_permissions(...)\` requires every named permission; super_admin bypasses the permission subset check.
- Sensitive workflows continue to enforce ownership, version binding, reviewer independence, active status and publication gates.

## Security and operations

- Never grant \`super_admin\` through public registration or the generic staff role CLI.
- Use the administrator RBAC API to grant multiple roles and optional expiry.
- Keep the last super administrator active. The server blocks its removal.
- Review role assignment audit events after privileged changes.
- Avoid granting overlapping author/reviewer/publisher roles to the same person for the same story; publication checks enforce separation of duties even when a user holds several roles.

## Remaining work

- Migrate every domain endpoint from broad role lists to explicit permission checks and resource/object scopes.
- Add organization/team scopes and per-section access boundaries.
- Add custom roles and administrator-managed role-permission editing with immutable change history.
- Add approval/dual-control for privileged role grants and high-impact permission changes.
- Add scheduled role expiry processing/notifications, periodic access reviews and break-glass access.
- Add richer admin search/pagination and exportable access-review reports.
