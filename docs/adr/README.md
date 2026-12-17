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

## Decisions made during the build

| ADR | Decision | Main alternative, and why not | Consequence | Status |
| --- | --- | --- | --- | --- |
| 0015 | JSON logs from `core/logging.py` on the standard `logging` module (M7 block 1) | structlog, as the A.10 tech table names: a dependency for what one formatter class does, and `core/` must stay standard library only | One JSON object per line with request, tenant and message IDs from context variables; redaction lives in the same formatter (FR-OPS-07) | Accepted |
| 0016 | NFR-OBS-01 and 03 are V1.1 gates, with FR-OPS-04 (CR-05) | Build `/metrics`, Prometheus and a Grafana dashboard in V1.0: pulls a V1.1 Must and a new dependency forward | V1.0 operators have JSON logs, `/healthz`, `/readyz` and the delivery log API; delivery lag is measured from the database | Accepted |
| 0017 | DR-13 audit checkpoint export is V1.1, with the FR-OPS-01 hash chain (CR-06) | Export an ID and count or a digest per tenant: a checkpoint of a chain that does not exist yet proves little | Backups carry no audit checkpoint; the operator guide says a database superuser can alter audit rows in V1.0 | Accepted |
| 0018 | Backend runtime uses `gcr.io/distroless/cc-debian13:nonroot` with Python 3.12 copied from `python:3.12-slim`; dashboard uses `gcr.io/distroless/nodejs22-debian13:nonroot` (S1, NFR-SEC-10) | `gcr.io/distroless/python3-debian12:nonroot` ships Python 3.11 (incompatible with Python 3.12 wheels and syntax); keeping Debian slim keeps `/bin/sh` and `apt`/`dpkg` | Zero shell or package manager at runtime; `partitions` uses a Python `--interval` flag instead of `sh -c`; `cap_drop: [ALL]` added to Compose | Accepted |
| 0019 | `ghcr.io/shopify/toxiproxy:2.12.0` runs in the chaos profile and reliability tests (S1, NFR-REL-01, 02) | Hand-written socket proxy in Python: duplicates Toxiproxy's battle-tested TCP reset, latency, and bandwidth toxics | Reliability suite tests real TCP resets, latency spikes, and half-open closes between worker and receiver | Accepted |
| 0020 | Syft SBOM (`anchore/sbom-action`), keyless Sigstore `cosign` in `.github/workflows/release.yml`, and OWASP ZAP API scan against `openapi.json` in `security.yml` (S1, NFR-SEC-11, 12) | Long-lived cosign private keys or paid scanners: violates C-01 zero-cost / adds key-management burden | Release workflow builds, generates SPDX SBOMs, signs and verifies images by digest; CI runs dynamic ZAP scan on every push/PR | Accepted |
