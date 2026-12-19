# EXECUTIVE SUMMARY — Production-Readiness Audit

**Subject:** webhook-platform @ `67d7bb2` (branch `fix/due-tenants-blocked-backlog`, tree identical
to `origin/main`), tag baseline `v1.1.0`, V2 built and untagged. **Audit date:** 19 Dec 2026.
**Type:** audit-only; nothing changed, committed or deployed. Full evidence in the sibling files;
findings in `FINDINGS-REGISTER.md`; metadata and commands in `AUDIT-METADATA.md`.

## Verdict

This is an unusually well-engineered codebase — strict hexagonal architecture enforced by seven
import contracts, forced row-level security on every tenant table, a lease-and-fencing delivery
queue, envelope encryption, mutual TLS in the split/Kubernetes topologies, SBOM + keyless image
signing, and documentation (SDLC record, ADRs, operator guide, an honest known-limits tracker)
that is better than most production systems ever get. The full verification suite passes at the
audited commit: **694 tests, 0 failures, 92.17% coverage**, all import and signature contracts
kept, reproduced in this audit.

**It is not yet ready to accept real customer traffic.** Three high-severity defects reproduced in
isolated containers during this audit each cause silent or unbounded failure, and the performance
and disaster-recovery claims that matter most for a delivery platform are unproven at production
scale. **Weighted engineering score: 81.6/100. Production readiness: ~72%.** The gap between those
two numbers is the point: the quality is high, but specific correctness and operational gaps gate a
launch.

## The five most important blockers

1. **Silent message loss on the egress-proxy path (P1-01).** If the egress proxy answers `/forward`
   with any non-5xx status that lacks an `error` field (a 404 wrong-path, a 422 version skew, a 401
   from something in front of it), the worker records the job **SUCCEEDED** and the customer never
   receives the webhook. Reproduced: HTTP 404/422/401 → `succeeded`. Affects exactly the
   split-stack and Kubernetes topologies the project positions as production.

2. **Unbounded poison-job loop (P1-02).** A corrupt or context-mismatched sealed secret/body raises
   `InvalidTag`, which escapes *before* an attempt row is created. Reproduced: the job sits
   `in_flight` forever, `attempt_count` stays 0, the fencing token climbs 1→2→3→4 as the lease is
   reclaimed every ~60 s, no attempt is logged and no dead-letter occurs; an ordered endpoint is
   blocked permanently.

3. **Tenant-controlled ReDoS degrades shared ingestion (P1-03).** A JSON-Schema `pattern` on an
   event type is validated only for size and remote `$ref`, then run with Python's backtracking
   `re` on the API event loop for every message. Reproduced: `^(a+)+$` with a 25-char input = ~2 s
   CPU, exponential; a few concurrent requests stall a uvicorn process — one tenant can degrade all
   tenants.

4. **Performance targets unmet and unproven at scale.** The authors' own benchmarks show
   NFR-PERF-01 (p99 < 50 ms at 500/s) and NFR-PERF-02 (1,000/s, <0.1% errors) **missed by both V1
   and V2** on the single test laptop; most scenarios ran once. The Kafka-queue tenant-isolation
   target (NFR-REL-03) is **not met reliably**. No representative production-scale benchmark exists.

5. **Disaster recovery not demonstrated for real.** Backups are daily `pg_dump` (RPO 24 h, no PITR,
   no backup signature). A restore with the real, offline age key and master key at real data size
   has **never been performed** (the authors concur); the 1-hour RTO is therefore unproven.

## Answers to the seven questions

1. **Can it safely accept real customer traffic today?** No. P1-01 (silent loss) and P1-02 (poison
   loop) can drop or stall deliveries without an operator noticing, and P1-03 lets one tenant harm
   others. Fix those three, then re-verify.
2. **Can it reliably deliver webhooks at scale?** Not demonstrated. The delivery core is sound in
   tests, but sustained-throughput and noisy-neighbour targets are missed/unreliable on the only
   hardware measured, and retention cannot keep up above ~28 rows/s/tenant (P2-02).
3. **Is multi-tenant isolation sufficiently secure?** Mostly yes at the data layer — forced RLS,
   composite FKs, one-caller lookup roles, bound-parameter SQL, all tested. But the **availability**
   dimension of isolation is broken by P1-03 (ReDoS) and dented by the maintenance serialisation and
   the Kafka noisy-neighbour miss. Minor SSRF edge cases (P3-01) remain.
4. **Can it recover from infrastructure failures?** Partially. Leases/fencing/worker-kill recovery
   are tested and solid; backups and restore scripts exist and passed small-scale trials. But DR is
   unproven at real size with real keys, RPO is 24 h, and `/readyz` misses a *hung* database
   (P2-03), so a frozen primary is not drained.
5. **Is the deployment process genuinely production-grade?** Close. CI is strong (SHA-pinned
   actions, SBOM, cosign sign+verify, 11 required checks, admission policy). Gaps: no deployment
   environment/approvals/rollback automation, `images (backup)` is not a required check, Compose has
   no image-admission check, and the Kubernetes/IaC paths are validated mainly by the authors'
   own unreproduced trials.
6. **Five most important remaining blockers?** The five above.
7. **Exact work to reach 95% readiness?** See `REMEDIATION-ROADMAP.md`. In short: fix P1-01/02/03 with
   regression tests; add `SELECT 1` to readiness; close the audit-log coverage gap; make retention
   adaptive; run a representative production-scale benchmark on real hardware and meet (or formally
   re-baseline) NFR-PERF-01/02 and the Kafka NFR-REL-03 target; perform a real-key, real-size
   restore drill and add PITR; add alert rules and refused-request metrics; address auth product
   gaps (verification/reset/lockout) or scope them out explicitly.

## What is genuinely strong

Architecture and layering; database isolation design; the delivery state machine (claim/lease/
fence/retry/dead-letter) with real chaos and worker-kill tests; secret handling (envelope
encryption, SHA-256 token storage, redaction); supply-chain hygiene; and documentation honesty —
the project's own tracker already flags most of the known limits this audit confirms. The
engineering culture here is the asset; the blockers are specific and fixable, not systemic.
