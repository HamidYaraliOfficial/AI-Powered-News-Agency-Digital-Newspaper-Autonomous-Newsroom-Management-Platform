# Authentication: Components, Request Flow and Token Handling

## Current scope

The initial authentication slice is implemented in backend/app/. The repository started without application code: it contained only the project README and license. Therefore, the description below documents the new implementation, not a pre-existing mechanism.

## Components

| Component | Responsibility |
|---|---|
| app/auth.py | Registration, login, refresh, logout and current-profile endpoints |
| app/security.py | Argon2 password hashing, JWT creation/validation and refresh-token digesting |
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

Email verification and staff invitation workflows are not implemented yet. The initial super_admin can be created through the interactive backend command PYTHONPATH=backend python -m app.admin_cli; it prompts for credentials and refuses to overwrite an existing account. An already registered account can receive a newsroom role through PYTHONPATH=backend python -m app.role_cli from a trusted server shell. That command cannot grant or change super_admin.

## Login flow

1. The client sends credentials to POST /api/auth/login over HTTPS in production.
2. The API looks up the normalized email and verifies the submitted password against the stored Argon2 hash.
3. Invalid credentials produce a generic authentication error.
4. The server generates a cryptographically random opaque refresh token and a session-family identifier.
5. Only the SHA-256 digest of the refresh token is stored in the database.
6. The API creates a short-lived access JWT containing sub, sid, jti, iss, aud, iat, nbf, exp and typ=access.
7. The access JWT is returned in the JSON body. The refresh token is set only as an HttpOnly, SameSite cookie scoped to /api/auth.
8. A separate random CSRF value is set in a readable cookie for the double-submit check used by refresh and logout.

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

- email verification and secure password-reset flow;
- MFA and recovery codes;
- staff invitation and identity lifecycle management;
- distributed login/registration/refresh rate limiting and abuse detection;
- full RBAC, permission registry and object-level access controls;
- device/session listing and user-initiated session revocation;
- audit events, key rotation and managed secret storage;
- database migrations and concurrency tests against PostgreSQL.

The current role field is a starter guard, not the final newsroom authorization matrix. Do not treat this implementation as a security certification.
