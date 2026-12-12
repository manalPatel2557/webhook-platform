# Project context and V1 build scope

Handoff for Claude Code and for any new chat. It summarises everything decided so far, says exactly what to build in V1 and what not to, and records how the author wants to work. The detailed source of truth is `docs/sdlc/SDLC-record.md` (planning, requirements RB-1.4, design DS-1.5). If this file and the SDLC record disagree, the SDLC record wins.

Last updated: 11 December 2026.

---

## 1. Who and why

- **Author:** Manal Patel, a student building three industry-level resume projects to apply for internships. Time is short, so the plan is **build first, study afterwards** (section 6).
- **The three projects:**

  | # | Project | Domains | State |
  | --- | --- | --- | --- |
  | 1 | **webhook-platform** (this repo) | Backend, DevOps, security, distributed systems | Planning, requirements and design done; coding at M1 |
  | 2 | AI engineering project built on RAG | LLMs, retrieval, evaluation | Problem not chosen yet |
  | 3 | ML/DL + MLOps + distributed systems, likely real-time fraud detection | Modelling, pipelines, scale | Not started |

- **Fixed constraints:** ₹0 cost (open-source only, no paid cloud, public GitHub repo, demo from the laptop through Cloudflare Tunnel); one developer; 16 GB laptop; Python 3.12, FastAPI, SQLAlchemy 2 async, Alembic, HTTPX, PostgreSQL 16, Docker Compose, GitHub Actions; custom asyncio workers (no Celery); modular monolith with closed layers.

## 2. What the project is

A self-hostable, multi-tenant webhook delivery platform. SaaS companies send events to it through an API; it delivers them to their customers' HTTP endpoints reliably and securely, so one failing customer cannot slow down the rest. It follows the Standard Webhooks specification.

## 3. Decisions already made (do not reopen without a change request)

| Topic | Decision |
| --- | --- |
| Baselines | Requirements **RB-1.4** (108 requirements: 67 functional, 27 non-functional, 14 data rules). Design **DS-1.5**. Any change goes through a change request (SDLC record B.16) |
| CR-01 (accepted) | A 429 pauses the whole endpoint until its `Retry-After` (5 s default); in-flight requests finish; afterwards one request at a time until a request **started after** the pause succeeds; a later 429 may extend the pause, never shorten it |
| CR-02 (accepted) | Seven editorial fixes to the requirements |
| CR-03 (accepted) | Signatures: HMAC `v1` by default from V1.0; ed25519 **`v2a`** per endpoint from **V1.1** (FR-SEC-07). `v2a` signs `{endpoint id}.{webhook-id}.{timestamp}.{body}` → SHA-256 → pure ed25519; keys `whsk_` (private, never revealed) and `whpk_` (public). Official libraries do not cover `v2a`, so contract tests use verifiers written from the spec |
| CR-04 / DB-08 (accepted) | `delivery_attempts` is **partitioned by day** on `started_at` from the first migration; partitions created 7 days ahead and dropped after retention by `cli/admin.py maintain-partitions`, run hourly under the **owner** role (DB-19). No default partition. Unique indexes across partitions are impossible, so "one open attempt per job" and "no repeated attempt number" are kept by the protocol and checked by tests |
| Queue | PostgreSQL with `FOR NO KEY UPDATE SKIP LOCKED`, 60 s leases renewed every 20 s, fencing tokens, global lock order endpoint → job → attempt (DB-15), no reaper process |
| Sessions in V1.0 | Opaque 1-hour bearer tokens, stored as SHA-256 hashes (DB-14). Refresh tokens and cookies are V1.1 |
| Body storage | Exact envelope bytes (`bytea`), never re-serialised (DB-07) |
| Tenant deletion | `DELETE /v1/tenant` (route 34) marks the tenant `deleting`; maintenance removes rows within 7 days, keeps audit events and a nameless tombstone (DB-17) |

## 4. V1 scope, strictly

V1 ships in two increments. **Build V1.0 now. Do not build anything marked V1.1, Should, Could or Won't until V1.0 is finished and the author says so.**

### 4.1 BUILD NOW: V1.0 (40 Must requirements, milestones M1–M7)

| Group | Requirement IDs | In short |
| --- | --- | --- |
| Auth | FR-AUTH-01, FR-AUTH-05 | Register and log in (Argon2id); every request checked against role or key scopes |
| API keys | FR-KEY-01, 02, 03 | Scoped 256-bit keys shown once; list by prefix; instant revocation with an append-only audit row |
| Applications | FR-APP-01, 02 | CRUD with optional external ID; registered event types |
| Endpoints | FR-END-01, 02, 03, 09, 10 | CRUD, enable and disable; SSRF checks at save and send time; filters (`exact`, `prefix.*`, `*`); disable cancels waiting jobs; HTTPS only outside dev mode |
| Secrets | FR-SEC-01, 04, 06 (local key file) | `whsec_` 32-byte secrets with envelope encryption; versioned signature schemes; key-provider interface with a local master-key file |
| Ingestion | FR-ING-01 to 06 | Send a message; idempotency keys (24 h, RFC 8785 fingerprint); commit before 202; message + jobs in one transaction; 256 KB limit; `{type, timestamp, data}` envelope |
| Delivery | FR-DEL-01 to 05, 09, 11 to 14 | Standard Webhooks `v1` signing; 2xx in 15 s is success; long and short retry schedules; dead-lettering; leases with fencing; no redirects; 410 disables; 429 pause (CR-01); retry classes from config; no transaction during HTTP |
| Logs and replay | FR-LOG-01, 02, 03, 06 | List messages and attempts with error classes; response capture off by default and redacted; replay one message; lists omit bodies, page size ≤ 100 |
| Operations | FR-OPS-03, 07 | `/healthz` and `/readyz` per process; no secrets in logs |
| API conventions | FR-API-01, 02, 03 | One error shape; cursors bound to sort and filter (`invalid_cursor`, `cursor_mismatch`); 409 on duplicates |

Also in V1.0:
- **API routes 1–34** from SDLC record C.8.6 (route 34 is tenant deletion).
- **Data rules DR-01 to DR-14** (RLS on every tenant table, prefixed ULID IDs, UTC, 30-day retention, daily attempt partitions, backups).
- **Every non-functional *Gate*** that applies to V1.0 features (C.11.2): security suite, scanners, RLS and roles, encryption, coverage ≥ 80% on `domain/`, `services/`, `security/`, import contracts, JSON logs, `docker compose up` works, `v1` contract tests with the official Python, JavaScript and Go libraries, ₹0 cost.
- **Performance targets** (NFR-PERF-01 to 04, NFR-REL-03, NFR-SCAL-01) are *measured and published* in M7, not release blockers.

### 4.2 Milestones and their state

| Milestone | Scope | Exit check | State |
| --- | --- | --- | --- |
| M1 | Repo, CI, `core/` and `domain/` | Unit tests green; import contracts in place | **Done** (see 4.3) |
| M2 | Roles, Alembic migrations, RLS, lookup functions, attempt partitions and `maintain-partitions`, repositories | C.5.9 permission and isolation tests green on real PostgreSQL 16 | **Done** (repositories move to the milestone that first uses them; the hourly Compose service arrives with the Dockerfile in M3) |
| M3 | Auth, API keys, applications, event types, endpoints (routes 1–26) | Contract tests against `openapi.json` | **Done** (blocks 1–8: API foundation; register, login, logout, me; tenant settings and API keys; applications, key authentication, signed cursors; event types; endpoints and SSRF checks; signing secrets and envelope encryption; Dockerfile, Compose services and Schemathesis contract tests) |
| M4 | Ingestion (route 27) | Idempotency and concurrency tests | **Done** (see 4.3) |
| M5 | Worker: claim, attempt start, renew, record, chaos receiver | C.5.9 and C.6.4 queue tests, including four workers and deadlock tests | **Done.** Queue, outbound sender, worker loop, chaos receiver |
| M6 | Logs and replay (routes 28–32), tenant deletion (route 34), health (route 33) | Remaining V1.0 acceptance criteria | **Done:** blocks 1 (routes 28–31, the delivery log), 2 (replay, response capture) and 3 (health, tenant deletion, maintenance). |
| M7 | Reliability, security and contract suites; backups; first benchmark | All V1.0 release gates (C.11.2) | — |

**Resume priority:** M1–M5 give a working, tested delivery path and are enough to start applying. M6–M7 follow before V1.0 is called done.

### 4.3 Done so far (commits on `main`)

- **Commit 1, skeleton:** layer packages; `backend/pyproject.toml` with ruff, strict mypy, pytest, the 80% coverage gate and 7 import-linter contracts; `docker-compose.yml` (PostgreSQL only); `.github/workflows/ci.yml`; `CLAUDE.md`; `LEARNING.md`; `docs/sdlc/SDLC-record.md`.
- **Commit 2, domain:** `core/errors.py`, `core/clock.py`; `domain/delivery_state.py` (states, T1–T10); `domain/retry_classes.py` + `config/retry_classes.toml`; `domain/retry_policy.py` (schedules, jitter, `Retry-After`, 429 pause); `domain/subscriptions.py`. 92 tests, 100% coverage of `domain/`. CI green.

- **Commit 3, M1 gaps:** `core/ids.py` (prefixed Crockford ULIDs, DB-01); `domain/payload_envelope.py` (exact envelope bytes, `Decimal` digits kept, FR-ING-06, DB-07); `domain/fingerprint.py` (RFC 8785 + SHA-256, DR-06, tested with the RFC's own examples); `security/signing.py` (`v1` header, one signature per active secret, tested with the Standard Webhooks reference vector); `domain/ports.py` with `UnitOfWork` and `KeyProvider` only.

**Scope note:** the repository Protocols listed in design C.3 are added to `domain/ports.py` with the service that first calls them (M3–M5), so their records are designed against real use.

- **M2 block 1:** `infra/postgres/init-roles.sh` creates the roles (cluster-wide, so outside Alembic); migration `0001` creates schemas, the 15 tables, the 11 C.5.7 indexes and the DB-16 grants; 22 database tests run as `webhook_app` and `webhook_worker` against PostgreSQL 16, locally and in CI. Migrations are forward-only. Locally, run `docker compose down -v` once so the role script runs.
- **M2 block 2:** migration `0002` forces RLS on the 12 tenant tables (plus `own_memberships`) and adds `lookup_api_key`, `lookup_session`, `revoke_session`, `purge_sessions` and `due_tenants`, each `SECURITY DEFINER`, owned by `webhook_lookup`, with a pinned `search_path` and one caller role. `lookup_portal_link` waits for the V1.1 portal tables. The `UnitOfWork` adapter arrives with the first repository (M3); tests set `app.tenant_id` the same way.
- **M2 block 3:** migration `0003` adds the owner-only PL/pgSQL function `maintain_attempt_partitions(today, days_ahead, retention_days)`; `python -m webhooks.cli.admin maintain-partitions` calls it through `db/repositories/partitions.py` and keeps today plus 7 days ahead, dropping partitions whose day ended before `WEBHOOK_RETENTION_DAYS` (1–90, default 30). Until the Compose service exists, run it by hand after `alembic upgrade head`.
- **M3 plan:** (1) API foundation; (2) register, login, logout, me (routes 1–4) with `UnitOfWork` and the first repositories; (3) tenant and API keys (5–9); (4) applications and signed cursors (10–14); (5) event types (15–18); (6) endpoints, filters, SSRF (19–25); (7) secrets, key provider, encryption (26); (8) Dockerfile and the Compose `api` and hourly `partitions` services.
- **M3 block 1:** `api/main.py` (`create_app`), `api/errors.py` (the C.8.3 shape for every error, including unhandled ones, with no stack trace), `api/middleware.py` (`req_` request ID, `Cache-Control: no-store`, 415 for non-JSON bodies). `openapi.json` is committed; a test fails if it differs from the app (`make openapi` regenerates it).
- **M3 block 2:** routes 1–4. `security/passwords.py` (Argon2id), `services/auth.py` (`whs_` tokens stored as SHA-256, 1-hour expiry, dummy hash for unknown emails), `db/session.py` (`SqlUnitOfWork.begin(tenant_id=, user_id=)` as a context manager; this replaced the M1 placeholder port), one repository module per account table, `api/dependencies.py` (bearer session). Tests run end to end through the API on PostgreSQL; services coverage therefore needs the database, so run `make check` with it up. The two `Contained` import contracts now allow indirect imports, so entry points can build security adapters; direct imports of `argon2`, `cryptography` and `httpx` outside `security/` stay forbidden.
- **M3 block 3:** routes 5–9. `X-Tenant-Id` resolves to a `TenantMember` (403 `not_a_member` otherwise); only owners change settings. Keys are `whk_<key id>_<secret>`, secret stored as SHA-256, scopes checked against `domain/api_keys.SCOPES`; key routes refuse API keys (403). Creation and revocation write `audit_events`. Lesson: `memberships` has two permissive RLS policies that PostgreSQL ORs, so `role_of` names the tenant explicitly; a test caught it. Key listing is one page of 100 with `next_cursor: null` until signed cursors land in block 4. Coverage now tracks greenlets (SQLAlchemy async). Not yet tested: non-owner roles other than viewer, key authentication itself (block 4).
- **M3 block 4:** routes 10–14. `authorize(scope)` in `api/dependencies.py` accepts an API key (tenant fixed by the key; revoked keys and keys of non-active tenants get 401; `last_used_at` written at most once a minute) or a session with `X-Tenant-Id` (400 without it); owners hold every scope, other roles only `:read` until V1.1's role matrix. `{app}` is an `app_` ID or an external ID; DELETE archives (endpoint disabling joins in block 6). `api/pagination.py` signs cursors with `WEBHOOK_CURSOR_KEY` (new setting, at least 32 characters); routes 8 and 11 page with `limit` 1–100 (default 50) and `cursor`. Open question: an archived app keeps its external ID (see LEARNING.md).
- **M3 block 5:** routes 15–18. Names follow the database rule (dot-separated `[a-zA-Z0-9_]` words, at most 100 characters here); descriptions at most 500. PATCH changes only the description; DELETE archives; archived types are listed only with `include_archived=true`, which is part of the cursor binding. Ingestion (block 7) will refuse unregistered or archived types with 422 `unknown_event_type` (DB-02). Open question: an archived name stays taken (see LEARNING.md).
- **M3 block 6:** routes 19–25. `security/ssrf.py` (`SsrfGuard` behind the `UrlGuard` port) checks URLs on save: https only unless `WEBHOOK_DEV_MODE=true`, no userinfo, canonical IP literals only, every resolved address public (`is_global`, multicast, IPv4-mapped, NAT64 and 6to4 handled). DNS runs before the transaction opens. `create_app` takes a resolver so tests fake DNS. Exact filters must name registered, unarchived event types; duplicates are dropped. Quota of 50 non-deleted endpoints per application, enforced under a row lock on the application. Disable, delete and application archive cancel pending and retrying jobs (`endpoint_disabled`). Deferred: the signing secret and `signing` field (block 7); secret destruction on delete and attempt-time URL checks with a pinned IP (M4, M6).

- **M3 block 7:** route 26 and the `signing` field. Creating an endpoint also stores secret version 1 (scheme `v1`): 32 random bytes sealed by `security/encryption.py` (AES-256-GCM, a fresh data key and 12-byte nonce per secret, `{tenant}/{endpoint}/{version}` as associated data) with the data key wrapped by `security/key_provider/local.py` (RFC 3394 under the master key in `WEBHOOK_MASTER_KEY_FILE`, a new required setting; the API won't start without it). Sealing and opening happen outside the transaction. Services reach the cipher through a new `SecretCipher` port. `GET .../endpoints/{id}/secret` needs `secrets:reveal`, returns each active version as `whsec_` + Base64, and writes a `secret.revealed` audit event. `cryptography` is a new dependency. Deferred: the 5-minute unwrapped-key cache (no use with a local key; comes with OpenBao in V1.1), rotation (V1.1).

- **M3 block 8:** `backend/Dockerfile` (multi-stage, uid 10001, served by `uvicorn`, a new dependency) builds one image for three new Compose services: `migrate` (`alembic upgrade head` as the owner, then exits), `api` (on `127.0.0.1:8000`, read-only filesystem, master key as a Compose secret) and `partitions` (`maintain-partitions` every hour, DB-19). `docker compose up -d --build` now starts the whole V1.0-so-far stack; `.env` needs `WEBHOOK_CURSOR_KEY` and `WEBHOOK_MASTER_KEY_FILE`. M3 exit check: `tests/integration/api/test_openapi_contract.py` runs Schemathesis (new dev dependency) over every route except logout with an owner session: no 500s, documented statuses and bodies, valid data accepted, invalid data rejected. It found and fixed: the contract documented FastAPI's 422 body instead of the one error shape (now `4XX`/`5XX` → `ErrorOut`); 405s lost the `Allow` header; email, API key scopes and endpoint filters were under-documented (now `format: email`, an `enum` and a `pattern`). Schema-valid data may get 400 (a forged cursor), never 422.

- **M4:** route 27, `POST /v1/apps/{app}/messages` with `messages:write`. `services/ingestion.py` builds the envelope bytes once (`domain/payload_envelope.py`, decimals and big integers keep the sender's digits, DB-07), rejects envelopes above 262,144 bytes with 413 (requests above the proxy's 270,336 too), then in one transaction resolves the app, requires a registered event type (422 `unknown_event_type`), matches filters of enabled endpoints in Python (DB-11), claims the idempotency key (C.5.5, DB-03; an expired key is taken over), stores the message and one `pending` job per match. A live key with the same RFC 8785 fingerprint returns the stored 202 with `Idempotent-Replayed: true`; a different fingerprint is 409 `idempotency_conflict`. `data` must be a JSON object; NaN, Infinity and lone surrogates are 400. A lost database is 503 `unavailable`, never 202 (FR-ING-03). The route parses the body itself (FastAPI would turn decimals into floats) and documents it with `openapi_extra`. Tests cover 20 concurrent duplicates (one message), replay, conflict, expiry, tenant scoping, fan-out, exact bytes, size and envelope errors, scopes and 503; Schemathesis now covers route 27 too.

- **M5 block 1:** the queue of C.5.6 in `db/repositories/jobs.py` and `services/delivery.py` (`DeliveryService`, one transaction per step, run as `webhook_worker`). CLAIM locks endpoints (`SKIP LOCKED`, rotation by `last_claimed_at`), settles expired leases that may not be sent again (dead after attempt 10, cancelled on a disabled endpoint), and leases up to the free slots (1 while the 429 gate is closed), closing taken-over attempts as `lease_expired`. ATTEMPT START, RENEW, the key-provider deferral (T4) and RECORD are fenced by the token. RECORD locks the endpoint first, decides with the pure `domain/delivery.decide` (retry schedule, Retry-After against the database clock, T8 on a disabled endpoint, 410 disables and cancels with an audit event), requires exactly one attempt row, then applies success (only the probe opens the gate) or a 429 pause. `SqlUnitOfWork.begin` turns deadlocks, lock timeouts and lost connections into `TransientDatabaseError` (503 in the API); RECORD retries up to 3 times and, after a commit it could not confirm, checks its own attempt row. Tests: two and four workers, 1,000 rounds with no deadlock, the in-flight limit, rotation, gate and probe, takeover, settling, missing attempt, disable during flight, 410, deferral, forced deadlock before and after commit, `due_tenants` behind a pause, and a scan that only the claim sets `in_flight`.

- **M5 block 2:** `security/http_transport.py` (`PinnedTransport`), the only outbound HTTP client: it POSTs to the address the SSRF guard just checked, with the URL's host as Host, TLS SNI and certificate name; no redirects, no environment proxies, 15 s for the whole request, and the response body is never read. Failures come back classified (timeout, tls, connect, redirect, http) with every `Retry-After` value and the `Date` header. `DeliveryService.deliver(lease)` does one attempt: reads the URL and stored body under the lease, opens the active secrets (deferring on `KeyProviderUnavailableError`), ATTEMPT START, the URL check again (`ssrf_blocked`, or `dns` if the host does not resolve), the signed POST with `webhook-id`, `webhook-timestamp`, `webhook-signature` and `user-agent`, then RECORD. `SsrfGuard.check` now returns the checked addresses. httpx moved to the runtime dependencies. Tests: a local TLS server with a certificate for an unresolvable name proves the pinning, Host, SNI, exact body and ignored proxy; redirect, 429 headers, wrong certificate, closed port and timeout; and on PostgreSQL the signed send, the refused URL, the key-provider deferral and the lost lease.

- **M5 block 3:** `worker/dispatcher.py` runs the claim loop: due tenants in due order, one claim per tenant per pass, a tenant with nothing claimable skipped for 1 s, at most 100 sends in flight, each send in its own task beside a renewer that extends the lease every 20 s. Errors are logged by job ID only and never stop the loop. On SIGTERM it claims nothing more and gives sends 25 s; a send still running is cancelled and its lease runs out (NFR-REL-04). `worker/main.py` is the composition root (`python -m webhooks.worker.main`), silences httpx's URL logging (FR-OPS-07), and runs as the Compose `worker` service (`stop_grace_period: 30s`); the image now ships `config/`. `tools/chaos-receiver/receiver.py` is a standard-library fake customer server (ok, status, slow, retry-after, redirect, flaky, `/log`, signature check with `CHAOS_SECRET`). Migration 0004 fixes `maintain_attempt_partitions`, which could parse a date from any `pg_class` name (such as `alembic_version`) depending on the query plan. End-to-end tests on PostgreSQL with the real transport and the receiver: signed delivery verified by the receiver, no open transaction while the receiver holds the request, lease renewal during a request, stop finishing the send in flight, and a killed worker's job taken over with the same `webhook-id`. Compose check: the worker runs as uid 10001 and exits 0 within a second of SIGTERM.

- **M6 block 1:** routes 28–31, the delivery log (`services/logs.py`, `db/repositories/logs.py`, `api/routes/v1/messages.py` and `attempts.py`), all needing `messages:read`. Route 28 lists messages newest first with sizes, never bodies, filtered by `event_type`, `status`, `since` (inclusive) and `until` (exclusive); the status is derived from the jobs as C.8.6 defines (`pending`, `failed`, `succeeded`, `no_endpoints`). Route 29 shows one message with one delivery row per job; its `body` is the stored bytes spliced into the JSON unparsed, so every digit survives (DB-07). Routes 30 and 31 page the attempts of a message or an endpoint; route 31 filters `status` (`succeeded` is a recorded 2xx, `failed` a recorded error) and `since`. Optional filters are bound parameters that switch off when NULL, so each list is one fixed statement. Cursors are bound to the filters. IDs from another application or tenant give 404. `test_partitions` now ignores partitions other tests made for the real date.

- **M6 block 2:** route 32 (`services/replay.py`, `replay:write`) adds one pending job per target endpoint, linked by `replay_of_job_id` to that endpoint's newest job for the message, and writes `message.replayed` to the audit log; the message is never touched (DR-07) and the worker sends it with the same `webhook-id`. With no body it targets every endpoint that originally got the message and is still enabled (not today's subscriptions); a named endpoint that never got it gives 422 `validation_failed` (`endpoint_id`, `not_delivered`), a disabled or deleted one 409 `endpoint_disabled`. Response capture (FR-LOG-02): the worker reads `tenants.response_capture` with the job, and only then does `PinnedTransport` read the first 4 KB of the response and pass it through `security/redaction.py` (secret-named JSON keys, `Bearer`/`Basic` values, secret-named pairs in any text, `whsec_`/`sk_`-style tokens and JWTs; the result is cut to 4,096 UTF-8 bytes). A body that breaks off keeps its status, with no excerpt. The chaos receiver gained `/echo`.
- **M6 block 3:** route 33 (`/healthz`, `/readyz`) on the API (PostgreSQL) and on the worker, which serves them from a bare asyncio server on port 8001 (PostgreSQL and the key provider; the Compose worker uses `/readyz` as its healthcheck); each check has a 3-second limit and a 503 names only the failing dependency. Route 34 (`DELETE /v1/tenant`, owner only, 202) sets `deleting`, revokes every API key, disables every endpoint (`tenant_deleted`) and cancels waiting jobs in one transaction, and audits `tenant.deletion_requested`. The worker's maintenance loop (`services/maintenance.py`, hourly, each batch of 5,000 its own transaction) purges expired sessions and idempotency records, deletes finished jobs and then messages past `WEBHOOK_RETENTION_DAYS`, removes deleted endpoints and archived applications once nothing refers to them, and empties a `deleting` tenant children first, leaving a job in flight until it finishes, then clears the name and sets `deleted`; audit events and the tenant row stay. Migration 0005 grants the worker SELECT on the key columns its deletes filter on.

### 4.4 DO NOT BUILD YET: V1.1 (15 Musts), after V1.0

FR-AUTH-03 (refresh tokens), FR-AUTH-04 (invites and roles), FR-SEC-02 (rotation overlap), FR-SEC-03 (role-gated reveal), FR-SEC-06 with OpenBao, **FR-SEC-07 (`v2a` ed25519)**, FR-END-06 (email notifications), FR-DEL-06 (fair scheduling), FR-DEL-07 (circuit breaker), FR-LOG-04 (bulk replay), FR-POR-01 to 03 (customer portal), FR-OPS-01 (hash-chained audit), FR-OPS-04 (Prometheus), FR-OPS-05 (rate limiting with Valkey), and the Next.js dashboard. Their routes are reserved in C.8.6, and their columns (breaker, `scheme`, `public_key`) already exist in the V1.0 tables.

### 4.5 LATER: Should, Could, Won't

- **Should, after V1.1, in this order:** FR-AUTH-02 (passkeys), FR-DEL-08 (configurable concurrency), FR-DEL-10 (in-flight byte bounds), FR-END-05 (auto-disable), FR-END-07 (configurable quota), FR-END-04 (endpoint rate limit), FR-OPS-06 (config validation messages), FR-OPS-02 (audit chain verify command), FR-LOG-05 (SSE live updates).
- **Could, only if time remains:** FR-APP-03 (JSON Schema validation), FR-SEC-05 (payload encryption at rest), FR-END-08 (custom headers).
- **Won't in V1:** inbound webhooks, payload transformations, non-HTTP destinations, ordered delivery, egress proxy and mTLS, Kubernetes, billing, GET-parameter delivery, any auth-disable switch.
- **V2 (separate later phase):** Kafka, microservices, Kubernetes with KEDA, egress proxy, mTLS, S3-compatible archive, OpenTelemetry. Measure the improvement over V1.

## 5. Rules for writing code

These are also in `CLAUDE.md`, which Claude Code reads automatically.

- Small blocks, each with a short explanation and a test; the fewest lines that do the job.
- Follow the milestone order; don't build ahead.
- Closed layers and the import-linter contracts; pure `domain/`; SQL only in `db/repositories/` with bound parameters.
- Invariants: no transaction during HTTP; fencing token on every write after a claim; only `JobQueue.claim` sets `in_flight`; exact body bytes; no secrets in logs; tenant context only in `UnitOfWork.begin()`.
- Commit after each reviewed block; name requirement or design IDs in the message; `make check` must pass before every push.
- **Git:** this repo must stay **SHA-1** (GitHub does not support SHA-256 repositories; an earlier SHA-256 push broke CI and the repo had to be recreated). Check with `git rev-parse --show-object-format`. Run `git pull` before working, push after, so this chat and Claude Code don't overwrite each other.

## 6. How the author learns: build first, study after

1. **Build** each project (code written with AI help), with tests, a README and measured numbers.
2. **Explain pass before the project goes on the resume** (1–2 days): draw the architecture and trace one request; explain the 5–6 hardest decisions (for Project 1: PostgreSQL queue with leases, fencing tokens, RLS, SSRF, HMAC and `v2a`, retry classes); answer the 20 most likely interview questions; quote only measured numbers.
3. **Order:** Project 1 build → explain pass → start applying → Project 2 → explain pass → Project 3 → explain pass → full study of all three.
4. **Full study, per topic and file**, tracked in `LEARNING.md`:
   - Claude lists the topic names to learn; when the author says "done", Claude gives about **15 questions**: about 5 easy, 5–6 medium and 3–5 **hard, interview-level** ones.
   - **Question formats, mixed:** MCQ, multiple select, predict the output, find the bug, spot the vulnerability, fill in the blank, code completion, ordering, matching, true/false with a reason, trace the state, short answer, explain this file, write a block from a spec (then compare with the project's version), design trade-off. Add other formats when a topic suits them.
   - Then for each file: the author explains what it does and why it exists, and writes blocks of it from a given spec.
   - Wrong answers go into the "Weak spots" list in `LEARNING.md`.
5. Keep a little daily DSA practice alongside; most internship shortlists start with a coding round.
