# Sprint plan to production (2026-12-22)

Turns the phases of `docs/PRODUCTION-PLAN.md` into **six two-week sprints**. Each sprint makes progress in every
area at once (frontend, backend, data, platform, observability, security, CI/CD, tests, docs), instead of
finishing one area before starting the next. Block IDs (F1, B1, D2, ...) are the ones defined in
`PRODUCTION-PLAN.md` §2; audit IDs (P1-01, ...) are in `audit/production-readiness/FINDINGS-REGISTER.md`.

Status: **accepted** as CR-28 (production readiness programme), 22 December 2026. Sprint 1 started that day.

## Where we are (from the evidence, not a guess)

The estimate "30 to 40% done" is too low for features and about right for **operations**:

| Measure (audit, 2026-12-19) | Score | What is left |
| --- | ---: | --- |
| Features built (V1 + V2) | ~90% | Account features: password reset, email verification, lockout (P2-05) |
| Engineering quality | 81.6 / 100 | Three P1 defects, seven P2 defects, four groups of P3 findings, **all still open** (nothing has been fixed since the audit) |
| Production readiness | ~72% | HA database, PITR, log storage, alerts, deploy pipeline, real-size DR drill, performance proof |
| Frontend UX | 78 | Design system, loading/empty/error states, responsive layout, a11y gate. Tailwind v4 base merged (PR 49) |

So the work left is mostly **hardening, operations and UX polish**, not new features. That is why each sprint
pairs one slice of user-visible work with one slice of production safety.

## Rules that apply to every sprint

- One block = one branch from `main`, one PR, tests in the same PR, CI green, the user merges (`CLAUDE.local.md`).
- Defects first: no sprint ends with a known P1 open that was planned for it.
- Every block names its IDs (FR-, NFR-, audit, CR-) in the commit; `security-reviewer` runs on any block that
  touches `api/`, `security/`, `db/`, `services/`, migrations or config.
- **Frontend work follows the UI/UX brief** (audit → design direction → implement → Playwright check → report):
  screenshots before and after at 375, 768 and 1440 px, no backend or API change, no invented features, design
  tokens in one place, no new runtime dependency without a reason in the PR body.
- Each sprint ends with: the tracker updated, `HANDOFF.local.md` rewritten, a short demo (screenshots or a
  recorded delivery), and its risks written down. Unverified work is called unverified.

## Sprint overview

| Sprint | Theme | Frontend | Backend | Data and platform | Observability | Security, CI, tests |
| --- | --- | --- | --- | --- | --- | --- |
| **S1** wk 1-2 | Stop silent loss, lay foundations | UI audit with screenshots; **F1** tokens | **B1** P1-01, **B2** P1-02, **B3** P1-03, **B4** `/readyz` | **D1** Garage object storage (Compose) | Count refused requests; first alert rules file (delivery success, backlog) | **C1** Trivy blocking, `images (backup)` required; regression test per P1 |
| **S2** wk 3-4 | Components and durable data | **F2** component kit, **F3** app shell | **B5** audit every mutation (P2-01); P3-03 redaction of own token prefixes | **D2** CloudNativePG, 3 instances + PITR to Garage; **K1** replicas, PDBs | **O1** kube-prometheus-stack; **O2** Loki + Alloy with a redaction test | SSRF edges P2-06, P3-01; Playwright screenshot job (not yet required) |
| **S3** wk 5-6 | Core delivery workflows | **F4a** Overview, Apps, Endpoint detail, Messages + attempts + replay | **B6** adaptive retention (P2-02); P3-02 gzip cap; P2-04 signed timestamp for inbound HMAC | **D3** real-size DR drill, RTO measured; **K2** HPA for API and dashboard | **O3** Tempo, trace id carried API → queue → worker → egress | **C2** deploy workflow: `staging` auto, `prod` with approval |
| **S4** wk 7-8 | Remaining screens and accounts | **F4b** Event types, Keys, Members, Settings, Audit, Portal, Login; P2-07 hide write controls from viewers | P2-05 account features (reset, verify, lockout, sign out everywhere) **if CR accepted** | **D4** Strimzi Kafka + rerun NFR-REL-03; **D5** Valkey + Sentinel; **K3** ingress, cert-manager, ADR-0037 | **O4** Grafana dashboards: delivery SLO, tenant, queue, DB, Kafka | **C3** rollback + expand/contract migration rule; e2e for new auth flows |
| **S5** wk 9-10 | Quality gates and secrets | **F5** axe a11y per page in CI, Lighthouse budget, CSP nonce; keyboard and mobile pass | P3-04 hardening items; close what S1-S4 left | **D6** OpenBao (ADR-0038); **K4** OpenTofu modules + `staging` / `prod` | **O5** Alertmanager + runbook per alert | **C4** post-deploy smoke test; a11y and screenshot jobs become required |
| **S6** wk 11-12 | Proof and release | Final before/after UI report | Fix what the proof finds | Production-scale benchmark (NFR-PERF-01/02) | Every alert fired once in staging | Chaos run, DR drill timed, audit re-run with no P1/P2 open, tag `v2.0.0` |

## Sprint detail

### S1 — Stop silent loss, lay foundations (weeks 1-2)

Goal: no customer webhook can be lost silently, and the frontend has one design foundation.

| Area | Work | Done when |
| --- | --- | --- |
| Frontend | Starts from the Tailwind v4 base (PR 49, merged). Run the UI audit from the brief: inventory skills (`web-design-guidelines`, `playwright-cli`, `taste-skill`, `screenshot-to-code`) and `.claude/design/DESIGN.md`; screenshot all 12 routes at 3 widths; list the defects by route. **F1:** colour (light + dark), type scale, spacing, radius, focus ring as Tailwind `@theme` tokens | Audit report in `docs/ui/`; no raw hex outside the token file; AA contrast checked |
| Backend | **B1** egress proxy: non-2xx without a valid success reply = failed attempt. **B2** unseal/decode errors record an attempt and dead-letter. **B3** bounded JSON-Schema regex off the event loop. **B4** `/readyz` runs `SELECT 1` with a timeout | Each has a test that failed before the fix |
| Data | **D1** Garage in Compose, buckets `backups`, `wal`, `logs`, `traces` | Backup job writes to Garage |
| Observability | Refused requests counted in metrics; 503 no longer blames the database; first Prometheus rule file | Rules load in the Compose Prometheus |
| Security / CI | **C1** Trivy blocks HIGH/CRITICAL on every image; `images (backup)` required. `security-reviewer` on B1-B3 | Required checks updated on `main` |
| Docs | CR-28 recorded in SDLC C.13; tracker rows for P1-01..03 | |

Design note: `.claude/design/DESIGN.md` describes Linear's dark **marketing** site. Use it for restraint (one
accent, surface ladder, hairline borders, no gradients), not as a template: the dashboard is a dense data tool
and needs a light theme too.

### S2 — Components and durable data (weeks 3-4)

| Area | Work |
| --- | --- |
| Frontend | **F2** `app/ui/`: Button, Field, Input, Select, Card, Badge (delivery status), Table (sort, pagination, sticky header), Dialog and ConfirmDialog (native `<dialog>`), Toast, Skeleton, EmptyState, CopyButton, Tabs; each with a unit test. **F3** responsive shell: collapsible sidebar, mobile drawer, breadcrumbs, `loading.tsx` / `error.tsx` / `not-found.tsx` |
| Backend | **B5** audit entry for every state-changing admin action (P2-01); P3-03 redaction covers `whsk_`/own prefixes |
| Data / platform | **D2** CloudNativePG: primary + 2 replicas, PgBouncer, WAL to Garage (PITR, RPO minutes). **K1** API, dashboard, egress proxy ≥ 2 replicas, PDBs, anti-affinity |
| Observability | **O1** kube-prometheus-stack + ServiceMonitors. **O2** Loki + Alloy; a test proves secrets stay out of Loki (FR-OPS-07) |
| Security / tests | P2-06 Kafka destination pinned to the checked address, SASL over TLS only; P3-01 IPv6 classification. Playwright screenshot job runs on PRs, not yet required |

### S3 — Core delivery workflows (weeks 5-6)

| Area | Work |
| --- | --- |
| Frontend | **F4a** the screens operators use most: Overview (KPIs from `/usage`), Apps, Endpoint detail, Messages + attempts (filters, live SSE, replay). Each gets skeleton, empty and error states; destructive actions confirm |
| Backend | **B6** adaptive retention (P2-02); P3-02 cap before decompressing; P2-04 inbound HMAC timestamp signed or window enforced |
| Data / platform | **D3** real-size restore with the real offline keys, RTO measured against 1 h. **K2** HPA for API and dashboard; KEDA keeps the workers |
| Observability | **O3** Tempo; one trace follows a message from ingestion to the receiver |
| CI/CD | **C2** GitHub Environments: `staging` deploys from `main`, `prod` from `v*` tags with approval; cosign verify before deploy |

### S4 — Remaining screens and accounts (weeks 7-8)

| Area | Work |
| --- | --- |
| Frontend | **F4b** Event types, Keys, Members, Settings, Audit, Portal, Login. P2-07: write controls hidden from viewers (the server still decides) |
| Backend | P2-05 account features. **These are new features**: they need their own CR before work starts; if refused, document the limit instead |
| Data / platform | **D4** Strimzi Kafka (KRaft, 3 brokers), then repeat the NFR-REL-03 noisy-neighbour run (mains power). **D5** Valkey replica + Sentinel; decide fail-open or fail-closed. **K3** ingress + cert-manager; decide ADR-0037 |
| Observability | **O4** Grafana dashboards per service and the delivery SLO |
| CI/CD | **C3** rollback job; migrations expand/contract only |

### S5 — Quality gates and secrets (weeks 9-10)

| Area | Work |
| --- | --- |
| Frontend | **F5** `@axe-core/playwright` per page (WCAG 2.2 AA), Lighthouse CI (perf ≥ 90, a11y ≥ 95), strict CSP with nonce. Keyboard-only and 375 px pass on every route |
| Backend | P3-04 items; anything S1-S4 carried over |
| Data / platform | **D6** OpenBao for master key and DB credentials (decide ADR-0038, unseal method). **K4** OpenTofu: one module per layer, `staging` and `prod` |
| Observability | **O5** Alertmanager rules (table in `PRODUCTION-PLAN.md` §2), routed to email or ntfy, each with a runbook in `docs/runbooks/` |
| CI/CD | **C4** smoke test after deploy; a11y and screenshot jobs become required checks |

### S6 — Proof and release (weeks 11-12)

1. Production-scale benchmark: meet NFR-PERF-01/02 or re-baseline them through a CR.
2. Chaos: kill the PostgreSQL primary, a Kafka broker, a worker, Valkey; no lost deliveries.
3. DR drill timed; every alert fired once in staging and reached its channel.
4. Final UI report: before/after screenshots, a11y results, what is still weak.
5. Audit re-run with no P1/P2 open; then tag `v2.0.0`.

## Honest limits of this plan

- Twelve weeks assumes one developer at full time and no large surprises. S2 and S4 are the heaviest; expect
  them to take three weeks each. If a sprint slips, **cut frontend polish before backend defects or alerts**.
- Hardware: the full stack needs 16 to 24 GB RAM. k3d on this PC is fine for staging; a public deployment
  needs Oracle Always Free or a paid node (decision 2 below).
- Benchmarks and DR drills run locally (CI cannot), on mains power, and only when the user asks.

## Decisions still open

CR-28 accepted and PR 49 merged (22 December 2026).

1. Whether P2-05 account features are in scope (needs its own CR, before S4).
2. Where production runs: k3d demo, Oracle Always Free, or a paid node.
3. ADR-0036 accept; ADR-0037 option (needed by S4); ADR-0038 accept (needed by S5).
