# LEARNING.md — study checklist

The projects are built first and studied afterwards. For each topic: learn it, answer about 15 questions (easy, medium, hard), then explain and rewrite the files that use it. Paste this file at the start of each study session so the next step is clear.

**Question formats:** MCQ, multiple select, predict the output, find the bug, spot the vulnerability, fill in the blank, code completion, ordering, matching, true/false with a reason, trace the state, explain this file, write a block from a spec, design trade-off.

## Topics

| # | Topic | Used by | Learned | Questions | Score |
| --- | --- | --- | --- | --- | --- |
| 1 | Python basics: types, functions, modules, packages | everything | ☐ | ☐ | |
| 2 | Python: dataclasses, enums, type hints, `Protocol` | `domain/` | ☐ | ☐ | |
| 3 | Python: exceptions and custom errors | `core/errors.py`, `domain/` | ☐ | ☐ | |
| 4 | Dates and times: `datetime`, time zones, HTTP dates | `domain/retry_policy.py` | ☐ | ☐ | |
| 5 | Regular expressions | `domain/subscriptions.py` | ☐ | ☐ | |
| 6 | pytest: tests, fixtures, parametrize | `tests/` | ☐ | ☐ | |
| 7 | Tooling: venv, pyproject, ruff, mypy, import-linter | `backend/pyproject.toml` | ☐ | ☐ | |
| 8 | Git and GitHub Actions CI | `.github/workflows/ci.yml` | ☐ | ☐ | |
| 9 | Docker and Docker Compose | `docker-compose.yml` | ☐ | ☐ | |
| 10 | Architecture: layers, ports and adapters, dependency rule | whole repo | ☐ | ☐ | |
| 11 | Webhooks: retries, backoff, jitter, `Retry-After`, state machines | `domain/` | ☐ | ☐ | |
| 12 | IDs: ULIDs, Crockford base32, bit shifts, `secrets` | `core/ids.py` | ☐ | ☐ | |
| 13 | JSON in depth: `Decimal` parsing, escapes, UTF-16 order, RFC 8785, float printing | `domain/payload_envelope.py`, `domain/fingerprint.py` | ☐ | ☐ | |
| 14 | Hashing and MACs: SHA-256, HMAC, Base64, Standard Webhooks signatures | `domain/fingerprint.py`, `security/signing.py` | ☐ | ☐ | |
| 15 | SQL tables: types, CHECK, composite foreign keys, partial indexes, range partitioning | `migrations/versions/0001_*` | ☐ | ☐ | |
| 16 | PostgreSQL roles and privileges: GRANT, column grants, schemas, BYPASSRLS | `infra/postgres/init-roles.sh`, `0001_*` | ☐ | ☐ | |
| 17 | Alembic migrations; asyncpg; async tests with pytest-asyncio | `migrations/env.py`, `tests/integration/db/` | ☐ | ☐ | |
| 18 | Row-level security: policies, `FORCE`, `set_config` per transaction, what RLS does not stop | `0002_*` | ☐ | ☐ | |
| 19 | `SECURITY DEFINER` functions: `search_path` hijacking, `REVOKE … FROM PUBLIC`, parameter-name shadowing | `0002_*` | ☐ | ☐ | |
| 20 | PL/pgSQL, dynamic DDL with `format('%I')`, partition create and drop, `argparse` | `0003_*`, `cli/admin.py` | ☐ | ☐ | |
| 21 | FastAPI: app factory, exception handlers, middleware, Pydantic validation, OpenAPI, TestClient | `api/` | ☐ | ☐ | |
| 22 | HTTP API design: status codes, one error shape, request IDs, `Cache-Control`, 415 | `api/errors.py`, `api/middleware.py` | ☐ | ☐ | |
| 23 | Password storage: Argon2id, salts, PHC strings, timing-safe login, `asyncio.to_thread` | `security/passwords.py`, `services/auth.py` | ☐ | ☐ | |
| 24 | Bearer session tokens: random tokens, storing only hashes, expiry, revocation | `services/auth.py`, `db/repositories/sessions.py` | ☐ | ☐ | |
| 25 | Unit of work and dependency injection: ports, adapters, composition root, FastAPI `Depends` | `db/session.py`, `api/main.py`, `api/dependencies.py` | ☐ | ☐ | |
| 26 | API keys: prefix + secret format, scopes, revocation, audit trail | `domain/api_keys.py`, `services/api_keys.py` | ☐ | ☐ | |
| 27 | Permissive RLS policies are OR'ed: why queries still name the tenant | `db/repositories/memberships.py` | ☐ | ☐ | |
| 28 | Keyset pagination and HMAC-signed cursors: binding, expiry, ties on equal timestamps | `api/pagination.py` | ☐ | ☐ | |
| 29 | Authorization: one dependency for API keys and sessions, scope inclusion, constant-time compare | `api/dependencies.py`, `services/auth.py`, `domain/api_keys.py` | ☐ | ☐ | |
| 30 | SSRF: URL parsing pitfalls, ambiguous IP literals, public vs private ranges, DNS rebinding | `security/ssrf.py`, `tests/security/test_ssrf_bypasses.py` | ☐ | ☐ | |
| 31 | Row locks for quotas (`SELECT ... FOR UPDATE`), soft delete, cancelling waiting jobs | `db/repositories/endpoints.py`, `services/endpoints.py` | ☐ | ☐ | |
| 32 | Python scoping trap: a method named `list` shadows the builtin in later annotations | `domain/ports.py` (`builtins.list`) | ☐ | ☐ | |
| 33 | Envelope encryption: AES-256-GCM, nonces, associated data, key wrapping (RFC 3394), master-key backup | `security/encryption.py`, `security/key_provider/local.py` | ☐ | ☐ | |
| 34 | Containers for production: multi-stage builds, non-root users, read-only filesystems, Compose secrets, one-shot migration services | `backend/Dockerfile`, `docker-compose.yml` | ☐ | ☐ | |
| 35 | Property-based API testing: Hypothesis, Schemathesis checks, what an OpenAPI contract promises | `tests/integration/api/test_openapi_contract.py` | ☐ | ☐ | |
| 36 | Idempotency keys: `INSERT ... ON CONFLICT DO UPDATE ... WHERE`, waiting on a unique index, deferred foreign keys, fingerprints | `db/repositories/messages.py`, `services/ingestion.py` | ☐ | ☐ | |
| 37 | Reading a raw request body: `parse_float=Decimal`, NaN and lone surrogates, size limits, documenting a hand-parsed body in OpenAPI | `api/routes/v1/messages.py` | ☐ | ☐ | |
| 38 | Work queues in PostgreSQL: `FOR NO KEY UPDATE SKIP LOCKED`, leases, fencing tokens, lock order, data-modifying CTEs, retrying deadlocks | `db/repositories/jobs.py`, `services/delivery.py` | ☐ | ☐ | |
| 39 | Outbound HTTP safely: pinning a checked IP, TLS SNI and certificate names, httpx streams and timeouts | `security/http_transport.py` | ☐ | ☐ | |
| 40 | asyncio task management: create_task, wait with FIRST_COMPLETED and timeouts, cancellation, signal handlers | `worker/dispatcher.py`, `worker/main.py` | ☐ | ☐ | |
| 41 | How PostgreSQL may evaluate WHERE conditions in any order; CASE to force an order | `migrations/versions/0004_fix_partition_date_parse.py` | ☐ | ☐ | |
| 42 | Optional SQL filters without building SQL (`CAST(:x AS text) IS NULL OR ...`), `CROSS JOIN LATERAL` with aggregates, returning raw JSON bytes from FastAPI | `db/repositories/logs.py`, `api/routes/v1/messages.py` | ☐ | ☐ | |
| 43 | `SELECT DISTINCT ON` for "newest row per group"; inserting several rows from parallel arrays with `unnest` | `db/repositories/jobs.py` | ☐ | ☐ | |
| 44 | Regular expressions for redaction; why redacting too much is the safe failure; UTF-8-safe truncation | `security/redaction.py` | ☐ | ☐ | |
| 45 | Deleting in batches (`DELETE ... WHERE key IN (SELECT ... LIMIT n)`); why a DELETE needs SELECT on the columns it filters; deleting children before parents | `db/repositories/maintenance.py` | ☐ | ☐ | |
| 46 | Liveness versus readiness; `asyncio.start_server` and a minimal HTTP response; `asyncio.timeout` | `worker/health.py`, `services/health.py` | ☐ | ☐ | |
| 47 | Python `logging` (loggers, handlers, filters, formatters, `dictConfig`); `contextvars` and why each asyncio task sees its own values | `core/logging.py`, `api/middleware.py` | ☐ | ☐ | |
| 48 | Reading the PostgreSQL catalog (`pg_class`, `pg_attribute`, `pg_policies`, `has_table_privilege`) to check a rule for every table; fail-closed start-up | `tests/integration/db/test_rls_and_lookups.py`, `tests/security/test_fail_closed.py` | ☐ | ☐ | |
| 49 | CI security scanners: static analysis (Semgrep custom rules and rule tests, Bandit), dependency and image CVEs (pip-audit, Trivy), secret scanning of git history (gitleaks); why an image needs OS upgrades on top of its base | `.github/workflows/security.yml`, `.semgrep/`, `backend/Dockerfile` | ☐ | ☐ | |
| 50 | Contract tests across languages: one generator, three independent verifiers (Python, JavaScript, Go) using the official Standard Webhooks libraries; positive and negative cases; pinning a Go module with `go.mod`/`go.sum` | `backend/tests/contract/`, `.github/workflows/contract.yml` | ☐ | ☐ | |
| 51 | Chaos testing without a chaos tool: killing a worker by cancelling its tasks, simulating a database restart with `pg_terminate_backend`, moving a lease's expiry forward instead of waiting; counting accepted vs delivered IDs to prove no loss | `tests/integration/db/test_reliability.py` | ☐ | ☐ | |
| 52 | Backups and recovery: `pg_dump`/`pg_restore` custom format, `age` public-key encryption, RPO and RTO, retention, restoring into a new database, why a restore test must use the stored keys; Compose profiles; why a superuser bypasses RLS even when it is forced | `infra/backup/`, `services/restore_check.py`, `docs/operator-guide.md` | ☐ | ☐ | |
| 53 | Load testing and release checks: prepared-statement generic plans vs catch-all `:x IS NULL OR` filters (why route 31 got its own fixed query); denormalising a column to make an index possible on a partitioned table; process-level scaling (`WEB_CONCURRENCY`) and connection budgets; k6 arrival-rate executors (why a fixed rate exposes queueing that a fixed number of users hides), percentiles, saturation; queue latency vs HTTP latency measured from the database; a reverse proxy's body limit and HSTS (Caddy); outbound-only tunnels; mapping controls to OWASP ASVS | `tools/load-tests/`, `infra/caddy/Caddyfile`, `docs/benchmarks.md`, `docs/asvs-mapping.md` | ☐ | ☐ | |
| 54 | V1.1 in one pass: ed25519 signing over a hash (`v2a`) and key rotation with an overlap; refresh-token rotation and reuse detection by token family; role matrices as scopes; hash chains (`prev_hash` → `hash`) serialised by a locked head row; circuit breakers (closed, open, half-open, one probe); fair-share scheduling; paged background jobs with a cursor; `INSERT ... ON CONFLICT` on a partial unique index for deduplication; Prometheus counters, histograms and gauges, label cardinality, multiprocess mode; fixed-window rate limits in Valkey and why they fail open; envelope encryption with OpenBao Transit and a key cache; cookie sessions with `HttpOnly`, `Secure`, `SameSite=Strict` and a CSRF token; a backend-for-frontend in Next.js route handlers | `migrations/versions/0008_v1_1_tables.py`, `services/members.py`, `services/portal.py`, `services/chores.py`, `db/repositories/audit.py`, `security/key_provider/`, `observability/metrics.py`, `api/rate_limit.py`, `dashboard/` | ☐ | ☐ | |
| 55 | The after-V1.1 Should items: WebAuthn passkeys (challenges, discoverable credentials, sign counts) with the `webauthn` library; per-endpoint concurrency and per-second limits inside one SQL claim; bounding a worker by bytes as well as count; auto-disable rules; per-application quotas set by an operator command; fail-fast configuration checks; re-verifying a hash chain; Server-Sent Events from a polling generator, proxied as a stream | `migrations/versions/0009_should_items.py`, `security/webauthn.py`, `db/repositories/passkeys.py`, `db/repositories/jobs.py`, `worker/dispatcher.py`, `core/config.py`, `services/audit.py`, `api/routes/v1/attempts.py`, `dashboard/lib/passkey.ts` | ☐ | ☐ | |
| 56 | The three Could items: JSON Schema (Draft 2020-12) with the `jsonschema` library, `check_schema`, `iter_errors` and why remote `$ref` is refused; sealing a JSON object of header values and showing only the names; per-tenant encryption at rest of message bodies with a data key per message, associated data binding a ciphertext to its row, and a CHECK that knows the 16-byte GCM tag; finding an unnamed constraint through `pg_constraint` in a `DO` block | `migrations/versions/0010_could_items.py`, `services/json_schema.py`, `services/ingestion.py`, `services/delivery.py`, `services/logs.py`, `api/schemas/endpoints.py` | ☐ | ☐ | |
| 57 | Testing without running: reading the code a test touches before writing it; catalog tests that compare `pg_policies` to a list; forcing a race with a held row lock and a second connection; Node's built-in test runner with type stripping (`node --test`, no Jest) | `tests/integration/db/test_rls_and_lookups.py`, `tests/integration/db/test_queue.py`, `dashboard/lib/api.test.mjs` | ☐ | ☐ | |
| 58 | S1 & defect 1: cookie deletion needs the same `path` it was set with, Node `mock.module` + `registerHooks` for extensionless `next/headers`; allowlisted, redacted response headers (`FR-LOG-07`); Toxiproxy fault injection (`NFR-REL-01, 02`); Debian 13 distroless Python 3.12 + Node 22 images (`NFR-SEC-10`); hashed `requirements.lock`, Syft SBOM, cosign, OWASP ZAP API scan (`NFR-SEC-11, 12`) | `dashboard/lib/session.ts`, `dashboard/lib/session.test.mjs`, `migrations/versions/0011_response_headers_safe.py`, `security/redaction.py`, `backend/Dockerfile`, `dashboard/Dockerfile`, `docker-compose.chaos.yml`, `.github/workflows/release.yml`, `.github/workflows/security.yml` | ☐ | ☐ | |

More topics are added as milestones M2–M7 add files (SQL, PostgreSQL locking and RLS, asyncio, FastAPI, HTTPX, cryptography, SSRF).

## Files to explain

| File | What it does | Topics | Explained | Rewritten |
| --- | --- | --- | --- | --- |
| `backend/pyproject.toml` | Dependencies, lint, types, tests, import contracts | 7, 10 | ☐ | ☐ |
| `backend/src/webhooks/core/errors.py` | Base error types | 3 | ☐ | ☐ |
| `backend/src/webhooks/core/clock.py` | Injectable clock for tests | 2, 4 | ☐ | ☐ |
| `backend/src/webhooks/domain/delivery_state.py` | Job states and allowed transitions (DR-09) | 2, 11 | ☐ | ☐ |
| `backend/src/webhooks/domain/retry_classes.py` | Failure → retry class (FR-DEL-13) | 2, 11 | ☐ | ☐ |
| `backend/src/webhooks/domain/retry_policy.py` | Schedules, jitter, Retry-After (FR-DEL-03, 12) | 4, 11 | ☐ | ☐ |
| `backend/src/webhooks/domain/subscriptions.py` | Event-type filters (FR-END-03) | 5 | ☐ | ☐ |
| `backend/src/webhooks/core/ids.py` | Prefixed ULIDs (DB-01, DR-02) | 12 | ☐ | ☐ |
| `backend/src/webhooks/domain/payload_envelope.py` | Exact `{type, timestamp, data}` bytes (FR-ING-06, DB-07) | 13 | ☐ | ☐ |
| `backend/src/webhooks/domain/fingerprint.py` | RFC 8785 + SHA-256 idempotency fingerprint (DR-06) | 13, 14 | ☐ | ☐ |
| `backend/src/webhooks/security/signing.py` | Standard Webhooks `v1` header (FR-DEL-01, FR-SEC-04) | 14 | ☐ | ☐ |
| `backend/src/webhooks/domain/ports.py` | `UnitOfWork` and `KeyProvider` Protocols (C.3) | 2, 10 | ☐ | ☐ |
| `infra/postgres/init-roles.sh` | Creates `webhook_app`, `webhook_worker`, `webhook_lookup` (C.5.4) | 9, 16 | ☐ | ☐ |
| `backend/migrations/env.py` | Runs migrations as the owner role | 17 | ☐ | ☐ |
| `backend/migrations/versions/0001_schema_and_grants.py` | 15 tables, 11 indexes, DB-16 grants | 15, 16 | ☐ | ☐ |
| `backend/migrations/versions/0002_rls_and_lookup_functions.py` | RLS on 12 tenant tables; 5 hardened lookup functions | 18, 19 | ☐ | ☐ |
| `backend/src/webhooks/api/main.py` | Builds the FastAPI app | 21 | ☐ | ☐ |
| `backend/src/webhooks/api/errors.py` | One error shape for every failure (FR-API-01) | 21, 22 | ☐ | ☐ |
| `backend/src/webhooks/api/middleware.py` | Request ID, `no-store`, JSON-only bodies (C.8.1) | 21, 22 | ☐ | ☐ |
| `backend/src/webhooks/domain/accounts.py` | User, membership and session records; email normalisation | 2, 24 | ☐ | ☐ |
| `backend/src/webhooks/security/passwords.py` | Argon2id hasher | 23 | ☐ | ☐ |
| `backend/src/webhooks/db/session.py` | `SqlUnitOfWork`: one transaction with tenant and user context | 18, 25 | ☐ | ☐ |
| `backend/src/webhooks/db/repositories/{tenants,users,memberships,sessions}.py` | SQL for the account tables | 17, 24 | ☐ | ☐ |
| `backend/src/webhooks/services/auth.py` | Register, login, authenticate, logout, me | 23, 24, 25 | ☐ | ☐ |
| `backend/src/webhooks/api/dependencies.py` | Bearer session authentication for routes | 21, 25 | ☐ | ☐ |
| `backend/src/webhooks/api/routes/v1/auth.py`, `api/schemas/` | Routes 1–4 and their request and response models | 21 | ☐ | ☐ |
| `backend/src/webhooks/domain/{api_keys,audit}.py` | API key and audit event records, known scopes | 26 | ☐ | ☐ |
| `backend/src/webhooks/services/{tenants,api_keys}.py` | Tenant settings; create, list, revoke keys | 26 | ☐ | ☐ |
| `backend/src/webhooks/db/repositories/{api_keys,audit}.py` | SQL for keys and the audit table | 17, 26 | ☐ | ☐ |
| `backend/src/webhooks/api/routes/v1/{tenant,api_keys}.py` | Routes 5–9 | 21, 26 | ☐ | ☐ |
| `backend/src/webhooks/api/pagination.py` | Signed cursors and page cutting | 28 | ☐ | ☐ |
| `backend/src/webhooks/domain/applications.py`, `services/applications.py`, `db/repositories/applications.py` | Applications by ID or external ID; archive on delete | 17, 21 | ☐ | ☐ |
| `backend/src/webhooks/api/routes/v1/applications.py`, `api/schemas/applications.py` | Routes 10–14 | 21, 28, 29 | ☐ | ☐ |
| `backend/src/webhooks/domain/event_types.py`, `services/event_types.py`, `db/repositories/event_types.py` | Event types: name rule, archive, `include_archived` listing | 17, 28 | ☐ | ☐ |
| `backend/src/webhooks/api/routes/v1/event_types.py`, `api/schemas/event_types.py` | Routes 15–18 | 21, 28, 29 | ☐ | ☐ |
| `backend/src/webhooks/security/ssrf.py` | Endpoint URL checks (FR-END-02, FR-END-10) | 30 | ☐ | ☐ |
| `backend/src/webhooks/domain/endpoints.py`, `services/endpoints.py`, `db/repositories/{endpoints,jobs}.py` | Endpoints, filters, quota, disable and delete with job cancelling | 17, 31 | ☐ | ☐ |
| `backend/src/webhooks/api/routes/v1/endpoints.py`, `api/schemas/endpoints.py` | Routes 19–26; route 26 reveals secrets, audited | 21, 28, 29 | ☐ | ☐ |
| `backend/src/webhooks/domain/secrets.py` | Sealed secret records, `whsec_` format, associated data (FR-SEC-01, NFR-SEC-04) | 2, 14, 33 | ☐ | ☐ |
| `backend/src/webhooks/security/encryption.py` | `EnvelopeCipher`: fresh data key and nonce per secret, behind the `SecretCipher` port | 33 | ☐ | ☐ |
| `backend/src/webhooks/security/key_provider/local.py` | Master key from a file; wraps and unwraps data keys (FR-SEC-06) | 33 | ☐ | ☐ |
| `backend/src/webhooks/db/repositories/secrets.py` | SQL for `endpoint_secrets` | 17, 33 | ☐ | ☐ |
| `backend/tests/unit/security/test_encryption.py` | Round trip, tampering, wrong context, wrong master key | 6, 33 | ☐ | ☐ |
| `backend/tests/security/test_ssrf_bypasses.py` | SSRF bypass suite (NFR-SEC-01) | 30 | ☐ | ☐ |
| `backend/Dockerfile`, `backend/.dockerignore` | The one image for api, migrate and partitions | 9, 34 | ☐ | ☐ |
| `docker-compose.yml` | postgres, migrate, api, partitions | 9, 34 | ☐ | ☐ |
| `backend/tests/integration/api/test_openapi_contract.py` | Schemathesis over every route (M3 exit check) | 6, 35 | ☐ | ☐ |
| `backend/src/webhooks/domain/messages.py`, `services/ingestion.py` | Send a message: envelope, size, fan-out, idempotency (FR-ING-01 to 06) | 13, 36 | ☐ | ☐ |
| `backend/src/webhooks/db/repositories/messages.py` | The ingestion SQL: claim key, message, jobs (C.5.5) | 17, 36 | ☐ | ☐ |
| `backend/src/webhooks/api/routes/v1/messages.py`, `api/schemas/messages.py` | Route 27 | 21, 37 | ☐ | ☐ |
| `backend/tests/integration/api/test_messages.py` | Idempotency, concurrency, fan-out and envelope tests (M4 exit check) | 6, 36 | ☐ | ☐ |
| `backend/src/webhooks/domain/delivery.py` | Lease, outcome and `decide`: what RECORD writes (C.6) | 2, 11, 38 | ☐ | ☐ |
| `backend/src/webhooks/db/repositories/jobs.py` | CLAIM, ATTEMPT START, RENEW, defer and RECORD SQL (C.5.6) | 15, 38 | ☐ | ☐ |
| `backend/src/webhooks/services/delivery.py` | One transaction per step; RECORD retries | 25, 38 | ☐ | ☐ |
| `backend/src/webhooks/security/http_transport.py` | The pinned-IP POST: Host, SNI, no redirects, no proxies, 15 s (FR-END-02) | 39 | ☐ | ☐ |
| `backend/tests/security/test_http_transport.py` | Local TLS servers prove pinning, SNI and error classes | 39 | ☐ | ☐ |
| `backend/src/webhooks/worker/dispatcher.py` | Claim loop, in-flight cap, lease renewer, graceful stop (C.7.8) | 40 | ☐ | ☐ |
| `backend/src/webhooks/worker/main.py` | Worker composition root and signal handling | 40 | ☐ | ☐ |
| `backend/migrations/versions/0004_fix_partition_date_parse.py` | Partition names checked before parsing a date from them | 41 | ☐ | ☐ |
| `backend/tests/integration/db/conftest.py` | Shared queue fixtures and fakes; the chaos receiver and loop helpers (moved from `test_worker.py`) | 6, 40 | ☐ | ☐ |
| `backend/tests/integration/db/test_worker.py` | Worker loop end to end with the chaos receiver | 40 | ☐ | ☐ |
| `tools/chaos-receiver/receiver.py` | Fake customer server that misbehaves on demand | 40 | ☐ | ☐ |
| `backend/src/webhooks/domain/logs.py` | Message status, deliveries and attempts as the log shows them | 42 | ☐ | ☐ |
| `backend/src/webhooks/db/repositories/logs.py` | The log queries: optional filters, derived status, keyset pages | 42 | ☐ | ☐ |
| `backend/src/webhooks/services/logs.py` | Routes 28–31, scoped to one application | 25, 42 | ☐ | ☐ |
| `backend/src/webhooks/api/routes/v1/attempts.py` | Routes 30–31 | 42 | ☐ | ☐ |
| `backend/tests/integration/api/test_logs.py` | Log filters, paging, exact bodies, isolation, scopes | 42 | ☐ | ☐ |
| `backend/src/webhooks/services/replay.py` | Route 32: replay to original endpoints, audited | 43 | ☐ | ☐ |
| `backend/src/webhooks/security/redaction.py` | Redaction and 4 KB cap of captured response bodies | 44 | ☐ | ☐ |
| `backend/tests/security/test_redaction.py` | Redaction cases, size cap, bad UTF-8 | 44 | ☐ | ☐ |
| `backend/tests/integration/api/test_replay.py` | Replay targets, refusals, scope, audit | 43 | ☐ | ☐ |
| `backend/src/webhooks/services/maintenance.py` | Hourly housekeeping: retention, cleanup, tenant deletion | 45 | ☐ | ☐ |
| `backend/src/webhooks/db/repositories/maintenance.py` | Batched deletes, children first | 45 | ☐ | ☐ |
| `backend/src/webhooks/services/health.py` | Readiness checks with a time limit | 46 | ☐ | ☐ |
| `backend/src/webhooks/worker/health.py` | The worker's probes on a bare asyncio server | 46 | ☐ | ☐ |
| `backend/migrations/versions/0005_worker_maintenance_reads.py` | Column reads the worker's deletes need | 45 | ☐ | ☐ |
| `backend/tests/integration/db/test_maintenance.py` | Retention, cleanup, in-flight hold, worker probes | 45 | ☐ | ☐ |
| `backend/tests/integration/api/test_tenant_deletion.py` | Route 34 end to end, API probes | 45 | ☐ | ☐ |
| `backend/src/webhooks/core/logging.py` | JSON log lines with IDs and redaction | 47 | ☐ | ☐ |
| `backend/config/logging.json` | Uvicorn's log configuration (dictConfig) | 47 | ☐ | ☐ |
| `backend/tests/security/test_log_redaction.py` | No secrets in logs; IDs per task | 47 | ☐ | ☐ |
| `backend/tests/security/test_fail_closed.py` | Missing security config stops the API; dev mode keeps auth (NFR-SEC-06) | 48 | ☐ | ☐ |
| `backend/tests/integration/db/test_queue.py` | Concurrency, gate, takeover and retry tests (C.5.9, C.6.4) | 6, 38 | ☐ | ☐ |
| `backend/openapi.json` | The committed API contract; a test fails if it drifts | 21 | ☐ | ☐ |
| `backend/migrations/versions/0003_partition_maintenance.py` | Owner-only function that creates and drops daily attempt partitions (DB-19) | 20 | ☐ | ☐ |
| `backend/src/webhooks/db/repositories/partitions.py` | Calls that function with bound parameters | 17, 20 | ☐ | ☐ |
| `backend/src/webhooks/cli/admin.py` | `maintain-partitions` command | 20 | ☐ | ☐ |
| `backend/tests/integration/db/` | Permission, isolation, constraint and lookup-function tests on real PostgreSQL (C.5.9) | 6, 16–19 | ☐ | ☐ |
| `.github/workflows/security.yml` | NFR-SEC-02 gate: Semgrep, Bandit, pip-audit, Trivy, gitleaks; weekly run as well | 49 | ☐ | ☐ |
| `.semgrep/sql-string-formatting.yml` (+ `.py` fixture) | Fails CI on SQL built with f-strings, `%`, `.format` or `+` (C.5.9, T27); the fixture is its test | 49 | ☐ | ☐ |
| `backend/tests/contract/generate.py` | Signs fixtures with the platform's own signer for the contract verifiers (NFR-COMP-01, FR-DEL-01) | 50 | ☐ | ☐ |
| `backend/tests/contract/verify.py`, `verify.mjs`, `verify.go` (+ `go.mod`, `go.sum`) | Verify each fixture with the official Python, JavaScript and Go libraries | 50 | ☐ | ☐ |
| `backend/tests/integration/db/test_reliability.py` | Reliability gates: no loss when workers and connections die, lease bound, shutdown release (NFR-REL-01, 02, 04, 05) | 51 | ☐ | ☐ |
| `.github/workflows/contract.yml` | NFR-COMP-01 gate: runs the generator and the three verifiers on push and PR | 50 | ☐ | ☐ |
| `.gitleaksignore` | Fingerprint of the one fake key in a redaction test | 49 | ☐ | ☐ |
| `.github/dependabot.yml` | Weekly updates for pip, the base image and actions (T29) | 49 | ☐ | ☐ |
| `infra/backup/backup.sh`, `restore.sh`, `Dockerfile` | Daily encrypted dump, off-machine copy, newest 7 kept; restore into a new database (DR-11) | 52 | ☐ | ☐ |
| `infra/backup/restore-test.sh`, `self-test.sh` | Release gate: backup → retention and encryption checks → restore → open every secret (DR-11, DR-14) | 52 | ☐ | ☐ |
| `backend/src/webhooks/services/restore_check.py` (+ `cli/admin.py check-secrets`) | Opens every stored secret with the loaded master key; prints IDs only | 33, 52 | ☐ | ☐ |
| `docs/operator-guide.md` | Backups, restore, master-key backup and loss, audit checkpoints (DR-11, DR-13, DR-14) | 52 | ☐ | ☐ |
| `infra/caddy/Caddyfile` (+ `caddy`, `tunnel` in `docker-compose.yml`) | Front proxy: 270,336-byte body limit with the API's error shape, HSTS; cloudflared quick tunnel, opt-in | 53 | ☐ | ☐ |
| `tools/load-tests/ingest.js`, `lists.js`, `delivery.sql`, `seed_attempts.sql`, `compose.bench.yml` | Benchmark: ingestion at a fixed rate, list queries over 1M attempts, delivery lag from the database (NFR-PERF-01 to 06) | 53 | ☐ | ☐ |
| `backend/migrations/versions/0007_due_tenants_probe.py` | `due_tenants()` as a `LATERAL` per-tenant probe with `LIMIT 1` through partial indexes (CR-11) | 53 | ☐ | ☐ |
| `backend/migrations/versions/0006_attempt_endpoint_index.py` | `endpoint_id` on attempts, backfilled with RLS lifted for the owner, and the route 31 index (CR-09) | 53 | ☐ | ☐ |
| `docs/benchmarks.md`, `docs/release-checklist.md`, `docs/asvs-mapping.md`, `docs/adr/README.md` | Release evidence: benchmark conditions and results, hand-checked gates, ASVS mapping, ADR index | 53 | ☐ | ☐ |
| `backend/migrations/versions/0008_v1_1_tables.py` | Every V1.1 table, policy, grant and lookup function (CR-12) | 54 | ☐ | ☐ |
| `backend/src/webhooks/security/signing.py`, `services/endpoints.py` (`rotate`) | `v2a` ed25519 signatures, rotation with a 24-hour overlap (FR-SEC-02, 07) | 54 | ☐ | ☐ |
| `backend/src/webhooks/services/members.py`, `db/repositories/invitations.py`, `api/routes/v1/members.py` | Invitations, roles, last-owner rule (FR-AUTH-04) | 54 | ☐ | ☐ |
| `backend/src/webhooks/services/auth.py` (`refresh`), `db/repositories/sessions.py` | Access and refresh tokens, family revocation (FR-AUTH-03) | 54 | ☐ | ☐ |
| `backend/src/webhooks/db/repositories/audit.py`, `domain/audit.py`, `services/audit.py` | Hash-chained audit log per tenant (FR-OPS-01) | 54 | ☐ | ☐ |
| `backend/src/webhooks/domain/delivery.py` (`counts_for_breaker`), `db/repositories/endpoints.py` (`count_failure`), `jobs.py` (claim) | Circuit breaker (FR-DEL-07) | 54 | ☐ | ☐ |
| `backend/src/webhooks/worker/dispatcher.py` | Fair share per tenant (FR-DEL-06) | 54 | ☐ | ☐ |
| `backend/src/webhooks/services/chores.py`, `db/repositories/replay_tasks.py`, `notices.py`, `integrations/mailer.py` | Bulk replay pages and failure notices (FR-LOG-04, FR-END-06) | 54 | ☐ | ☐ |
| `backend/src/webhooks/services/portal.py`, `api/routes/v1/portal.py`, `api/dependencies.py` | Customer portal: links, cookie sessions, CSRF, one application (FR-POR-01 to 03) | 54 | ☐ | ☐ |
| `backend/src/webhooks/observability/metrics.py`, `infra/prometheus/`, `infra/grafana/` | Prometheus metrics and the Grafana dashboard (FR-OPS-04, NFR-OBS-01, 03) | 54 | ☐ | ☐ |
| `backend/src/webhooks/api/rate_limit.py`, `integrations/valkey.py`, `api/middleware.py` | Rate limits per IP and credential (FR-OPS-05) | 54 | ☐ | ☐ |
| `backend/src/webhooks/security/key_provider/openbao.py`, `cache.py`, `__init__.py` | OpenBao Transit, 5-minute key cache, key ring (FR-SEC-06) | 54 | ☐ | ☐ |
| `dashboard/` | Next.js dashboard and portal page; tokens in HttpOnly cookies behind `/api/proxy` (CR-16) | 54 | ☐ | ☐ |
| `backend/tests/integration/api/test_auth_refresh.py`, `test_members.py`, `test_audit.py`, `test_bulk_replay.py`, `test_portal.py`, `test_metrics_and_rate_limits.py`, `test_event_type_schemas.py`, `test_endpoint_headers.py`, `test_payload_encryption.py`; `db/test_rate_limit_claim.py`, `test_auto_disable.py`, `test_audit_verifier.py`, `test_sealed_delivery.py` | V1.1, Should and Could tests, one file per feature (split from `test_v1_1.py`, `test_could_items.py`, `test_should_items.py`); shared `register_owner` and `login` in `api/conftest.py` | 54, 55, 56 | ☐ | ☐ |
| `backend/tests/unit/integrations/test_mailer.py`, `test_valkey.py`; `unit/security/test_webauthn.py`; `unit/domain/test_portal.py` | Unit tests with fakes (no SMTP, Valkey or browser): mailer config and login, limiter window and fail-open, passkey options and errors, portal scopes | 54, 55 | ☐ | ☐ |
| `.githooks/pre-push` | Git hook: runs `scripts/verify-block.ps1 -Mode fast` before a push and stops the push if it does not pass (`core.hooksPath`) | 7 | ☐ | ☐ |
| `.github/workflows/ci.yml` | CI in three jobs: `fast` (lint, types, import contracts, openapi sync, unit + security tests, no database), `integration` (PostgreSQL, whole suite, coverage gate; only after `fast`), `dashboard` (tsc + next build in node:22-slim) | 7 | ☐ | ☐ |
| `.githooks/pre-push` | Git hook: runs `scripts/verify-block.ps1 -Mode fast` before a push and stops the push if it does not pass (`core.hooksPath`) | 7 | ☐ | ☐ |

## Open questions

- **V2 scope (CR-19, 2026-12-17).** Every Won't and V2 item from the planning drafts is now a V2 requirement, built in sprints S0 to S10 (SDLC record C.11.5). Each sprint opens with its own design and ADRs. Open choices: transformation template language (S4), ML-DSA library and scheme label (S5), MinIO, SeaweedFS or Garage (S6), Kafka or Redpanda and how leases and fencing map onto a log (S7), kind or k3d (S9). Check memory on the 16 GB laptop before S7.
- **V1.1 verification prep (2026-12-16, nothing run).** Added tests: RLS policy shape for every tenant table, refresh-token expiry and a concurrent double refresh, stale-lease fencing for every outcome, invitation used/revoked/expired/already-member, portal cross-tenant and admin routes; dashboard `node --test` for `lib/api.ts` and `act()`. CI: test reports uploaded, dashboard `npm test` + `npm audit`, Trivy also scans the dashboard image. Suspected defects for Phase 2 are in `HANDOFF.local.md` §7 (dashboard logout leaves the `/api`-path refresh cookie; parallel 401s refresh the same token and trip reuse detection; per-IP rate limit sees Caddy's address; tenant purge deletes an in-flight job's open attempt).
- **V1.1 (2026-12-16) is written but untested.** Not run: any test, lint, types, import contracts, openapi regeneration, `npm install` / `next build`. Expect fixes on the first run.
- V1.1 gaps chosen on purpose: no email verification (an invitation is accepted by whoever is signed in with the invited email); jobs dead-lettered by the claim's settle statement (expired lease after the 10th attempt) send no notice; the `v2a` Go verifier was not written (Python and Node only); the dashboard has no lock file.
- **The nine Should items (2026-12-16) are written but untested**, like V1.1. Choices: the endpoint rate limit counts attempts started and jobs leased in the last second (errs low, not a token bucket); the worker's byte bound can overshoot by one claim; passkey login needs a browser with `PublicKeyCredential.parse*OptionsFromJSON`; the live attempt stream polls every 2 s and closes after 5 minutes (EventSource reconnects); the endpoint quota is per application, set only by the operator command. Not in the SDLC record yet as a CR.
- DR-13's checkpoint export reads `audit_chain_heads` as the owner, which works only while the owner bypasses RLS (superuser in the local image); a plain owner role needs a lookup function for it.
- Readiness of the worker still fails whenever the key provider cannot wrap, even if cached keys would let it deliver (FR-SEC-06 says "no cached key"); decide whether that is acceptable.

- OWASP ZAP (answered by CR-19: NFR-SEC-12, sprint S1) is listed in the tech table and the `security.yml` tree comment but is not in the NFR-SEC-02 gate; it needs a running stack. Left out of M7 block 3; decide whether it is V1.0 or later. **Not yet recorded in the SDLC record.**
- pip-audit checks the runtime dependencies (what ships), not the dev extras. Dependencies are not locked (T29 says "locked"): a lock file would make audits reproducible.
- An archived event type keeps its name (it is the primary key), so registering it again gets 409, and there is no route to restore it. Should POST of an archived name restore it instead?

- An archived application keeps its external ID, so the same external ID cannot be used again in that tenant (409). Should archiving free it (a migration changing `applications_external_id_uq` to `WHERE archived_at IS NULL`)?

- Repository ports are added with the service that first calls them (M3–M5), not up front: confirm in the SDLC record.

- DB-16 gives the worker DELETE without SELECT on some tables, but `DELETE … WHERE col = …` also needs SELECT on `col`: settle when the maintenance queries are written (M6).

- The design's port table (C.3) has only `KeyProvider`, but services may not import `cryptography`, so block 7 added a `SecretCipher` port that `security/encryption.py` implements. Add it to C.3 in the SDLC record.

- Route 26's response shape isn't spelled out in C.8.7. It returns `{"data": [{"version", "scheme", "secret", "valid_until"}]}`. Confirm or record it.

- The design puts Schemathesis in `tests/fuzz/`; it lives in `tests/integration/api/` to reuse the database and client fixtures. Move it if the layout matters.

- Starlette's 405 `Allow` header lists only the methods of the first route that matched the path (for example `POST` on `/v1/apps`, which also has GET). Harmless; revisit if a client relies on it.

- C.5.5 inserts the idempotency record (with the stored response) before reading the endpoints, but the response includes `endpoints_matched`, so M4 reads the endpoints first. Record this order in the SDLC record.

- The design names `db/repositories/messages.py` and `idempotency.py`; M4 keeps the four ingestion statements in one `SqlIngestionRepository` in `messages.py`.

- C.6.1 says a 410 sets `cancel_reason` without naming it; M5 uses `endpoint_gone` for the 410 job itself and `endpoint_disabled` for the others. Record it in the SDLC record.

- Logs use the standard library instead of structlog (named in the tech table): about 60 lines, no new dependency. Record the change in the SDLC record or switch if structlog's features are wanted.

- The API's access line has the tenant ID once authentication has run; a request refused before that (bad key, 415) has none. Uvicorn lines from before the first request carry no IDs.

- Every worker runs the maintenance loop, so with several workers the passes overlap. The batched deletes are safe to run twice at once (a row already deleted is simply skipped), but they do the work twice; a PostgreSQL advisory lock would let one worker run it. Decide before scaling the worker.

- Route 34 returns 202 with `{"deletion_requested_at"}`; C.8.6 gives no body. A second delete gets 403 `not_a_member`, not 404 or 409, because membership checks already ignore the tenant. Record both in the SDLC record.

- Retention deletes only finished jobs, so a job still retrying keeps its message past the retention window until it finishes. Replays of a message close to the window may lose their history soon after.

- Route 32's response is `{"data": [{"endpoint_id", "job_id"}]}`; C.8.6 says only "new job IDs". Replay to all with no enabled original endpoint returns 202 with an empty list rather than an error. A named endpoint that never got the message is 422 `validation_failed` with detail code `not_delivered`, because C.8.3 has no code of its own for it. Record all three in the SDLC record.

- A replay that commits while the same endpoint is being disabled can leave a pending job on a disabled endpoint (the disable's cancel does not see the uncommitted job). It is never sent, because the claim reads only enabled endpoints; it would be sent if the endpoint is enabled again. Ingestion has the same window. Lock the endpoint row in both if that matters.

- The capture patterns are broad on purpose and will sometimes hide harmless text (any key containing "key", for example). Reading the excerpt counts toward the 15-second limit, so a receiver that sends headers fast and then trickles the body ends as a timeout.

- Route 31's `status` filter is not defined in C.8.6. M6 reads it as `succeeded` (a recorded attempt with no error) and `failed` (any recorded error); an attempt still running matches neither. Record it in the SDLC record.

- A message's status counts replay jobs too, so a replay that is still waiting makes the message `pending` again. That follows C.8.6's precedence; check it reads well once replay (route 32) exists.

- Route 30 reads the whole message, body included, only to prove it belongs to the application. Fine at 256 KB; add an exists query if the M7 list benchmark shows it.

- The chaos receiver is not a Compose service yet: the SSRF guard rightly refuses its private address, so the worker cannot reach it inside Compose. Using it for the M7 benchmark and chaos tests needs a decision, for example an operator allowlist of private hosts that is off by default. The tests run it in-process with a URL check that answers 127.0.0.1.

- Fair scheduling (FR-DEL-06) is V1.1. Until then the loop makes one claim per due tenant per pass, in due order, so one tenant's backlog takes at most its share of each pass.

- The byte bound on in-flight work (FR-DEL-10, Should) is not built; only the count (100) is.

- On SIGTERM a send still running after 25 s is cancelled and its lease left to expire (at most 60 s), not released at once. NFR-REL-04 says "finishes or releases"; requests time out at 15 s, so this path only runs if the database hangs.

- Migration 0004's fix cannot be proved by a test, because the bug depends on the plan PostgreSQL picks. It showed up when the worker tests ran after the other database tests.

- The transport opens a new HTTP client for every attempt, so no TLS connection is reused. A shared pool keys connections by IP and could reuse one opened for another host name. Revisit with the M7 benchmark.

- Response capture (FR-LOG-02, off by default per tenant) is not built: the body is never read, so `response_excerpt` stays null. It needs the redaction module of C.7; decide its milestone.

- A URL that fails the attempt-time check because its host no longer resolves is recorded as `dns` (long retry); any other refusal is `ssrf_blocked` (no retry).

- C.5.9 asks for rotation with 10,000 jobs per endpoint; the test uses 200, because the order, not the volume, is under test. The volume belongs in the M7 benchmark.

- C.8.3 has no code for 405; the API answers `method_not_allowed`. Add it to the error table in the SDLC record.

- "Token reuse" in NFR-SEC-01 means refresh-token reuse (FR-AUTH-03, V1.1). In V1.0 it is covered by a logged-out session and a revoked key being refused on the next request. "Signature replay" is stopped by the receiver (T19); the platform's part is that the ID and timestamp are signed, which `test_signing.py` checks. Portal scope and CSRF are V1.1.

- **DR-13 deferred to V1.1** (user decision, 2026-12-14): the audit hash chain (FR-OPS-01) is V1.1, so V1.0 backups export no chain heads; the operator guide says a superuser can change audit entries in V1.0. **Not yet recorded in the SDLC record** (traceability row for DR-13 and C.5.8 "Backups").

- **The three Could items (2026-12-16, CR-18) are written but untested**, like V1.1. Choices: a schema checks only `data`, not the envelope; remote `$ref` is refused, so no schema can make the API fetch a URL; custom headers are stored lowercase, reserved names (`content-type`, `host`, `user-agent`, `webhook-*`, hop-by-hop) are refused and the platform's headers win anyway; payload encryption applies only to messages sent after it is turned on (old rows stay plaintext, turning it off leaves sealed rows sealed); each sealed body has its own data key, so ingestion makes one key-provider wrap per message (slow with OpenBao) and one extra short read of the tenant row per message. No dashboard controls for these three yet (API only).
- DR-14's "rotate every endpoint secret" uses endpoint replacement in V1.0 (create, reveal, delete), because the rotate route (FR-SEC-02) is V1.1. Messages sent before the replacement cannot reach the new endpoint (replay targets original endpoints only).

- A secret sealed by a master key that is no longer loaded makes `EnvelopeCipher.open` raise `ValueError`, which `DeliveryService.deliver` does not catch (only `KeyProviderUnavailableError`); the behaviour for such jobs is not tested. Decide whether a missing key should defer or dead-letter.

- The backup image (`infra/backup/Dockerfile`) is not scanned by Trivy in CI (only the backend image is).

- **Benchmark findings (M7 block 7, `docs/benchmarks.md`):** run 1 found three limits, fixed by CR-08 (dispatcher no longer skips a tenant that is only at its endpoint caps; 0.25 s idle pause), CR-09 (`endpoint_id` on attempts + index, migration 0006) and CR-10 (4 API processes). Run 2: delivery lag p95 306 ms and list queries p95 25 ms now meet their targets; ingestion reached 117 msg/s (target 500). CR-11 (migration 0007) made `lookup.due_tenants()` a per-tenant index probe: 60 ms → 2.4 ms at 100k due jobs, PostgreSQL 620% → 402% CPU under load (run 3). **Still open, needs a decision:** delivery stays at ~22/s per tenant with 2 endpoints, bounded by the per-endpoint row lock at ATTEMPT START and RECORD (DB-15, ADR 0010) and the 10-in-flight cap (DB-13); and the API spends about 34 ms of CPU per message (profile it). `delivery_jobs_due_global` may now be unused.

- The compose owner role is a superuser (shortcut in `docker-compose.yml`). The API does not use it, but make it a plain role before the tunnel exposes a real deployment.

- Caddy answers an oversized body with `request_id: null` (it has no request ID); every other error carries one.

## Weak spots

(Filled in after each question set: questions answered wrong, to revisit.)
