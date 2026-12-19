# V2 implementation tracker

State of the V2 blocks on 19 December 2026, `main` at `df44ef8`. **Implementation is merged (PRs 23, 24, 35 and 38 to 41). V2 is
not released and not production-ready:** the open gates below remain. The final verification ran on the tree of PR 24. The code of
PR 35 came after it and has the GitHub evidence and the local checks below; the code of PRs 38 to 41 has the GitHub evidence, and
PR 39 a browser check.

## Blocks

| Block | Scope | Code | Targeted evidence |
| --- | --- | --- | --- |
| V2-VERIFY-01 | Preflight | Merged (PR 23) | Full suite at that commit |
| V2-VERIFY-02 | Bootstrap superuser (ADR-0032) | Merged (PR 23) | Full suite at that commit, Compose stack on a fresh volume |
| V2-VERIFY-03 | Split stack mTLS (ADR-0033) | Merged (PR 24) | `scripts/split-smoke.sh`, all pass |
| V2-VERIFY-04 | Kubernetes, KEDA, OpenTofu (ADR-0034) | Merged (PR 24) | `scripts/k8s-up.sh` from nothing and again; `scripts/k8s-smoke.sh`, all pass: 1 to 10 workers, 1 to 4 egress proxies |
| V2-VERIFY-05 | Real Kafka, S3, Valkey (ADR-0035) | Merged (PR 24) | `scripts/live-infra.sh`, 7 of 7; `QUEUE=kafka sh scripts/split-smoke.sh`, all pass |
| V2-VERIFY-06 | Scanners, CI, checklist | Merged (PR 24) | ZAP job's set-up run locally (signed-in request answers 200); Trivy configuration scan and `npm audit` clean; contracts pass except ML-DSA in JavaScript; workflows parse |
| V2-VERIFY-07 | Gap audit | Merged (PR 24) | `scripts/pq-smoke.sh`, all pass; 413 check in the split smoke |
| V2-VERIFY-08 | Documents | Merged (PR 24) | Read against the code |
| Deployment readiness | Signed images by digest, state encryption, backups, request limit, Kafka fair share (ADR-0036; ADR-0037 and 0038 are proposals only) | Merged (PR 35) | See "On GitHub" |
| Dashboard V2 screens (CR-25) | Dashboard controls for event types, endpoint kinds, inbound sources, usage, tenant settings, message replay | Merged (PR 39) | CI passes: type check, 33 unit tests, audit, build, scanners. Checked in a browser on a fresh Compose stack, 19 Dec 2026: pass after four fixes. A delivery that succeeds is covered since by the `e2e` job (PR 40). Not checked: real S3 or Kafka |
| PR 3, block 1 | Reliability suite on the PostgreSQL and Kafka queues, CI job `integration-kafka` (NFR-SCAL-02) | Merged (PR 40) | `integration-kafka`: 8 passed, 4 tests on each queue |
| PR 3, block 2 | A tenant alone with due work leaves a tenth of a worker's send slots free (NFR-REL-03, ADR-0028) | Merged (PR 40) | Its tests pass in CI, on both queues. The benchmark was repeated on 19 Dec 2026 and does not meet the target reliably: see "Open gates" |
| PR 3, block 3 | Overload test of `WEBHOOK_MAX_IN_FLIGHT_REQUESTS` on the real application (FR-OPS-06) | Merged (PR 40) | Its tests pass in CI |
| PR 3, block 4 | Browser end-to-end tests of the dashboard, CI job `e2e` (CR-26) | Merged (PR 40) | `e2e`: 9 passed, one of them added by PR 41 |
| PR 3, block 5 | Production deployment guide, known limits in the README | Merged (PR 40) | Commands read against the code, not run |
| Login and invitation forms | Sent before the page's script loads, they no longer put the password or invitation code in the URL (FR-OPS-07) | Merged (PR 41) | A browser test in the `e2e` job |

The evidence for V2-VERIFY-01 to 08 is from each block; the final verification below supersedes it.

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

Not run then: `k8s-up.ps1`; see "Local checks" below.

## On GitHub, 18 December 2026

`main` at `817c61a`, after PR 35 and the Dependabot updates. All four workflows pass.

| Check | Result |
| --- | --- |
| Backend suite | 695 passed, 7 skipped (they need `live-infra.sh`); 92.65% coverage |
| `stacks` | `split-smoke.sh` on PostgreSQL 37 of 37; `live-infra.sh` 7 of 7 tests; `pq-smoke.sh` pass. `split-smoke.sh` on Kafka is not a CI job |
| `manifests` | The base manifests build; the OpenTofu configuration is formatted and valid. No cluster, no state |
| Scanners | gitleaks, Semgrep, Trivy on the three images and the configuration: pass. ZAP: 0 failures, 4 warnings |
| Release | Backend, dashboard and backup images signed and verified with cosign 2.6.6; the release overlay renders with their digests |
| Dependabot locks | Regenerated and committed both files on PRs 27 and 30 |

`split-smoke` failed on PRs 27 and 30 because the probe used ingestion before it was listening (502). It now waits for it (PR 35).

## On GitHub, 19 December 2026

`main` at `df44ef8`, after PRs 38 to 41. All four workflows pass.

| Check | Result |
| --- | --- |
| Backend suite | 710 passed, 11 skipped (they need `live-infra.sh` or a Kafka broker, which other jobs have); 92.65% coverage |
| `integration-kafka` | 8 passed: the reliability suite on the PostgreSQL queue and on a real Kafka broker |
| `e2e` | 9 passed: the dashboard in a real browser, on the Compose stack |
| Dashboard | Types, 33 tests, audit and build pass |
| `stacks`, `manifests` | `split-smoke.sh` on PostgreSQL, `live-infra.sh` (7 of 7) and `pq-smoke.sh` pass; the manifests build and the OpenTofu configuration is valid |
| Scanners | gitleaks, Semgrep, Trivy on the three images and the configuration, ZAP: pass |
| Release | The three images signed, and their signatures verified with the signer restricted to `main` and `v*` tags (PR 38); the release overlay renders with their digests |

Not run since PR 38: the `Dependabot locks` workflow. The admission policy was tried on a cluster afterwards: see "Signed-image trial".

## Restore test, 19 December 2026 (DR-11, DR-14)

On the code of `main` at `c888734`, on this PC, with throwaway stacks, age keys and master keys: the backups of 18 December were gone.
Each stack held one tenant with one endpoint, one message and its delivery. The backup came from the stack's own service or CronJob,
with the writers stopped. "Identical" compares every row of the 37 tables, the sequences, and the schema with its grants and policies.

| Check | Split stack | Cluster (k3d) |
| --- | --- | --- |
| Restore next to the live database | Pass in 5 s, identical | Pass in 3 s, identical |
| `check-secrets` with the saved master key, `verify-audit` | Pass | Pass |
| Wrong age key; wrong master key | Both refused; no half-made database left | The same |
| Recovery on a new server (empty volumes, new CA) or a new cluster (new state, `TF_VAR_master_key` set) | Pass, identical | Pass, identical |
| Afterwards: old session, old message, and a new message to the restored endpoint | Pass, answered 200 | Pass, answered 405: `example.com` takes no POST, so the request left but no receiver checked its signature |
| Time | 71 s from empty volumes to the delivery | 367 s for `k8s-up.ps1`, then 66 s from the restore to the delivery |

- Not covered: a database of real size (the dumps are about 200 kB), so the 1-hour RTO is not shown; off-site storage that is really
  separate; the operator's own offline keys.
- The operator guide had no restore steps for the cluster, so this test used a pod of its own. Section 9 now has them, with
  `infra/k8s/restore.yaml`. Its commands for steps 2 to 7 then ran unchanged on another k3d cluster that was still running: all pass, and a change
  made after the backup was undone. Not run from the guide: step 1 for a lost cluster (the table covers it with other commands) and
  the release overlay.
- Copy a dump into a pod with `kubectl cp` and compare its checksum. `kubectl exec -i ... cat` cut it short in 8 of 8 tries here; `age`
  refused the damaged file.

## Signed-image trial, 19 December 2026 (NFR-SEC-11, ADR-0036)

On a throwaway k3d cluster: the `release-manifests` artifact of `main` at `c888734` (Release run 50450324250), policy-controller chart
0.10.8 installed with Helm 4.3.3, and the policy that trusts only signatures made on `main` or a `v*` tag.

| Case | Result |
| --- | --- |
| Backend, dashboard and backup images signed on `main` | Admitted |
| Unsigned image: the backend's linux/amd64 part, as a pod, as a new Deployment and in a running Deployment | Refused each time: `no signatures found` |
| The same unsigned image in a namespace without the policy | Admitted, so the refusal comes from the policy |
| Image signed on `main`, with the policy narrowed to `v*` tags for this case | Refused: `none of the expected identities matched`, and it names `refs/heads/main`. Admitted again with the original policy |
| `release.yaml` in the ADR's stages | Rolled out in 127 s; our pods run the signed digests; `/healthz`, `/readyz` and `/login` answer 200 |
| Backup with the signed backup image | Written, after setting an age recipient and the `.offsite` marker |

- The admission cases were server dry runs, which go through the same admission webhook; the rollout was real.
- Not covered: an image really signed from another branch. None exists, because `release.yml` publishes only from `main` and `v*` tags;
  narrowing the policy stands in for it. An image signed from a `v*` tag was not tried either.
- KEDA reports `Target resource doesn't exist` at first, because its ScaledObjects are applied one stage before the Deployments. Both
  became ready without help within 3 minutes.

## Overload test, 19 December 2026

The load that ran the ingestion pod out of memory on 18 December, on the code of `fd22d79`: 100 messages/s to 10 endpoints (1,000
deliveries/s) for 3 minutes, on a throwaway k3d cluster on this PC, on mains power. API rate limits raised, development mode on, and a
local receiver. Each run was followed by 30 s at 5 messages/s.

| Measure | Run 1 | Run 2 |
| --- | --- | --- |
| Pods killed or restarted | 0 | 0 |
| Ingestion pod, peak memory (limit 1 GiB) | 635 MiB | 639 MiB |
| Accepted (202) | 6,445, about 34/s | 5,545, about 29/s |
| Refused (503) / failed in the proxy (502) | 11,301 / 12 | 12,225 / 2 |
| Accepted messages that were stored | All | All |
| Response time of a 202, p50 / p95 | 8.9 s / 26.4 s | 12.3 s / 24.8 s |
| Response time of a 503, p50 / p95 | 37 ms / 231 ms | 70 ms / 173 ms |
| Light load afterwards | 150 of 150 accepted and delivered, p95 245 ms | 151 of 151, p95 269 ms |

- **The request limit works:** it made all but one of the 23,526 refusals. The pod peaked at 536 MiB before any load, so the old
  512 MiB limit would be too small for 4 processes.
- **Readiness fails during the overload:** `/readyz` answered the probe with 503 24 times. It skips the request limit but needs a database
  connection. With one replica this can take the only pod out of service; whether it did was not checked.
- **PostgreSQL is near its 1 GiB limit:** after the runs 691 MiB of process memory and 217 MiB of shared memory. It touched the limit once and nothing was killed.
- The rate limiter could not reach Valkey 61 times and let those requests through, as designed (CR-15).
- Delivery did not keep up: about 59,000 and 49,000 jobs were still waiting when the runs ended.

## Local checks, 18 December 2026

What GitHub cannot run, on `main` at `44b336c` plus the fixes named here. Each ran once unless the row says otherwise.

| Check | Result |
| --- | --- |
| `k8s-up.sh` without `TF_VAR_state_passphrase` | Pass: refuses with a clear message, exit 1, no cluster made |
| `k8s-up.sh` with it, as merged in PR 35 | **Fail:** Windows Application Control blocked `terraform-provider-kubernetes.exe`, so `tofu apply` stopped before it wrote a state. `init` had also added hashes to `.terraform.lock.hcl` (restored) |
| `k8s-up.sh`, new version (OpenTofu through WSL from Git Bash), on the cluster and state of `k8s-up.ps1` | First run **failed:** `Error acquiring the state lock: open terraform.tfstate: permission denied`. `k8s-up.ps1` writes the state as root from its container, and the WSL user may not write it. `init` and the provider worked; state and lock file unchanged. Fixed in `k8s-up.ps1`, which now opens the files' Linux mode after each run. **Pass** on the second run, at `c5b3c8f`: `k8s-up.ps1` from nothing (414 s), then `k8s-up.sh` (82 s, 0 resources changed), all pods running, state encrypted, lock file unchanged. `k8s-up.sh` has not made a cluster from nothing on Windows |
| `k8s-up.ps1` from nothing | Pass in 8 min, OpenTofu 1.9.0 in Docker |
| State encryption | Pass: the new state holds `encrypted_data`, no plain text, no `terraform.tfstate.backup`. Migrating an older plain-text state was not tried |
| `k8s-smoke.sh` | Pass, 29 of 29, 1 to 10 workers. It leaves 30,000 jobs retrying to a host that does not exist, which kept about 12 of 16 cores busy until they were deleted |
| Backup CronJob, as merged in PR 35 | **Fail:** `pg_dump` ran before the network policies had reached the new pod, was refused, and the job slept an hour before its next try. Measured: no answer from postgres for about the first second |
| Backup CronJob, fixed (it waits for postgres, at most about a minute) | Pass in 6 s: one `.dump.age` on each volume, identical, with an age header. Both volumes are on one disk here. No restore tried |
| Split-stack backup (`--profile backup`) | Pass: an encrypted dump on the volume and in `BACKUP_OFFSITE_DIR`; the container sees only `ca.crt`, `tls.crt` and `tls.key`. No restore tried |
| Request limit, main stack, limit 2, 4 processes, 20 parallel POSTs | Pass: 6 answered 202 and 14 answered 503 `unavailable`, all 14 logged by the limit; `/healthz` and `/readyz` 200 throughout; the next request 202. With the limit back at 100, 20 of 20 answered 202 |
| `QUEUE=kafka sh scripts/split-smoke.sh` | Pass, 38 of 38; every pointer acknowledged by the broker |
| Admission (ADR-0036): policy-controller chart 0.10.8, release manifests of `44b336c` | Pass: the signed backend image was admitted and ran; its unsigned linux/amd64 part, same content, was refused (`no signatures found`) and accepted in a namespace without the policy. The release rolled out on the signed GHCR images; postgres, valkey and caddy restarted under the policy |

Docker Desktop restarted its engine twice during the cluster backup check, the second time for a WSL setting. The passing backup runs are from after that.

## Open gates and known limits

| Item | State |
| --- | --- |
| NFR-SCAL-02 "reliability suite run on both queues" | Met in CI, 19 Dec 2026 (PR 40): `test_reliability.py` passes on both queues. It covers workers and the database killed under load, shutdown, network faults, and a tenant with failing endpoints |
| NFR-SCAL-04 "scaling test under k6 load" | Met, see above |
| NFR-SEC-11 "deployment refuses unsigned images", images pinned by digest | **Open.** The release workflow verifies signatures; Compose builds locally. In a cluster, verified on k3d on 18 Dec 2026: the release overlay runs our images by digest and an unsigned one is refused. Signer restricted to `main` and `v*` tags after that check (PR 38); the trial was repeated with that policy on 19 Dec 2026 and passed, see "Signed-image trial". ADR-0036 is still proposed, and closing this is the author's decision |
| NFR-PERF-07 | Met: all configurations measured. Where V2 is worse is in the report |
| NFR-REL-03 on the Kafka queue | **Not met reliably.** Run 7: a noisy tenant raised another's p95 lag from 242 ms to 1.7 s. Repeated three times on `c888734`, with the changes of PRs 35 and 40: +65%, -0.1% and +3%, against a limit of 5% ([run 8](benchmarks-v2.md)). Met on the PostgreSQL queue and the split stack. Two causes proposed from the code and the figures on 18 Dec 2026, neither confirmed by a run. The first (the consumer bypassed the fair share) is changed in PR 35 and its tests pass; nothing changed for the second (API time counted in the lag). PR 40 also keeps a tenth of the send slots from a tenant alone; it is not shown to be a cause of the miss. Diagnosed in run 8: the main contributor is `lookup.due_tenants`, which reads a blocked tenant's whole backlog on every call and is called more often on Kafka. A cheaper version, tried in a throwaway database, brought the rise from +16% to +3%. Migration 0022 (CR-27) now has that version; CI and a repeat of the benchmark on it are pending |
| NFR-PERF-01, NFR-PERF-02 (targets) | Missed on this laptop, by V1 too |
| Overload | One ingestion pod with one process ran out of memory (512 MiB) at 1,000 deliveries/s offered. It now has 4 processes and 1 GiB, and PR 35 adds a limit per process (`WEBHOOK_MAX_IN_FLIGHT_REQUESTS`, 503 above it). Repeated twice on 19 Dec 2026: no pod was killed or restarted, see "Overload test". Still open: readiness fails during the overload, and PostgreSQL has little memory left |
| CR-23, CR-24 (migrations 0020, 0021) | Accepted by the author, 18 December 2026 |
| CR-27 (migration 0022) | Proposed, the author decides |
| One unexplained test failure, 1 of 36 once on 18 December 2026 | Probably the claim race above. Not seen again in the final runs |
| Body above the limit | Always refused, but a client still sending may see a closed connection instead of the JSON 413 (2 of 70 tries): the proxy answers and closes early |
| Split stack | No email, tracing or OpenBao; Kafka destinations are refused. It has a backup service (profile `backup`), seen working, and a restore from it passed on 19 Dec 2026. OpenBao: ADR-0038 proposed, no code |
| Cluster | No email, tracing, Prometheus, Kafka or S3. The state file holds every secret. The state is encrypted (a new one; migrating an old one was not tried). The backup CronJob works after a fix, and a restore from it passed on 19 Dec 2026 (steps in the operator guide, section 9). Pods may resolve public names: ADR-0037 proposed, no code |
| Dependabot | Does not refresh `requirements*.lock`; the `Dependabot locks` workflow does. Its pip-tools version was seen working on PRs 27 and 30; the rewrite with uv is merged (PR 38) but has not run yet: no Dependabot pip PR has come since. CI on its commit waits for "Approve workflows to run" or a branch update. Dependabot does not update the cosign version pinned in `release.yml` |
