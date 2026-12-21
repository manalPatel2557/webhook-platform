# Production plan (2026-12-21, accepted as CR-28 on 2026-12-22)

Goal: take webhook-platform from "V2 built, not verified" to a deployment we can honestly call production
ready, using only free and open-source software. Order: **frontend first** (user decision), then the backend
blockers, then the platform layers.

Status: **accepted as CR-28 "Production readiness programme" (2026-12-22, SDLC C.13).** It adds scope (UI
redesign, HA PostgreSQL, Loki, alerts, object storage, HPA) beyond the V2 verification, so it went in through
a change request (SDLC B.16).

**Schedule:** the blocks below are scheduled as six cross-cutting sprints in `docs/SPRINT-PLAN.md` (2026-12-22),
which replaces the phase-by-phase order of §3. Decision 2 in §4 is settled: CR-29 chose Tailwind CSS v4.

---

## 0. Where we really are (from the audit, `audit/production-readiness/`, 2026-12-19)

"Everything is bad" is not what the evidence says. The audit scored engineering **81.6/100** and readiness
**~72%**: 694 tests, 92% coverage, forced RLS, leases and fencing, envelope encryption, mTLS, SBOM and cosign.
The gaps are specific:

| Layer | Have today | Missing for production |
| --- | --- | --- |
| Frontend (Next.js 16, React 19, TS 7) | Every V2 screen, correct auth/CSRF, 33 unit tests, Playwright e2e | Design system, loading/empty/error states, responsive layout, a11y gate, polish (audit UX score 78) |
| API (FastAPI) | Full V2 API, OpenAPI contract tests | **P1-01** silent loss on egress proxy, **P1-02** poison-job loop, **P1-03** tenant ReDoS, audit gaps (P2-01), `/readyz` misses a hung DB (P2-03) |
| PostgreSQL | 16 with RLS, daily `pg_dump` | **HA** (k8s has `replicas: 1`), PITR, real-size restore drill |
| Queue (Kafka) | Optional Kafka queue (V2) | Noisy-neighbour target NFR-REL-03 not met reliably; operator-managed cluster |
| Cache (Valkey) | Rate limiter, single replica | Replication + Sentinel (or accept loss: limiter only) |
| Object storage | S3 is only an *endpoint kind* | A bucket for backups, large payloads, exports |
| Secrets | Envelope encryption, master key file | OpenBao (ADR-0038 only proposed) |
| Containers / K8s | Images, Kustomize base, k3d tested | HA replicas, PDBs, HPA for the API |
| Autoscaling | KEDA ScaledObject for workers | HPA for API and dashboard |
| IaC (OpenTofu) | Namespace, secrets, KEDA | Operators (CNPG, Strimzi), observability stack, environments |
| CI/CD | 5 workflows, 11 required checks | Deploy environments, approvals, rollback |
| Image security | SBOM, cosign keyless, admission policy | Trivy as a blocking gate on every image (check it is), backup image required |
| Metrics / dashboards | Prometheus, one Grafana dashboard | SLO dashboards per service |
| Tracing | OTel collector -> Jaeger | Tempo (keeps traces in object storage) |
| Logs | stdout only | **Loki** + Alloy/Promtail |
| Alerts | none | **Alertmanager** + rules + runbooks |

## 1. Free-of-cost stack (all self-hosted, open source)

| Need | Pick | Licence | Why this one |
| --- | --- | --- | --- |
| UI components | Own components on CSS tokens (no UI kit) | - | Keeps the dependency surface the audit praised; native `<dialog>`, `<details>` cover modals and menus |
| PostgreSQL HA | **CloudNativePG** operator, 3 instances | Apache-2.0 | Streaming replication, failover, PITR to S3 built in |
| Kafka | **Strimzi** operator, KRaft, 3 brokers | Apache-2.0 | No ZooKeeper; topics as CRDs |
| Cache | **Valkey** + Sentinel (Bitnami-free manifests) | BSD-3 | Already used |
| Object storage | **Garage** (or SeaweedFS) | AGPL / Apache-2.0 | MinIO's community edition stopped shipping images in 2025; Garage is small and S3-compatible |
| Secrets | **OpenBao** | MPL-2.0 | Vault fork, free; finishes ADR-0038 |
| Autoscaling | **KEDA** (workers, Kafka lag) + **HPA** (API, dashboard) | Apache-2.0 | KEDA already in place |
| IaC | **OpenTofu** (via WSL / Docker, see `CLAUDE.local.md`) | MPL-2.0 | Already in place |
| CI/CD | **GitHub Actions** | free for public repos, 2,000 min/month private | Already in place |
| Image security | **Trivy**, **Syft** SBOM, **cosign** keyless | Apache-2.0 | Already partly in place |
| Metrics, alerts | **Prometheus** + **Alertmanager** (kube-prometheus-stack) | Apache-2.0 | Standard |
| Dashboards | **Grafana** OSS | AGPL-3.0 | Free to self-host |
| Tracing | **OpenTelemetry** SDK + collector -> **Tempo** | Apache / AGPL | Tempo stores in Garage |
| Logs | **Loki** + **Grafana Alloy** | AGPL-3.0 | Same Grafana, same object store |
| Alert delivery | Email (SMTP), Discord/Slack webhook, or **ntfy** | free | No PagerDuty cost |

**Honest cost note.** All software is free. Hardware is not: the full stack (3x PostgreSQL, 3x Kafka,
Prometheus, Loki, Tempo, Grafana) needs about 16 to 24 GB RAM.

- Development and staging: **k3d on this PC** ($0).
- A public $0 deployment: **Oracle Cloud Always Free** (4 ARM cores, 24 GB RAM) is the only realistic option.
  No SLA, capacity is not guaranteed, idle instances can be reclaimed. Good for a demo, not for paying customers.
- Real customers: budget for at least one paid node, or a managed PostgreSQL. Say this before calling it "production".

## 2. Phases

Each phase is a set of blocks; each block = one branch, one PR, tests with it, CI green, user merges
(`CLAUDE.local.md`, Git).

### Phase F — Frontend (first, 6 blocks, ~2 to 3 weeks)

No new backend endpoints: every screen uses the existing V2 API.

| Block | What | Done when |
| --- | --- | --- |
| **F0 Clean start** | Decide on the uncommitted dashboard edits (sidebar, icons, empty states, on branch `docs/manual-testing-kit`): move them to `feat/ui-foundation` or drop them | Working tree clean; PR 48 holds only the testing kit |
| **F1 Design tokens** | `globals.css` rewritten as tokens: colour (light + dark, `prefers-color-scheme`), type scale, spacing, radius, shadows, focus ring; contrast AA checked | One token file; no raw hex outside it |
| **F2 Component kit** | `app/ui/`: Button, Input, Select, Field (label + error), Card, Badge (delivery status colours), Table (sort, pagination, sticky header), Dialog (native `<dialog>`), ConfirmDialog for deletes, Toast, Skeleton, EmptyState, CopyButton, Tabs | Each component has a unit test; a `/ui` preview page in dev only |
| **F3 App shell** | Responsive layout: collapsible sidebar, mobile drawer, breadcrumbs, tenant switcher, user menu; Next `loading.tsx`, `error.tsx`, `not-found.tsx` per route group | Works at 375 px, 768 px, 1440 px; keyboard-only navigation works |
| **F4 Screens** | Redesign in this order: Overview (KPIs from `/usage`: success rate, attempts, failing endpoints) -> Apps -> Endpoint detail -> Messages + attempts (status filters, live SSE, replay) -> Event types -> Keys -> Members -> Settings -> Audit -> Portal -> Login | Every screen has skeleton, empty and error states; destructive actions confirm |
| **F5 Quality gates** | `@axe-core/playwright` a11y test per page in CI (WCAG 2.2 AA), Playwright screenshot tests, Lighthouse CI budget (perf >= 90, a11y >= 95), strict CSP with nonce | New CI job required on `main` |

Frontend rules kept: tokens never in React state, secrets shown once, server-side authz, no new runtime
dependency without a reason in the PR body.

### Phase B — Backend blockers (start right after F0; small, high value)

Recommendation: run **B1 to B3 in parallel with Phase F**. They are effort S/M and P1-01 drops customer
webhooks silently. They are the real gate to production, more than the UI.

| Block | Audit item | What |
| --- | --- | --- |
| B1 | P1-01 / R1 | Egress proxy: any non-2xx without a valid success reply = failed attempt |
| B2 | P1-02 / R2 | Catch `InvalidTag` and decode errors: record the attempt, dead-letter the job |
| B3 | P1-03 / R3 | Bound JSON-Schema regex (RE2 or timeout in a worker thread, pattern length cap) |
| B4 | P2-03 / R7 | `/readyz` runs `SELECT 1` with a timeout |
| B5 | P2-01 / R8 | Audit every mutation |
| B6 | P2-02 / R6 | Adaptive retention |
| B7 | P2-05, P3-x / R10-R12 | Auth gaps, SSRF edges, gzip-bomb cap, redaction |

### Phase D — Data layer

| Block | What |
| --- | --- |
| D1 Object storage | Garage in Compose and k8s; buckets `backups`, `wal`, `traces`, `logs` |
| D2 PostgreSQL HA | CloudNativePG cluster (1 primary, 2 replicas), PgBouncer pooler, WAL archive to Garage = **PITR**, RPO minutes instead of 24 h |
| D3 DR drill | Real-size restore with the real offline keys; measure RTO against the 1 h target (R5) |
| D4 Kafka | Strimzi KRaft, 3 brokers, topics as CRDs; rerun NFR-REL-03 noisy neighbour after migration 0022 |
| D5 Valkey | Replica + Sentinel; the API keeps working (fails open or closed, decide) if Valkey is down |
| D6 OpenBao | Accept ADR-0038; master key and DB credentials from OpenBao; auto-unseal decision |

### Phase K — Kubernetes and scaling

| Block | What |
| --- | --- |
| K1 | HA replicas (API >= 2, dashboard >= 2, egress proxy >= 2), PodDisruptionBudgets, anti-affinity, resource requests/limits from benchmark data |
| K2 | HPA (CPU + request rate via Prometheus adapter) for API and dashboard; KEDA on Kafka lag / queue depth for workers |
| K3 | Ingress + cert-manager (Let's Encrypt, free), ADR-0037 cluster DNS decision |
| K4 | OpenTofu: one module per layer (cluster, operators, observability, app), `staging` and `prod` workspaces, encrypted state |

### Phase O — Observability and alerts

| Block | What |
| --- | --- |
| O1 | kube-prometheus-stack via OpenTofu; ServiceMonitors for API, worker, egress proxy, PostgreSQL, Kafka, Valkey |
| O2 | Loki + Alloy; JSON logs with trace id; redaction test proves FR-OPS-07 still holds in Loki |
| O3 | Tempo; OTel SDK traces API -> queue -> worker -> egress (trace id carried in the job) |
| O4 | Grafana dashboards: delivery SLO, per-tenant, queue, PostgreSQL, Kafka, Valkey, Kubernetes |
| O5 | **Alerts** (Alertmanager, routed to email/Discord/ntfy), each with a runbook in `docs/runbooks/`: |

Alert set for O5:

| Alert | Condition (first guess, tune after benchmarks) | Severity |
| --- | --- | --- |
| DeliverySuccessLow | success rate < 99% over 15 min | page |
| QueueBacklogGrowing | due jobs rising for 10 min | page |
| JobStuckInFlight | lease reclaimed > 3 times for one job | page |
| DeadLetterSpike | dead letters > 5x baseline | warn |
| APIErrorRate | 5xx > 1% over 5 min | page |
| APILatencyP99 | p99 > 500 ms over 10 min | warn |
| PostgresReplicaLag | lag > 30 s | page |
| PostgresFailover | primary changed | warn |
| BackupMissing | no successful base backup in 26 h | page |
| KafkaConsumerLag | lag rising 15 min | warn |
| ValkeyDown | no Valkey for 2 min | warn |
| CertExpiring | cert < 14 days | warn |
| PodCrashLooping, NodeDiskPressure | standard kube rules | warn |
| SLOBurnRate | multi-window burn rate on the delivery SLO | page |

### Phase C — CI/CD and supply chain

| Block | What |
| --- | --- |
| C1 | Trivy blocking on HIGH/CRITICAL for every image incl. backup; `images (backup)` required |
| C2 | Deploy workflow: GitHub Environments `staging` (auto on `main`) and `prod` (manual approval, from `v*` tags), cosign verify before deploy |
| C3 | Rollback: `kubectl rollout undo` job + database migration policy (expand/contract only) |
| C4 | Smoke test after deploy (`/healthz`, `/readyz`, one end-to-end delivery) |

### Phase P — Proof (before saying "production ready")

1. Production-scale benchmark on representative hardware: meet or formally re-baseline NFR-PERF-01/02 (R4).
2. Chaos: kill PostgreSQL primary, a Kafka broker, a worker, Valkey; no lost or duplicated-beyond-contract deliveries.
3. DR drill (D3) passed and timed.
4. All alerts fired once in staging and reached the channel.
5. Audit re-run: no P1/P2 open. Then tag `v2.0.0`.

## 3. Order and rough timeline (one developer)

```
Week 1-3   F0 F1 F2 F3 F4 F5        (frontend)
Week 1-2   B1 B2 B3 B4  in parallel (backend blockers, small)
Week 4-5   B5-B7, D1 D2 D3
Week 6-7   D4-D6, K1-K4
Week 8-9   O1-O5, C1-C4
Week 10    P1-P5, tag v2.0.0
```

## 4. Decisions needed from the user

1. Accept CR-28 (this scope) — required before merging new features.
2. UI approach: own components on CSS tokens (recommended) or Tailwind + Radix/shadcn.
3. What happens to the uncommitted dashboard edits on `docs/manual-testing-kit` (F0).
4. Where "production" runs: k3d only (demo), Oracle Always Free (public demo), or a paid node.
5. Open ADRs: 0036 (accept?), 0037 (A/B/C), 0038 (OpenBao).
