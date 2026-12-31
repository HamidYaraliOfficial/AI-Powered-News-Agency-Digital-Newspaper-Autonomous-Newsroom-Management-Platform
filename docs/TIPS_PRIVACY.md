# Public News Tip Intake and Privacy Boundaries

## Public flows

- POST /api/tips accepts a submission only when the explicit consent flag is true.
- GET /api/tips/status/{tracking_code} reveals the current workflow status, public note and timestamps only.
- The web form is available at /submit-tip.
- The sender receives a high-entropy tracking code once. The raw code is not persisted; the database stores a SHA-256 digest.
- The newsroom inbox is GET /api/tips/inbox and requires an editor role. Confidential entries are represented without their title or event location in that general queue.
- GET /api/tips/{tip_id}/details requires super_admin and decrypts private fields.
- PATCH /api/tips/{tip_id}/status allows a newsroom editor to change state and add separate public/internal notes.

## Data handling

The following content fields are encrypted before persistence with Fernet using TIP_PII_ENCRYPTION_KEY:

- Reporter name
- Contact email
- Tip title
- Tip description
- Event location

The database stores ciphertext for these fields. The Fernet key is not stored in the repository or database. Generate it in a trusted environment:

~~~bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
~~~

Set the result as TIP_PII_ENCRYPTION_KEY in the deployment secret store or local .env file. The API returns HTTP 503 for tip submissions when private-field encryption is not configured. Production configuration validation requires a valid key.

The public tracking endpoint never returns the encrypted content, reporter identity, contact email, tracking digest or internal note. A confidential tip is masked in the general editor queue; only super_admin can access its decrypted detail through the initial API.

## Important limits before production

- Fernet provides application-layer encryption for the listed fields, but key custody, backup, rotation and re-encryption are operational responsibilities. Losing the key makes existing encrypted fields unreadable.
- No automatic key-rotation/re-encryption workflow exists yet.
- Database backups, disk encryption, TLS, log redaction and secret-manager integration must also be configured.
- The confidentiality flag controls visibility in this first implementation; it is not a legal whistleblower-protection guarantee.
- Rate limiting, abuse detection, CAPTCHA/honeypot controls, retention/deletion policy, attachment support, malware scanning and a dedicated source-protection threat model remain open.
- The tracking code is a bearer secret. Anyone who obtains it can view the limited public status for that submission. The sender must keep it private.
- Public status messages must never include private identity details, sensitive evidence or internal editorial notes.

Do not use this first implementation as a secure whistleblower portal until the remaining production controls have been independently reviewed and deployed.
