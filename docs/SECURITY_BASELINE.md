# OWASP-Aligned Security Baseline

## Scope and assurance statement

This repository uses the following references as engineering and verification baselines:

- [OWASP Top 10:2025](https://owasp.org/Top10/2025/) for current web application risk awareness.
- [OWASP Application Security Verification Standard (ASVS) 5.0.0](https://asvs.owasp.org/) as the testable control catalogue. The target baseline for this platform is Level 2; Level 3 controls may be applied to privileged administration, key management and the autonomous execution control plane.
- [OWASP API Security Top 10:2023](https://api-security.owasp.org/) for API-specific authorization, resource-consumption and integration risks.

These references do not make the product OWASP-certified. OWASP does not certify applications against ASVS. A control is complete only when code, negative tests and review evidence exist; a checklist or scanner run alone is insufficient. No independent penetration test or complete ASVS assessment has been performed yet.

## CI controls added in this repository

- README progress consistency is checked against the acceptance ledger.
- Bandit provides Python SAST findings.
- pip-audit checks resolved Python dependencies for known vulnerabilities.
- npm audit checks the frontend dependency graph.
- CodeQL analyses Python and JavaScript/TypeScript code.
- Dependabot proposes dependency and GitHub Actions updates.

The security workflows are gates, not a substitute for threat modelling, manual authorization review, DAST or penetration testing. Any scanner exception must be documented with owner, scope, justification and expiry.

## OWASP Top 10:2025 mapping

| Risk | Relevant platform controls | Verification evidence still required |
|---|---|---|
| A01 Broken Access Control | Central role/permission dependencies; ownership checks; server-side admin gates; public DTOs separate from staff DTOs. | Systematic BOLA/BFLA/property-level matrix for every endpoint; cross-role negative tests; expiry/revocation edge cases. |
| A02 Security Misconfiguration | Environment-driven configuration; explicit CORS origin list; production readiness checks; separate worker services. | Production TLS/reverse proxy, HSTS/CSP/security-header verification, debug/OpenAPI exposure policy, hardened container runtime. |
| A03 Software Supply Chain Failures | Python/npm dependency audit jobs; CodeQL; Dependabot. | Lockfiles for both ecosystems, artifact provenance/SBOM, container image scanning, pinned third-party action SHAs and release policy. |
| A04 Cryptographic Failures | Argon2 password hashing; short-lived signed access tokens; refresh-token digests; encrypted MFA/tip/AI/newsletter fields. | Formal key inventory and rotation drill; KMS/secret-manager integration; TLS and backup encryption validation; cryptographic design review. |
| A05 Injection | SQLAlchemy parameterized statements; Pydantic input schemas; React escaped rendering; bounded query inputs. | Systematic injection tests for search, Markdown/HTML/media, templates and provider payloads; CSP validation. |
| A06 Insecure Design | Human approval gates, version-bound editorial decisions, published-version pointers, default-supervised AI workflows. | Threat models for editorial abuse, source trust, mass assignment, AI prompt injection, high-risk publishing and emergency operations. |
| A07 Authentication Failures | Argon2, timing-equalized dummy verification for unknown/locked accounts, expiring JWTs, rotating opaque refresh sessions, CSRF checks, TOTP MFA, recovery codes, IP/account throttling, progressive account lockout, HMAC-correlated audit events and a super-admin abuse dashboard. | Passkey option, external alert routing, session anomaly alerts, auth threat-model review and production secret rotation. |
| A08 Software or Data Integrity Failures | Alembic migrations; versioned articles; approval gates; audit events; CI migration upgrade/downgrade checks. | Signed build/release provenance, backup restore verification, immutable audit storage, deployment rollback and data-integrity drills. |
| A09 Security Logging and Alerting Failures | Request IDs, audit events, worker heartbeat monitoring and operational logs. | Central log shipping, tamper-resistant retention, PII/token redaction checks, alert routing, alert SLOs and incident exercises. |
| A10 Mishandling of Exceptional Conditions | Typed API errors, DB transaction boundaries, worker leases/retries, readiness checks and fail-closed authorization dependencies. | Fault-injection tests for DB/Redis/provider failures, retry exhaustion, malformed external responses and partial state recovery. |

## OWASP API Security Top 10:2023 mapping

| API risk | Required engineering rule |
|---|---|
| API1 Broken Object Level Authorization | Every object ID supplied by a caller must be checked against the authenticated principal's ownership, assignment or explicit privileged scope. |
| API2 Broken Authentication | Token/session validation, refresh rotation, replay handling, MFA, CSRF and rate limiting must have negative tests. |
| API3 Broken Object Property Level Authorization | Use explicit request/response DTOs; never bind privileged properties from generic dictionaries without allowlists. |
| API4 Unrestricted Resource Consumption | Bound page sizes, search lengths, upload sizes, concurrent tasks, provider calls, email sends and worker leases. |
| API5 Broken Function Level Authorization | Enforce role/permission checks in every administrative, editorial and AI control endpoint; frontend visibility is not authorization. |
| API6 Unrestricted Access to Sensitive Business Flows | Add quotas, idempotency, throttling and abuse monitoring to newsletter, complaints, comments, breaking-news and autonomous actions. |
| API7 Server Side Request Forgery | Validate schemes/hosts, block loopback/private/link-local/metadata addresses, revalidate redirects and restrict egress for any server-side URL fetcher. |
| API8 Security Misconfiguration | Apply a production configuration checklist for CORS, cookies, headers, debug endpoints, reverse proxy and service identities. |
| API9 Improper Inventory Management | Keep route inventory, OpenAPI versioning, exposure policy and deprecated-endpoint review in CI/release checks. |
| API10 Unsafe Consumption of APIs | Treat provider/source content as untrusted; enforce timeouts, response-size limits, schema validation and safe error handling. |

## Mandatory rules for each future feature

1. Define public, authenticated, role-restricted and owner-only data separately.
2. Add positive and negative authorization tests before marking the feature complete.
3. Validate request fields with explicit schemas and enforce size/rate limits.
4. Ensure public responses cannot expose emails, user IDs, secrets, internal notes, private source records or draft content.
5. Record privileged state changes in the audit log without storing passwords, access tokens, refresh tokens, MFA secrets or raw PII.
6. Run migration upgrade/downgrade, backend tests, frontend type-check/build and security scans.
7. Update the roadmap and README progress in the same commit; CI rejects stale progress.

## Known open security work

- Complete the route-by-route ASVS evidence matrix and object/property/function authorization tests.
- Harden production headers, TLS termination, container capabilities, non-root execution and read-only filesystems.
- Add a committed dependency lockfile and image/SBOM scanning.
- Add DAST (OWASP ZAP), upload abuse, SSRF, IDOR/BOLA, rate-limit and prompt-injection test suites.
- Integrate a production secret manager and document independent key rotation.
- Complete security monitoring, incident response, backup restoration and a third-party penetration test.


## Temporary dependency risk exception

- `Pillow==13.0.0` is currently flagged for `CVE-2026-137940`. The advisory describes an integer-overflow crash in ImageMath integer division/modulo for a mode-I TIFF image; the direct-upload endpoint rejects TIFF at the signature/extension allow-list and does not import or call Pillow ImageMath. The security workflow ignores this one advisory only, with the exact exception recorded in code.
- Upstream has indicated the fix is planned for Pillow 13.1.0, but that release is not available as of December 31, 2026. Re-check the upstream release and remove this exception as soon as the patched version is published. This is a known, accepted temporary dependency risk, not a claim that the CVE is fixed.
- `python-multipart` is pinned to 0.0.37 to address the 2026 advisories detected against 0.0.20.
