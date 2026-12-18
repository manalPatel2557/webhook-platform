# OWASP ASVS 4.0.3 Level 2 mapping (NFR-SEC-05)

Scope: the V1.0 API and worker (routes 1–34, design C.8.6). V1.0 has no browser UI, no file
uploads, no GraphQL and no cookies, so the ASVS chapters and items written for those are marked
"not applicable". Threat IDs (T..) and residual risks (R..) are from design C.9.2 and C.9.4. Test
paths are relative to `backend/tests/`.

Status: **Met** (control in code and tested), **Partly** (met with a stated limit), **Gap** (not in
V1.0, with the reason), **N/A**.

| ASVS | Control | Where | Verified by | Status |
| --- | --- | --- | --- | --- |
| **V1 Architecture** | | | | |
| 1.1.6 | Central security controls, not duplicated | Hexagonal layers; one SSRF guard (`security/ssrf.py`), one HTTP client (`security/http_transport.py`), one cipher (`security/encryption.py`) | import-linter contracts (`pyproject.toml`), Semgrep | Met |
| 1.2.2, 1.2.3 | Components authenticated; least-privilege service accounts | Database roles `webhook_app`, `webhook_worker`, `webhook_lookup`, `webhook_backup`, owner (C.5.4, ADR-0032); api and worker use different roles | `integration/db/test_schema_and_grants.py` | Met in Compose: no service but `postgres` holds a superuser credential. Not in `infra/k8s`, which does not create the roles yet |
| 1.4.1, 1.4.4 | Access control enforced server-side at one trusted point | `api/dependencies.py` (`authorize(scope)`, membership); tenant context set only in `UnitOfWork.begin()` | `integration/api/test_tenant_and_keys.py`, `integration/db/test_rls_and_lookups.py` | Met |
| 1.5.x, 1.6.x | Input handling and crypto architecture | Pydantic schemas at the API edge; key-provider port with envelope encryption (ADR 0004) | see V5, V6 | Met |
| 1.14.1, 1.14.6 | Segregated components; no unsupported technology | Compose network; only caddy published, on 127.0.0.1; database on 127.0.0.1 only | `docker-compose.yml`; release port scan (T25) | Met |
| **V2 Authentication** | | | | |
| 2.1.1, 2.1.2 | Passwords at least 12 characters; 128 allowed | `api/schemas/auth.py` (min 12, max 128) | `integration/api/test_auth.py` | Met |
| 2.1.7 | Passwords checked against breached-password lists | Not in V1.0 | — | Gap: no offline breach list shipped; V1.1 with email verification |
| 2.2.1 | Anti-automation (rate limiting, lockout) | Not in V1.0 (FR-OPS-05 is V1.1) | — | Gap: R3; run V1.0 only as a demo with known tenants |
| 2.4.1, 2.4.2 | Passwords stored with Argon2id and a salt | `security/passwords.py` (argon2-cffi defaults, RFC 9106) | `unit/security/test_passwords.py` | Met |
| 2.5.x | Credential recovery | No password reset in V1 | — | N/A |
| 2.9.x, 2.10.x | Service credentials not hard-coded | API keys `whk_` (256-bit, shown once, stored as SHA-256, `hmac.compare_digest`); database passwords and master key from `.env` and Compose secrets | `integration/api/test_tenant_and_keys.py`, gitleaks in CI | Met |
| 2.2.x timing | Same response for unknown email and wrong password | Dummy Argon2 hash for unknown emails (`services/auth.py`) | `integration/api/test_auth.py` (T17) | Partly: registration reveals existing emails (R4) |
| **V3 Session management** | | | | |
| 3.2.1, 3.2.2 | New random token at login; at least 64 bits | `whs_` bearer tokens from `secrets`, stored as SHA-256 (ADR 0011) | `integration/api/test_auth.py` | Met |
| 3.3.1, 3.3.2 | Logout and expiry invalidate the session | 1-hour expiry; logout revokes; `revoke_session` | `integration/api/test_auth.py`, `integration/db/test_rls_and_lookups.py` | Met |
| 3.4.x, 3.5.x | Cookie attributes; token-based sessions | Header tokens only, no cookies, so no CSRF surface (T02) | — | Met / N/A |
| **V4 Access control** | | | | |
| 4.1.1, 4.1.3 | Server-side, least privilege, deny by default | Scopes per API key; keys cannot manage keys, members or tenant settings (T26) | `integration/api/test_tenant_and_keys.py` | Met |
| 4.2.1 | No IDOR across tenants | Tenant from the credential only; RLS forced on every tenant table; composite foreign keys; 404 for foreign IDs (T05) | `integration/db/test_rls_and_lookups.py`, cross-tenant tests in `integration/api/` | Met |
| 4.3.1 | Administrative interfaces protected | Admin CLI (`cli/admin.py`) runs only inside the deployment with owner credentials; no admin route | `docker-compose.yml` | Met |
| **V5 Validation, sanitisation, encoding** | | | | |
| 5.1.1–5.1.4 | Input validated by schema, allow lists | Pydantic v2 models; event type names `[a-zA-Z0-9_.]`; endpoint filters | `integration/api/test_openapi_contract.py` (Schemathesis), route tests | Met |
| 5.1.5 | URL redirects and forwards to allowed destinations | Outbound client follows no redirects | `security/test_http_transport.py` | Met |
| 5.2.6 | SSRF protection | `SsrfGuard` on save and before every attempt; connect to the checked IP; userinfo and non-canonical IP literals refused (T04) | `security/test_ssrf_bypasses.py` | Met |
| 5.3.4 | Parameterised queries | All SQL in `db/repositories/` with bound parameters | Semgrep custom rule (`.semgrep/`), Bandit | Met |
| 5.5.x | Safe deserialisation | JSON only; `NaN`, `Infinity`, duplicate keys and nesting deeper than 64 refused; body ≤ 270,336 bytes at caddy and envelope ≤ 262,144 bytes at the API (T20, C.8.1) | `integration/api/test_messages.py`; caddy limit in `docs/release-checklist.md` | Met |
| **V6 Stored cryptography** | | | | |
| 6.2.1, 6.2.2 | Approved, failing-closed algorithms | AES-256-GCM envelope encryption (`cryptography`), HMAC-SHA256 signing, Argon2id | `unit/security/test_encryption.py`, `security/test_fail_closed.py` | Met |
| 6.2.5, 6.2.6 | Nonces and keys not reused | Fresh data key and 12-byte random nonce per seal | `unit/security/test_encryption.py` | Met |
| 6.3.1, 6.3.2 | Cryptographically secure randomness | `secrets` module for keys, secrets, tokens; ULIDs with 80 random bits from `secrets.randbits` (`core/ids.py`) | Code review | Met |
| 6.4.1, 6.4.2 | Key management; key not stored with data | Master key in a file mounted as a Compose secret, behind `KeyProvider`; never in the database or backup (DR-14) | `integration/db/test_restore_check.py`, operator guide §2 | Partly: local key file in V1.0; OpenBao in V1.1 (FR-SEC-06) |
| **V7 Errors and logging** | | | | |
| 7.1.1, 7.1.2 | No credentials or sensitive data in logs | JSON log formatter redacts secrets, keys, tokens, URL userinfo and query strings (FR-OPS-07, ADR 0015) | `security/test_log_redaction.py`, `security/test_redaction.py` | Met |
| 7.1.3, 7.1.4 | Security events logged with context | Request, tenant and message IDs on every line; audit rows for key create and revoke, secret reveal, automatic disable on 410, replay and tenant actions (other endpoint edits are not audited in V1.0) | `integration/api/test_tenant_and_keys.py`, `integration/api/test_replay.py` | Met |
| 7.3.3 | Logs protected from tampering | Insert-only grants on `audit_events` | `integration/db/test_schema_and_grants.py` | Partly: hash chain and checkpoint are V1.1 (FR-OPS-01, DR-13, CR-06); R2 |
| 7.4.1 | Generic error message, no stack trace | One error shape (C.8.3); 500 without trace | `unit/api/test_foundation.py`, Schemathesis | Met |
| **V8 Data protection** | | | | |
| 8.1.1 | Sensitive data not cached | `Cache-Control: no-store` on every response, errors included | `unit/api/test_foundation.py` | Met |
| 8.3.1, 8.3.4 | Sensitive data not in URLs; identified and protected | Credentials in headers only; signing secrets encrypted at rest; response capture off by default, 4 KB, redacted (FR-LOG-02, T15) | `security/test_redaction.py`, `integration/api/test_replay.py` | Met |
| 8.3.2 | Users can delete their data | Tenant deletion, route 34 (DR-12) | `integration/api/test_tenant_deletion.py` | Met |
| 8.3.8 | Retention | 30-day retention, daily attempt partitions (DR-08, DR-10) | `integration/db/test_maintenance.py`, `integration/db/test_partitions.py` | Met |
| **V9 Communications** | | | | |
| 9.1.1 | TLS for all client connections | TLS at the Cloudflare edge; caddy sends HSTS; endpoint URLs must be HTTPS outside dev mode (FR-END-10) | `integration/api/test_endpoints.py` | Partly: the edge-to-caddy hop is inside the tunnel, caddy serves plain HTTP on the Compose network |
| 9.2.1 | Outbound TLS verified | `PinnedTransport` checks the certificate for the URL's host (SNI) while connecting to the pinned IP | `security/test_http_transport.py` | Met |
| 9.2.2 | Encrypted, authenticated connections between components | Split stack: TLS with a certificate from the internal CA on every hop (NFR-SEC-08, ADR-0033) | `unit/security/test_egress_and_mtls.py`, `scripts/split-smoke.sh` | Met in `docker-compose.split.yml`. Also on every hop of `infra/k8s` (ADR-0034, `scripts/k8s-smoke.sh`). The default Compose stack uses plain connections on its own network |
| **V10 Malicious code** | | | | |
| 10.3.2 | Dependencies and integrity | pip-audit, Trivy, gitleaks, Semgrep, Bandit in CI; Dependabot (T29) | `.github/workflows/security.yml` | Met |
| **V11 Business logic** | | | | |
| 11.1.2, 11.1.4 | Limits on business actions; anti-automation | 50 endpoints per application (FR-ING-04, T21); idempotency keys per tenant (T10) | `integration/api/test_endpoints.py`, `integration/api/test_messages.py` | Partly: no per-tenant rate limit (R3) |
| **V12 Files** | Uploads and file handling | No file uploads or downloads | — | N/A |
| **V13 API** | | | | |
| 13.1.3 | No secrets in URLs | API keys and sessions in `Authorization` only | route tests | Met |
| 13.2.1, 13.2.5 | Allowed methods and content types | 405 for other methods; 415 for non-JSON bodies (`api/middleware.py`) | `unit/api/test_foundation.py`, Schemathesis | Met |
| 13.2.6 | Request size limits | caddy 270,336 bytes, API `Content-Length` check and envelope limit | `integration/api/test_messages.py` | Met |
| 13.4.x | GraphQL | None | — | N/A |
| **V14 Configuration** | | | | |
| 14.1.1, 14.1.5 | Repeatable, hardened build | Multi-stage image, uid 10001, read-only containers, no Docker socket (T30); Trivy image scan | `backend/Dockerfile`, CI | Met |
| 14.2.1 | Components up to date | Dependabot; pip-audit in CI | `.github/workflows/security.yml` | Met |
| 14.3.2, 14.3.3 | No debug output; no version banners | No debug mode in production; caddy drops `Server` | `infra/caddy/Caddyfile` | Partly: FastAPI's `/docs`, `/redoc` and `/openapi.json` are served (the schema is public in the repository anyway) |
| 14.4.1, 14.4.5 | Content type and HSTS headers | `application/json`; HSTS from caddy (effective on the HTTPS tunnel path; browsers ignore it on the plain localhost listener) | `infra/caddy/Caddyfile` | Met |

## Gaps carried to V1.1

- 2.1.7 breached-password check; 2.2.1 rate limiting and lockout (R3, FR-OPS-05).
- 7.3.3 tamper-evident audit log (FR-OPS-01 hash chain, DR-13 checkpoint, CR-06).
- 6.4.x external key store (OpenBao, FR-SEC-06).
- 1.2.x Kubernetes database roles: closed by ADR-0034 (`init-roles.sh` runs there as `webhook_bootstrap`).
