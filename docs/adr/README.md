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
| 0023 | Inbound webhooks (`FR-INB-01`..`03`, S3, DS-1.8) seal per-source secrets (`inbound_sources`), resolve sources before tenant context via `SECURITY DEFINER` `lookup.lookup_inbound_source`, verify HMAC/`v1` outside any transaction, and feed `IngestionService` with `inb:{source}:{msg_id}` idempotency keys | Separate ingestion/storage pipeline or exposing `inbound_sources` ciphertext to `webhook_app`: duplicates pipeline invariants and leaks secrets | Reuses envelope storage, schema validation, payload encryption, plan limits, metering, and ordered delivery; per-source + per-IP Valkey rate limits protect the unauthenticated route. `hmac_sha256` signs only the body, so it dedupes by SHA-256 of the body, not by unsigned sender-ID headers; it has no signed timestamp, so a captured request can be replayed once its 24 h key expires | Accepted |
