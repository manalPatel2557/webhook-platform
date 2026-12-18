# V2 implementation tracker

State of the V2 blocks on 18 December 2026. **Implementation is complete and the final verification ran on the
tree of the release PR. V2 is not released and not production-ready:** the open gates below remain, and the new CI jobs have
not run.

## Blocks

| Block | Scope | Code | Targeted evidence |
| --- | --- | --- | --- |
| V2-VERIFY-01 | Preflight | Merged (PR 23) | Full suite at that commit |
| V2-VERIFY-02 | Bootstrap superuser (ADR-0032) | Merged (PR 23) | Full suite at that commit, Compose stack on a fresh volume |
| V2-VERIFY-03 | Split stack mTLS (ADR-0033) | Release PR | `scripts/split-smoke.sh`, all pass |
| V2-VERIFY-04 | Kubernetes, KEDA, OpenTofu (ADR-0034) | Release PR | `scripts/k8s-up.sh` from nothing and again; `scripts/k8s-smoke.sh`, all pass: 1 to 10 workers, 1 to 4 egress proxies |
| V2-VERIFY-05 | Real Kafka, S3, Valkey (ADR-0035) | Release PR | `scripts/live-infra.sh`, 7 of 7; `QUEUE=kafka sh scripts/split-smoke.sh`, all pass |
| V2-VERIFY-06 | Scanners, CI, checklist | Release PR | ZAP job's set-up run locally (signed-in request answers 200); Trivy configuration scan and `npm audit` clean; contracts pass except ML-DSA in JavaScript; workflows parse |
| V2-VERIFY-07 | Gap audit | Release PR | `scripts/pq-smoke.sh`, all pass; 413 check in the split smoke |
| V2-VERIFY-08 | Documents | Release PR | Read against the code |

The evidence above is from each block; the final verification below supersedes it.

## Defects found by running it for real

| Defect | Fix |
| --- | --- |
| A Kafka outage hung the outbox relay for good, holding its lock (idempotent aiokafka producer) | Plain producer that gives a batch up after 10 s; the rows stay in the outbox |
| The post-quantum proxy issued no certificate, so every TLS handshake failed | Certificate from Caddy's own CA; TLS test added |
| KEDA never scaled: forced RLS showed it no jobs | `lookup.due_job_count` and `webhook_scaler` (CR-24) |
| One egress proxy ran out of memory behind 10 workers | It scales with the workers; 512 MiB each |
| The Kubernetes manifests had no roles, certificates, partitions or working network policies | Rewritten (ADR-0034) |
| S3 and the Kafka queue did not work in the split stack | S3 through the egress proxy; Kafka with mTLS (ADR-0035) |
| `WEBHOOK_RATE_*`, the SMTP user and password and the retry-class file in `.env` had no effect in Compose | Passed to the services |
| A tenant whose last send ended while the worker was claiming was paused as if idle (0.25 s; also in V1) | The in-flight count is read before the claim; a test forces the race |
| ZAP scanned signed out, so most routes only answered 401 | Signed-in scan; its options are split as a shell does, so the token is quoted |
| The split and post-quantum proxies answered 413 without the JSON error | Same error body as the main proxy |
| Found in the final run: each process kept 5 database connections and closed up to 10 more after every use, so under load most requests paid for a new TLS handshake (NFR-PERF-05) | `pooled_engine`: 10 connections per process, all kept; a test checks that a burst reuses them |
| Found in the final run: ingestion ran one process in the split stack and on Kubernetes, not the four of CR-10 | `WEB_CONCURRENCY` 4 in both; 1 GiB for the pod |
| Found in the final run: with every database connection busy the API answered 500 and logged two tracebacks per request | 503 `unavailable`, as documented for a database that cannot be reached |
| Found in the final run: the queue and breaker gauges kept their last value when the queue emptied | Absent states are set to 0; tested |
| Found in the final run: the broker of `docker-compose.yml --profile kafka` never started (controller listener on 0.0.0.0), and the workers' fallback hid it | Loopback listener, as in the split stack; tested |
| Found in the final run: `run-v2-bench.sh` left the rate limits on and could not measure the split stack | Rewritten: run 4's five scenarios on all three configurations |
| The ML-DSA Go verifier had no `go.sum` | Pinned; CI no longer runs `go mod tidy` |

## Final verification, 18 December 2026

| Check | Result |
| --- | --- |
| Backend suite | 673 passed, 0 failed, repeated on the final code; 92% coverage. 24 skipped there and passed elsewhere: 7 in `live-infra.sh`, 17 from a full checkout |
| `verify-block -Mode release` | Pass, before the fixes marked "final run"; its suite, contracts and scanners were repeated after them, and the main stack ran again in the monitoring check |
| Contracts | v1, v2a and ML-DSA pass in Python, Go and JavaScript |
| Dashboard | Types, 17 tests, audit and build pass |
| Scanners | gitleaks, Semgrep, Bandit, pip-audit, Trivy image and configuration, npm audit: clean. Trivy 0.77.0 on the dashboard and backup images: clean |
| ZAP API scan, signed in | 0 failures, 4 low warnings (two headers, `text/csv` on the usage export, ZAP's own age); repeated on the final code, same result |
| `split-smoke.sh` | Pass on PostgreSQL (36) and Kafka (37) |
| `live-infra.sh`, `pq-smoke.sh` | Pass |
| Tracing and monitoring | 12 of 12: one trace spans API and outbound request, no secret in a span or tenant in a label, targets up, dashboard loads |
| Kubernetes from nothing | `k8s-up.sh`, then `k8s-smoke.sh` 29 of 29 |
| KEDA under k6 (50 messages/s, 3 min) | 1 to 10 workers and 1 to 4 proxies in about 50 s; 8,968 of 8,968 accepted; no restarts; back to one afterwards in an earlier run. Delivery kept its known limit of about 25/s for two endpoints, so a backlog was left when the cluster was removed |
| Benchmarks | `docs/benchmarks-v2.md`, run 7 |

Not run: `k8s-up.ps1` (this PC's Application Control policy blocks `tofu.exe`; it now uses the Docker image, not yet run) and the CI jobs `stacks`, `manifests` and
`trivy-config` on GitHub (they need a push).

## Open gates and known limits

| Item | State |
| --- | --- |
| NFR-SCAL-02 "reliability suite run on both queues" | **Open.** Outage, recovery and delivery on Kafka are tested; the whole reliability suite runs on PostgreSQL only |
| NFR-SCAL-04 "scaling test under k6 load" | Met, see above |
| NFR-SEC-11 "deployment refuses unsigned images", images pinned by digest | **Open.** The release workflow verifies signatures; Compose builds locally and names service images by tag, and the cluster has no admission check. Code written 18 Dec 2026, not verified |
| NFR-PERF-07 | Met: all configurations measured. Where V2 is worse is in the report |
| NFR-REL-03 on the Kafka queue | **Missed** in one run: a noisy tenant raised another's p95 lag from 242 ms to 1.7 s. Met on the PostgreSQL queue and the split stack. Two causes proposed from the code and the figures on 18 Dec 2026, neither confirmed by a run. Code for the first (the consumer bypassed the fair share) written 18 Dec 2026, not verified; nothing changed for the second (API time counted in the lag) |
| NFR-PERF-01, NFR-PERF-02 (targets) | Missed on this laptop, by V1 too |
| Overload | One ingestion pod with one process ran out of memory (512 MiB) at 1,000 deliveries/s offered. It now has 4 processes and 1 GiB; that load was not repeated, and nothing caps the requests waiting. Code written 18 Dec 2026, not verified |
| CR-23, CR-24 (migrations 0020, 0021) | Accepted by the author, 18 December 2026 |
| One unexplained test failure, 1 of 36 once on 18 December 2026 | Probably the claim race above. Not seen again in the final runs |
| Body above the limit | Always refused, but a client still sending may see a closed connection instead of the JSON 413 (2 of 70 tries): the proxy answers and closes early |
| Split stack | No email, tracing, OpenBao or backup service; Kafka destinations are refused. Code written 18 Dec 2026, not verified (backup only). OpenBao: ADR-0038 proposed, no code |
| Cluster | No backup, email, tracing, Prometheus, Kafka or S3. Pods may resolve public names. The state file holds every secret. Code written 18 Dec 2026, not verified (backup, state encryption). DNS: ADR proposed, no code change |
| Dependabot | Does not refresh `requirements*.lock`; regenerate them by hand. Code written 18 Dec 2026, not verified |
