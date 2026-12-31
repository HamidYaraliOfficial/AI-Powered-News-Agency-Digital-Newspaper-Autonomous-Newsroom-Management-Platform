# Authentication: Components, Request Flow and Token Handling

## Current scope

The initial authentication slice is implemented in backend/app/. The repository started without application code: it contained only the project README and license. Therefore, the description below documents the new implementation, not a pre-existing mechanism.

## Components

| Component | Responsibility |
|---|---|
| app/auth.py | Registration, login, refresh, logout and current-profile endpoints |
| app/security.py | Argon2 password hashing, JWT creation/validation and refresh-token digesting |
| app/mfa_service.py | TOTP secret encryption, provisioning URIs, replay-protected counters, recovery-code digests and single-use MFA challenges |
| app/models.py | User and refresh-session persistence |
| app/database.py | SQLAlchemy engine and request-scoped database sessions |
| app/dependencies.py | Bearer-token validation, active-session lookup and role guard |
| app/config.py | Environment-based signing, expiry, cookie and CORS settings |
| app/schemas.py | Validated request/response contracts |

## Registration flow

1. The client sends an email and password to POST /api/auth/register.
2. Pydantic validates the email and enforces a 12–128 character password boundary.
3. The service normalizes the email to lowercase and checks uniqueness.
4. The password is hashed using Argon2; plaintext is never stored.
5. The user is persisted with the low-privilege reader role.
6. Registration does not automatically grant newsroom privileges.

Email verification is implemented through expiring, one-time tokens delivered by configured SMTP. Staff invitations are not implemented yet. The initial super_admin can be created through the interactive backend command PYTHONPATH=backend python -m app.admin_cli; it prompts for credentials and refuses to overwrite an existing account. An already registered account can receive a newsroom role through PYTHONPATH=backend python -m app.role_cli from a trusted server shell. That command cannot grant or change super_admin.

## Login flow

1. The client sends credentials to POST /api/auth/login over HTTPS in production.
2. The API looks up the normalized email and verifies the submitted password against the stored Argon2 hash.
3. Invalid credentials produce a generic authentication error. If email verification is enforced, an unverified account is denied.
4. Accounts without MFA proceed to create a refresh session and access JWT.
5. Accounts with MFA receive a five-minute signed mfa_challenge token. No access JWT or new refresh cookie is issued at this stage.
6. The browser submits the challenge token and a TOTP or unused recovery code to POST /api/auth/login/mfa.
7. The challenge record is locked and checked for ownership, expiry, consumption and failed-attempt limits. A TOTP counter must be newer than the last accepted counter; a recovery-code digest is atomically consumed once.
8. Only after successful second-factor verification does the API create the refresh session and short-lived access JWT.
9. The access JWT is returned in the JSON body. The refresh token is set only as an HttpOnly, SameSite cookie scoped to /api/auth.
10. A separate random CSRF value is set in a readable cookie for the double-submit check used by refresh and logout.

## MFA enrollment and recovery

- The user opens /account/mfa and re-authenticates with the current password to start enrollment.
- The API generates a TOTP secret and stores only its Fernet-encrypted pending form. The pending enrollment expires after ten minutes.
- The secret and otpauth provisioning URI are returned only to the authenticated user during setup. The user must submit a valid six-digit TOTP with the current password before MFA is enabled.
- Ten high-entropy recovery codes are returned once. Only keyed SHA-256 digests are stored; each recovery code is consumed once and cannot be displayed again.
- MFA secrets require the separate MFA_ENCRYPTION_KEY. Production startup rejects missing or invalid values. This key must be managed separately from TIP_PII_ENCRYPTION_KEY.
- Accepted TOTP counters are stored per user. Reusing the same time-step code is rejected. Login challenges expire after five minutes, are single-use, and are locked after five failed attempts.
- Recovery-code regeneration requires the password and a fresh TOTP; previous codes are invalidated. Disabling MFA requires password plus fresh TOTP and revokes all active sessions.

## Authenticated request flow

1. The browser sends Authorization: Bearer <access-token>.
2. get_current_user pins validation to HS256 and checks JWT signature, issuer, audience, required claims, expiry and token type.
3. The dependency loads the referenced refresh session (sid) and rejects missing, revoked or expired sessions.
4. The user record is loaded and must still be active.
5. Route-specific role checks can be added with require_roles(...); every sensitive route must enforce authorization on the server.

The database session lookup makes logout and refresh-family revocation take effect for subsequent authenticated requests, rather than waiting only for JWT expiry.

## Refresh and rotation flow

1. The browser sends the HttpOnly refresh cookie and echoes the CSRF cookie value in X-CSRF-Token.
2. The API compares the header and cookie using constant-time comparison.
3. The API hashes the opaque refresh value and looks up the matching session row under a database row lock.
4. An active, unexpired token is marked revoked and linked to its replacement.
5. A new opaque refresh token is generated in the same family; only its digest is stored.
6. A new access JWT is issued and both cookies are renewed.
7. Reuse of an already-revoked token revokes every still-active session in that token family and requires the user to authenticate again.

The database transaction is important: the old token must not remain usable after the replacement is committed.

## Logout flow

POST /api/auth/logout requires the CSRF double-submit check. The API hashes the refresh cookie, revokes its session when present, then clears both cookies. The access JWT also stops working because every authenticated request verifies that its session remains active.

## Credential and token storage

- Passwords: Argon2 hashes only; never logged or returned.
- Access token: signed JWT returned in response JSON; short lifetime (10 minutes by default). Browser code should keep it in memory, not localStorage or sessionStorage.
- Refresh token: random opaque value in an HttpOnly cookie; never returned in JSON; never stored in plaintext in the database.
- Refresh database value: SHA-256 digest, session family, expiry, revocation timestamp and replacement link.
- CSRF token: separate random, JavaScript-readable cookie scoped to `/`, echoed in `X-CSRF-Token` for refresh/logout; it contains no authentication credential.
- Signing secret: environment variable JWT_SECRET_KEY; never commit it. Production startup rejects a short signing secret.
- Provider API keys: not yet implemented. Future credentials must be encrypted server-side and must never reach frontend code, logs or agent prompts.

## Configuration

See .env.example. Production deployment must set:

- APP_ENV=production
- a unique high-entropy JWT_SECRET_KEY
- COOKIE_SECURE=true
- HTTPS at the ingress/reverse proxy
- a trusted CORS_ORIGINS list
- a managed PostgreSQL database and migration process

Do not use the example development secret or local database configuration in production.

## Important limitations before production

This first slice is not a complete identity platform. Still required:

- formal staff invitation and identity lifecycle management;
- account lockout policy, broader abuse detection and bot controls;
- full RBAC, permission registry and object-level access controls;
- complete audit coverage for every security-sensitive operation;
- encryption-key rotation, recovery and managed secret storage;
- database migration and concurrency tests against PostgreSQL, including simultaneous TOTP challenges and refresh-token rotation.

The current role field is a starter guard, not the final newsroom authorization matrix. Do not treat this implementation as a security certification.
