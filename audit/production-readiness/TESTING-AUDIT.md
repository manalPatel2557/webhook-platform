# TESTING AUDIT

Scope: `backend/tests/**`, `dashboard/lib/*.test.mjs`, `dashboard/e2e/*.spec.ts`, coverage config.
Evidence: the full suite reproduced in this audit and direct reading of test names/bodies. Score 86.

## What ran (reproduced this audit)

`scripts/verify-block.ps1 -Mode block -AllowInstall`: **694 passed, 28 skipped, 1 warning, 63
subtests, coverage 92.17%** (gate 80% on domain/services/security). ruff, strict mypy, 7 import
contracts, openapi.json sync, and signature contracts (Python 15 / JS 5 / Go 10 / v2a 5 /
ML-DSA-65 JS 5) all pass. No flaky failures observed in the single run.

## Breadth (strong)

~12,200 lines of tests across unit, integration (real PostgreSQL), security, and contract tiers.
Notable, genuinely meaningful tests (not superficial):

- **Isolation:** `test_rls_and_lookups` / `test_schema_and_grants` assert forced RLS on every tenant
  table, policies no wider than the tenant check, one-caller lookup roles, app roles cannot read key
  hashes or sessions, worker cannot change URLs/secrets, cross-tenant update/insert denied.
- **Delivery state machine:** `test_worker` / `test_queue` / `test_ordered_delivery` cover claim/
  lease/fence, expired-lease takeover, stale-lease no-op, disabled-while-in-flight, 410 disable,
  key-provider-down defer, four-workers-one-endpoint no deadlock, no-tx-during-HTTP, lease renewal,
  ordered head-of-line, "record without its attempt rolls back".
- **Reliability/chaos:** `test_reliability` with Toxiproxy — no accepted message lost when workers
  and the DB die under load, graceful-stop in-flight send, network faults; `integration-kafka` runs
  the suite on both queues.
- **Crypto/DR:** sealed delivery, `check_secrets` with wrong key, audit chain tamper detection,
  contract verification against official libraries.
- **API:** cross-tenant 404s, cursor binding, viewer 403 on every write, 503-not-500 when the pool
  is exhausted, request-limit 503 while health still answers.
- **Dashboard:** 33 unit tests (session cookie scoping, parallel-refresh de-dup, proxy traversal,
  form mappers) + 9 Playwright e2e on the live stack (incl. delivery+replay, before-hydration secret
  leak, viewer sees no controls and API refuses writes).

## Gaps the suite does **not** cover (each maps to a finding)

The green suite coexists with real defects because these paths are untested:

- **P1-01** — no test points the worker at an egress proxy returning a non-5xx JSON error; the
  success-on-404 path is unexercised.
- **P1-02** — no test corrupts a stored sealed secret and asserts a bounded/dead-lettered outcome;
  `InvalidTag` from `cipher.open` in `_deliver_in_span` is never provoked. (Tests cover
  `SecretUnsealError` and `KeyProviderUnavailable`, but not `InvalidTag`.)
- **P1-03** — schema tests check mismatch reporting and remote-`$ref` refusal, not regex safety/
  time bounds; no adversarial-pattern test.
- **P2-01** — the audit test asserts the chain and the events that *are* recorded, never asserts an
  event per mutating route, so the omissions pass unnoticed.
- **P2-03** — `test_tenant_deletion::test_readyz_names_a_database_that_is_down` covers a *down* DB;
  a *hung* DB (lazy transaction returns ready) is not tested.
- **P3-01/P3-02/P3-03** — SSRF edge literals, gzip-bomb capture, and `wh*_` redaction prefixes are
  not in the respective test files.

These are not superficial-test problems; the existing tests are substantive. They are **coverage
holes at the failure boundaries** — the suite tests the happy and the common-error paths, but not
the specific corrupt-input / degraded-dependency corners where the P1s live.

## Coverage config

`fail_under=80`, branch coverage, but `include` is limited to `*/webhooks/domain|services|security/*`
— `api/`, `worker/`, `db/`, `integrations/`, `observability/`, `cli/` are **excluded from the gate**
(they are still exercised by integration tests, but a regression there would not trip the 80%
floor). The 92% figure is for the three included packages. Reasonable, but the gate's scope should
be stated when quoting "92% coverage".

## Skips / flakiness

28 skips are infrastructure-gated (`live-infra`/Kafka broker/Toxiproxy absent) and documented;
`retries: 0` in Playwright ("a flaky test must show"). The authors note one unexplained 1/36 failure
on 18 Dec (suspected claim race), not reproduced. No flakiness seen here.

## Verdict

Testing quality is high and honest. The actionable improvement is to add regression tests at the
failure boundaries the P1/P2 findings expose, and to widen (or clearly caveat) the coverage gate's
package scope.
