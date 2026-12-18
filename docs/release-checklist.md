# V1.0 release checklist (design C.11.2)

The gates that CI does not enforce on every pull request. Each row says what was checked, how,
and the result of the last check. Rerun it before every release.

Last run: 14 December 2026, on `main` after `99f7f46` plus the M7 block 7 changes.

## Gates checked by hand

| Gate | Check | How | Result |
| --- | --- | --- | --- |
| NFR-SEC-04 | Encryption review | Read `security/encryption.py`, `security/key_provider/local.py`, `domain/secrets.py`, `services/endpoints.py`, `services/auth.py`, `services/api_keys.py` against the requirement | **Pass.** AES-256-GCM with a fresh 256-bit data key and random 96-bit nonce per seal; the data key is wrapped (RFC 3394) by the key provider and stored with its key ID; associated data is `tenant/endpoint/version`; session tokens and API key secrets stored as SHA-256 only; passwords as Argon2id. `v2a` keys, portal and refresh tokens are V1.1 |
| NFR-SEC-05 | ASVS Level 2 mapping | `docs/asvs-mapping.md` | **Pass**, with the V1.1 gaps listed at its end |
| NFR-MAIN-03 | ADRs | `docs/adr/README.md`: 0001–0014 in SDLC C.10, 0015–0017 from the build | **Pass** |
| NFR-PERF-05 | Connection pools | `api/main.py` and `worker/main.py` create one SQLAlchemy engine per process at start-up (5 + 10 overflow then; since V2 `pooled_engine`, 10 connections, none closed after use); no code opens a connection per request | **Pass** (code review; the benchmark ran through the same pools) |
| NFR-PERF-06 | Benchmark states its conditions | `docs/benchmarks.md` | **Pass** |
| NFR-PORT-01 | `docker compose up` from a fresh clone | `git clone` into an empty folder (block 7 files copied in), then the README "Run it" steps unchanged: `.env` from `.env.example`, a new `master.key`, `docker compose up -d --build` | **Pass.** postgres healthy, migrate exited 0, api, caddy, partitions up, worker healthy; `/readyz` and `/healthz` 200 through caddy |
| NFR-COST-01 | Zero cost | Every image is open source (`python:3.12-slim`, `postgres:16-alpine`, `caddy`, `cloudflare/cloudflared`, `grafana/k6`); the repository is public, so GitHub Actions is free; the tunnel is a free quick tunnel with no account; no paid service is configured | **Pass** |
| T09, DR-11, DR-14 | Restore test | `sh infra/backup/restore-test.sh` on the fresh-clone stack with one endpoint; the real-keys restore of operator guide §1 is the operator's step on the real deployment | **Pass** (`secrets opened: 1, failed: 0`); real-keys restore not done: no real deployment exists yet |
| T25 | Port scan | `docker ps` published ports and `Get-NetTCPConnection -State Listen` on the host with the stack up | **Pass.** The stack publishes only `127.0.0.1:8000` (caddy) and `127.0.0.1:5432` (postgres); api, worker and receiver publish nothing. The public path is the outbound tunnel (`--profile tunnel`). Other listeners on the host are Windows system services, outside the platform |
| T20, FR-ING-05 | Proxy body limit | `curl` a 300,000-byte POST, plain and chunked, to `http://127.0.0.1:8000/v1/apps/x/messages` with the stack up | **Pass.** Both 413 with `{"error":{"code":"payload_too_large",...}}` from caddy; a 270,000-byte body passes to the api |
| NFR-OBS-01, 03 | Metrics | — | **Not a V1.0 gate** (V1.1 with FR-OPS-04, CR-05) |

## V1.1 verification (Phase 2, not yet run)

Before the V1.1 release, in this order (commands in `HANDOFF.local.md`): `ruff` fix and format,
regenerate `backend/openapi.json`, `verify-block -Mode block -AllowInstall` (full suite with the
coverage gate), `npm install` and commit `dashboard/package-lock.json`, `npm test`, `npm run
typecheck`, `npm run build`, `verify-block -Mode release -AllowInstall`. Then rerun the gates
above that V1.1 touched: NFR-SEC-04 (v2a keys, refresh and portal tokens), NFR-SEC-05 (ASVS
gaps), NFR-OBS-01/03 (metrics now V1.1), T25 port scan (valkey, mailpit, dashboard, openbao).

## Gates enforced in CI

NFR-SEC-01, 03, 06 (security suite), NFR-SEC-02 and NFR-MAIN-02 (lint and scanners), NFR-MAIN-01
(coverage), NFR-REL-01, 02, 04, 05 (reliability suite), NFR-COMP-01 (signature contracts),
NFR-OBS-02 (JSON logs). Since V1.1: dashboard type check, unit tests (`npm test`), `npm audit`
(runtime, high and critical) and build; Trivy scans the backend and dashboard images; the
integration job uploads `junit.xml` and `coverage.xml`. The same checks run locally with
`scripts/verify-block.ps1 -Mode release -AllowInstall`.

## V2 verification (S4–S10)

State and evidence: `docs/V2-IMPLEMENTATION-TRACKER.md`. Every item below must be run again on the
release commit, in the consolidated verification; none counts as passed for the release yet. Last run before the release commit, on the same tree: 18 December 2026.

1. Regenerate `backend/requirements.lock` and `backend/requirements-dev.lock` (adds `opentelemetry-*`, `aiokafka`) and `backend/openapi.json` (`make openapi`).
2. Run `scripts/verify-block.ps1 -Mode release -AllowInstall` (ruff, strict mypy, 7 import-linter contracts, pytest with PostgreSQL + Redis + Chaos, contract verifiers for `v1`, `v2a` and `mldsa65`; scanners with `npm audit` and the infrastructure configuration).
3. Verify `tests/contract/verify_mldsa65.mjs` (Node >=24.7) and `tests/contract/mldsa65/verify.go` (Go 1.25 + `cloudflare/circl`).
4. Smoke test Caddy PQ TLS (`sh scripts/pq-smoke.sh`), tracing (`--profile tracing`), SeaweedFS S3 archive + `cli/admin.py fetch-archive` (`--profile storage`), Kafka outbox (`--profile kafka`), and split mTLS stack (`sh scripts/split-smoke.sh`, and again with `QUEUE=kafka`). Outages and recovery of Kafka, S3 and Valkey: `sh scripts/live-infra.sh`.
5. Validate Kubernetes manifests (`kubectl kustomize --load-restrictor LoadRestrictionsNone infra/k8s/base`), OpenTofu (`tofu -chdir=infra/terraform validate`), then a live cluster (`sh scripts/k8s-up.sh`, `sh scripts/k8s-smoke.sh`), and export V2 benchmark metrics (`tools/load-tests/run-v2-bench.sh` -> `docs/benchmarks-v2.md`).
