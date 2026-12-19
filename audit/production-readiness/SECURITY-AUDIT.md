# SECURITY AUDIT

Scope: authn/authz, tenant isolation, OWASP-style classes (injection, SSRF, XSS/CSRF, crypto,
secrets, logging), and infrastructure security. Evidence: source, the green suite (incl.
`tests/security/*`, ZAP, Schemathesis), and the isolated reproductions in `FINDINGS-REGISTER.md`.

## Tenant isolation (strong)

- **Forced RLS on every tenant table**, policy = the tenant check and nothing wider; composite
  foreign keys; tenant context set only in `UnitOfWork.begin()` from the authenticated principal.
  Dedicated tests: `test_rls_and_lookups.py`, `test_schema_and_grants.py` (e.g.
  `test_every_tenant_table_has_forced_rls`, `test_tenant_cannot_update_another_tenants_rows`,
  `test_app_never_reads_api_key_hashes`).
- **Least-privilege roles:** `webhook_app`/`webhook_worker` NOBYPASSRLS; `webhook_lookup` NOLOGIN
  BYPASSRLS owns only hardened SECURITY DEFINER functions, each with exactly one caller role;
  `webhook_scaler` may call only `due_job_count`. Verified by tests and `init-roles.sh`.
- **The one availability hole:** **P1-03 ReDoS** lets one tenant stall the shared API — isolation is
  intact for *data* but broken for *availability*. Also P2-02 (serial maintenance) and the Kafka
  noisy-neighbour miss (authors' benchmark) are isolation-under-load concerns.

## Authentication & session (score 72)

Good: Argon2id (RFC 9106 defaults), min-12 passwords, dummy-hash timing equalisation on login,
`whs_`/`whk_` tokens stored as SHA-256 with `compare_digest`, refresh rotation with reuse-detected
family revocation (`test_refresh_rotates_and_reuse_revokes_the_family`), passkeys/WebAuthn.
Gaps (**P2-05**): registration enumerates accounts; no email verification, password reset, account
lockout, passkey list/delete, or global session revoke; per-IP rate limit fails open if Valkey is
down. These are acknowledged design risks R3/R4 carried into V2.

## Authorization (score 90)

Server-side `authorize(scope)` and `tenant_member`/role checks; API keys cannot manage keys,
members or tenant settings; tenant derived from the credential only. The dashboard's client-side
`canWrite`/`isManager` is **not** the boundary — the API refuses a viewer's writes, confirmed by the
e2e test. Recorded as P2-07 (informational): keep server-side authoritative.

## Injection / validation

- **SQLi:** not found. All SQL is bound-parameter `text(...)`; Semgrep custom rule + Bandit in CI.
- **Command/path:** no shell-exec of user input in the app; dashboard proxy has an explicit
  path-traversal guard (`buildProxyPath`, unit-tested).
- **Deserialisation:** JSON only, strict, size- and depth-bounded.
- **ReDoS (P1-03):** the one injection-class defect — tenant regex on the event loop.

## SSRF (strong, one edge case)

`SsrfGuard` runs on save and before every HTTP attempt; connects to the pinned IP (no second
resolution → no DNS rebinding); refuses userinfo, non-canonical IPv4 literals, and
mapped/NAT64/6to4-embedding/CGNAT/link-local/ULA. 3xx never followed. **P3-01:** `is_public` returns
True for site-local `fec0::/10`, IPv4-compatible `::a.b.c.d`, and 6to4 anycast `192.88.99.0/24` —
exploitable only via a hostname that *resolves* to such an address (literal is caught at parse).
**P2-06:** Kafka destinations check the host then reconnect by name (pin bypass); opt-in, trusted-
tenants-only.

## Cryptography & secrets (strong)

AES-256-GCM envelope encryption, fresh 256-bit data key + 96-bit nonce per seal, context =
tenant/endpoint/version as AAD (copy to another row fails to decrypt), master key never in DB/backup.
Signing: HMAC `v1` (contract-verified against the official libraries), ed25519 `v2a`, ML-DSA-65 —
contract tests pass in Python/JS/Go. Tokens/keys from `secrets`. **The flip side is P1-02**: the
same strong AAD binding means any context/ciphertext mismatch raises `InvalidTag`, which the
delivery path mishandles.

## Logging & redaction

JSON logs, IDs only, URL userinfo/query stripped, credential-shaped values masked; audit insert-only
with a per-tenant hash chain and checkpoints. **P3-03:** redaction regexes miss `whs_`/`whr_`/`whi_`/
`whpl_`/`whps_` prefixes. **P2-01:** audit log omits most config mutations (reproduced empty).

## Infrastructure security (score 85)

Split/K8s: mutual TLS on every hop with a per-service internal CA, default-deny network policies,
egress proxy as the only internet path, distroless non-root digest-pinned read-only cap-dropped
containers, localhost-only published ports, SBOM + cosign signing with a release-only signer
identity and a Sigstore admission policy. **P1-01** lives here (egress proxy error handling).
Residuals: dev-mode OpenBao only; pods may resolve public names (DNS exfil, ADR-0037 proposed);
Compose stack uses plain intra-network connections and has no image-admission check; cluster mTLS/
admission evidence is the authors' unreproduced trials (UNVERIFIED here).

## OWASP-style summary

| Class | State |
| --- | --- |
| A01 Broken access control | Strong (RLS, scopes); UI gate non-authoritative (correct) |
| A02 Crypto failures | Strong; P1-02 is error-handling, not a crypto weakness |
| A03 Injection | SQLi/cmd/path clear; **ReDoS P1-03** |
| A04 Insecure design | Mostly sound; auth product gaps (P2-05), DR not drilled |
| A05 Misconfiguration | Hardened images; `/docs` in prod; dev-mode OpenBao |
| A06 Vulnerable components | pip-audit/Trivy/npm-audit/Dependabot in CI; Dependabot alerts disabled on repo (UNVERIFIED) |
| A07 Auth failures | No lockout/verify/reset; enumeration (P2-05) |
| A08 Integrity failures | SBOM+cosign+admission (K8s); Compose unprotected |
| A09 Logging failures | Hash-chained audit but **coverage gaps P2-01**; redaction prefix gap P3-03 |
| A10 SSRF | Strong guard; edge cases P3-01, P2-06 |
