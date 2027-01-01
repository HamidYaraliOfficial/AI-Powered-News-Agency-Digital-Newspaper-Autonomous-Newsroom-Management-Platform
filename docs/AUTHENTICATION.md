# Authentication: Components, Request Flow and Token Handling

This document describes the current implementation in the repository. It distinguishes implemented controls from the remaining production-hardening work; it is not a security certification.

## 1. Components

| Component | Responsibility |
|---|---|
| `backend/app/auth.py` | Registration, login, MFA challenge, email verification, password reset, refresh, logout and session-management endpoints |
| `backend/app/security.py` | Argon2 password hashing, HS256 access JWTs, opaque refresh-token generation and SHA-256 refresh-token digests |
| `backend/app/mfa_service.py` | TOTP secrets, Fernet encryption, replay-protected counters, single-use recovery-code digests and signed login challenges |
| `backend/app/models.py` | User, RefreshSession, AuthActionToken, MFA challenge/recovery records and normalized RBAC persistence |
| `backend/app/dependencies.py` | Bearer JWT validation, active-session lookup, `require_roles` and `require_permissions` |
| `GET /api/auth/me/roles` | Returns only the authenticated caller's active normalized roles for multi-role client authorization |
| `backend/app/rbac_service.py` and `backend/app/rbac.py` | Active-role/permission evaluation, role assignment and administration |
| `backend/app/rate_limit.py` | Redis-backed request counters; production fails closed when Redis is unavailable |
| `backend/app/config.py` | Environment configuration and Production startup validation |
| `frontend/lib/api.ts` | Credentialed API requests and in-memory Access Token handling |
| `frontend/components/auth-form.tsx` | Registration, login and MFA challenge UI |
| `frontend/components/session-manager.tsx` | Current-user session listing and revocation UI |

## 2. Registration

1. The browser sends email and password to `POST /api/auth/register`.
2. The Pydantic request schema validates the input; the password boundary is 12–128 characters.
3. The backend trims and lowercases the email and checks uniqueness.
4. `hash_password` stores an Argon2 hash; plaintext passwords are not persisted.
5. The user receives the low-privilege `reader` role. When the normalized role catalogue is present, a corresponding `UserRole` assignment is also created.
6. Registration does not grant newsroom or administrative privileges.
7. When email verification is required or SMTP is configured, the backend creates a one-time email-verification token and sends a link. The token lifetime is 24 hours.

The Production configuration requires `REQUIRE_EMAIL_VERIFICATION=true`, `SMTP_HOST`, `SMTP_FROM_EMAIL` and an HTTPS `PUBLIC_APP_URL`. Elevated staff roles are granted through trusted administrative provisioning, not public registration. The interactive first-admin command is `PYTHONPATH=backend python -m app.admin_cli`; the trusted role command is `PYTHONPATH=backend python -m app.role_cli`. The latter cannot grant or alter `super_admin`.

## 3. Login and MFA

### Password login

1. The browser submits credentials to `POST /api/auth/login`.
2. The backend normalizes the email, applies request throttling, loads the user and verifies the submitted password against the Argon2 hash.
3. Invalid credentials, inactive users and active account lockouts use the same generic credential response: `401 Invalid email or password`.
4. The backend performs one Argon2 verification for every credential attempt. If the email is unknown or the account is currently locked, it verifies against a random process-local dummy Argon2 hash rather than skipping the expensive hash operation or checking the real password while locked. The random dummy hash is generated at process startup and is never persisted or logged.
5. The account row is locked during password verification so concurrent API workers update the persistent failed-attempt counter serially.
6. Five consecutive failures trigger a 5-minute lock. Each additional block of five failed attempts escalates the lock to 15 and then 60 minutes (maximum). The counter resets after a successful password check or after a 30-minute quiet period.
7. Attempts made while an account is locked do not extend the active lock. Successful password reset also clears the lockout state and revokes existing sessions.
8. Lockout/failure audit events correlate an HMAC account fingerprint and an HMAC client-IP fingerprint; raw email addresses, passwords and IP addresses are not written to the audit metadata.
9. The request throttle is an independent layer. It may return `429 Too Many Requests` with `Retry-After` when the caller crosses the IP or account/client rate window; this is separate from the generic credential response.
10. When `REQUIRE_EMAIL_VERIFICATION` is enabled, unverified users are denied.
5. For users without MFA, the backend creates a refresh-session record and an Access JWT.
6. For users with MFA, the backend returns a short-lived signed MFA challenge instead. No authenticated refresh session or Access JWT is issued until the second factor succeeds.

### MFA login

- The challenge expires after five minutes, is stored server-side, is single-use and is locked after five failed attempts.
- The user submits the challenge and either a six-digit TOTP code or an unused recovery code to `POST /api/auth/login/mfa`.
- TOTP counters must advance beyond the last accepted counter; a previously accepted time-step code is rejected.
- Recovery codes are high-entropy, returned only at generation time, and stored as HMAC-SHA-256 digests. A recovery code is atomically consumed once.
- Successful second-factor verification creates the refresh session and Access JWT.

### MFA enrollment and recovery

- `POST /api/auth/mfa/setup` requires an authenticated user and a fresh password check. A pending secret is encrypted and expires after ten minutes.
- The raw TOTP secret and provisioning URI are returned only during setup so the user can enrol an authenticator application.
- `POST /api/auth/mfa/enable` requires the password and a valid TOTP proof. Ten recovery codes are returned once.
- Recovery-code regeneration invalidates the previous codes and requires fresh authentication proof.
- `POST /api/auth/mfa/disable` requires password plus fresh TOTP and revokes all active sessions.

## 4. Access-token validation and authorization

The Access JWT includes:

- `sub`: user identifier;
- `sid`: refresh-session identifier;
- `jti`: unique token identifier;
- `iss` and `aud`: configured issuer and audience;
- `iat`, `nbf`, and `exp`: issue, activation and expiry timestamps;
- `typ=access`: token-purpose discriminator.

`decode_access_token` pins the accepted algorithm to HS256 and validates signature, issuer, audience, required claims, expiry and token type. `get_current_user` then loads the `RefreshSession` referenced by `sid`; missing, revoked, expired or user-mismatched sessions are rejected. The user record must still exist and be active.

Authentication and authorization are separate. A valid Access JWT establishes the user identity; it does not itself grant editorial privileges. Route dependencies use `require_roles(...)` and `require_permissions(...)` to enforce role or permission requirements in the backend. The repository has normalized `roles`, `permissions`, `role_permissions` and `user_roles` tables, role expiry/revocation and an administrative RBAC manager. However, the roadmap still tracks migration of every domain endpoint to fine-grained permissions and object/section-level scope checks. Do not assume every domain route has completed that migration.

The authenticated caller can retrieve their own active role slugs through `GET /api/auth/me/roles`. This endpoint returns no other user's data and lets multi-role clients make UI decisions using the same normalized active-role semantics as backend dependencies. The AI Control Center uses this endpoint so a user with `super_admin` as a secondary active role is not incorrectly hidden by the legacy primary-role field.

## 5. Refresh-token rotation and replay handling

1. The browser sends the opaque refresh cookie to `POST /api/auth/refresh`.
2. It also reads the separate CSRF cookie and echoes its value in `X-CSRF-Token`.
3. The backend compares the CSRF cookie and header using constant-time comparison.
4. The backend hashes the presented refresh value with SHA-256 and finds the session row under a database row lock.
5. An active, unexpired session is revoked and linked to a newly created replacement in the same `family_id`.
6. The replacement token is sent in a renewed HttpOnly cookie; only the token digest is persisted.
7. If a previously revoked token is presented again, all still-active sessions in that token family are revoked and the request is denied.

The frontend coalesces simultaneous refresh calls within one JavaScript runtime and uses the browser Web Locks API (`newsroom-auth-session-rotation`) to serialize refresh and logout operations across same-origin tabs when Web Locks are available. The lock is acquired before the CSRF cookie is read, so a waiting tab sends the newly rotated cookie rather than the single-use token that preceded it. Browsers without Web Locks retain only the in-runtime promise protection; multi-tab rotation remains unsupported there. Devices and separate browser profiles do not share the lock. Cross-tab browser E2E and database-level concurrent rotation must still be validated against PostgreSQL before Production acceptance.

## 6. Logout and session management

- `POST /api/auth/logout` requires the CSRF double-submit check, revokes the matching refresh session when present and clears both authentication cookies.
- Since every authenticated request checks the session row, the Access JWT tied to a revoked session is rejected even if its JWT expiry time has not elapsed.
- `GET /api/auth/sessions` lists the current user's most recent sessions (up to 100).
- `DELETE /api/auth/sessions/{session_id}` revokes only a session belonging to the authenticated user; another user's session is returned as not found.
- `POST /api/auth/sessions/revoke-all` revokes all active sessions owned by the authenticated user.
- Password reset and MFA disable also revoke active sessions.

## 7. Credential and token storage

| Item | Implementation |
|---|---|
| Password | Argon2 hash only; never returned by the API |
| Access token | Signed JWT in response JSON; held in a module-level JavaScript variable, not localStorage/sessionStorage |
| Refresh token | Random opaque token in an HttpOnly cookie scoped to `/api/auth`; not exposed to JavaScript or JSON |
| Refresh database value | SHA-256 digest plus family, expiry, revocation and replacement metadata |
| CSRF token | Separate random, JavaScript-readable cookie scoped to `/`; not an authentication credential |
| Email verification / reset tokens | Random, expiring, purpose-bound, one-time tokens; SHA-256 digest persisted |
| TOTP secret | Fernet-encrypted at rest using `MFA_ENCRYPTION_KEY` |
| Recovery codes | HMAC-SHA-256 digests; raw codes returned once |
| JWT signing secret | `JWT_SECRET_KEY`; shared by API instances and never committed |

The refresh cookie is configured with `HttpOnly`, the configured `SameSite` policy and `COOKIE_SECURE`; its path is `/api/auth`. The CSRF cookie is not HttpOnly because the browser client must copy it into the request header. Production requires secure cookies and HTTPS. CORS is credential-enabled but must use explicit trusted origins.

## 8. Email verification, password reset and throttling

- Email verification uses a 24-hour token. Resending invalidates prior unconsumed tokens for the same user and purpose.
- Password-reset tokens expire after 30 minutes and are consumed once. The password-reset request is designed to avoid account-existence disclosure.
- Login throttling includes an IP limit and an account-identity fingerprint combined with the client fingerprint; the login identity key is therefore not a global per-account lockout.
- Production request throttling permits 20 login requests per IP and 5 requests per HMAC account/IP identity per 15 minutes. MFA login permits 10 requests per 15 minutes per client. Registration permits 10 attempts per hour per client.
- Account lockout threshold and quiet-period reset are configurable through `AUTH_LOGIN_LOCKOUT_THRESHOLD` (default 5) and `AUTH_LOGIN_FAILURE_RESET_MINUTES` (default 30). Lock state is stored in the user row, not in Redis.
- Separately, each active account has a database-persisted progressive lockout counter. Five consecutive password failures trigger a 5-minute lock; each additional block of five failures escalates to 15 and then 60 minutes. The failure counter resets after a successful password login or a 30-minute quiet period. Attempts against an already locked account do not extend the active lock.
- Lockout, failed-login and blocked-login audit events store HMAC fingerprints for account and client correlation; raw email addresses, passwords and raw IP addresses are not included. The credential-validation path returns the same generic `401` response for locked, unknown, inactive and invalid-password accounts; independent IP/account request throttling can still return `429` with `Retry-After` when its separate window is exceeded.
- Redis is mandatory in Production for distributed request throttling. If Redis is unavailable, rate-limited endpoints fail closed with `503`; local in-process counters are only a non-production fallback. The account lock state itself is persisted in PostgreSQL and is independent of Redis.

## 9. Production configuration

Set the following outside source control:

- `APP_ENV=production`
- a unique high-entropy `JWT_SECRET_KEY` (at least 48 characters);
- `COOKIE_SECURE=true` and HTTPS at the ingress;
- an explicit `CORS_ORIGINS` allowlist;
- managed PostgreSQL and Redis;
- `REQUIRE_EMAIL_VERIFICATION=true`, SMTP host/from address and HTTPS `PUBLIC_APP_URL`;
- separate valid Fernet keys for MFA, tips, AI provider credentials, AI task data, newsletter PII and reader-feedback PII.

Never use the development values in `.env.example` for Production. Do not put secrets in frontend environment variables, client bundles, logs, prompts or Git history.


## 10. Staff invitations and newsroom identity lifecycle

Public registration remains reader-only. Privileged newsroom roles are provisioned through a super-administrator workflow; the invitation endpoint does not accept `reader` or `super_admin`.

### Invitation issuance

- `POST /api/admin/staff-invitations` requires an active `super_admin` role.
- The allowlisted roles are `reporter`, `section_editor`, `fact_checker`, `legal_reviewer` and `editor_in_chief`.
- The request includes an email, role and expiry between 1 and 30 days (default 7).
- If the email already belongs to an account, issuance returns HTTP 409. An existing user must sign in and have roles assigned through the RBAC manager; an invitation is never used to attach privileges to an existing identity.
- A cryptographically random, single-use token is emailed. Only its SHA-256 digest is stored in `staff_invitations`; the raw token is not returned in JSON, written to the audit log or stored in the database.
- A newer invitation for the same email revokes any older, active, unexpired invitation before creating the replacement.
- `GET /api/admin/staff-invitations` lists the latest 100 invitations, and `POST /api/admin/staff-invitations/{id}/revoke` revokes a pending invitation with a required reason. All privileged lifecycle events are audited.

### Delivery certainty

The invitation record is committed before SMTP is called. The API reports one of four delivery states:
- `sent`: SMTP accepted the message.
- `failed`: the email service determined that submission did not occur.
- `unknown`: a network/SMTP failure happened after submission may have begun, so delivery cannot be asserted either way.
- `sending`: the process stopped before a delivery result was recorded.

The system does not automatically retry an `unknown` delivery, to avoid sending duplicate invitations after an ambiguous SMTP timeout. An administrator can revoke the record and issue a new invitation after checking the mail provider. No SMTP account or provider credential is fabricated; production SMTP must be configured by the operator.

### Acceptance

- Public acceptance: `POST /api/auth/staff-invitations/accept`; browser page: `/staff-invite?token=...`.
- The token is hashed and looked up under a database row lock. Expired, revoked, missing and already accepted tokens are rejected with a generic invalid-invitation response.
- Acceptance creates a new active account with an Argon2 password hash, the invited role as its initial role, and a normalized `user_roles` assignment. The invitation is consumed in the same transaction.
- The invited email is marked verified because acceptance requires possession of the email-delivered one-time link.
- The endpoint does not issue an Access JWT, refresh cookie or authenticated session. The new staff member signs in through the normal login flow.
- If an account for the email already exists by acceptance time, the endpoint returns HTTP 409 and requires an administrator to use the RBAC workflow instead.
- Invitation creation/acceptance is rate-limited; invite tokens are single-use and expiry is timezone-aware.

### Security boundary

Only a super administrator can issue, list or revoke staff invitations. An invitation cannot assign `super_admin`, and an existing account cannot use an invitation to upgrade its privileges. These controls are enforced in the backend; the frontend visibility rules are not the authorization boundary.


## 11. Remaining security work

The current authentication foundation is substantial, but the following items remain open in the implementation ledger:

- external alert routing, bot/challenge controls, lockout-rate SLOs and incident-response thresholds;
- complete fine-grained permission migration and object/section-level access tests for every domain endpoint;
- complete security-sensitive audit coverage;
- managed secret storage, encryption/signing key rotation and recovery procedures;
- cross-tab refresh coordination and PostgreSQL session-rotation concurrency tests;
- browser end-to-end, accessibility and independent penetration testing.

The implementation should not be described as Production-certified until these checks and operational controls are completed.
