# Reporter Profiles and Public Bylines

## Design

Reporter biographies are stored in `reporter_profiles`, not directly on the authentication account. The profile is keyed by a unique `user_id` and unique public `slug`. It contains a display name, role title, areas of expertise, public biography, portrait URL and an explicit `is_public` visibility flag.

A new profile is private by default. An account must be active and have a journalist role (reporter, correspondent, investigative or specialist journalist, photojournalist or video journalist). Public visibility is controlled by editor-in-chief or super-admin.

## API

| Method | Endpoint | Access |
|---|---|---|
| GET | `/api/reporters` | Public; approved profiles only |
| GET | `/api/reporters/{slug}` | Public; approved profile only |
| GET | `/api/reporters/me` | Active journalist account |
| PUT | `/api/reporters/me` | Owner journalist account |
| GET | `/api/reporters/manage` | Editor-in-chief / super-admin |
| PUT | `/api/reporters/manage/{user_id}` | Editor-in-chief / super-admin |

Self-service writes cannot set `is_public`; only the manager schema and privileged endpoint can change that flag. Writes generate audit events.

## Public data boundary

The public API may return only the profile's public display fields and stories whose article status is public, whose `published_version_number` is set, and whose `published_at` exists. The detail page uses the published version title and summary rather than the latest draft values.

Public profile and article responses do not contain account email, internal user ID, password hash, login state, MFA state, refresh token, recovery codes or other authentication/session information. The article response contains a nested, safe reporter summary (or `null` if no public profile is approved) instead of `author_user_id`.

The admin response is intentionally different and includes the target account's email and user ID for authorized newsroom management only.

## Frontend routes

- `/journalists`: public directory.
- `/journalists/{slug}`: public byline profile with published stories.
- `/newsroom/reporter-profile`: journalist self-service form.
- `/admin/reporters`: editor-in-chief/super-admin visibility approval page.

## Migration and tests

Migration: `backend/migrations/versions/0025_reporter_profiles.py`.

Automated tests: `backend/tests/test_reporters.py`. They cover default-private creation, admin approval, public directory/profile access, absence of private fields in public output, exclusion of draft stories, slug uniqueness and role enforcement.

The latest UI/backend commit must still pass repository CI and browser-level responsive, keyboard and screen-reader acceptance before requirement 36.4 is marked fully complete.
