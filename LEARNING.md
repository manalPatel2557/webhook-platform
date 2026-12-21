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
| 59 | Verification and lock files: hashed locks (`--require-hashes --no-deps`), a dev lock constrained by the runtime lock; why a skipped test is not a pass; what a fake proves and what only a real service proves; why PostgreSQL's bootstrap user must stay a superuser | `backend/requirements.lock`, `backend/requirements-dev.lock`, `infra/postgres/init-roles.sh`, `.github/workflows/ci.yml` | ☐ | ☐ | |
| 60 | A plain database owner: role attributes are never inherited but privileges are (`WITH INHERIT`, `SET`); `ALTER FUNCTION ... OWNER TO` needs membership and the new owner's CREATE on the schema; `FORCE ROW LEVEL SECURITY` also stops `pg_dump`; `ALTER DEFAULT PRIVILEGES` during a restore; idempotent role scripts with `\gexec` | `infra/postgres/init-roles.sh`, `infra/backup/backup.sh`, `infra/backup/restore.sh`, `tests/integration/db/test_schema_and_grants.py` | ☐ | ☐ | |
| 61 | Mutual TLS between containers: a private CA, SAN and client certificates; who owns a key file and why PostgreSQL refuses a loose one; `pg_hba.conf` (`hostssl`, `clientcert=verify-ca`); a sidecar in a shared network namespace; why an internal Docker network has no public DNS, and checking addresses yourself when someone else resolves the name | `scripts/gen-mtls-certs.py`, `docker-compose.split.yml`, `infra/postgres/pg_hba.split.conf`, `infra/caddy/Caddyfile.dashboard-mtls`, `security/http_transport.py` (`EgressResolver`) | ☐ | ☐ | |
| 62 | Autoscaling under row-level security: a SECURITY DEFINER count for a role that reads nothing else; bounded counting; why the egress proxy must scale with the workers; default-deny network policies; secrets in OpenTofu state | `migrations/versions/0021_*.py`, `infra/k8s/base/`, `infra/terraform/` | ☐ | ☐ | |
| 63 | Outages of Kafka, S3 and Valkey: why an idempotent producer that never gives up hangs a relay; at-least-once pointers with a fenced claim; failing open or closed; Toxiproxy | `integrations/kafka_client.py`, `services/outbox.py`, `tests/integration/db/test_live_infra.py` | ☐ | ☐ | |
| 64 | Cost of finding nothing: why `LIMIT 1` still reads a whole backlog when no row passes the filter; `CASE WHEN EXISTS` as an early exit; plan caching in PL/pgSQL against a SQL function; counting rows read with `pg_stat_xact_user_tables` in a test | `migrations/versions/0022_*.py`, `tests/integration/db/test_rls_and_lookups.py` | ☐ | ☐ | |
| 65 | Poison jobs: an exception that escapes before an attempt row exists is a crash, not a failure, so the lease expires and the job is reclaimed forever; AES-GCM `InvalidTag` as a permanent integrity error; translating a library exception at the layer boundary; `no_retry` against a long retry for errors that can never succeed (P1-02) | `security/encryption.py`, `services/delivery.py`, `config/retry_classes.toml`, `tests/integration/db/test_worker.py` | ☐ | ☐ | |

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
| `infra/postgres/init-roles.sh` | Creates the owner, app, worker, lookup and backup roles as the bootstrap superuser (C.5.4, ADR-0032) | 9, 16, 60 | ☐ | ☐ |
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
| `backend/requirements-dev.lock` | Hashed versions of the runtime and dev tools; CI installs from it when it exists | 59 | ☐ | ☐ |
| `scripts/split-smoke.sh`, `scripts/split_probe.py` | Live check of the split stack with throwaway secrets: refusals, delivery, egress and failure isolation | 61 | ☐ | ☐ |
| `scripts/live-infra.sh`, `tools/live-infra/compose.yml` | Real Kafka, S3 and Valkey, each cut off and brought back | 63 | ☐ | ☐ |
| `scripts/k8s-smoke.sh` | Live checks of a test cluster: roles, policies, delivery, autoscaling | 62 | ☐ | ☐ |
| `scripts/pq-smoke.sh` | Names the TLS group the post-quantum proxy negotiates | — | ☐ | ☐ |

## Open questions

All V1.1/Could/Should open questions, D1–D6 decisions, CR-20, and CR-21 reconciliation items
have been resolved and recorded across `docs/sdlc/SDLC-record.md` §C.13 and `docs/adr/README.md`
(ADR-0024..0030). Remaining architectural trade-offs documented for study:

- Schemathesis lives in `tests/integration/api/` (instead of `tests/fuzz/`) to reuse DB/client fixtures; Starlette `405` `Allow` lists only the first matched route's methods.
- Retention deletes only finished jobs; retrying jobs past retention keep their message until finished (or exported to S3 archives when enabled).
- V1.1 gaps kept on purpose: no email verification on invitations; dead-lettered expired leases after attempt 10 send no notice; dashboard portal SSR route handlers / `merged()` refactoring remain P3.
- Dashboard still serves `nginx`-free Next.js distroless behind Caddy (`request_id: null` on Caddy's own 413 body).
- `webhook_owner` may `SET ROLE` to two BYPASSRLS roles. Why is that no extra access for a role that owns the tables?
- Any internal certificate opens a connection to any internal server. What would it take to allow only the worker to call the egress proxy's `/forward`?
- `pooled_engine` (`db/session.py`) has no overflow. Why can 10 kept connections serve more requests than 5 kept and 10 temporary ones, above all with TLS?
- The Kafka broker was down and every message still arrived. Which metric or alert would have shown it?
- Dependabot edits `pyproject.toml`, not the lock files: how should the locks be refreshed?
- A damaged sealed value now dead-letters at once (`unsealable`, P1-02). A replay of that dead job fails the same way until the row is repaired or the secret rotated: should the dashboard say so?

## Weak spots

(Filled in after each question set: questions answered wrong, to revisit.)
