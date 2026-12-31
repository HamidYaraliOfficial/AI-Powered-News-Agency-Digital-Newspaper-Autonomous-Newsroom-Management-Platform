# Reader Corrections and Complaints

## Public reader endpoints

| Method | Path | Purpose |
|---|---|---|
| POST | `/api/reader-feedback` | Submit a correction or complaint and receive a one-time tracking code. |
| POST | `/api/reader-feedback/track` | Query the public status using the tracking code. |

The browser routes are `/feedback` (intake) and the tracking tab on that page. A request can reference a public article by slug. A contact email is optional; when supplied, the reader must explicitly consent to follow-up contact.

## Editorial management

| Method | Path | Permission | Purpose |
|---|---|---|---|
| GET | `/api/reader-feedback` | `feedback.manage` | Paginated case inbox with filter options. |
| GET | `/api/reader-feedback/staff` | `feedback.manage` | Find active users who hold case-management permission. |
| PATCH | `/api/reader-feedback/{feedback_id}` | `feedback.manage` | Change status, assign an owner, add a public message, internal note or resolution. |

The browser route is `/admin/feedback`. The UI is not a security boundary: every management endpoint checks the dedicated permission on the backend. The permission is seeded for section editors, editors-in-chief and super administrators by migration `0027_reader_feedback`.

Allowed lifecycle transitions are:

- `received` → `triaged` or `rejected`
- `triaged` → `in_review`, `resolved` or `rejected`
- `in_review` → `triaged`, `resolved` or `rejected`
- `resolved` → `in_review` (reopen)
- `rejected` → `triaged` (reopen)

A move into `resolved` requires a public resolution message. State transitions create public history messages even when the editor does not provide free text. Assignments notify the receiving manager, but do not send a self-notification when an editor assigns a case to themselves.

## Privacy and abuse controls

- The tracking code contains 256 bits of random entropy. Only its SHA-256 digest is persisted.
- Title, description, optional contact email and internal notes are encrypted using `FEEDBACK_PII_ENCRYPTION_KEY`, separate from all other data-encryption keys.
- The tracking response never returns title, description, contact details, owner IDs, internal notes, or the tracking digest.
- A public status lookup is rate-limited; invalid codes return the same not-found response and reveal no case metadata.
- Submission requires a non-empty title and a meaningful description. Contact details require explicit consent.
- Creation and privileged updates are audit-logged without storing submitted PII or raw tracking codes in audit metadata.

## Operational requirements

Set a dedicated Fernet key in `.env` and your deployment secret store:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Production startup refuses to run without this key. Losing it without a tested recovery process makes encrypted feedback data unreadable. Key rotation and historical-key migration are still an operational follow-up.

This feature has automated positive/negative authorization, encryption-boundary, public-data minimization, state-transition and notification tests. It is not marked fully accepted until CI passes on SQLite and PostgreSQL and the manual browser workflow is reviewed.
