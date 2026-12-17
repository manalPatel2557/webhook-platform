# Architecture decision records (NFR-MAIN-03)

The design ADRs 0001–0014 live in one table in the design record,
[SDLC record C.10](../sdlc/SDLC-record.md#c10-architecture-decision-records). They are linked, not
copied into one file each as C.10 planned, so there is one copy to keep current (author's decision,
14 December 2026).

| ADR | Decision | Where |
| --- | --- | --- |
| 0001 | PostgreSQL is the job queue (`SKIP LOCKED`, leases) | C.10 |
| 0002 | Custom asyncio workers | C.10 |
| 0003 | Row-level security plus composite foreign keys for tenancy | C.10 |
| 0004 | Envelope encryption (AES-256-GCM) behind a key-provider port | C.10 |
| 0005 | Leases with fencing tokens; no transaction during HTTP | C.10 |
| 0006 | Retry classes from one configuration table | C.10 |
| 0007 | HMAC-SHA256 `v1` by default; ed25519 `v2a` from V1.1 | C.10 |
| 0008 | Modular monolith with hexagonal layers, enforced by import-linter | C.10 |
| 0009 | Store the exact envelope bytes (`bytea`) | C.10 |
| 0010 | One lock order; the claim as three statements | C.10 |
| 0011 | Opaque, hashed bearer sessions in V1.0 | C.10 |
| 0012 | Endpoint-wide 429 pause with a single probe | C.10 |
| 0013 | Soft delete for applications and endpoints | C.10 |
| 0014 | Free hosting: laptop with Cloudflare Tunnel | C.10 |
| 0015 | JSON logs with the standard library | below |
| 0016 | Metrics gates move to V1.1 | below |
| 0017 | Audit checkpoint export moves to V1.1 | below |
| 0018 | Distroless runtime images for backend and dashboard | below |
| 0019 | Toxiproxy for chaos network faults in the reliability suite | below |
| 0020 | Syft SBOM, keyless cosign signing, and OWASP ZAP API scan in CI | below |
| 0021 | Ordered delivery via per-key head-of-line claim rule and job `seq` | below |
| 0022 | Daily usage metering (`daily_usage`) and advisory-locked plan limits | below |
| 0023 | Unauthenticated inbound ingestion via `lookup_inbound_source` and sealed secrets | below |
| 0024 | Declarative JSON DSL and per-job transformed payload storage | below |
| 0025 | OpenTelemetry distributed tracing with OTLP/HTTP + Jaeger and strict redaction | below |
| 0026 | Post-quantum `mldsa65` webhook signing and Caddy `X25519MLKEM768` TLS | below |
| 0027 | SeaweedFS Apache-2.0 S3 storage with pure SigV4 client and verified retention archives | below |
| 0028 | Apache Kafka KRaft dual queue with `job_outbox` and PostgreSQL fencing | below |
| 0029 | Split API entry points, SSRF-enforcing egress proxy, and internal ECDSA mTLS | below |
| 0030 | Kubernetes (`k3d`), KEDA queue-depth scaling, default-deny NetworkPolicies, and OpenTofu | below |
| 0031 | S3 and Kafka clients make outbound connections outside `http_transport.py` | below |

## Decisions made during the build

| ADR | Decision | Main alternative, and why not | Consequence | Status |
| --- | --- | --- | --- | --- |
| 0015 | JSON logs from `core/logging.py` on the standard `logging` module (M7 block 1) | structlog, as the A.10 tech table names: a dependency for what one formatter class does, and `core/` must stay standard library only | One JSON object per line with request, tenant and message IDs from context variables; redaction lives in the same formatter (FR-OPS-07) | Accepted |
| 0016 | NFR-OBS-01 and 03 are V1.1 gates, with FR-OPS-04 (CR-05) | Build `/metrics`, Prometheus and a Grafana dashboard in V1.0: pulls a V1.1 Must and a new dependency forward | V1.0 operators have JSON logs, `/healthz`, `/readyz` and the delivery log API; delivery lag is measured from the database | Accepted |
| 0017 | DR-13 audit checkpoint export is V1.1, with the FR-OPS-01 hash chain (CR-06) | Export an ID and count or a digest per tenant: a checkpoint of a chain that does not exist yet proves little | Backups carry no audit checkpoint; the operator guide says a database superuser can alter audit rows in V1.0 | Accepted |
| 0018 | Backend runtime uses `gcr.io/distroless/cc-debian13:nonroot` with Python 3.12 copied from `python:3.12-slim`; dashboard uses `gcr.io/distroless/nodejs22-debian13:nonroot` (S1, NFR-SEC-10) | `gcr.io/distroless/python3-debian12:nonroot` ships Python 3.11 (incompatible with Python 3.12 wheels and syntax); keeping Debian slim keeps `/bin/sh` and `apt`/`dpkg` | Zero shell or package manager at runtime; `partitions` uses a Python `--interval` flag instead of `sh -c`; `cap_drop: [ALL]` added to Compose | Accepted |
| 0019 | `ghcr.io/shopify/toxiproxy:2.12.0` runs in the chaos profile and reliability tests (S1, NFR-REL-01, 02) | Hand-written socket proxy in Python: duplicates Toxiproxy's battle-tested TCP reset, latency, and bandwidth toxics | Reliability suite tests real TCP resets, latency spikes, and half-open closes between worker and receiver | Accepted |
| 0020 | Syft SBOM (`anchore/sbom-action`), keyless Sigstore `cosign` in `.github/workflows/release.yml`, and OWASP ZAP API scan against `openapi.json` in `security.yml` (S1, NFR-SEC-11, 12) | Long-lived cosign private keys or paid scanners: violates C-01 zero-cost / adds key-management burden | Release workflow builds, generates SPDX SBOMs, signs and verifies images by digest; CI runs dynamic ZAP scan on every push/PR | Accepted |
| 0021 | Ordered delivery (`FR-DEL-15`, S2, DS-1.7) adds `endpoints.ordered`, `ordering_key` on `messages`/`delivery_jobs`, `delivery_jobs.seq`, and a head-of-line `NOT EXISTS` guard in `CLAIM` and `lookup.due_tenants` | Dedicated per-key lock table or Kafka-only ordering: extra lock contention before S7 | Distinct keys on an ordered endpoint run concurrently; replays inherit `ordering_key`; 429 gate and breaker probes still honour head-of-line order | Accepted |
| 0022 | Usage metering & plans (`FR-BIL-01`..`03`, S2, DS-1.7) store per-UTC-day rows in `daily_usage` (upserted on ingestion and `RECORD`), plan limits on `tenants` set via `cli/admin.py set-plan`, and serialise limit checks with `pg_advisory_xact_lock` | Querying `messages`/`delivery_attempts` directly for `GET /v1/usage` or granting `UPDATE` on `tenants` to `webhook_app`: slow scans across partitions, and weakens DB-16 role separation | Fast O(1) range queries for JSON/CSV `GET /v1/usage`; `webhook_app` cannot mutate its own plan limits | Accepted |
| 0023 | Inbound webhooks (`FR-INB-01`..`03`, S3, DS-1.8) seal per-source secrets (`inbound_sources`), resolve sources before tenant context via `SECURITY DEFINER` `lookup.lookup_inbound_source`, verify HMAC/`v1` outside any transaction, and feed `IngestionService` with `inb:{source}:{msg_id}` idempotency keys | Separate ingestion/storage pipeline or exposing `inbound_sources` ciphertext to `webhook_app`: duplicates pipeline invariants and leaks secrets | Reuses envelope storage, schema validation, payload encryption, plan limits, metering, and ordered delivery; per-source + per-IP Valkey rate limits protect the unauthenticated route. `hmac_sha256` signs only the body, so it dedupes by SHA-256 of the body, not by unsigned sender-ID headers; it has no signed timestamp, so prefer timestamped schemes in docs | Accepted |
| 0024 | Payload transformations (`FR-TRN-01..02`, S4, D6) evaluate a pure-stdlib JSON DSL (`{"$path": "a.b"}`, <= 16 KiB, depth <= 32, <= 256 KiB output) once at job creation into `delivery_jobs.body` (`COALESCE` on send) and dead-letter failures with `transform_error` | Executing JavaScript/WASM or re-transforming at delivery time: violates no-user-code sandbox simplicity and DB-07 exact-byte invariance across retries/replays | Zero extra dependencies; retries and replays sign identical stored bytes; template evaluation errors isolate per endpoint without failing the whole message | Accepted |
| 0025 | Distributed tracing (`FR-OPS-08`, S5) wraps FastAPI requests and worker deliveries in OpenTelemetry OTLP/HTTP spans propagated across `delivery_jobs.traceparent` while stripping query strings, auth/secret tokens, and bodies via allowlisted attributes; opt-in `--profile tracing` runs `otel-collector` + `jaeger` | Storing/logging raw URLs or installing auto-instrumentation that logs request bodies/query params | W3C `traceparent` spans end-to-end with zero secret leakage and zero collector cost when `WEBHOOK_OTEL_ENDPOINT` is unset | Accepted |
| 0026 | Post-quantum signing (`FR-SEC-08`) adds FIPS 204 `mldsa65` using existing `cryptography` OpenSSL 3.5+ (`MLDSA65PrivateKey`, 32-byte sealed seed, 1952-byte `whpk_` public key, SHA-256 of `{endpoint}.{id}.{ts}.` + body); `NFR-SEC-09` configures Caddy 2.11 TLS 1.3 `curves x25519mlkem768 x25519 secp256r1` (`infra/caddy/Caddyfile.pq`) | Educational pure-Python `dilithium-py` (explicitly unsafe against side channels) | Production constant-time FIPS 204 signatures with zero added dependencies, verified across Python, Node >=24.7, and Go `cloudflare/circl` | Accepted |
| 0027 | Object storage (`FR-OPS-09`, `FR-DST-02`, S6) adds SeaweedFS (`--profile storage`, Apache-2.0) and pure AWS SigV4 (`security/s3_client.py` over `httpx` + `SsrfGuard`); `MaintenanceService` gzip+AES-256-GCM exports and HEAD-verifies past-retention tenant days before `purge_retention(..., only_archived=True)` deletes rows | Pulling `boto3`/`botocore` or deleting retention rows before upload verification | Zero AWS SDK bloat; SSRF guard enforced on every S3 attempt; failed or mismatched uploads defer deletion without data loss; `cli/admin.py fetch-archive` decrypts archives | Accepted |
| 0028 | Kafka dual queue + destination (`NFR-SCAL-02`, `FR-DST-01`, S7) runs Apache Kafka 3.9 KRaft (`--profile kafka`, `-Xmx384m`, `aiokafka` Apache-2.0), writing `job_outbox` in the ingestion transaction, relaying outside DB transactions keyed by `{tenant}:{endpoint}:{ordering_key}`, and still claiming via PostgreSQL `fencing_token` | Dual-writing directly to Kafka on HTTP request or replacing PostgreSQL leases with Kafka offsets | Zero lost or double-executed deliveries during Kafka rebalances; preserves `FR-DEL-15` order and `JobQueue.claim` invariants; SSRF-checked Kafka destinations | Accepted |
| 0029 | Split services, egress isolation, and internal mTLS (`NFR-SCAL-03`, `NFR-SEC-07`, `NFR-SEC-08`, S8) separate `ingestion_app` and `management_app`, move outbound HTTP behind mTLS-authenticated `webhooks.egress.main` bridging `backend_net` (`internal: true`) to `egress_net`, and generate internal ECDSA P-256 certs via `scripts/gen-mtls-certs.py` | Sharing worker network routes with customer callbacks or paid service meshes | Workers cannot dial private or external IPs directly; ingestion scales/survives management maintenance independently | Accepted |
| 0030 | Kubernetes + IaC (`NFR-SCAL-04`, `NFR-SEC-10`, `NFR-MAIN-04`, S9) target `k3d` (MIT, 16 GB laptop friendly), KEDA `ScaledObject` scaling `worker` 1..10 on due PostgreSQL job count, default-deny `NetworkPolicy` blocking public egress from workers, and OpenTofu (`infra/terraform/`) using local state | Managed cloud EKS/GKE or Terraform Cloud | One-command OSS deployment (`scripts/k8s-up.sh` / `.ps1`) reproducible at ₹0 cost | Accepted |
| 0031 | `security/s3_client.py` (httpx, SigV4) and `integrations/kafka_client.py` (aiokafka) are the only outbound clients besides `security/http_transport.py`, an exception to the CLAUDE.md rule. S3 calls are pinned to the `SsrfGuard` address (an empty address is refused), never follow redirects and read at most 4 KB (archives 1 GiB). Kafka destinations stay off unless `WEBHOOK_KAFKA_DESTINATIONS=true`, because aiokafka resolves broker names and follows advertised broker addresses itself, so only the configured `host:port` is SSRF-checked | Route S3 and Kafka through `http_transport.py`: Kafka is not HTTP, and an S3 SDK would add `boto3` | import-linter does not catch new outbound clients, so review must. Kafka destinations are for trusted operators until a pinned connection factory exists | Accepted |
