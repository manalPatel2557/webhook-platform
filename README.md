# webhook-platform

A self-hostable, multi-tenant webhook delivery platform that sends events to customer endpoints reliably and securely, with tenant isolation, so one failing customer cannot slow down the rest.

> **Status:** milestone M1 (repository, tooling and the pure domain layer). Delivery is not running yet.

## What it will do (V1.0)

- Accept events through an API with idempotency keys, and store each event and its delivery jobs in one PostgreSQL transaction.
- Deliver them with custom asyncio workers: leases with fencing tokens, retry classes over about 3 days, dead-lettering, and a per-endpoint 429 pause.
- Sign every request with Standard Webhooks HMAC (`v1`); ed25519 (`v2a`) arrives in V1.1.
- Block SSRF at save time and at send time (pinned IPs, no redirects, no proxies).
- Isolate tenants with row-level security and composite foreign keys.

## Design

Everything is planned before it is coded: [`docs/sdlc/SDLC-record.md`](docs/sdlc/SDLC-record.md) holds the planning record, the requirements baseline (RB-1.4) and the design (DS-1.5): database, state machine, UML, API specification, STRIDE threat model and ADRs.

## Running the checks

```bash
cd backend
uv venv -p 3.12 .venv && source .venv/bin/activate
uv pip install -e ".[dev]"
make check
```

## Milestones

| | Scope | State |
| --- | --- | --- |
| M1 | Repository, tooling, CI, domain layer | In progress |
| M2 | Roles, migrations, RLS, lookup functions, repositories | — |
| M3 | Auth, keys, applications, event types, endpoints | — |
| M4 | Ingestion | — |
| M5 | Worker: claim, send, record, retries, 429 pause | — |
| M6 | Logs, replay, tenant deletion, health | — |
| M7 | Hardening, chaos tests, benchmarks | — |

## License

MIT
