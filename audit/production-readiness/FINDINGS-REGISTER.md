# FINDINGS-REGISTER

All findings, most severe first. Severity: **P0** critical blocker · **P1** high · **P2** medium ·
**P3** low. Confidence: **CONFIRMED** (reproduced here) · **CODE-VERIFIED** (traced in source) ·
**UNVERIFIED** (infrastructure/claim not exercised).

Reproductions ran at commit `67d7bb2`, in isolated Docker containers with no published ports and
throwaway secrets, against the real backend image (byte-identical to the tree). Nothing in the
repo was modified.

---

## P1-01 — Egress proxy: a non-5xx error reply is recorded as a successful delivery (silent message loss)

- **Confidence:** CONFIRMED.
- **Location:** [`backend/src/webhooks/security/http_transport.py:105`](../../backend/src/webhooks/security/http_transport.py) (`_post_via_proxy`).
- **Evidence (reproduced):** a stub standing in for the egress proxy returned `{"detail":"x"}` with various status codes. The worker's `_post_via_proxy` only maps `resp.status_code >= 500` to `CONNECT`; for anything else it does `data = resp.json(); err = ErrorClass(data["error"]) if data.get("error") else None`. A reply without an `error` key yields `Outcome(error=None, status_code=None)`, and `domain.delivery.decide(...)` then returns:

  ```
  proxy HTTP 404: outcome.error=None status_code=None -> succeeded
  proxy HTTP 422: outcome.error=None status_code=None -> succeeded
  proxy HTTP 401: outcome.error=None status_code=None -> succeeded
  proxy HTTP 500: outcome.error=connect  -> (classified, retried)
  ```

- **Explanation:** the proxy contract is a JSON body shaped like `serialize_outcome(...)`. Any intermediary or misconfiguration that makes the `/forward` endpoint answer a non-5xx JSON object that lacks `error` (a 404 from a wrong path, a 422 from a body/version skew, a 401/403 from something in front of the proxy, an LB health page) is read as "delivered, no error". The job is marked `SUCCEEDED`, no delivery is actually made, and the customer silently never receives the webhook. Contrast the S3 path (`s3_client`) which correctly treats `!= 200` as failure.
- **Production impact:** silent, unaudited data loss on the split-stack / Kubernetes topology (the only ones that use the egress proxy). Hard to detect because it increments the success metric.
- **Remediation:** treat any proxy HTTP status that is not 200, or any body missing the expected `error`/`status_code`/`latency_ms` keys, as a transport failure (`CONNECT`), not success. Validate the proxy reply with a Pydantic model before trusting it.
- **Verification:** unit test `_post_via_proxy` with a 404/422 JSON reply and assert the outcome is an error; add a reliability test that points the worker at a proxy returning 404 and asserts the job retries/dead-letters rather than succeeding.

---

## P1-02 — Unseal failure (corrupt/foreign secret ciphertext) causes an unbounded redelivery loop; no attempt, no dead-letter

- **Confidence:** CONFIRMED.
- **Location:** [`backend/src/webhooks/services/delivery.py:134-178`](../../backend/src/webhooks/services/delivery.py) (`_deliver_in_span`): the `try` around `cipher.open(...)` catches only `KeyProviderUnavailableError` and `SecretUnsealError`. `EnvelopeCipher.open` ([`security/encryption.py:34`](../../backend/src/webhooks/security/encryption.py)) raises cryptography's **`InvalidTag`** when the ciphertext/nonce/context no longer matches — this is **not** caught, so it propagates out of the worker's delivery coroutine *before* `start()` creates an attempt row.
- **Evidence (reproduced):** flipped one byte of `endpoint_secrets.ciphertext` for a live endpoint, enqueued a message, ran a real worker:

  ```
  after   5s: status=in_flight attempt_count=0 fencing_token=1 last_error=NULL  attempt rows=0
  after  70s: status=in_flight attempt_count=0 fencing_token=2 ...              attempt rows=0
  after 135s: status=in_flight attempt_count=0 fencing_token=3 ...              attempt rows=0
  after 200s: status=in_flight attempt_count=0 fencing_token=4 ...              attempt rows=0
  worker log: 4× "Delivery failed" / InvalidTag
  ```

  The job stays `in_flight`, `attempt_count` never rises, the lease expires every ~60 s and a new claim takes it over forever (fencing token climbs 1→2→3→4). No `delivery_attempts` row is ever written.
- **Explanation:** a damaged or context-mismatched sealed value (DB corruption, a restore that mixed rows, a bug that seals a value under the wrong tenant/endpoint/version context, a wrong-key restore that nonetheless loads *a* key) is a permanent error that the code treats as a crash, not a classified failure. The same leaked exception also applies to the sealed **body**, **headers** and **destination** config, and to `json.loads` of decrypted headers/destination. Because the exception escapes before `start()`, the retry/dead-letter machinery never runs.
- **Production impact:** one poisoned row pins a worker slot in a 60-second reclaim loop indefinitely, writes no attempt and raises no `failure` metric with a usable class; for an **ordered** endpoint it blocks that ordering key's queue permanently (head-of-line). Operators see `in_flight` that never resolves and no attempt log explaining why. At scale, several such rows erode worker capacity.
- **Remediation:** catch `InvalidTag` (and `json.JSONDecodeError` / `ValueError` from decrypting headers/destination) in `_deliver_in_span` and record a terminal/classified failure (e.g. a new `unsealable` error class that dead-letters after N attempts), symmetric with the `SecretUnsealError → KEY_UNAVAILABLE` path that already starts an attempt.
- **Verification:** integration test — seal a secret, corrupt the stored ciphertext, run a delivery, assert exactly one attempt row and a terminal/dead-letter decision within a bounded number of attempts; assert the lease is released and the job does not reappear `in_flight`.

---

## P1-03 — Tenant-supplied JSON-Schema `pattern` runs on the API event loop (ReDoS → ingestion denial of service)

- **Confidence:** CONFIRMED.
- **Location:** event-type schema is validated and stored with only structural checks ([`services/json_schema.py`](../../backend/src/webhooks/services/json_schema.py) `schema_problem` checks size and remote `$ref` only — **not** regex safety), then applied to every message at ingestion: [`services/ingestion.py:185`](../../backend/src/webhooks/services/ingestion.py) `schema_errors(registered.schema, data)` → `Draft202012Validator(...).iter_errors(data)`, which compiles `pattern` keywords with Python's backtracking `re` engine, synchronously, inside the request's open DB transaction on the API event loop.
- **Evidence (reproduced):** created an event type with `{"properties":{"s":{"type":"string","pattern":"^(a+)+$"}}}` (accepted, HTTP 201), then sent one message per input length:

  ```
  n=10  HTTP 422 in 0.03 s
  n=20  HTTP 422 in 0.12 s
  n=22  HTTP 422 in 0.68 s
  n=24  HTTP 422 in 1.95 s   (then the server disconnected under the growing load)
  ```

  Growth is exponential in input length; a ~27-character input is multiple seconds of pure CPU, and a handful of concurrent such requests saturate a uvicorn worker process.
- **Explanation:** a tenant member with `event_types:write` controls both the regex and (via messages) the input — a classic catastrophic-backtracking ReDoS. The work blocks the event loop while holding a DB transaction, so it also ties up a connection. `WEBHOOK_MAX_IN_FLIGHT_REQUESTS` caps concurrency per process but does not stop a few slots from pinning all CPU.
- **Production impact:** a single authenticated tenant can degrade or stall ingestion for all tenants on the shared API (multi-tenant blast radius). This is a tenant-isolation and availability defect, not merely a self-inflicted one.
- **Remediation:** validate schemas with a non-backtracking engine or a `re2`-style matcher for `pattern`; or reject schemas whose patterns are not linear-time (static analysis / `pattern` length and construct limits); or run schema validation in a worker thread/process with a hard CPU timeout; and bound the validated input size. At minimum, apply a wall-clock timeout around `iter_errors`.
- **Verification:** unit test that a known evil pattern + input is rejected or bounded under a timeout; property test with Schemathesis-style adversarial patterns; confirm one tenant's evil schema does not raise another tenant's p95 ingestion latency.

---

## P2-01 — Audit log omits most state-changing admin actions

- **Confidence:** CONFIRMED.
- **Location:** `repos.audit.append(...)` is called only from `api_keys`, `auth`, `delivery` (410 auto-disable), `endpoints` (secret reveal/rotate only), `members`, `portal`, `replay`, `tenants` (deletion only). No audit event is written for endpoint create/update/url-change/enable/manual-disable/delete, event-type create/update/archive, application create/rename/archive, inbound-source create/update/delete, or tenant-settings changes (`response_capture`, `encrypt_payloads`).
- **Evidence (reproduced):** performed endpoint create, URL change, disable, enable; `response_capture` on; event-type archive+restore; app rename — then read `/v1/audit-events`:

  ```
  recorded actions: []
  ```

- **Explanation:** the hash-chained audit log (FR-OPS-01, a V1.1 feature) covers authentication, key lifecycle, secret reveal/rotate, membership, portal, replay and tenant deletion, but not the configuration changes an operator most needs during an incident (who repointed an endpoint URL, who turned off payload encryption, who disabled a source). The ASVS mapping acknowledges this ("other endpoint edits are not audited").
- **Production impact:** an incident responder cannot answer "who changed this endpoint's URL / disabled encryption / archived this type and when" from the audit log. Repointing an endpoint URL is a security-sensitive act (exfiltration vector) and is unlogged.
- **Remediation:** append audit events for every create/update/delete on endpoints (URL changes especially), event types, applications, inbound sources, and tenant settings, with before/after where useful; they already run inside the same UoW transaction so the pattern is established.
- **Verification:** extend the audit integration test to assert an event per mutating route; the reproduction above becomes the regression test.

---

## P2-02 — Retention/maintenance throughput is capped well below peak ingestion (unbounded table growth under sustained load)

- **Confidence:** CODE-VERIFIED (arithmetic from constants; consistent with the authors' own backlog observations).
- **Location:** [`services/maintenance.py:31`](../../backend/src/webhooks/services/maintenance.py) `MAX_BATCHES = 20`; purge batch 5,000 rows; [`worker/main.py:51`](../../backend/src/webhooks/worker/main.py) `MAINTAIN_EVERY = 3600`. The pass holds a global advisory lock, so one worker does it.
- **Evidence:** 20 batches × 5,000 rows = 100,000 rows per tenant per kind per hour ≈ **27.8 rows/s** sustained deletion. The authors' own benchmarks (`docs/benchmarks-v2.md`) show accepted ingestion of 63–88 msg/s sustained and attempts far higher; the overload and KEDA runs left "about 59,000 and 49,000 jobs still waiting" and "a backlog". Tenant deletion (`_delete_tenant`) and idempotency purge share the same `MAX_BATCHES` cap.
- **Explanation:** when a tenant's finished-job + message creation rate exceeds ~28/s for sustained periods, retention cannot keep up and `delivery_jobs`/`messages`/`delivery_attempts` grow without bound between the fixed hourly passes; one slow tenant also delays others because the pass is serial under a single lock.
- **Production impact:** disk growth, query slowdown and eventually a full volume on a busy deployment; tenant deletion (DR-12 / GDPR-style erasure) of a large tenant can take many hours to days.
- **Remediation:** make the cap adaptive (run until caught up, or scale batches/passes with backlog), or run maintenance more frequently / in parallel per tenant with bounded fairness; expose a backlog metric and alert.
- **Verification:** load test retention against sustained >30/s finished-job creation and confirm steady-state table sizes; measure deletion time for a large tenant.

---

## P2-03 — `/readyz` reports ready while the database is hung (lazy transaction, no round-trip, no pool pre-ping)

- **Confidence:** CONFIRMED (for a *hung* database; correctly detects a *stopped* one).
- **Location:** [`services/health.py:28`](../../backend/src/webhooks/services/health.py) `async with self._uow.begin(): pass` — opens a transaction but issues no statement; asyncpg/SQLAlchemy begin lazily, and `pooled_engine` sets no `pool_pre_ping`.
- **Evidence (reproduced):**
  - Database **stopped** → `/readyz` 503 `{"failing":["postgres"]}` in ~3.0 s (the `asyncio.timeout(3.0)` fires). Good.
  - Database **paused** (TCP alive, server frozen — models a hung primary, a stuck failover, PgBouncer with no backend) → `/readyz` **200 `{"status":"ok"}`** repeatedly. A pooled connection with no actual round-trip reports healthy.
- **Explanation:** `begin(); pass` proves only that a pooled connection object exists, not that PostgreSQL answers. Against a hung server the probe passes until something forces I/O.
- **Production impact:** a frozen/over-connected database is not drained by readiness; traffic keeps routing to a replica that cannot serve, extending an outage. (The stopped-DB case is handled, so impact is limited to the hung/saturated case — but that is the common real-world failure.)
- **Remediation:** execute `SELECT 1` inside the readiness transaction (and consider `pool_pre_ping=True`), keeping the 3 s timeout so a hang surfaces as "not ready".
- **Verification:** the reproduction (pause the DB container) becomes the test: assert `/readyz` → 503 within the timeout.

---

## P2-04 — Inbound `hmac_sha256` sources are replayable after the 24 h dedup window; timestamp is unsigned

- **Confidence:** CODE-VERIFIED.
- **Location:** inbound verification [`security/inbound.py`](../../backend/src/webhooks/security/inbound.py) / dedup by body hash with `IDEMPOTENCY_TTL` (24 h). The `hmac_sha256` scheme signs the body only; no timestamp is inside the MAC, and dedup expires.
- **Explanation:** a captured signed inbound request can be replayed verbatim after 24 h and will be accepted again (the HMAC still verifies and the dedup record has expired). Conversely, two legitimately identical bodies within 24 h are silently dropped as duplicates. `standard_v1` mitigates via its signed timestamp; the raw-HMAC mode does not.
- **Production impact:** replay of third-party inbound events (double-processing after a day); and false-positive drops of legitimate identical payloads. Documented behaviour is thin.
- **Remediation:** for `hmac_sha256`, require and verify a signed timestamp header with a bounded skew, or document the mode as replay-vulnerable and recommend `standard_v1`.
- **Verification:** test that a replayed request outside the window is rejected once a timestamp is enforced.

---

## P2-05 — Open registration enumerates accounts; no email verification, password reset, lockout, passkey management, or "sign out everywhere"

- **Confidence:** CODE-VERIFIED.
- **Location:** [`api/routes/v1/auth.py`](../../backend/src/webhooks/api/routes/v1/auth.py) exposes register/login/refresh/logout/me and passkey register/login only. Registration returns a conflict for an existing email (enumeration, risk R4 in the design); login uses a dummy Argon2 hash to equalise timing (good) but registration does not. No reset/verification/lockout routes; rate limiting is per-IP and **fails open** if Valkey is unset/down (CR-15).
- **Explanation:** these are acknowledged V1 gaps (ASVS 2.1.7, 2.2.1, 2.5.x; risk R3/R4) but remain open in the V2 tree. There is also no passkey list/delete and no session-wide revoke.
- **Production impact:** account enumeration at open registration; no self-service recovery; brute-force throttling degrades to nothing when the rate-limiter backend is unavailable; a lost/compromised passkey cannot be removed by the user; a user cannot revoke all sessions.
- **Remediation:** email verification + neutral registration responses; password reset; account lockout/backoff that does not fail fully open; passkey management routes; global session revoke. These are product gaps — scope accordingly.
- **Verification:** auth integration tests for each flow.

---

## P2-06 — Kafka destination SSRF check resolves a host but the client reconnects by name (pin bypass); SASL may be plaintext

- **Confidence:** CODE-VERIFIED.
- **Location:** [`services/delivery.py:183-189`](../../backend/src/webhooks/services/delivery.py): for Kafka, each broker host is SSRF-checked (`guard.check("https://"+host)`) and `addresses[0]` kept — but the aiokafka client is then given **broker host names**, not the pinned address, so it re-resolves at connect time (DNS rebinding) and honours advertised-listener redirection. Off by default (`WEBHOOK_KAFKA_DESTINATIONS=false`); SASL_PLAINTEXT is permitted.
- **Explanation:** the pin that protects HTTP delivery is not applied to Kafka; a name that passes the check can resolve to an internal address at connect time, or the broker can advertise an internal listener. Credentials may travel in cleartext if TLS is not selected.
- **Production impact:** SSRF to internal brokers/services for tenants allowed to use Kafka destinations; credential exposure. Mitigated by being opt-in and "trusted tenants only", and by the egress network policy in the split/K8s topologies.
- **Remediation:** keep the feature opt-in and documented as trusted-only (current), and/or resolve-and-pin at the socket layer, forbid advertised-listener redirection to non-public addresses, and require TLS for SASL.
- **Verification:** test that a Kafka endpoint whose broker re-resolves to a private address is refused at connect time.

---

## P2-07 — Dashboard trusts no server-rendered authorization; UI-only gating (defence-in-depth note, not a bypass)

- **Confidence:** CODE-VERIFIED (and the API *does* enforce server-side).
- **Location:** dashboard pages gate controls with `canWrite(useMe()?.role)` / `isManager` purely client-side (`dashboard/app/*`). The API enforces scopes and roles server-side (`api/dependencies.authorize`, `tenant_member`), and the e2e test `an invited viewer … the API refuses their writes` confirms enforcement.
- **Explanation:** correctly, the frontend is not the authorization boundary — the API is. This is recorded only to confirm the audit checked it: a viewer who crafts requests is still refused by the API. No action required beyond awareness; keep server-side checks authoritative.
- **Production impact:** none (informational). Risk would arise only if a future route relied on the UI gate.
- **Remediation:** none required; maintain the invariant.

---

## P3-01 — SSRF IPv6 classification: site-local and IPv4-compatible/6to4/NAT64-embedded addresses treated as public when reached via DNS

- **Confidence:** CONFIRMED (classification), CODE-VERIFIED (reachability caveat).
- **Location:** [`security/ssrf.py:40`](../../backend/src/webhooks/security/ssrf.py) `is_public`.
- **Evidence (reproduced):** `is_public(fec0::1)=True`, `is_public(::127.0.0.1)=True`, `is_public(::10.0.0.1)=True`, `is_public(192.88.99.1)=True` (6to4 anycast). Mapped (`::ffff:10.0.0.1`), NAT64 (`64:ff9b::…`), 6to4-embedding (`2002:…`), CGNAT, link-local and ULA are correctly refused.
- **Explanation:** Python's `is_global` returns True for deprecated site-local `fec0::/10`, IPv4-compatible IPv6 `::a.b.c.d`, and 6to4 relay anycast `192.88.99.0/24`. A literal in the URL is caught earlier by the canonical-IP parser, so exploitation requires a **hostname that resolves to** such an address (attacker-controlled DNS). Narrow, but real.
- **Production impact:** limited SSRF to deprecated/edge ranges via DNS; most are unroutable on modern networks. The egress network policy (K8s/split) also blocks RFC1918 at L3, reducing impact there.
- **Remediation:** add `fec0::/10`, `::/96` (IPv4-compatible), and `192.88.99.0/24` to the refusal set in `is_public`.
- **Verification:** extend `tests/security/test_ssrf_bypasses.py` with these literals via a stub resolver.

---

## P3-02 — Response-capture decompresses before the 4 KB cap (gzip amplification)

- **Confidence:** CONFIRMED.
- **Location:** [`security/http_transport.py:155`](../../backend/src/webhooks/security/http_transport.py) `_excerpt` iterates `response.aiter_bytes()` (httpx decodes gzip) and stops at `MAX_BYTES` of *decoded* output; the undecoded stream can be far larger per chunk.
- **Evidence (reproduced):** a receiver returning a 194 KB gzip body that inflates to 200 MB; with `capture=True`, 10 parallel sends raised worker RSS 219 → **485 MiB** (≈27 MiB decoded per in-flight response before the cap trips); `capture=False` stayed at 219 MiB.
- **Explanation:** the cap counts decoded bytes accumulated across chunks, so a single large decompressed chunk is materialised before the break. Capture is opt-in per tenant.
- **Production impact:** a malicious/compromised receiver can inflate worker memory when a tenant has response capture on; many concurrent sends could approach the 512 MiB container limit. Same pattern for captured S3 error bodies.
- **Remediation:** cap on raw (undecoded) bytes read, or disable transparent decompression for the excerpt and bound the compressed read; enforce a hard per-response byte ceiling before decoding.
- **Verification:** the reproduction becomes a test asserting bounded RSS / bounded bytes read for a gzip bomb.

---

## P3-03 — Log/trace redaction misses the platform's own token prefixes

- **Confidence:** CODE-VERIFIED.
- **Location:** [`core/logging.py`](../../backend/src/webhooks/core/logging.py) `_SECRETS` matches `whsec|whsk|whk|sk|rk|pk`; [`observability/tracing.py:40`](../../backend/src/webhooks/observability/tracing.py) `_SECRET_RE` matches `whsec|whsk|whpk`. Neither covers `whs_` (session), `whr_` (refresh), `whi_` (invitation), `whpl_`/`whps_` (portal) prefixes seen in the dashboard and routes.
- **Explanation:** if one of these tokens ever reaches a log message or span attribute (e.g. via an error echo), it would not be masked. Tokens are normally kept out of logs by design (IDs only), so this is defence-in-depth.
- **Production impact:** low; a mistake that logs a session/refresh/invitation/portal token would not be redacted.
- **Remediation:** extend both regexes to cover all `wh*_` credential prefixes.
- **Verification:** add each prefix to `tests/security/test_log_redaction.py` and the tracing redaction test.

---

## P3-04 — Minor operational / hardening observations (grouped)

- **Confidence:** CODE-VERIFIED unless noted.
- Refused requests invisible to metrics: 415/429/503 (rate limit and `MAX_IN_FLIGHT_REQUESTS`) are answered before the request is counted and are not in `/metrics` (the operator guide says to watch logs instead) — hard to alert on overload/abuse.
- FastAPI `/docs`, `/redoc`, `/openapi.json` are served in production (ASVS 14.3 notes it; schema is public anyway).
- `GET /portal/redeem?token=` is a single-use capability in a URL; link-prefetchers/scanners can consume it before the customer clicks.
- Forward-only migrations; `CREATE INDEX` is non-concurrent and some `ALTER`s table-lock with no `lock_timeout` — a large table migration can block writes (UNVERIFIED at scale).
- `delivery_attempts` has no DEFAULT partition; only the `partitions` service (7 days ahead, hourly) creates them. If it stops for >7 days, all attempt inserts fail. No dedicated alert for partition-maintenance health. (CODE-VERIFIED; impact UNVERIFIED.)
- API reads the whole body before the size check in some paths, relying on Caddy's 270,336-byte cap as the first limit; the authors note a body over the limit may see a closed connection instead of the JSON 413 (2/70 tries).
- No alert rules / alertmanager shipped (README and operator guide say so); operator must author SLOs/alerts.
- Backups are daily `pg_dump` only — RPO 24 h, no PITR/WAL archiving, no backup signature; real-key real-size restore never performed (authors concur).
- OpenBao token read once at start, no renewal; an expired token surfaces as `KEY_UNAVAILABLE` and consumes attempts. Bundled OpenBao is dev-mode only.
- `webhook_owner` has CREATEDB; `pg_hba.split.conf` includes `local all all trust` (local socket only). CODE-VERIFIED; low impact given network isolation.

---

## Confirmed-safe (checked, no defect)

- **Full suite green at the audited commit:** 694 passed, 28 skipped, **92.17%** coverage; 7 import-linter contracts kept; signature contracts pass in Python/JS/Go incl. v2a and ML-DSA-65. (CONFIRMED, this audit.)
- **Image = source:** the built backend image is byte-identical to `src/webhooks` (149/149 files). (CONFIRMED.)
- **Caddy client-IP:** a client-supplied `X-Forwarded-For` is replaced (reproduced: echo showed the peer IP, not the injected value); only `CF-Connecting-IP` from a private peer is trusted — matches the documented requirement that the TLS terminator must set it. (CONFIRMED.)
- **`/readyz` detects a stopped database** (503 in ~3 s). (CONFIRMED; the hung-DB gap is P2-03.)
- **Tenant isolation primitives:** forced RLS on every tenant table, composite FKs, one-caller lookup roles, bound-parameter SQL only, fencing-token-guarded writes, no transaction held during outbound HTTP, no redirects followed, DNS pinned for HTTP delivery — all have dedicated passing tests (`test_rls_and_lookups`, `test_schema_and_grants`, `test_worker`, `test_http_transport`). (CODE-VERIFIED + suite.)
