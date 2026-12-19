# SCORECARD

Scores are 0–100, evidence-weighted. "Documented but not implemented" earns no full credit;
"implemented but unverified" is capped and labelled. Confidence: **High** (reproduced or directly
traced + tests), **Medium** (traced, not exercised at scale), **Low** (depends on the authors'
unreproduced claims). Evidence lives in `FINDINGS-REGISTER.md` and the per-area audits.

## Category scores

| # | Category | Score | Confidence | Basis (short) |
| --- | --- | ---: | --- | --- |
| 1 | Backend implementation | 88 | High | Feature-complete V1+V2; clean layering; one silent-loss bug (P1-01) and a poison-loop (P1-02) |
| 2 | Backend architecture | 92 | High | Strict hexagonal layers, 7 import contracts kept, ports/adapters, no tx during HTTP |
| 3 | Frontend implementation | 82 | High | Next.js 16, HttpOnly-cookie proxy, CSRF via `x-dashboard`, path-traversal guard, unit+e2e tests |
| 4 | Frontend UX | 78 | Medium | Functional, accessible-ish (aria, roles); sparse loading/empty states; minimal styling |
| 5 | Database engineering | 90 | High | Forced RLS everywhere, composite FKs, SKIP LOCKED + leases + fencing, partitions; retention cap (P2-02), non-concurrent indexes |
| 6 | Authentication | 72 | High | Argon2id, refresh rotation w/ reuse-revoke, passkeys; no reset/verify/lockout, enumeration (P2-05) |
| 7 | Authorization | 90 | High | Server-side scopes+roles, tenant from credential only, RLS; UI gate is non-authoritative (correct) |
| 8 | Application security | 74 | High | SSRF guard, envelope crypto, redaction, strict JSON; ReDoS (P1-03), audit gaps (P2-01), minor SSRF (P3-01) |
| 9 | Infrastructure security | 85 | Medium | mTLS split/K8s, network policies, distroless non-root digest-pinned, egress proxy; proxy error bug (P1-01), dev-mode OpenBao |
| 10 | API engineering | 88 | High | Consistent error shape, signed cursors, Schemathesis+ZAP in CI, idempotency; refused-request metrics gap |
| 11 | Testing quality | 86 | High | 694 tests, 92% gate on core, reliability/chaos/ordered/contract suites; some areas infra-gated, coverage scope limited to core 3 packages |
| 12 | CI/CD & DevSecOps | 84 | High | 4 workflows, SHA-pinned actions, SBOM+cosign sign/verify, 11 required checks; `images (backup)` not required, no deploy env/approvals |
| 13 | Docker | 88 | High | Multi-stage distroless, read-only, cap-drop, tmpfs, digest-pinned, localhost-only ports |
| 14 | Kubernetes | 80 | Low | Full base+release overlay, KEDA, admission policy, netpols; cluster trials are the authors' (UNVERIFIED here); DNS exfil open (ADR-0037 proposed) |
| 15 | Infrastructure as Code | 78 | Low | OpenTofu encrypted state, per-service CA; plain→encrypted migration untried; state holds all secrets; providers HashiCorp not OpenTofu-forked |
| 16 | Observability | 72 | Medium | Prometheus metrics, Grafana dashboard, OTel traces; no alert rules shipped, refused requests uncounted, no partition-health alert |
| 17 | Performance | 55 | Low | Authors' benchmarks: NFR-PERF-01/02 missed on the test laptop by V1 and V2; one-run figures; not reproduced here |
| 18 | Reliability | 82 | Medium | Leases/fencing/retries/dead-letter, worker-kill tested; poison-loop (P1-02), readiness-hang (P2-03), retention cap (P2-02) |
| 19 | Scalability | 70 | Low | KEDA autoscaling + Kafka queue exist; Kafka noisy-neighbour target not met reliably (authors); maintenance throughput cap |
| 20 | Disaster recovery | 68 | Low | Encrypted offsite backups, restore scripts, restore-check; RPO 24h, no PITR, real-key real-size restore never done |
| 21 | Documentation | 93 | High | Exceptional: SDLC record, ADRs, operator guide, honest tracker and known-limits |
| 22 | Developer experience | 90 | High | One-command stack, verify-block levels, pre-push hook, subagents, clear CLAUDE.md |

## Weighted overall

| Group | Weight | Member categories (avg) | Contribution |
| --- | ---: | --- | ---: |
| Backend & architecture | 15% | (1,2)=90.0 | 13.50 |
| Frontend | 7% | (3,4)=80.0 | 5.60 |
| Database | 8% | (5)=90.0 | 7.20 |
| Application & infrastructure security | 15% | (8,9)=79.5 | 11.93 |
| Testing | 10% | (11)=86.0 | 8.60 |
| CI/CD & DevSecOps | 10% | (12)=84.0 | 8.40 |
| Docker & Kubernetes | 8% | (13,14)=84.0 | 6.72 |
| IaC | 5% | (15)=78.0 | 3.90 |
| Observability | 7% | (16)=72.0 | 5.04 |
| Performance & scalability | 7% | (17,19)=62.5 | 4.38 |
| Reliability & DR | 6% | (18,20)=75.0 | 4.50 |
| Documentation & DX | 2% | (21,22)=91.5 | 1.83 |
| **Weighted overall** | **100%** | | **81.6 / 100** |

## Headline readiness indices

| Index | Score | Note |
| --- | ---: | --- |
| Overall implementation completeness | **90%** | Nearly all planned V1+V2 features are built and tested; gaps are product features (reset/verify/lockout), not missing core. |
| **Overall production readiness** | **72%** | High engineering quality, but P1 defects (silent loss, poison loop, ReDoS) and unverified infra/DR/perf hold it below a ship bar. |
| Security readiness | **74%** | Strong isolation and crypto; lowered by ReDoS, audit-coverage gaps, auth product gaps, minor SSRF. |
| Operational readiness | **68%** | Good metrics/logs/runbooks; no alert rules, readiness-hang gap, refused-request blind spot, DR not drilled for real. |
| Testing confidence | **85%** | Broad, honest, green suite with chaos/contract coverage; infra and load paths are only partly exercised, and coverage gate scopes 3 packages. |

## Production blockers (independent of score)

1. **P1-01** silent delivery loss on the egress-proxy path.
2. **P1-02** unbounded poison-job reclaim loop with no attempt/dead-letter.
3. **P1-03** tenant-controlled ReDoS that degrades shared ingestion.
4. Performance targets NFR-PERF-01/02 **missed** on the only hardware measured; no representative production-scale benchmark exists.
5. Disaster recovery **not demonstrated** with real keys at real size; RPO 24 h, no PITR.

These are gating regardless of the 81.6 engineering score: the system is well-built but not
yet safe to accept real customer traffic without closing them.
