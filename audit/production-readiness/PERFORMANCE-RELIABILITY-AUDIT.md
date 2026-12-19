# PERFORMANCE, RELIABILITY & DISASTER-RECOVERY AUDIT

Scope: `docs/benchmarks.md`, `docs/benchmarks-v2.md`, `tools/load-tests/*`, reliability tests,
`infra/backup/*`, operator-guide DR sections, and the authors' V2 tracker. Load tests were **not**
re-run in this audit (project rule: benchmarks on request only); figures below are the **authors'
own measurements**, labelled as such. Reliability code paths were read and partly reproduced.

## Performance (score 55, confidence Low)

The benchmarks are methodologically honest (conditions stated, discarded runs noted, battery vs
mains documented) — but the results are not production-grade and are mostly single-run on one
16 GB laptop:

- **NFR-PERF-01** (p99 < 50 ms ingestion at 500/s): **missed by V1 and V2.** Accepted throughput
  ~66–88 msg/s with multi-second p99; the API is CPU-bound (~34 ms CPU/msg, 4 processes saturate
  ~400% CPU).
- **NFR-PERF-02** (1,000/s sustained, <0.1% errors): **missed**; real capacity ~60–88/s.
- **NFR-PERF-03** (delivery lag p95 < 1 s at low rate): **met** at 5–10/s; backlog grows under load
  (delivery ~19–33 attempts/s in several runs).
- **NFR-PERF-04** (list queries p95 < 300 ms at 1M attempts): **met** (partitioned index scans).
- **NFR-PERF-07** (all topologies measured): met; the split stack costs ~20% ingestion, the Kafka
  queue is slower here (adds broker + outbox write to the same transaction).

**Reproducibility:** most scenarios ran once; "differences under ~10% are noise on this laptop."
There is **no benchmark on representative production hardware**, so the real ceiling is unknown. The
honest read: the delivery/queue design is efficient and the list paths scale, but the ingestion CPU
cost and single-laptop testing mean throughput at scale is **unproven**, and two headline NFRs are
formally unmet.

## Reliability (score 82, confidence Medium)

Strong, well-tested core: leases + fencing tokens, retry classes over ~3 days with dead-lettering,
per-endpoint 429 pause and circuit breaker, graceful 25 s drain, Kafka outbox with PostgreSQL
fallback. `test_reliability` shows no accepted message lost when workers/DB die under load (Toxiproxy
faults), and worker-kill lease takeover is exercised.

Defects/limits that lower the score:

- **P1-02 poison loop** (reproduced): a corrupt sealed row loops `in_flight` forever, no attempt, no
  dead-letter, blocks an ordered key — a reliability hole the suite misses.
- **P2-02 retention cap** (~28 rows/s/tenant, serial): backlog growth and slow erasure under
  sustained load; consistent with the authors' "59k/49k jobs still waiting" overload observations.
- **P2-03 readiness-hang** (reproduced): a frozen DB reports ready; traffic not drained.
- **NFR-REL-03 Kafka noisy-neighbour: not met reliably** (authors' run 8: +65% / −0.1% / +3% vs 5%
  target). Root cause diagnosed (`lookup.due_tenants` reading a blocked tenant's whole backlog, worse
  on Kafka); migration 0022 (CR-27, this branch) aims to fix it but the benchmark has **not** been
  repeated on it. The partition `delivery_attempts` has no DEFAULT partition and depends on the
  hourly `partitions` service staying within 7 days ahead — a single-point maintenance dependency
  with no dedicated alert.
- Worker-kill lease recovery was "not exercised" in several V2 runs (the killed worker held no
  claim); exercised in earlier runs within the 2-minute target.

## Scalability (score 70, confidence Low)

KEDA autoscaling (workers 1→10, egress 1→4 on queue depth) and the Kafka queue exist and the
authors' k8s-smoke trial reached 10 workers; but delivery stayed ~25/s for two endpoints (per-endpoint
10-in-flight cap, DB-13), leaving a backlog, and the noisy-neighbour isolation target is unreliable.
Horizontal scale of ingestion is CPU-bound per process. Scale is plausible by design but
**unproven** beyond a laptop/k3d.

## Disaster recovery (score 68, confidence Low)

Mechanics are good: age-encrypted `pg_dump` written encrypted (no plaintext on disk), offsite copy,
newest-7 retention, hourly retry, refuses without an age recipient + `.offsite` marker; `restore.sh`
restores into a *new* DB and `check-secrets`/`verify-audit` validate it; cluster restore steps are
documented with `infra/k8s/restore.yaml`. Small-scale restores (split + k3d, ~200 kB) passed on
19 Dec per the tracker.

Gaps that gate DR confidence:

- **RPO 24 h, no PITR / WAL archiving.** Up to a day of accepted messages can be lost.
- **No backup signature** (integrity of the dump relies on age encryption only).
- **Real-key, real-size restore never performed** (authors concur): the 1-hour **RTO is unproven**,
  and "the keys you stored can actually recover the data" has not been demonstrated at scale.
- The master key and (on K8s) the entire OpenTofu state are single points of total loss — documented,
  but operationally heavy and error-prone.

## Operator diagnosability

Metrics (`webhooks_delivery_lag_seconds`, `queue_jobs{status}`, `delivery_attempts_total{result,
error_class}`, `endpoint_breakers{state}`, HTTP route metrics) + Grafana dashboard + OTel traces give
good visibility into lag, failures, backlog and breakers. **But:** no alert rules/alertmanager ship
(operator must author them); refused requests (429/503/415) are not counted (overload/abuse blind
spot); no partition-maintenance health metric; and P1-01/P1-02 both produce *misleading* signals (a
lost delivery counts as success; a poison job shows as perpetual `in_flight` with no error class).

## Verdict

Reliability engineering is a genuine strength in the tested paths; performance and DR are the
weakest areas for production because the headline throughput NFRs are unmet, the Kafka isolation
target is unreliable, and DR has never been drilled with real keys at real size. None of this is
hand-waved by the authors — the tracker says so — but it must be closed before real traffic.
