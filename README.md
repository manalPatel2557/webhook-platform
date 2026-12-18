# webhook-platform

A self-hostable, multi-tenant webhook delivery platform that sends events to customer endpoints reliably and securely, with tenant isolation, so one failing customer cannot slow down the rest.

> **Status:** V1.1 is released (`v1.1.0`): V1.0 plus the portal, dashboard, roles, refresh tokens, `v2a` signing, rotation, breaker, fair scheduling, bulk replay, notices, audit chain, metrics, rate limits and OpenBao. V2 is built and **not yet fully verified or released**: [`docs/V2-IMPLEMENTATION-TRACKER.md`](docs/V2-IMPLEMENTATION-TRACKER.md). Release evidence: [`docs/release-checklist.md`](docs/release-checklist.md), [`docs/benchmarks.md`](docs/benchmarks.md).

## What it does (V1.0)

- Accept events through an API with idempotency keys, and store each event and its delivery jobs in one PostgreSQL transaction.
- Deliver them with custom asyncio workers: leases with fencing tokens, retry classes over about 3 days, dead-lettering, and a per-endpoint 429 pause.
- Sign every request with Standard Webhooks HMAC (`v1`); ed25519 (`v2a`) since V1.1.
- Block SSRF at save time and at send time (pinned IPs, no redirects, no proxies).
- Isolate tenants with row-level security and composite foreign keys.

## What V2 adds

- Ordered delivery, usage metering and plans, inbound webhooks, JSON transformations.
- Kafka and S3 destinations, an encrypted S3 archive, and Kafka as an optional job queue.
- Tracing, post-quantum signatures (ML-DSA-65) and key exchange (X25519MLKEM768).
- A split stack with mutual TLS and an egress proxy (`docker-compose.split.yml`), and a Kubernetes
  deployment with autoscaling (`scripts/k8s-up.sh`).

## Design

Everything is planned before it is coded: [`docs/sdlc/SDLC-record.md`](docs/sdlc/SDLC-record.md) holds the planning record, the requirements baseline (RB-1.6) and the design (DS-1.5): database, state machine, UML, API specification, STRIDE threat model and ADRs.

## Run it

Needs Docker with Compose. From a fresh clone:

```bash
cp .env.example .env        # then replace every change-me value (URL-safe characters only)
python -c "import base64, secrets; print(base64.b64encode(secrets.token_bytes(32)).decode())" > master.key
docker compose up -d --build
curl http://127.0.0.1:8000/readyz
```

The API is on `http://127.0.0.1:8000/v1` (OpenAPI in [`backend/openapi.json`](backend/openapi.json)).
Back up `master.key` separately from the database: without it no signing secret can be opened.
Backups, restore and the public tunnel (`--profile tunnel`) are in
[`docs/operator-guide.md`](docs/operator-guide.md).

## Running the checks

```bash
cd backend
uv venv -p 3.12 .venv && source .venv/bin/activate
uv pip install -e ".[dev]"
make check
```

Before each push, a git hook runs the fast check (lint, types, import contracts, `openapi.json`,
unit tests) in Docker. Turn it on once per clone with `git config core.hooksPath .githooks`; skip
it once with `git push --no-verify`.

## Milestones

| | Scope | State |
| --- | --- | --- |
| M1 | Repository, tooling, CI, domain layer | Done |
| M2 | Roles, migrations, RLS, lookup functions, repositories | Done |
| M3 | Auth, keys, applications, event types, endpoints | Done |
| M4 | Ingestion | Done |
| M5 | Worker: claim, send, record, retries, 429 pause | Done |
| M6 | Logs, replay, tenant deletion, health | Done |
| M7 | Hardening, chaos tests, backups, benchmarks | Done (release checks: see the checklist) |

## License

MIT
