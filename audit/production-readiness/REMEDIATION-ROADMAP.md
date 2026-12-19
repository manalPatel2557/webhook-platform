# REMEDIATION ROADMAP

Ordered by priority, with dependencies, effort (S/M/L) and explicit acceptance criteria. IDs map to
`FINDINGS-REGISTER.md`. This is advisory; no change was made by the audit.

## Phase 0 — Production blockers (must close before any real traffic)

### R1 · Egress proxy: fail on non-success replies (P1-01) — effort S
- **Do:** in `_post_via_proxy`, parse the proxy reply with a strict Pydantic model; treat any
  non-200 HTTP status, or a body missing `error`/`status_code`/`latency_ms`, as `CONNECT` failure.
- **Depends on:** nothing.
- **Accept:** new test — proxy returns HTTP 404/422/401 JSON → outcome is an error and the job
  retries/dead-letters (never `SUCCEEDED`); existing success path unchanged; reliability test added.

### R2 · Catch unseal/decode failures in delivery (P1-02) — effort S
- **Do:** in `_deliver_in_span`, wrap `cipher.open(...)` (secret, body, headers, destination) and the
  subsequent `json.loads` so `InvalidTag`, `JSONDecodeError` and `ValueError` start an attempt and
  record a classified, dead-letterable failure (e.g. `UNSEALABLE`), symmetric with the existing
  `SecretUnsealError → KEY_UNAVAILABLE` branch.
- **Depends on:** nothing.
- **Accept:** corrupt a stored sealed secret → exactly one attempt row, a terminal/dead-letter
  decision within N attempts, lease released, job not stuck `in_flight`; ordered-endpoint test shows
  the queue unblocks.

### R3 · Bound JSON-Schema regex evaluation (P1-03) — effort M
- **Do:** reject or linear-time-validate `pattern` keywords (re2-style engine, or static safety
  check at schema registration), and/or run `schema_errors` in a worker thread with a hard CPU
  timeout; bound validated input size. Apply at both registration (`schema_problem`) and ingestion.
- **Depends on:** nothing.
- **Accept:** `^(a+)+$` + adversarial input is rejected or bounded under a fixed timeout; one
  tenant's evil schema does not raise another tenant's p95 ingestion latency in a concurrency test.

### R4 · Prove performance on representative hardware — effort L
- **Do:** run the existing `run-v2-bench.sh` scenarios on production-class hardware, ≥3 runs each;
  either meet NFR-PERF-01/02 or formally re-baseline them via a change request with the real numbers.
- **Depends on:** R1–R3 (so the run reflects fixed behaviour).
- **Accept:** documented multi-run results on real hardware; NFRs met or re-baselined and signed off;
  sustained-load backlog is bounded (ties to R6).

### R5 · Real disaster-recovery drill + RPO improvement — effort L
- **Do:** perform the operator-guide restore with the **offline** age key and **backed-up** master
  key at realistic data size; record RTO. Add WAL archiving / PITR (or document RPO 24 h as accepted)
  and a backup-integrity signature.
- **Depends on:** nothing (can run in parallel).
- **Accept:** a timed real-key restore under the 1-hour RTO at real size; PITR demonstrated or RPO
  formally accepted; restored DB passes `check-secrets` + `verify-audit`.

## Phase 1 — High-value operational hardening

### R6 · Adaptive retention/maintenance (P2-02) — effort M
- **Do:** run purge until caught up (or scale batches/frequency with backlog); consider per-tenant
  parallelism with fairness; expose a backlog gauge + alert.
- **Accept:** steady-state table sizes under sustained >30/s finished-job creation; large-tenant
  deletion completes in bounded time; backlog metric visible.

### R7 · Readiness does a real round-trip (P2-03) — effort S
- **Do:** `SELECT 1` inside the readiness transaction; add `pool_pre_ping=True`.
- **Accept:** pausing the DB container → `/readyz` 503 within the timeout (the audit reproduction
  becomes the test).

### R8 · Audit every mutation (P2-01) — effort M
- **Do:** append audit events for endpoint create/update/**url-change**/enable/disable/delete,
  event-type and application changes, inbound-source changes, and tenant-settings changes.
- **Accept:** integration test asserts one audit event per mutating route; the audit reproduction
  (previously empty) now lists each action.

### R9 · Alerting + refused-request visibility — effort M
- **Do:** ship example alert rules (lag p95, pending growth, failure share, `key_unavailable`>0,
  breaker open, target down, partition-maintenance age, backup age); count 429/503/415 in metrics.
- **Accept:** alert rules in-repo and firing in a test; refused-request counters present in
  `/metrics`.

## Phase 2 — Security & correctness cleanups

### R10 · Auth product gaps (P2-05) — effort L
- Email verification + neutral registration responses; password reset; lockout/backoff that does not
  fail fully open; passkey list/delete; global session revoke. Or scope out explicitly per release.
- **Accept:** flows implemented + tested, or a signed-off scope decision.

### R11 · SSRF edge cases + Kafka pin (P3-01, P2-06) — effort S/M
- Add `fec0::/10`, `::/96`, `192.88.99.0/24` to `is_public` refusals; resolve-and-pin or
  advertised-listener-restrict Kafka brokers and require TLS for SASL (keep opt-in).
- **Accept:** `test_ssrf_bypasses` covers the new literals; a Kafka broker re-resolving to a private
  address is refused.

### R12 · Gzip-bomb cap + redaction prefixes (P3-02, P3-03) — effort S
- Cap `_excerpt` on raw bytes read; extend log/trace redaction to all `wh*_` prefixes.
- **Accept:** gzip-bomb test shows bounded RSS/bytes; redaction tests cover `whs_/whr_/whi_/whpl_/whps_`.

## Phase 3 — DevSecOps & docs

### R13 · Deployment governance — effort M
- Require `images (backup)`; add a deploy environment with approvals, a rollback runbook, and
  post-deploy verification; decide on required human review and Dependabot security alerts; restrict
  `v*` tag creation; consider Compose image-admission or document its absence prominently.
- **Accept:** required checks updated; a documented, gated deploy path exists; tag-creation
  restricted.

### R14 · Finish proposed ADRs as decisions — effort varies
- Resolve ADR-0036/0037/0038 (signed-image admission as the standard, cluster-only DNS, production
  OpenBao) from "Proposed" to accepted/rejected with rationale; remove the temporary plain-state
  fallback in `versions.tf` once migration is verified.
- **Accept:** ADRs marked Accepted/Rejected; fallback removed; state confirmed encrypted.

## Dependency / ordering summary

- R1, R2, R3 are independent and together unblock a meaningful R4 benchmark.
- R5 is independent and can run in parallel with Phase 0.
- Phase 1 (R6–R9) and Phase 2 (R10–R12) are independent of each other; R6 feeds R4's backlog
  acceptance.
- Phase 3 matters once a real deploy target exists.

## Definition of "95% production ready"

R1–R9 closed with regression tests; R4 shows met-or-re-baselined NFRs on real hardware with bounded
backlog; R5 demonstrates a real-key restore under RTO; R10–R12 closed or explicitly scoped; R13
deployment governance in place. At that point the three silent/unbounded-failure modes are gone, the
performance and DR claims are proven rather than asserted, and the operational blind spots are
instrumented.
