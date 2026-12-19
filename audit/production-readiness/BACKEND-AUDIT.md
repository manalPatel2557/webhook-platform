# BACKEND AUDIT

Scope: `backend/src/webhooks` (api, worker, cli, services, domain, security, db, integrations,
observability, core). Evidence: source reading, the green verification suite, and the isolated
reproductions in `FINDINGS-REGISTER.md`.

## Architecture (score 92)

- **Hexagonal, enforced.** Closed layers `api|worker|cli → services → domain → core`; `domain/` is
  pure stdlib+core; services depend on `domain/ports.py` Protocols; adapters live in
  `db/`, `security/`, `integrations/`. Import-linter reports **7 contracts kept** (verified in the
  suite output). Only `security/` imports crypto; only `security/http_transport.py` and the egress
  proxy make outbound HTTP.
- **Composition roots** (`api/main.py`, `worker/main.py`) build adapters and inject them — services
  never touch `db/`/`security/` directly. This is textbook and consistently applied.
- **SQL discipline:** every statement in `db/repositories/` is a fixed `text(...)` with bound
  parameters; no f-string/`%` SQL (confirmed by Semgrep rule in CI and by reading every repository).

## Delivery core (score: strong, with two P1s)

The claim→lease→send→record pipeline is the heart of the system and is well-designed: `JobQueue.claim`
is the only mover to `in_flight`; every post-claim write is guarded by the fencing token
(`finish_job ... AND fencing_token = :token`); no DB transaction is held during the outbound HTTP
request (`test_worker::test_no_transaction_is_open_while_the_receiver_is_slow`); leases renew every
20 s over a 60 s window; retries are classified with dead-lettering; redirects are never followed;
the delivered body is the exact stored bytes.

Two defects break this core:

- **P1-02 poison loop** — `InvalidTag` from `cipher.open` escapes `_deliver_in_span` before
  `start()`, so a corrupt sealed row loops `in_flight` forever with no attempt and no dead-letter.
  Reproduced (fencing token 1→2→3→4, attempt_count stays 0). This is the most serious reliability
  defect: it silently consumes a worker slot and head-of-lines an ordered endpoint.
- **P1-01 egress-proxy success-on-error** — `_post_via_proxy` maps only `>= 500` to failure; a
  non-5xx JSON reply lacking `error` is read as a successful delivery. Reproduced. Silent loss.

Both are narrow code fixes with clear regression tests (see roadmap).

## Services (score 88)

- `ingestion` applies the event-type JSON Schema synchronously on the event loop inside the open
  transaction — the ReDoS vector **P1-03** and a general latency concern (schema/transform CPU on
  the request path). Reproduced exponential blow-up.
- `maintenance` caps work at `MAX_BATCHES=20 × 5,000` rows/hour ≈ 28/s per tenant per kind, serial
  under one advisory lock — **P2-02** (backlog growth, slow tenant deletion).
- `delivery` archive path (`maintenance._archive_expired_days`) loads a tenant-day via `export_day(...).all()`
  and base64+gzip+seal in the worker loop — memory spike for large tenants (archive is opt-in).
- `health` readiness opens a transaction with no round-trip — **P2-03** (passes against a hung DB).
- `audit` coverage omits most mutations — **P2-01**.
- `auth` is solid where present (Argon2id, dummy-hash timing equalisation, refresh rotation with
  reuse-detected family revocation, single-use sessions) but lacks reset/verification/lockout and
  enumerates at registration — **P2-05**.

Everything else (`endpoints`, `event_types`, `applications`, `logs`, `replay`, `usage`, `portal`,
`members`, `tenants`, `inbound`, `outbox`, `chores`, `restore_check`) is clean, well-scoped, and
tested; cross-tenant access returns 404 and is covered by dedicated tests.

## API layer (score 88)

Consistent `C.8.3` error shape, `Cache-Control: no-store` everywhere, strict JSON (`extra=forbid`,
NaN/Infinity/dup-keys refused, 64-level nesting cap), signed+bound pagination cursors, idempotency
keys per tenant, 405/415 handling, split ingestion/management apps. Schemathesis + ZAP run in CI.
Gaps: refused requests (429/503/415) are not counted in metrics (P3-04); `/docs` served in prod.

## Worker & integrations (score strong)

Dispatcher bounds in-flight (100 sends / 16 MiB), graceful 25 s drain on SIGTERM, Kafka wake-up with
transactional outbox and PostgreSQL fallback, JIT disabled for the claim query (documented reason).
Kafka destination SSRF pin is incomplete (**P2-06**, opt-in). Valkey rate limiter fails open by
design (documented). OpenBao token has no renewal (P3-04).

## Positives worth preserving

No tx during HTTP; fencing on every write; `claim` the sole `in_flight` mover; exact-bytes delivery;
pure domain; bound-parameter SQL; one SSRF guard / one HTTP client / one cipher. These invariants are
the backbone and they hold.
