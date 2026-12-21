# Webhook Delivery Platform V1 — SDLC Record: Planning, Requirements and Design

Manal Patel · compiled 10 December 2026

| SDLC stage | Baseline | Status |
| --- | --- | --- |
| Planning | Planning record (5–9 December 2026) | Complete; kept as written, with what later phases changed listed in A.20 |
| Requirements analysis | RB-1.6: 82 functional, 38 non-functional, 14 data rules | Frozen; CR-01 to CR-04 (B.16.1), CR-05 to CR-18 (B.16.2) and CR-19, the V2 scope (B.16.3), accepted and applied |
| Design | DS-1.6 | Complete for V1 and V2 Sprint 1 (C.11.5); later V2 sprints designed sprint by sprint |

**How to read this file.** The three parts keep their own section numbers, prefixed A, B and C in the headings. Inside a part, "section 7" or "5.6" means that part's own section; references to another part name it ("Part B section 10"). Requirement IDs (FR-, NFR-, DR-, UC-) come from Part B, and design decisions (DB-, T, ADR) from Part C. Where planning and a later part disagree, the later part wins. Diagrams are Mermaid and render on GitHub and most Markdown viewers.

**Open decisions:** none for these three stages. Performance target values are set after the first benchmark, and the ASVS mapping is written during implementation (C.11.3).

## Contents

- [Part A — Planning](#part-a--planning)
  - [A.1 Goal of this effort](#a1-goal-of-this-effort)
  - [A.2 How the three-project plan evolved](#a2-how-the-three-project-plan-evolved)
  - [A.3 Final three-project distribution](#a3-final-three-project-distribution)
  - [A.4 General career guidance discussed](#a4-general-career-guidance-discussed)
  - [A.5 Project 1 history: from RAG to MCP gateway to webhooks](#a5-project-1-history-from-rag-to-mcp-gateway-to-webhooks)
  - [A.6 Where to find real industry problems](#a6-where-to-find-real-industry-problems)
  - [A.7 Chosen Project 1: webhook delivery platform](#a7-chosen-project-1-webhook-delivery-platform)
  - [A.8 Existing technology and competitors](#a8-existing-technology-and-competitors)
  - [A.9 Licenses of reference projects](#a9-licenses-of-reference-projects)
  - [A.10 Technology stack: decisions and reasoning](#a10-technology-stack-decisions-and-reasoning)
  - [A.11 Security plan](#a11-security-plan)
  - [A.12 V1 and V2 strategy](#a12-v1-and-v2-strategy)
  - [A.13 Zero-cost plan](#a13-zero-cost-plan)
  - [A.14 Architecture](#a14-architecture)
  - [A.15 Repository structure](#a15-repository-structure)
  - [A.16 SDLC: planning phase](#a16-sdlc-planning-phase)
  - [A.17 Open decisions](#a17-open-decisions)
  - [A.18 Next steps](#a18-next-steps)
  - [A.19 Sources](#a19-sources)
  - [A.20 What later phases changed](#a20-what-later-phases-changed)
- [Part B — Requirements analysis](#part-b--requirements-analysis)
  - [B.1 Introduction](#b1-introduction)
  - [B.2 Elicitation plan](#b2-elicitation-plan)
  - [B.3 Existing technology review and GitHub issue analysis](#b3-existing-technology-review-and-github-issue-analysis)
  - [B.4 Simulated stakeholder interviews (T3)](#b4-simulated-stakeholder-interviews-t3)
  - [B.5 Other elicitation techniques](#b5-other-elicitation-techniques)
  - [B.6 Actors and stakeholders](#b6-actors-and-stakeholders)
  - [B.7 Functional requirements](#b7-functional-requirements)
  - [B.8 Non-functional requirements](#b8-non-functional-requirements)
  - [B.9 Data requirements](#b9-data-requirements)
  - [B.10 Use case model](#b10-use-case-model)
  - [B.11 Prioritization (MoSCoW)](#b11-prioritization-moscow)
  - [B.12 Acceptance criteria](#b12-acceptance-criteria)
  - [B.13 Constraints and assumptions](#b13-constraints-and-assumptions)
  - [B.14 Traceability matrix](#b14-traceability-matrix)
  - [B.15 Validation review](#b15-validation-review)
  - [B.16 Baseline and change control](#b16-baseline-and-change-control)
  - [Sources](#sources)
- [Part C — Design](#part-c--design)
  - [C.1 Repository structure](#c1-repository-structure)
  - [C.2 Changes from the planning-phase structure](#c2-changes-from-the-planning-phase-structure)
  - [C.3 Module boundaries and import rules](#c3-module-boundaries-and-import-rules)
  - [C.4 Design artifacts and their order](#c4-design-artifacts-and-their-order)
  - [C.5 Database design](#c5-database-design)
  - [C.6 Delivery state machine](#c6-delivery-state-machine)
  - [C.7 UML diagrams](#c7-uml-diagrams)
  - [C.8 API specification](#c8-api-specification)
  - [C.9 Threat model (STRIDE)](#c9-threat-model-stride)
  - [C.10 Architecture decision records](#c10-architecture-decision-records)
  - [C.11 Design sign-off](#c11-design-sign-off)
  - [C.12 Design review log](#c12-design-review-log)
  - [C.13 Post-V1.0 change requests and V2 addendum](#c13-post-v10-change-requests--v2-baseline-addendum-cr-20-to-cr-25-ds-16ds-115)

---

## Part A — Planning

Planning record, 5–9 December 2026, as written. A.20 lists what the later phases changed.

> A detailed record of everything discussed and decided in this conversation (5–9 December 2026): the overall resume-project strategy, how Project 1 evolved, the research done, and the full planning for the chosen project, a **multi-tenant webhook delivery platform**.
>
> Facts from web research were cross-checked against their sources while this document was written. Where a source was a vendor writing about competitors, that is noted.

---

### A.1 Goal of this effort

Build **three industry-level projects** for the resume, each in a different domain, so that together they show breadth and each one shows depth. "Industry level" was defined during the discussion as:

- Solves a **real problem** that real companies or developers have (evidence: GitHub issues, vendor products, research, engineering blogs).
- Has **measurable results** (latency, throughput, failure recovery, security test results), not just a list of technologies.
- Has the "unglamorous" parts: tests, CI/CD, Docker, a deployed demo, monitoring, and a README with architecture diagrams and the reasoning behind design choices.
- Every technology must solve an actual requirement. No technology added just to look impressive.

Target roles: **SDE / backend**, **AI engineer**, **ML engineer / ML platform**.

---

### A.2 How the three-project plan evolved

#### A.2.1 First proposal (by the user)

1. **Project 1:** Full stack + cloud + cybersecurity + GenAI + AI engineering (RAG / LLM)
2. **Project 2:** ML + MLOps + deep learning
3. **Project 3:** to be decided; distributed systems was suggested

**Feedback given:**
- Project 1 stacked five domains. Risk: breadth over depth ("a chatbot with a login page"). Suggested making security and RAG depend on each other: **permission-aware RAG** (users only get answers from documents they're allowed to see), plus prompt-injection defenses, a RAG evaluation harness in CI, rate limiting, audit logs, secrets management, Terraform and monitoring.
- Noted that the user's existing team project (AURA, an AI assistant with role-based access) is similar, so Project 1 must be clearly different.
- Project 2 is strong if the MLOps is real: real messy data, a classical baseline vs deep learning comparison, experiment tracking (MLflow), model registry, data versioning (DVC), retraining pipeline, serving, drift monitoring.
- Project 3 as distributed systems was endorsed. Ideas: Raft-based key-value store, distributed job scheduler, Kafka event pipeline (saga pattern), distributed rate limiter. Other options: CRDT collaborative editor, streaming data pipeline, observability platform, developer tool.

#### A.2.2 "Put everything in Project 1"

The user proposed Project 1 = full stack + cloud + cybersecurity + GenAI + RAG/LLM + system design + distributed systems, to cover every SWE topic.

**Answer: no.** Reasons:
- You can't go deep in seven areas at once; interviewers expose shallow parts with one follow-up question.
- Distributed systems must be *needed*; a RAG web app doesn't naturally need consensus or sharding.
- One mega-project is likely to stall; three focused projects show range better.
- **System design is not a separate domain**; every serious project shows it through design docs and trade-offs.
- Cloud and distributed systems overlap; managed cloud services already show practical distributed-systems knowledge.

#### A.2.3 LLMs on the resume

Three levels of LLM knowledge were described:
1. **Building with LLMs (AI engineering):** prompting, structured outputs, tool calling, RAG (chunking, embeddings, vector DBs, reranking, hybrid search), agents, **evaluation** (stands out), production concerns (cost, latency, caching, streaming, prompt-injection defense).
2. **Understanding how LLMs work:** tokenization, embeddings, attention, transformers, pretraining vs fine-tuning vs RLHF, LoRA. Suggested exercise: build a tiny GPT from scratch (Karpathy's "Let's build GPT").
3. **Training LLMs from scratch:** research-lab territory, not needed.

Advice: don't write just "LLMs" in skills; put it in a project bullet with a measured result. **Only list what you can explain in an interview.**

#### A.2.4 Distributed systems project with LLMs and fine-tuning

When the user wanted LLMs and fine-tuning inside the distributed systems project, the suggestion was a **distributed multi-LoRA LLM serving platform**: users submit fine-tuning jobs, the platform trains LoRA adapters on a small open model and serves many adapters across worker nodes.
- Components: Raft-replicated control plane (or etcd first), distributed fine-tuning job scheduler with checkpointing, inference workers that hot-swap adapters, adapter-aware consistent-hash router, object storage plus registry, chaos tests.
- **Real-problem evidence found:** vLLM GitHub issue **#12174** asks for multi-tenant LoRA serving where tenants load/unload adapters without redeploying, and suggests solving it at the routing layer.
- Constraints: small models (Qwen 0.5B–1.5B, TinyLlama, SmolLM), free Colab/Kaggle GPUs for fine-tuning, CPU serving with llama.cpp/ONNX.

This idea was later **set aside** when the project distribution changed (see 2.6).

#### A.2.5 Coverage check

Asked whether the three projects cover all software domains: **no set of projects can**. Well covered: web, backend, cloud/DevOps, security, GenAI/RAG, ML/DL/MLOps, distributed systems, databases. Partly covered: data engineering, SRE/observability, testing. Not covered (and fine): mobile, embedded/IoT, low-level systems, game dev/AR/VR, blockchain, HPC. Recruiters check whether projects match the **role they're hiring for**, not whether everything is covered.

#### A.2.6 Merging ML/MLOps with distributed systems

**Yes, this is a natural combination.** Production ML at scale is a distributed-systems problem. Three ideas:
1. **Real-time fraud detection platform (recommended):** Kafka event stream, partitioned scoring workers, exactly-once processing, backpressure; XGBoost/LightGBM plus a deep-learning sequence model; real-time feature store (Redis online + Parquet offline), model registry, shadow/canary deployment, drift-triggered retraining. Public data available (Kaggle / IEEE-CIS fraud datasets). Runs on a laptop with Docker Compose.
2. Distributed training and hyperparameter search platform (weakness: needs GPUs; Ray hides much of the work).
3. Large-scale recommendation system (weakness: hard to get realistic data and traffic).

---

### A.3 Final three-project distribution

| # | Project | Domains | Main target roles |
|---|---|---|---|
| 1 | **Webhook delivery platform** | Full stack + DevOps + security (DevSecOps) + backend/distributed systems | SDE, backend, full stack |
| 2 | **AI engineering project built on RAG** | LLMs, retrieval, evaluation, production AI (fine-tuning optional) | AI engineer, GenAI |
| 3 | **ML/DL + MLOps + distributed systems** (likely: real-time fraud detection) | Modeling, pipelines, scale, reliability | ML engineer, ML platform, backend |

Notes on this split:
- Project 1 risked being a generic CRUD app; it now has a real problem (webhook delivery).
- Security is a requirement inside Project 1, not a separate project.
- Project 2 must be deep (evaluation, hybrid search, reranking, messy real documents, cost/latency tracking, guardrails), not "a chatbot over PDFs".

---

### A.4 General career guidance discussed

- **Depth beats breadth.** Two deeply finished projects beat three half-done ones.
- **Make every project measurable** (e.g., "p95 latency 120 ms at 500 req/s"). Numbers make resume bullets strong. Never put numbers you haven't measured.
- **SDE hiring reality (especially in India):** most SDE interviews filter first on **DSA** (online coding tests, LeetCode-style rounds). Projects mainly help with shortlisting and the project-discussion round. Balanced plan: consistent DSA practice (e.g., 1–2 problems/day), core CS subjects (OS, DBMS, computer networks, OOP), and the projects. Don't let projects crowd out DSA.
- **AI can write code; it can't explain your design decisions for you.** The advantage is deep understanding of why each choice was made.
- **Don't let research stall building.** "Better than existing products and proven" is a research-paper bar, not a resume-project bar.

---

### A.5 Project 1 history: from RAG to MCP gateway to webhooks

#### A.5.1 ChatGPT's "Enterprise AI Agent Security Platform" proposal

ChatGPT proposed an enterprise AI agent security and governance platform: a gateway between AI agents and the tools/data they access, with agent identity, fine-grained authorization, prompt-injection defense, DLP, tool-execution control, human approval, audit logging and security testing.

**Assessment:**
- Good: security as a design constraint; **authorization enforced by deterministic policies, not by asking an LLM**; gateway-first integration; not claiming "completely secure"; research before code.
- Concerns: scope of a company, not a project; statistics needed verification; frontend strength disappears; RAG/LLM become side features.
- Narrowed version proposed: **MCP security gateway** focused on runtime security of MCP tool calls: agent identity, OPA/Cedar policy engine, allow/deny/approval, output DLP, prompt-injection detection as a signal, tamper-evident audit log, attack test suite, Next.js admin console.

ChatGPT agreed and added three improvements: inspect at three stages (before, during and after execution), real authenticated agent identities, and measured security results (detection, prevention, false positives, latency) without promising numbers before experiments.

#### A.5.2 Research results for the MCP gateway

**Problem validated:**
- Microsoft's 2026 Digital Defense Report: **88%** of enterprises experimenting with AI agents; **82%** of leaders plan broader rollouts within 12–18 months. Risks named: agents proliferating faster than they can be tracked, access rarely revoked, no human accountable for autonomous actions. *(Verified via coverage of the report.)*
- Microsoft security blog "The state of MCP security in 2026": command injection/path traversal from unsanitized input is one of the largest classes of MCP vulnerabilities reported in 2026.
- Academic study tested seven MCP clients (Claude Desktop, Claude Code, Cursor, Cline, Continue, Gemini CLI, Langflow) against tool poisoning and found significant issues in most.
- **OWASP Top 10 for Agentic Applications 2026** (ASI01–ASI10) exists and can structure a threat model.

**But the space is crowded:** many open-source MCP security gateways already exist (Enkrypt AI MCP Gateway, mcp-zero, Lunar MCPX, OpenGate, AuthzX, McpVanguard, agentsec-gateway, Docker MCP Gateway).

**Correction made in this chat:** an earlier claim that "systematic evaluation of MCP gateways is unexplored" was an overreach. The cited paper said that about MCP **clients**. **GatewayBench** (arXiv, October 2026) is a systematic benchmark of MCP gateways (524 tasks, six domains, 11,118 tools from 251 MCP servers), and AIMultiple published an industry benchmark of six gateways.

**Docker MCP Gateway advisories (verified):**
- CVE-2025-64443: DNS rebinding vulnerability in SSE/streaming mode (fixed in 0.28.0).
- CVE-2026-55887: argument injection via a malicious OCI image label into the `docker run` command line (versions 0.21.0 to before 0.42.2).

**Positioning suggested at the time:** a multi-tenant MCP gateway designed against documented real-world failure classes, with a regression suite reproducing published CVE classes, reusing existing benchmarks plus custom multi-tenant attack tests, and transparent failure analysis.

#### A.5.3 Change of direction

The user then changed the plan to three separate projects (section 3). For Project 1 (full stack + DevOps), ChatGPT researched categories: incident management, API management, real-time collaboration, internal developer platforms, **webhook infrastructure**, vulnerability management, and proposed a combined "EventOps" platform.

**Decision: webhook infrastructure, not EventOps.**
- Webhooks: one sharp core problem (reliable delivery to endpoints that are slow, down or malicious), a proven market, natural security work (HMAC, SSRF, secret rotation, tenant isolation), fits Python/FastAPI/PostgreSQL/Redis, and a portal for the frontend.
- EventOps: bundles webhooks + visual workflow builder + collaboration + incident handling. Same scope bloat as the first MCP proposal, and not validated.
- Product type: a **self-hostable product other developers could actually use**.

**The MCP gateway** is no longer Project 1. One option discussed was reshaping it into Project 2 (a RAG system with permission-aware retrieval and prompt-injection hardening). Not yet decided.

---

### A.6 Where to find real industry problems

1. **Google Summer of Code project ideas:** open-source organizations (185 in 2026) publish problems they want solved. 2026 emphasized AI/ML and security. CNCF participates (cloud/distributed problems).
2. **GitHub issues** of major tools (vLLM, LangChain, LlamaIndex, MLflow, Kubeflow, Ray, Kafka), labels like `feature request`, `help wanted`, `good first issue`; issues with many 👍 show widespread pain.
3. **Y Combinator Requests for Startups:** what investors think is worth solving. The Winter 2027 list opens with "AI's biggest bottlenecks are moving beyond the models."
4. **Kaggle competitions:** real company data and problems (good for Project 3).
5. **Engineering blogs** (Uber, Netflix, Stripe, Airbnb, Flipkart, Swiggy).
6. Also from ChatGPT's list: Product Hunt, Hacker News (Show HN), Devpost, AlternativeTo, Awesome Selfhosted, Peerlist.

**Filter for choosing a problem:** Is it real (evidence)? Can a subset be solved in 1–2 months? Is success measurable? Does it fit the planned domain?

---

### A.7 Chosen Project 1: webhook delivery platform

#### A.7.1 What webhooks are

A webhook is how one system **notifies another when something happens**, by sending an HTTP request to a URL the receiver registered in advance.

Example: an online shop uses Stripe. When a customer pays, Stripe sends `POST https://myshop.com/webhooks/stripe` with a `payment.succeeded` event, so the shop doesn't have to keep polling.

```
 Stripe (sender)                          Your shop (receiver)
 payment.succeeded  ──── HTTP POST ────▶  /webhooks/stripe
                         {event JSON}      → mark order paid → ship
                    ◀──── 200 OK ────────
```

GitHub, Shopify, Slack, Twilio and Razorpay all do this. **Every SaaS company with an API eventually needs to send webhooks to its customers.**

#### A.7.2 The problem: reliable sending is hard

You're calling servers you don't control, at scale:

| What goes wrong | Why it's hard |
|---|---|
| Customer's server is down / returns 500 | Must retry; how often and how long? Immediate retries flood them when they recover. |
| Customer's server is very slow | Slow endpoints tie up workers and **delay everyone else** (noisy-neighbor problem). |
| Your worker crashes mid-delivery | The event must not be lost; it may be sent twice, so receivers need idempotency keys. |
| Fake webhooks | Anyone can POST to the receiver's URL; payloads must be signed (HMAC) and verified. |
| Malicious URLs | A customer registers `http://169.254.169.254/...` or an internal IP, making **your server attack your own infrastructure** (SSRF). |
| Ordering | `order.created` must not arrive after `order.cancelled`. |
| Debugging | Customers ask "why didn't I get it?" → delivery logs, error details, replay button. |
| Secrets | Signing secrets must rotate without breaking active customers. |

Every company that builds this in-house rebuilds the same retry queues, signatures, logs and portal, which is why **webhooks-as-a-service** exists as a product category.

#### A.7.3 Project pitch

> *A self-hostable, multi-tenant webhook delivery platform that sends events to customer endpoints reliably and securely, with tenant isolation, so one failing customer can't slow down the rest.*

#### A.7.4 How it works

```
SaaS app ──POST /events──▶ [API: auth, validate, idempotency] ──▶ PostgreSQL (event + delivery records)
                                                                     │
                                                              [Queue: per-tenant fair scheduling]
                                                                     │
                                                       [Delivery workers: sign → SSRF check → send]
                                                          │ success → log      │ failure → backoff retry
                                                          │                    └─ too many fails → circuit breaker / DLQ
                                                          ▼
                                                   Customer endpoints
Portal: endpoints · delivery logs · replay · secret rotation · metrics
```

#### A.7.5 Users

- **Tenant developer:** the SaaS company's engineer who integrates the API to send events.
- **Tenant admin:** manages the dashboard (applications, endpoints, team).
- **End customer:** uses the portal to add endpoints, see delivery logs and replay failed events.

#### A.7.6 V1 scope

1. Multi-tenant API: applications, endpoints, event types, API keys
2. Event ingestion with idempotency keys
3. Async delivery workers: retries with exponential backoff + jitter, dead-letter queue
4. HMAC signatures and secret rotation
5. SSRF protection on customer URLs (block internal IPs, protect against DNS rebinding)
6. Delivery logs and manual replay
7. Next.js portal and dashboard
8. Docker, CI/CD pipeline with security scanning, Prometheus metrics, a demo deployment

#### A.7.7 Differentiators (measured, not just claimed)

1. **Noisy-neighbor isolation:** per-tenant fair queuing + per-endpoint circuit breaker. Measure, e.g., "a failing tenant added under X% latency for other tenants."
2. **No-loss delivery under failures:** chaos tests that kill workers and the database under load, showing zero lost events and duplicates handled by idempotency.

Plus SSRF protection and Standard Webhooks compliance.

The goal is not to beat Svix, but to build the core of what it does yourself and go deep on these problems with measured results.

#### A.7.8 Contributing to other repos

Plan: study GitHub repos around webhooks, find bugs/issues and fix them as a demonstration. Advice: do this **after** the core delivery loop works. Svix is written in Rust; Python repos (e.g., Webhook Hub) are easier to contribute to. Merged PRs to open-source projects strengthen the resume.

---

### A.8 Existing technology and competitors

| Tool | What it is | Notes |
|---|---|---|
| **Svix** | Market leader. Hosted service plus a self-hostable server written in **Rust** | Used by Brex, Clerk, Twilio, PagerDuty, Lob, Resend, Replicate, Lithic, Benchling, Drata, incident.io and others (per Svix). Best architecture reference. |
| **Hookdeck Outpost** | Hookdeck's open-source outbound webhook/event delivery service, written in **Go**, Apache 2.0 | Newer. Hookdeck also sells a separate product for *receiving* webhooks (not open source). |
| **Convoy** | Go-based webhooks gateway on PostgreSQL + Redis; handles sending and receiving | Per Svix, it no longer has active full-time maintainers. |
| **Hook0** | Small bootstrapped European startup; hosted SaaS in the EU plus a self-hostable server, written in **Rust** | Source-available (see licenses). |

**Caution:** most comparison pages are written by Svix and Hookdeck, and each ranks itself first. They even disagreed on Convoy's license (resolved in section 9 by checking the repo).

**Building blocks these products use:**
- Message/job queues: Redis-based queues, RabbitMQ, Kafka, or PostgreSQL-backed queues
- **HMAC-SHA256** payload signatures
- The **Standard Webhooks** specification (started by Svix): consistent headers, signature formats and retry behavior. The project will follow it.
- Reliability patterns: exponential backoff with jitter, circuit breakers, dead-letter queues

**Smaller reference repos suggested by ChatGPT:** Webhook Hub (FastAPI, PostgreSQL, Redis, SAQ), WebHook Manager (FastAPI, Celery), Reliable Webhook Delivery Service (FastAPI, PostgreSQL), Hookrelay (NestJS, BullMQ), Sparrow (Go).

---

### A.9 Licenses of reference projects

| Project | License | Type |
|---|---|---|
| Svix | MIT | Permissive, true open source |
| Webhook Hub (Mikhail Kugan) | MIT | Permissive |
| Third reference repo checked by the user | MIT | Permissive |
| **Convoy** | **Elastic License v2.0** (current GitHub repo) | Source-available, not OSI open source. (One index lists MPL-2.0, probably an older version; licenses change over time.) |
| **Hook0** | **Server Side Public License v1** | Source-available; forbids offering it as a managed service |
| Hookdeck Outpost | Apache 2.0 | Permissive |

**What this means:**
- **Reading and learning from all of them is fine**: ideas and architecture aren't covered by copyright, only code.
- **MIT/Apache code** can be copied if copyright and license notices are kept.
- **Don't copy Convoy (ELv2) or Hook0 (SSPL) code**: both restrict offering the software as a hosted service, which is what this project is.
- **Decision: write all code yourself**, use references to learn *how* problems were solved, and credit them in the README ("References / inspired by": Svix, Webhook Hub, Standard Webhooks spec).
- (Not legal advice, but writing your own code and crediting references keeps a portfolio project safe.)

---

### A.10 Technology stack: decisions and reasoning

#### A.10.1 Questions answered

**FastAPI vs Django vs Flask:** FastAPI is async (good for thousands of outbound HTTP calls), validates input with Pydantic, and generates OpenAPI docs automatically. Django suits CRUD-heavy sites with an admin panel; Flask is minimal and synchronous by default. For an API-only, I/O-heavy service, FastAPI fits best.

**PostgreSQL vs NoSQL:**
- **Transactions:** saving the event *and* its delivery jobs atomically guarantees "accepted = never lost".
- **Relational data:** tenant → applications → endpoints → events → delivery attempts, with frequent filtered/joined queries.
- **It can be the queue** (`SELECT … FOR UPDATE SKIP LOCKED`), which removes a system.
- **Flexibility via `JSONB`** for event payloads.
- NoSQL would make sense later at huge scale for append-only delivery-attempt logs (Cassandra/ScyllaDB, DynamoDB), a future scaling note for the design doc. MongoDB would work but gives up simple transactional guarantees for no benefit here.

**Redis alternatives:** Valkey (Linux Foundation fork created in 2024 after Redis's license change; same commands, open source), Dragonfly/KeyDB (Redis-compatible, multi-threaded), Memcached (lacks the needed atomic data structures), PostgreSQL itself (slower for counters). **Decision: Valkey.**

**Next.js vs React:** Next.js *is* React plus routing, server rendering and build setup. React + Vite was suggested as simpler since the backend is the focus. **User's decision: Next.js**, kept as a thin client. **The backend is the centerpiece.**

**Why own asyncio workers, not Celery:** Celery hides the interesting parts. Per-tenant fair queuing, per-endpoint concurrency limits and circuit breakers are hard to build inside it. Writing the worker loop (~300–500 lines of asyncio) is where the system design story comes from.

**Why not Vercel for everything:** Vercel is fine for the **frontend**. The backend can't run there: delivery workers are long-running processes (loops, held connections, hours of retries), while serverless platforms run short request-response functions with time limits.

#### A.10.2 Has Kafka been replaced?

**No.** Kafka's **API became the standard**, and newer systems implement it more cheaply:
- **Redpanda:** Kafka-compatible rewrite in C++ (no JVM)
- **WarpStream:** Kafka-compatible, stores data directly in S3/object storage; owned by Confluent
- Kafka itself: since **Kafka 4.0**, clusters run in **KRaft mode without ZooKeeper**; the community accepted **KIP-1150 (Diskless Topics)** in March 2026
- Other "S3-native" options: AutoMQ, Bufstream, Aiven Diskless Kafka

**Messaging technologies not used in V1:**
| Technology | Type |
|---|---|
| Kafka / Redpanda / WarpStream | Event streaming log |
| Apache Pulsar | Streaming plus queuing |
| RabbitMQ | Traditional message broker |
| NATS JetStream | Lightweight messaging plus persistence |
| AWS SQS / SNS / Kinesis | Managed AWS queue, pub/sub, streaming |
| Google Pub/Sub | Managed GCP pub/sub |
| Celery / Temporal | Task queue / durable workflow engine |

#### A.10.3 Final stack

**Core (V1)**
| Layer | Technology | Why |
|---|---|---|
| Backend API | Python 3.12 + **FastAPI** + Pydantic v2 | Async, validation, OpenAPI docs |
| Database | **PostgreSQL 16** | Source of truth; transactions guarantee no loss; Row-Level Security |
| DB access | SQLAlchemy 2.0 (async) + asyncpg + **Alembic** | Type-safe queries, versioned migrations |
| Delivery queue | **PostgreSQL** (`FOR UPDATE SKIP LOCKED`) | Event and job written in the same transaction |
| Delivery workers | **Custom asyncio workers** + **httpx** | Fair scheduling, per-endpoint concurrency, timeouts, retries |
| Shared fast state | **Valkey** | Rate limiting, circuit-breaker state, per-tenant counters |
| Secrets / KMS | **OpenBao** (Transit engine) | Open-source Vault fork; master key for envelope encryption |
| Frontend | **Next.js** + TypeScript + Tailwind + shadcn/ui | Thin client: dashboard and customer portal |
| Frontend data | TanStack Query + **Server-Sent Events** | Caching and live delivery-log updates |
| Charts | Recharts | Success rate, latency, retries |

**Testing and reliability**
| Need | Technology |
|---|---|
| Unit/integration tests | **pytest** + pytest-asyncio + **Testcontainers** (real Postgres/Valkey) |
| API fuzzing | **Schemathesis** (from the OpenAPI spec) |
| Load testing | **k6** (or Locust) |
| Chaos testing | **Toxiproxy** + killing workers mid-delivery |
| Fake customer endpoints | Custom "chaos receiver" (slow/failing/flaky on demand) |
| Frontend end-to-end | **Playwright** |
| Dynamic security scan | **OWASP ZAP** |

**DevOps / DevSecOps**
| Need | Technology |
|---|---|
| Containers | **Docker** + **Docker Compose** |
| CI/CD | **GitHub Actions**: ruff, mypy, tests, build, deploy |
| Security scanning | **Trivy**, **pip-audit** + npm audit, **gitleaks**, **Bandit** / **Semgrep** |
| Architecture enforcement | **import-linter** (fails the build on forbidden imports) |
| Metrics / dashboards | **Prometheus** + **Grafana** |
| Logs | **structlog** (JSON, with request/event IDs) |
| Supply chain (V2) | **Syft** (SBOM), **cosign** (image signing) |

**V2 additions**
| Technology | Justified use |
|---|---|
| **Kafka** (Apache 2.0 preferred for cost/licensing; Redpanda an option) | Ingestion log partitioned by endpoint for per-endpoint ordering and replay; benchmark against the V1 Postgres queue |
| **Microservices (3–4)** | Ingestion API, dispatcher/scheduler, delivery workers, management/portal API, plus the egress proxy |
| **Kubernetes** (kind/k3d locally) + **KEDA** | Autoscale delivery workers on queue depth |
| **S3-compatible storage** | Archive old delivery logs and large payloads |
| OpenTelemetry | Trace one event through every delivery attempt |
| Terraform | Infrastructure as code (later) |
| Optional | Small Python SDK, MkDocs docs site |

**Earlier AWS mapping (for reference if ever moved to real cloud):** EKS (Kubernetes), RDS (Postgres), ElastiCache (Valkey/Redis), S3 (archives), KMS/Secrets Manager (keys), Lambda only for small scheduled jobs like log retention (not for workers). Warning: the EKS control plane alone costs roughly $70+/month; managed Kafka (MSK) costs much more. **Not used now because of the zero-cost rule.**

**Deliberately left out of V1:** Kubernetes, Kafka, Celery, microservices.

---

### A.11 Security plan

#### A.11.1 The quantum question

The rumor that "quantum computers can easily crack current web security" is **partly true and mostly exaggerated**:
- Quantum computers would break **public-key cryptography** (RSA, elliptic curves), used in TLS key exchange and many signatures. No quantum computer can do this today; the present concern is "harvest now, decrypt later".
- They would **not** break **symmetric cryptography with large keys**: **HMAC-SHA256 and AES-256 are considered quantum-resistant**. The project's core security already uses these.
- NIST published post-quantum standards in 2024: **ML-KEM** (key exchange, FIPS 203), **ML-DSA** and **SLH-DSA** (signatures, FIPS 204/205). Modern browsers/servers support hybrid post-quantum TLS key exchange.

**Project response:**
1. Symmetric, quantum-resistant crypto for signatures, secrets and internal tokens (AES-256, HMAC-SHA256).
2. TLS with hybrid post-quantum key exchange (X25519 + ML-KEM), verified in tests (V2).
3. **Crypto-agility:** versioned signature schemes (`v1` = HMAC) so a post-quantum asymmetric scheme like ML-DSA can be added later without breaking customers.

**"Even AI cannot break it" is not an honest claim.** No system is unbreakable, and real breaches almost always come from **bugs** (SSRF, broken authorization, leaked secrets, injection), not cracked cryptography. So the security that counts is testing. Claim "tested against these attack classes", never "unbreakable".

#### A.11.2 Principle: defense in depth

Several independent layers, so breaking one doesn't break the system.

#### A.11.3 V1 security features

| # | Feature | What makes it advanced |
|---|---|---|
| 1 | **Tenant isolation with PostgreSQL Row-Level Security** | Even with an application bug, the database refuses to return another tenant's rows |
| 2 | **API keys done properly** | Random 256-bit, stored hashed, visible prefix (`whk_live_…`), scopes (`events:write`, `endpoints:read`), instant revocation |
| 3 | **Dashboard auth** | Argon2id passwords, **passkeys (WebAuthn)**, short-lived access tokens, **refresh-token rotation with reuse detection** |
| 4 | **Webhook signatures (Standard Webhooks)** | HMAC-SHA256 with timestamp (replay protection), **zero-downtime secret rotation** (dual signing during overlap), versioned schemes |
| 5 | **Envelope encryption** | Per-secret data keys (AES-256-GCM), encrypted by a master key in **OpenBao**; key rotation |
| 6 | **Hardened SSRF protection** | Block private/loopback/link-local/metadata IPs (IPv4 and IPv6), pin resolved IP against DNS rebinding, re-validate redirects, http/https only |
| 7 | **Rate limiting and abuse limits** | Token bucket per API key in Valkey, payload size limits, request timeouts |
| 8 | **Tamper-evident audit log** | Hash chain: each entry includes the previous entry's hash |

Also: customer-portal access via short-lived signed links scoped to one application (the approach Svix uses); RBAC roles (owner, admin, viewer).

#### A.11.4 V2 security features

| # | Feature | What it adds |
|---|---|---|
| 9 | **Egress proxy** | Workers reach the internet only through a proxy enforcing SSRF rules; even a compromised worker can't reach internal services |
| 10 | **mTLS between microservices** | Services prove identity; nothing trusts the internal network |
| 11 | **Post-quantum TLS** | Hybrid X25519 + ML-KEM at the edge, verified |
| 12 | **Hardened containers** | Distroless, non-root, read-only filesystem, Kubernetes network policies |
| 13 | **Supply-chain security** | SBOM (Syft), image signing (cosign), pinned dependencies |

#### A.11.5 Security testing (proof, not claims)

- **Threat model** using STRIDE (in the design doc)
- **Requirements mapped to OWASP ASVS**
- **Automated attack suites in CI:** cross-tenant access, SSRF bypasses (encoded IPs, IPv6 tricks, DNS rebinding, redirects), signature replay, auth bypass, refresh-token reuse
- **API fuzzing with Schemathesis**
- **OWASP ZAP** dynamic scan in CI
- **Static/dependency scanning:** Semgrep, Bandit, Trivy, pip-audit, gitleaks

Interview line: *"Here is my threat model, here are the controls, and here are the automated tests proving each attack class is blocked."*

---

### A.12 V1 and V2 strategy

- **V1: standard, small-scale, correct.** PostgreSQL queue, modular monolith, Docker Compose. Get it working and measured.
- **V2: scalable.** Introduce Kafka, microservices, Kubernetes/KEDA, egress proxy, mTLS, and **measure the improvement over V1**.

Comparing before and after is a much better interview story than using every technology from day one.

---

### A.13 Zero-cost plan

**Rule: the project must cost ₹0.**

#### A.13.1 Software (all free to use)

| Component | Cost | Note |
|---|---|---|
| Python, FastAPI, PostgreSQL, Valkey, OpenBao, Next.js | Free | Open source |
| Prometheus, Grafana, k6, Trivy, Semgrep, gitleaks, ZAP | Free | Open source / free community versions |
| kind / k3d | Free | Kubernetes on the laptop |
| **Apache Kafka** | Free | Apache 2.0; preferred over Redpanda, whose community edition is source-available |
| S3-compatible storage | Free | MinIO has had licensing/distribution changes; check its status or use **SeaweedFS** / **Garage** |

#### A.13.2 Services

| Need | Free option | Trap to avoid |
|---|---|---|
| Code + CI/CD | GitHub **public** repo (Actions minutes free for public repos) | Private repos have monthly minute limits |
| Container images | GitHub Container Registry (free for public images) | — |
| Frontend hosting | Vercel Hobby | Non-commercial use only (fits a portfolio) |
| Backend demo | **Laptop + Cloudflare Tunnel** for a public HTTPS link | Oracle Always Free VM also possible but needs a card at signup |
| Domain | Free subdomains (`*.vercel.app`, tunnel URLs) | Buying a domain costs money |
| Email in development | **Mailpit** (local) | Avoid paid email APIs |
| Passkeys | Work on `localhost` without HTTPS | — |

#### A.13.3 Cost rules

1. No AWS/GCP/Azure accounts with a card on file for now.
2. If a cloud account is ever added, set a ₹0/$1 budget alert on day one.
3. Everything must run locally with `docker compose up`; cloud is only for demos.
4. Check each free tier's terms at signup (they change often).

Real costs are time and hardware: a full V2 setup needs about **16 GB RAM** to run comfortably (8 GB is tight; run V2 parts one at a time if needed).

---

### A.14 Architecture

#### A.14.1 Client-server, layered, producer-consumer

- **Client-server:** the whole system (Next.js client ↔ FastAPI server over HTTP).
- **Layered:** how the server is organized internally.
- **Producer-consumer:** the API produces delivery jobs; workers consume them.

#### A.14.2 Closed (opaque) layers

Each layer may call only the layer directly below it.

```
┌──────────────────────────────────────────────┐
│ Presentation    api/routes, delivery/main    │  HTTP in, jobs in
├──────────────────────────────────────────────┤
│ Application     services/ (use cases)        │  ingest event, rotate secret, replay
├──────────────────────────────────────────────┤
│ Domain          domain/                      │  state machine, retry policy (pure Python)
├──────────────────────────────────────────────┤
│ Infrastructure  db/repositories, integrations│  Postgres, Valkey, OpenBao, httpx
└──────────────────────────────────────────────┘
 Cross-cutting (usable by all): core/config, logging, errors, observability
```

**Why closed layers:**
- **Security:** routes can't touch the database without going through services, which enforce tenant checks, scopes and audit logging. One forgotten check in an open design would leak data.
- **One place per rule.**
- **Replaceable layers:** swapping the V1 Postgres queue for Kafka in V2 changes only infrastructure.

**Why not open (transparent) layers:** faster to write at first, but every shortcut is a place where a security check can be skipped. Fine for small CRUD apps, not for this project.

**Correction made during the discussion:** the first repo structure lacked an application layer (routes would have called repositories directly). A `services/` folder was added.

**Dependency rule (hexagonal / ports and adapters / clean architecture):** dependencies point inward toward the domain. The domain defines interfaces (e.g., `DeliveryJobQueue`); infrastructure implements them. Interview phrasing: *"layered architecture with closed layers and the dependency rule from hexagonal architecture."*

#### A.14.3 Modular monolith (V1) → microservices (V2)

**Modular monolith:** one codebase, one database, modules with strict boundaries (events, endpoints, delivery, security, auth, audit), communicating through service interfaces. V1 runs as two processes from the same code (API and worker); still a monolith with two process types.

**Why a modular monolith in V1:**
1. **Transactions:** event + delivery jobs saved atomically in one database transaction. Microservices would turn this into a distributed-transaction problem (outbox, sagas).
2. **One developer:** microservices mainly solve an organizational problem (many teams deploying independently).
3. **Fewer failure points:** function calls instead of network calls.
4. **Boundaries are cheap to fix** between folders, expensive between services.
5. **Easier debugging:** one log stream, one stack trace, one deploy.

**Why not microservices in V1:** premature microservices are a common mistake. Time would go into service discovery, network retries between your own services, distributed tracing and data duplication instead of the problems that make the project valuable.

**V2 split, only where justified and measured:**
| Service | Reason |
|---|---|
| Ingestion API | Must stay fast and available even when deliveries struggle |
| Delivery workers | Scale on queue depth (KEDA), independently of the API |
| Egress proxy | Security isolation: the only component allowed to reach the internet |
| Management/portal API | Different traffic pattern and access rules |

Interview line: *"I started with a modular monolith for transactional simplicity, found where it hit limits under load, and extracted services exactly there."*

#### A.14.4 High cohesion, low coupling: enforcement

| Rule | How |
|---|---|
| One responsibility per module | `events`, `endpoints`, `delivery`, `security`, `auth`, `audit` |
| Talk only through interfaces | Modules call each other's services, never repositories/models |
| Each module owns its tables | Only the `endpoints` module writes `endpoints`; also defines V2 boundaries |
| Dependencies point inward | Domain depends on nothing |
| No circular/forbidden imports | **import-linter in CI** (e.g., "api may not import db.repositories") |
| In-process domain events | e.g., `EventIngested` published by ingestion, consumed by delivery; these move to Kafka in V2 unchanged |

---

### A.15 Repository structure

`webhook-platform` is a placeholder name. Pick a short unique name before creating the repo; avoid "hookrelay" (already used on GitHub).

```
webhook-platform/
├── README.md                     # pitch, architecture diagram, benchmarks, how to run
├── LICENSE                       # MIT
├── Makefile                      # make dev, make test, make lint, make security-scan
├── docker-compose.yml            # api, worker, postgres, valkey, openbao, prometheus, grafana
├── docker-compose.chaos.yml      # adds toxiproxy + chaos receiver
├── .env.example                  # every config variable documented, no real secrets
├── .gitignore
├── .pre-commit-config.yaml       # ruff, mypy, gitleaks before every commit
│
├── .github/
│   ├── workflows/
│   │   ├── ci.yml                # lint → type check → tests → build images
│   │   ├── security.yml          # Semgrep, Bandit, Trivy, pip-audit, gitleaks, ZAP
│   │   └── release.yml           # SBOM (Syft), image signing (cosign) — V2
│   └── dependabot.yml
│
├── docs/
│   ├── architecture.md
│   ├── data-model.md
│   ├── delivery-state-machine.md
│   ├── threat-model.md           # STRIDE
│   ├── asvs-mapping.md           # OWASP ASVS requirement → control → test
│   ├── benchmarks.md             # load + chaos results, V1 vs V2
│   └── adr/                      # Architecture Decision Records
│       ├── 0001-postgres-as-queue.md
│       ├── 0002-custom-workers-not-celery.md
│       ├── 0003-row-level-security.md
│       └── 0004-envelope-encryption-openbao.md
│
├── backend/
│   ├── pyproject.toml
│   ├── Dockerfile                # multi-stage, distroless, non-root
│   ├── alembic.ini
│   ├── migrations/versions/      # schema + RLS policies as migrations
│   │
│   ├── src/webhooks/
│   │   ├── core/                 # config.py, logging.py, errors.py
│   │   │
│   │   ├── domain/               # PURE business logic — no FastAPI, no SQL
│   │   │   ├── tenants.py
│   │   │   ├── endpoints.py
│   │   │   ├── events.py
│   │   │   ├── delivery_state.py # pending → sending → succeeded / retrying → dead
│   │   │   └── retry_policy.py   # exponential backoff + jitter
│   │   │
│   │   ├── services/             # APPLICATION LAYER (use cases)
│   │   │   ├── event_ingestion.py    # validate → idempotency → save event + jobs in one transaction
│   │   │   ├── endpoint_management.py
│   │   │   ├── secret_rotation.py
│   │   │   ├── delivery_service.py   # used by the worker
│   │   │   └── replay_service.py
│   │   │
│   │   ├── db/
│   │   │   ├── models.py
│   │   │   ├── session.py        # sets tenant context for RLS per transaction
│   │   │   └── repositories/     # all SQL lives here
│   │   │       ├── events.py
│   │   │       ├── endpoints.py
│   │   │       └── delivery_jobs.py   # SKIP LOCKED queue queries
│   │   │
│   │   ├── security/
│   │   │   ├── api_keys.py
│   │   │   ├── passwords.py      # argon2id
│   │   │   ├── tokens.py         # access + refresh rotation, reuse detection
│   │   │   ├── webauthn.py       # passkeys
│   │   │   ├── signing.py        # Standard Webhooks HMAC, versioned schemes
│   │   │   ├── envelope.py       # AES-256-GCM + OpenBao master key
│   │   │   ├── ssrf.py
│   │   │   ├── rate_limit.py     # token bucket in Valkey
│   │   │   └── audit.py          # hash-chained audit log
│   │   │
│   │   ├── api/                  # ENTRY POINT 1: FastAPI service
│   │   │   ├── main.py
│   │   │   ├── dependencies.py
│   │   │   ├── middleware.py     # request IDs, security headers, size limits
│   │   │   ├── schemas/
│   │   │   └── routes/v1/
│   │   │       ├── auth.py
│   │   │       ├── applications.py
│   │   │       ├── endpoints.py
│   │   │       ├── events.py     # ingestion with idempotency keys
│   │   │       ├── attempts.py   # delivery logs + replay
│   │   │       ├── portal.py
│   │   │       └── health.py
│   │   │
│   │   ├── delivery/             # ENTRY POINT 2: worker service
│   │   │   ├── main.py           # startup, graceful shutdown
│   │   │   ├── scheduler.py      # per-tenant fair queuing
│   │   │   ├── dispatcher.py     # claims jobs, per-endpoint concurrency
│   │   │   ├── sender.py         # signs + sends via httpx through SSRF guard
│   │   │   ├── circuit_breaker.py
│   │   │   └── reaper.py         # recovers jobs from crashed workers
│   │   │
│   │   ├── integrations/         # valkey.py, openbao.py
│   │   └── observability/        # metrics.py, tracing.py (V2)
│   │
│   └── tests/
│       ├── conftest.py           # Testcontainers: real Postgres, Valkey, OpenBao
│       ├── unit/
│       ├── integration/
│       ├── security/
│       │   ├── test_cross_tenant.py
│       │   ├── test_ssrf_bypasses.py
│       │   ├── test_signature_replay.py
│       │   ├── test_token_reuse.py
│       │   └── test_auth_bypass.py
│       ├── fuzz/                 # Schemathesis
│       └── reliability/          # no-loss + noisy-neighbor tests
│
├── frontend/                     # Next.js thin client
│   ├── package.json
│   ├── Dockerfile
│   └── src/
│       ├── app/
│       │   ├── (auth)/           # login, passkey setup
│       │   ├── (dashboard)/      # tenants, apps, endpoints, metrics
│       │   └── (portal)/         # customer view: endpoints, logs, replay
│       ├── components/
│       └── lib/api/              # client generated from backend OpenAPI spec
│
├── tools/
│   ├── chaos-receiver/           # fake customer endpoint: slow, failing, flaky
│   ├── load-tests/               # k6 scripts
│   └── chaos/                    # Toxiproxy configs, worker-kill scripts
│
├── infra/
│   ├── monitoring/               # prometheus.yml, grafana/dashboards/
│   ├── openbao/                  # dev config + least-privilege policies
│   ├── k8s/                      # V2: base/, overlays/local/, keda/
│   └── terraform/                # later
│
└── scripts/
    ├── seed.py
    └── dev-setup.sh
```

**Why it's shaped this way:**
- `domain/` has no framework code, so it's easy to unit test and unchanged in V2.
- Two entry points, one codebase (`api/`, `delivery/`) → separate services in V2.
- All SQL in `repositories/` → swapping the queue for Kafka touches one module.
- `tests/security/` and `tests/reliability/` are separate folders for "how do you know it's secure/reliable?"
- `docs/adr/` records *why* each decision was made.

---

### A.16 SDLC: planning phase

#### A.16.1 Decided

| Item | Decision |
|---|---|
| Problem statement | Reliable, secure, multi-tenant webhook delivery |
| Research | Competitors, licenses, existing technology done |
| Tech stack | Section 10 |
| Architecture | Closed layers + dependency rule; modular monolith → microservices |
| Repo structure | Section 15 |
| **Scope** | **V1 scope defined** (section 7.6) |
| **SDLC model** | **Iterative + incremental** for the V1 work still to be done |
| **Cost** | **₹0** (section 13) |
| Release strategy | V1 → V2 |
| Time | User will dedicate a good amount of time; schedule detail not needed |

#### A.16.2 Planning items noted (user considers these lower priority)

- Explicit out-of-scope list to prevent scope creep (e.g., receiving webhooks, transformations, non-HTTP destinations, billing)
- Feasibility (technical learning curve for asyncio, RLS, OpenBao; schedule; hardware)
- Risk list with mitigations (scope creep, learning curve, time, free-tier changes, laptop limits)
- Laptop RAM check for V2 (~16 GB comfortable)

#### A.16.3 Items belonging to later SDLC phases (raised earlier, for reference)

Definition of Done, Git branching (trunk-based + PRs, Conventional Commits, semantic versioning), testing strategy, quality metrics, documentation plan.

---

### A.17 Open decisions

1. **Project name** (avoid "hookrelay").
2. **What happens to the MCP security gateway idea:** reshape into Project 2 (permission-aware, injection-hardened RAG) or drop.
3. **V2 streaming choice:** Apache Kafka (preferred for licensing/cost) vs Redpanda. Note: Project 3 also plans Kafka; consider varying the technology between projects.
4. **S3-compatible storage for V2:** MinIO vs SeaweedFS vs Garage (check MinIO's current status).
5. **Project 2 and Project 3 concrete problems:** Project 3 is likely real-time fraud detection; Project 2's specific RAG problem is not chosen yet.

---

### A.18 Next steps

1. **Requirements analysis (next SDLC phase):**
   - Functional requirements as user stories with acceptance criteria, e.g., *"As a tenant, I can rotate an endpoint secret, and deliveries keep succeeding during the overlap window."*
   - Non-functional requirements with **measurable targets**, e.g., ingestion latency p99, throughput on a laptop, zero event loss when a worker is killed, maximum latency impact from a failing tenant, security suite passing in CI, coverage on `domain/` and `security/`. *(Example targets discussed: p99 < 50 ms, ≥ 1,000 events/s, < 5% cross-tenant impact, ≥ 80% coverage. To be confirmed.)*
2. **Design phase:**
   - Data model: tenants, users, applications, endpoints, event types, events, delivery jobs, delivery attempts, API keys, audit log. RLS needs `tenant_id` on every table; the audit log needs a hash column; secrets need encrypted columns.
   - Delivery state machine: pending → sending → succeeded / retrying → failed / dead-lettered.
   - API design and STRIDE threat model.
3. **Prototype the hard parts early:** SKIP LOCKED queue, RLS.
4. **Build the minimal loop first:** ingest event → queue → worker → deliver → log.
5. **Study references:** Svix docs (concepts/architecture) and Webhook Hub code.
6. **Later:** contribute fixes to webhook-related open-source repos.

---

### A.19 Sources

Sources consulted during this conversation:

- vLLM issue #12174 (multi-tenant LoRA serving): https://github.com/vllm-project/vllm/issues/12174
- Google Open Source Blog, GSoC 2026 organizations: https://opensource.googleblog.com/2026/02/introducing-the-185-organizations-for-gsoc-2026.html
- Y Combinator Requests for Startups: https://ycombinator.com/rfs
- Microsoft Digital Defense Report 2026 coverage (CMS): https://cms.law/en/gbr/publication/ai-and-cyber-risk-key-takeaways-from-microsoft-s-2026-digital-defense-report
- Microsoft, "The state of MCP security in 2026": https://techcommunity.microsoft.com/blog/microsoft-security-blog/the-state-of-mcp-security-in-2026/4531327
- MCP client tool-poisoning study: https://arxiv.org/html/2603.21642
- OWASP Top 10 for Agentic Applications: https://genai.owasp.org/resource/owasp-top-10-for-agentic-applications/
- GatewayBench: https://arxiv.org/pdf/2610.23449
- Docker MCP Gateway CVE-2025-64443: https://nvd.nist.gov/vuln/detail/cve-2025-64443
- Docker MCP Gateway CVE-2026-55887: https://advisories.gitlab.com/golang/github.com/docker/mcp-gateway/CVE-2026-55887/
- Enkrypt AI MCP Gateway: https://www.enkryptai.com/product/mcp-gateway
- Svix comparisons (vendor-written): https://www.svix.com/webhooks/best-open-source-webhook-tools/
- Hookdeck comparisons (vendor-written): https://hookdeck.com/webhooks/platforms/best-open-source-webhook-tools
- Convoy repository: https://github.com/frain-dev/convoy
- Hook0 repository: https://github.com/hook0/hook0
- Svix server repository: https://github.com/svix/svix-webhooks
- Kafka alternatives (Estuary): https://estuary.dev/blog/kafka-alternatives
- Kafka 4.x / KRaft (Encore): https://encore.dev/articles/kafka-alternatives
- KIP-1150 mention (Confluent): https://www.confluent.io/fr-fr/blog/redpanda-kafka-confluent-comparison/

---

### A.20 What later phases changed

The sections above are the planning record as written on 5–9 December 2026. Requirements analysis (Part B) and design (Part C) later changed the points below; where they disagree with the record above, the later part wins.

| Planning said | Now | Where |
| --- | --- | --- |
| V1 is one release with fair scheduling, breaker, portal and dashboard (7.6) | V1.0 (40 Musts: API, ingestion, delivery, SSRF, logs, replay), then V1.1 (fair scheduling, breaker, OpenBao, Valkey rate limits, portal, Next.js dashboard, hash-chained audit) | Part B section 11 |
| Queue uses `FOR UPDATE SKIP LOCKED` (10.1, 10.3) | `FOR NO KEY UPDATE SKIP LOCKED`, with leases, fencing tokens and one lock order | Part C DB-13, DB-15 |
| Event payloads in `JSONB` (10.1) | The delivered body is stored as exact bytes (`bytea`), so signatures always cover what was sent | Part C DB-07 |
| Valkey holds breaker state and counters; OpenBao is core V1 (10.3) | Valkey is V1.1 and used for rate limits only; breaker state lives in PostgreSQL; V1.0 uses a local master-key file | Part C DB-12, ADR-0004 |
| HMAC-SHA256 called quantum-resistant (11.1) | Grover's algorithm only reduces its margin, which stays strong with 256-bit keys; this is not a post-quantum claim. V1 signs with HMAC `v1` by default and offers ed25519 `v2a` per endpoint from V1.1 | Part B decision D1, FR-SEC-07; Part C ADR-0007 |
| API keys `whk_live_…`, scope `events:write` (11.3) | `whk_<key id>_<secret>`; 11 scopes such as `messages:write` | Part C 8.2 |
| Passkeys and refresh-token rotation in V1 (11.3) | V1.0 uses opaque 1-hour session tokens; refresh tokens arrive in V1.1; passkeys are a Should | Part B 7.1, Part C DB-14 |
| Redirects re-validated (11.3) | Redirects are never followed | Part B FR-DEL-09 |
| Roles owner, admin, viewer (11.3) | Owner, admin, developer, viewer (V1.0 has the owner only) | Part B section 6 |
| `delivery/` entry point, `reaper.py`, `scheduler.py`, in-process `EventIngested` events (14.2, 14.4, 15) | `worker/` entry point; no reaper (the claim takes over expired leases); ingestion and delivery meet only in PostgreSQL | Part C sections 1–3 |
| Repository tree (15) | Superseded by the design tree | Part C sections 1 and 2 |
| States pending → sending → … → dead-lettered (15, 18) | Six states, ten transitions | Part C section 6 |
| Example performance targets (18) | Measured NFRs, set after the first benchmark | Part B section 8 |
| Next steps 1 and 2 (18) | Done: Part B and Part C | — |

---

## Part B — Requirements analysis

Requirements baseline RB-1.4: RB-1.3 as frozen on 10 December 2026, plus change requests CR-01 to CR-04 accepted during design (logged in B.16.1).

### B.1 Introduction

V1 of the webhook platform has 108 baselined requirements (67 functional, 27 non-functional, 14 data rules), derived from five elicitation techniques and checked against 25 real issues in competing products.

**Purpose.** This report is the output of the requirements analysis phase of the SDLC. It fixes what V1 must do, how well, and how each requirement will be verified, before design starts.

**Product.** A self-hostable, multi-tenant webhook delivery platform. SaaS companies send events to it through an API; it delivers them to their customers' HTTP endpoints reliably and securely, so one failing customer cannot slow down the rest.

**V1 scope.** Single-region, HTTP destinations only, modular monolith (API process + delivery worker process), PostgreSQL queue, Docker Compose deployment, ₹0 cost. V2 (Kafka, microservices, Kubernetes, egress proxy) is out of scope for this baseline.

**Releases.** V1 ships in two increments. **V1.0 (core)** is durable, secure, asynchronous webhook delivery, the smallest complete delivery path: API-key access, applications, endpoints, ingestion with idempotency, the PostgreSQL queue with fenced leases, signed delivery, retry classification, dead-lettering, logs, manual replay, SSRF protection and tenant isolation. **V1.1 (complete)** adds fair scheduling, circuit breakers, secret rotation, ed25519 `v2a` signatures, the customer portal, notifications, audit logging, rate limiting, OpenBao and the dashboard. V1.1 is the first complete multi-tenant platform; noisy-neighbour isolation is claimed only from V1.1. Section 11 assigns every requirement to one of them.

**Terminology** (follows the Svix model):

| Term | Meaning |
| --- | --- |
| Tenant | A SaaS company using the platform; the unit of isolation |
| Application | One of the tenant's customers; groups that customer's endpoints |
| Endpoint | A URL registered by the customer to receive webhooks |
| Message | One event sent by the tenant to one application |
| Delivery job | One message to one endpoint; the unit the queue schedules |
| Attempt | One HTTP request made for a delivery job |
| Portal | The customer-facing UI, reached through a scoped, short-lived link |

### B.2 Elicitation plan

Five techniques were used; every requirement in sections 7–9 names the technique and source it came from, so its origin can be checked.

| Code | Technique | Sources | What it produced |
| --- | --- | --- | --- |
| T1 | Competitor issue mining | Open GitHub issues of Svix, Convoy and Hookdeck Outpost; Convoy troubleshooting guide | Real failure modes that are language-independent (section 3) |
| T2 | Document analysis | Standard Webhooks specification; Svix and Outpost delivery documentation | Protocol rules for headers, signing, retries, status codes (section 5.1) |
| T3 | Simulated stakeholder interviews | Five personas, interviewer and interviewee both played by Claude | Needs per actor, quotas, notification and debugging needs (section 4) |
| T4 | Brainstorming with misuse cases | Attacker personas against each use case | Security requirements and abuse limits (section 5.2) |
| T5 | Scenario analysis | Failure scenarios: crashes, slow endpoints, outages, rotation | Reliability requirements and acceptance tests (section 5.3) |

**Limits of this elicitation.** No real users were interviewed: T3 is a simulation, and its findings are hypotheses to confirm with real developers once a demo exists. Hook0's issues live on GitLab and were not reachable, so Hook0 is covered only by its public feature list. Competitor issue pages show the newest open issues, not the full history.

### B.3 Existing technology review and GitHub issue analysis

Twenty-five issues from three competitors describe problems that do not depend on their language (Rust, Go); each became a V1 requirement or a recorded decision not to build.

#### B.3.1 Products reviewed

| Product | Language, license | Relevant capabilities | Open issues seen |
| --- | --- | --- | --- |
| [Svix server](https://github.com/svix/svix-webhooks) | Rust, MIT | Retry schedule with exponential backoff, manual retry, bulk "recover failed" from a date, portal | 25 on first page |
| [Convoy](https://github.com/frain-dev/convoy) | Go, Elastic License 2.0 | Linear or exponential retries with jitter, rate limiter, portal links | 31 open |
| [Hookdeck Outpost](https://github.com/hookdeck/outpost) | Go, Apache 2.0 | Multi-tenant, at-least-once, retries, portal, many destinations; needs Redis, PostgreSQL and a queue | 48 open |
| Hook0 | Rust, SSPL v1 | Subscriptions, retries, signatures, replay | Not reviewed (GitLab) |

#### B.3.2 Language-independent issues and what V1 does about them

| Product and issue | Problem | V1 response |
| --- | --- | --- |
| [Convoy #2913](https://github.com/frain-dev/convoy/issues/2913) | Endpoint URLs containing credentials are written to worker logs | FR-OPS-07 redacts URL userinfo, query and secrets in logs |
| [Convoy #2657](https://github.com/frain-dev/convoy/issues/2657) | Batch replay uses an unbounded page size, risking out-of-memory | FR-LOG-04 bulk replay runs as a paged background job |
| [Convoy #1767](https://github.com/frain-dev/convoy/issues/1767) | Crash when the payload is a string instead of a JSON object | FR-ING-06 accepts only a JSON object as `data` |
| [Convoy troubleshooting guide](https://www.getconvoy.io/docs/deployment/install-convoy/troubleshooting) | Deliveries stuck in scheduled or processing state in older versions; fixed by a manual retry command | FR-DEL-05 lease-based recovery; NFR-REL-05 bounds stuck time |
| [Convoy #1517](https://github.com/frain-dev/convoy/issues/1517), [#1269](https://github.com/frain-dev/convoy/issues/1269) | Users want error notifications and endpoint failure reporting | FR-END-06 failure notification to the tenant |
| [Convoy #1525](https://github.com/frain-dev/convoy/issues/1525) | Requests for ordered delivery | Won't in V1; ordering per endpoint planned for V2 |
| [Convoy #1427](https://github.com/frain-dev/convoy/issues/1427) | Better multi-tenant support requested | Confirms RLS-based isolation (NFR-SEC-03) |
| [Svix #2805](https://github.com/svix/svix-webhooks/issues/2805) | Listing attempted messages is slow on a large attempt table | NFR-PERF-04 bounds log-query latency at 1 million stored attempts (stretch: 10 million) |
| [Svix #2536](https://github.com/svix/svix-webhooks/issues/2536) | Request to encrypt message payloads at rest | FR-SEC-05 (Could): payload encryption at rest |
| [Svix #2803](https://github.com/svix/svix-webhooks/issues/2803) | A new cache connection per operation behind a global lock | NFR-PERF-05 pooled connections to Valkey and PostgreSQL |
| [Svix #1348](https://github.com/svix/svix-webhooks/issues/1348) | Request to limit endpoints per application | FR-END-07 per-application endpoint quota |
| [Svix #1006](https://github.com/svix/svix-webhooks/issues/1006) | Health check unavailable when the API role is off | FR-OPS-03 health endpoints on API and worker processes |
| [Svix #1012](https://github.com/svix/svix-webhooks/issues/1012), [#1435](https://github.com/svix/svix-webhooks/issues/1435) | Poor surfacing of cache connection and misconfiguration errors | FR-OPS-06 fail-fast config validation; readiness reports dependencies |
| [Svix #1821](https://github.com/svix/svix-webhooks/issues/1821) | Request for an environment variable that disables auth | Rejected: no auth bypass switch exists (NFR-SEC-06) |
| [Svix #1323](https://github.com/svix/svix-webhooks/issues/1323) | Request to send payload as GET parameters | Won't: POST with JSON body only, per the spec |
| [Outpost #1205](https://github.com/hookdeck/outpost/issues/1205) | List requests with large payloads can exhaust memory | FR-LOG-06 list APIs omit payloads and cap page size |
| [Outpost #1027](https://github.com/hookdeck/outpost/issues/1027) | No retention or partitioning for events and attempts | DR-08 retention purge; DR-10 time partitioning |
| [Outpost #1028](https://github.com/hookdeck/outpost/issues/1028) | No-response failures carry no diagnostic information | FR-LOG-02 records an error class for every failure |
| [Outpost #1111](https://github.com/hookdeck/outpost/issues/1111) | Pagination cursors accepted with a different sort or filter | FR-API-02 cursors are bound to their sort and filter |
| [Outpost #1112](https://github.com/hookdeck/outpost/issues/1112) | Invalid query parameters return two error shapes | FR-API-01 one error format everywhere |
| [Outpost #1116](https://github.com/hookdeck/outpost/issues/1116) | Creating with an existing ID returns 400 | FR-API-03 returns 409 Conflict |
| [Outpost #1068](https://github.com/hookdeck/outpost/issues/1068) | RFC for dual signatures when migrating schemes | FR-SEC-04 versioned schemes, several signatures per request |
| [Outpost #1096](https://github.com/hookdeck/outpost/issues/1096) | Consumer concurrency should be bounded by memory | FR-DEL-10 workers bound in-flight bytes as well as count |
| [Outpost #1290](https://github.com/hookdeck/outpost/issues/1290) | Vulnerable library inside a distroless base image | NFR-SEC-02 image scanning in CI blocks release |
| [Outpost #1287](https://github.com/hookdeck/outpost/issues/1287) | Credentials in custom headers shown unmasked | FR-END-08 (Could): custom headers stored encrypted, shown masked |

Sources were read on 10 December 2026; issue pages showed the newest open issues only.

### B.4 Simulated stakeholder interviews (T3)

Five structured interviews, each played by Claude as both interviewer and interviewee, surfaced needs the documents did not cover, mostly around notifications, roles and debugging. Personas are fictional; answers are plausible positions, not data.

#### B.4.1 Tenant admin — platform lead at a 40-person B2B SaaS

- **Q: Why not build webhooks in-house?** A: We did. Retries lived in a cron job, and when one customer's server hung, every customer's webhooks were late. I never want to debug that again.
- **Q: What do you check first each morning?** A: Which endpoints are failing and whether anyone got disabled overnight. I want an email, not a dashboard I have to remember to open.
- **Q: Who on your team touches this?** A: Two backend engineers create keys; support staff only read logs. Support must never see signing secrets.
- **Q: Biggest fear?** A: A key leaking. I need to revoke it in seconds and see what it did.
- **Findings:** fair scheduling (FR-DEL-06), failure notification (FR-END-06), viewer role without secret access (FR-AUTH-04, FR-SEC-03), instant revocation and key usage in audit log (FR-KEY-03, FR-OPS-01).

#### B.4.2 Tenant developer — backend engineer integrating the API

- **Q: How will you send events?** A: From inside our database transaction handlers. If your API times out I'll retry, so the same event must not be sent twice.
- **Q: What payloads do you send?** A: Mostly small JSON, but invoices can hit 100 KB.
- **Q: How do you onboard a customer?** A: Create an application with our own customer ID, then hand them a portal link. I don't want to store your application IDs.
- **Q: What annoys you in other APIs?** A: Inconsistent errors and pagination that breaks when data changes.
- **Findings:** idempotency keys (FR-ING-02), 256 KB limit with a 20 KB guideline (DR-04), lookup by external ID (FR-APP-01), consistent errors and stable cursors (FR-API-01, FR-API-02).

#### B.4.3 End customer — developer receiving the webhooks

- **Q: What happens when your server is down for a deploy?** A: I expect retries for at least a day, then a way to replay everything I missed.
- **Q: How do you verify a request is genuine?** A: With a standard library. I won't hand-roll HMAC code.
- **Q: What do you need when something fails?** A: The exact error: timeout, DNS, TLS, or my 500 with the body.
- **Q: Anything you do not want?** A: Being disabled after one bad minute, and redirects I didn't ask for.
- **Findings:** multi-day retry schedule (FR-DEL-03), bulk replay from a time (FR-LOG-04), Standard Webhooks compatibility (NFR-COMP-01), error class in attempts (FR-LOG-02), disable only after sustained failure (FR-END-05), no redirect following (FR-DEL-09).

#### B.4.4 Platform operator — SRE self-hosting the platform

- **Q: What breaks you at 3 a.m.?** A: Disks filling with logs nobody purges, and processes that look alive but deliver nothing.
- **Q: What must start-up do?** A: Refuse to start with bad config and say exactly what is wrong.
- **Q: How do you upgrade?** A: Rolling restart. In-flight work must not be lost or duplicated without its ID.
- **Findings:** retention and partitioning (DR-08, DR-10), health on every process (FR-OPS-03), delivery-lag and queue-depth metrics (NFR-OBS-01), fail-fast config (FR-OPS-06), graceful shutdown (NFR-REL-04).

#### B.4.5 Security reviewer — application security engineer

- **Q: What would you attack first?** A: The endpoint URL field. It makes your server send requests wherever I choose.
- **Q: And second?** A: Tenant boundaries. One missing WHERE clause and I read another company's payloads.
- **Q: What evidence do you want?** A: A threat model, tests for each attack class, and no secrets in logs.
- **Findings:** SSRF checks at save and send time (FR-END-02), RLS (NFR-SEC-03), security test suite (NFR-SEC-01), log redaction (FR-OPS-07), audit-log integrity (FR-OPS-02).

### B.5 Other elicitation techniques

The Standard Webhooks specification changed six earlier assumptions, including how redirects, 410 responses and timestamps are handled; misuse cases and failure scenarios produced the security and reliability requirements.

#### B.5.1 Document analysis: Standard Webhooks specification (T2)

Source: [Standard Webhooks spec](https://raw.githubusercontent.com/standard-webhooks/standard-webhooks/main/spec/standard-webhooks.md). The spec says "required" or "recommended" rather than MUST/SHOULD.

| Spec rule | Level | V1 requirement |
| --- | --- | --- |
| Send `webhook-id`, `webhook-timestamp`, `webhook-signature` headers | Required | FR-DEL-01 |
| Sign `msg_id.timestamp.payload` with HMAC-SHA256, base64, prefix `v1,` | Required | FR-DEL-01 |
| Secrets unique per endpoint, random 24–64 bytes, `whsec_` prefix | Required | FR-SEC-01 (32 bytes) |
| `webhook-id` identical across retries, not user-controlled, no `.` | Required | FR-DEL-01, DR-02 |
| `webhook-timestamp` is the attempt time, refreshed on every retry | Required | FR-DEL-01 |
| Payload envelope: `type`, `timestamp` (ISO 8601), `data` | Required | FR-ING-06 |
| Only 2xx is success; timeouts and resets are failures | Required | FR-DEL-02 |
| 410 Gone disables the endpoint | Required | FR-DEL-11 |
| Notify the consumer through another channel after persistent failure | Required | FR-END-06 |
| Rotation: sign with current and old key, space-delimited | Recommended | FR-SEC-02 |
| Asymmetric `v2a` (ed25519) preferred over symmetric | Recommended | FR-SEC-07 from V1.1; `v1` stays the default (decision D1) |
| Retry over days with backoff and jitter (immediate, 5 s, 5 min, 30 min, 2 h, 5 h, 10 h, 14 h, 20 h, 24 h) | Recommended | FR-DEL-03 |
| Do not follow 3xx redirects | Recommended | FR-DEL-09 |
| Throttle on 429, 502, 504; honour `Retry-After` | Recommended | FR-DEL-12 |
| Request timeout of 15–30 s | Recommended | FR-DEL-02 (15 s) |
| Payloads under about 20 KB | Recommended | DR-04 guideline |
| Event types dot-delimited, `[a-zA-Z0-9_]` | Recommended | FR-APP-02 |
| Route requests through a filtering proxy that blocks internal IPs | Recommended | FR-END-02 in-process (V1); egress proxy (V2) |
| Consumers list failed messages and replay single messages or ranges | Recommended | FR-LOG-01, FR-LOG-03, FR-LOG-04 |

**Decision D1.** The spec prefers asymmetric ed25519 signatures. Ed25519 relies on elliptic-curve cryptography, which a sufficiently capable quantum computer running Shor's algorithm could break. HMAC-SHA256 is a symmetric construction: Grover's algorithm only reduces its security margin, which stays strong with 256-bit keys. This is not a claim that HMAC is post-quantum or quantum-proof. V1 signs every endpoint with `v1` HMAC by default. From V1.1 an endpoint can also use `v2a` (FR-SEC-07): receivers then hold a public key instead of a shared secret, and a signature proves which platform sent it, at the cost of the quantum margin above. Because schemes are versioned (FR-SEC-04), an endpoint can carry both during a switch. (Revised by CR-03; RB-1.3 shipped `v1` only.)

**Decision D2.** The spec defines success (2xx only) but not which failures deserve retries; Hookdeck's guidance treats 4xx other than 429 as permanent. V1 separates the two: every non-2xx is a failure (FR-DEL-02), and FR-DEL-13 classifies failures into four retry classes. Most 4xx responses get a short schedule (3 attempts over about 1 hour), because 401, 403 and 404 often come from a receiver's half-finished deploy; network errors, 408, 429 and 5xx get the full multi-day schedule; 410 disables the endpoint. The classes live in one configuration table, not in worker code.

**Decision D3.** The developer role may reveal signing secrets, because developers configure receivers; every reveal is audit-logged (FR-SEC-03). Viewers never can.

**Decision D4.** Production mode accepts only HTTPS endpoint URLs; plain HTTP is allowed only when the operator enables development mode (FR-END-10). Signatures give integrity and authenticity, not confidentiality.

#### B.5.2 Brainstorming with misuse cases (T4)

| Misuse case | Attacker | Requirement |
| --- | --- | --- |
| Register `http://169.254.169.254/` or a hostname that rebinds to 10.0.0.5 | Malicious tenant or customer | FR-END-02, FR-DEL-09 |
| Change the tenant ID in a request to read another tenant's messages | Authenticated tenant user | NFR-SEC-03, FR-AUTH-05 |
| Replay a captured webhook to a receiver hours later | Network attacker | FR-DEL-01 timestamp; receiver tolerance check |
| Reuse a stolen refresh token | Session thief | FR-AUTH-03 |
| Brute-force or spray API keys | External attacker | FR-OPS-05, FR-KEY-01 (256-bit keys) |
| Flood ingestion to starve other tenants | Abusive tenant | FR-OPS-05, FR-DEL-06 |
| Delete or edit audit entries to hide actions | Insider with DB access | FR-OPS-02 |
| Read signing secrets from logs or backups | Insider | FR-OPS-07, FR-SEC-01 encryption |
| Use a portal link for a different application | End customer | FR-POR-01 |

#### B.5.3 Scenario analysis (T5)

| Scenario | Expected behaviour | Requirement |
| --- | --- | --- |
| Worker killed mid-request | Lease expires; another worker retries with the same `webhook-id` | FR-DEL-05, NFR-REL-01 |
| One tenant's 500 endpoints all time out | Other tenants' delivery lag stays within 5% | FR-DEL-06, FR-DEL-07, NFR-REL-03 |
| Customer down for 18 hours during a migration | Retries continue for about three days; nothing dead-lettered | FR-DEL-03 |
| Customer down for a week | Jobs dead-lettered; tenant notified; bulk replay recovers | FR-DEL-04, FR-END-06, FR-LOG-04 |
| Secret rotated while messages are in flight | Both signatures sent during the overlap; receiver accepts either | FR-SEC-02 |
| PostgreSQL restarts under load | API returns 503 and no accepted message is lost | NFR-REL-01 |
| Tenant API retries after a client timeout | Same idempotency key returns the original message | FR-ING-02 |

### B.6 Actors and stakeholders

Seven actors interact with V1: four start interactions (primary) and three are called by the system (secondary). Tenant users split into four roles with different permissions.

| Actor | Type | Who or what | Main goals |
| --- | --- | --- | --- |
| Tenant user | Primary, human | Staff of the SaaS company, in role owner, admin, developer or viewer | Manage keys, applications, endpoints; read logs; replay |
| Tenant application | Primary, system | The tenant's backend, authenticated by API key | Send messages; create applications; create portal links |
| End customer | Primary, human | The tenant's customer, through the portal | Manage own endpoints and secrets; read own logs; replay |
| Platform operator | Primary, human | Whoever self-hosts the platform | Monitor health, verify audit integrity, configure the instance |
| Customer server | Secondary, system | The receiving HTTP endpoint | Receive signed webhooks; answer 2xx quickly |
| Clock | Secondary, system | Time-based trigger | Make due retries, lease expiry and retention purges happen |
| OpenBao | Secondary, system | Key management service | Wrap and unwrap data keys for envelope encryption |

**Tenant roles**

| Permission | Owner | Admin | Developer | Viewer |
| --- | --- | --- | --- | --- |
| Manage members and roles | Yes | Yes | No | No |
| Create or revoke API keys | Yes | Yes | Yes | No |
| Manage applications, endpoints, event types | Yes | Yes | Yes | No |
| Reveal or rotate signing secrets | Yes | Yes | Yes | No |
| Read messages and attempts | Yes | Yes | Yes | Yes |
| Replay messages | Yes | Yes | Yes | No |
| Read audit log | Yes | Yes | No | No |
| Delete the tenant | Yes | No | No | No |

**Other stakeholders** (no direct interaction): the project author as builder and maintainer; interviewers and recruiters who evaluate the project; open-source maintainers of reference projects.

### B.7 Functional requirements

V1 has 67 functional requirements in 11 groups: 55 Must, 9 Should, 3 Could. CR-19 adds 15 for V2 (B.7.12). Priority is MoSCoW; Source gives the elicitation technique (T1–T5, section 2), P for a decision made in the planning phase, or R for the AI-assisted reviews (ChatGPT) incorporated in RB-1.1 to RB-1.3.

#### B.7.1 Authentication and access (FR-AUTH)

| ID | Requirement | Pri | Source |
| --- | --- | --- | --- |
| FR-AUTH-01 | A user can register a tenant and log in with email and password; passwords are hashed with Argon2id | M | P |
| FR-AUTH-02 | A user can register a passkey (WebAuthn) and log in with it | S | P, T4 |
| FR-AUTH-03 | Sessions use access tokens valid 15 minutes and rotating refresh tokens; reuse of a rotated refresh token revokes the whole token family | M | T4 |
| FR-AUTH-04 | An owner or admin can invite members and assign the roles owner, admin, developer or viewer (section 6) | M | T3 |
| FR-AUTH-05 | Every request is authorised against the caller's role or API-key scopes before any data access | M | T4 |

#### B.7.2 API keys (FR-KEY)

| ID | Requirement | Pri | Source |
| --- | --- | --- | --- |
| FR-KEY-01 | A user can create an API key with scopes (for example `messages:write`, `endpoints:read`); keys are 256-bit random values shown once | M | P, T4 |
| FR-KEY-02 | Keys are listed by prefix only, with created and last-used times | M | P |
| FR-KEY-03 | Revoking a key takes effect on the next request; key creation and revocation are written to an append-only audit table in V1.0, which V1.1 upgrades to the hash-chained log (FR-OPS-01) | M | T3 |

#### B.7.3 Applications and event types (FR-APP)

| ID | Requirement | Pri | Source |
| --- | --- | --- | --- |
| FR-APP-01 | Create, read, update and delete applications; an application can be addressed by an optional tenant-supplied unique external ID | M | T3 |
| FR-APP-02 | Create and list event types named with dot-delimited `[a-zA-Z0-9_]` segments, each with a description | M | T2 |
| FR-APP-03 | An event type can carry a JSON Schema that incoming payloads are validated against | C | T2 |

#### B.7.4 Endpoints (FR-END)

| ID | Requirement | Pri | Source |
| --- | --- | --- | --- |
| FR-END-01 | Create, update, enable, disable and delete endpoints for an application | M | T2 |
| FR-END-02 | Endpoint URLs are validated on save and at every attempt: no userinfo; host is a DNS name or a canonical IP literal (decimal, octal, hex and other ambiguous forms rejected); every resolved IPv4 and IPv6 address must be public (private, loopback, link-local, multicast, CGNAT, unspecified and cloud-metadata ranges rejected); the connection goes to a validated IP while the Host header and TLS SNI and certificate check use the original hostname; the HTTP client ignores environment proxy settings and never resolves the name a second time | M | T3, T4, R |
| FR-END-03 | An endpoint subscribes to a list of filters: an exact event type (`invoice.paid`), a prefix ending in `.*` that matches every type below it (`invoice.*` matches `invoice.paid` and `invoice.line.added`, not `invoice`), or `*` for all; filtering happens before jobs are created | M | T2, R |
| FR-END-04 | An endpoint can carry a rate limit in deliveries per second | S | P |
| FR-END-05 | An endpoint is disabled automatically when its last successful attempt is more than 5 days old and it had a failed attempt or breaker probe in the last 24 hours; while its breaker is open, a probe is sent at least once a day if jobs are waiting; the reason is recorded | S | T3, R |
| FR-END-06 | Owners and admins are emailed when an endpoint is disabled or jobs are dead-lettered; notices are grouped per endpoint into at most one email per hour, deduplicated, and sent through configurable SMTP with retries (Mailpit in development); the portal shows the same notice | M | T1, T2, T3, R |
| FR-END-07 | Each application has an endpoint quota (default 50), configurable by the operator | S | T1 |
| FR-END-08 | An endpoint can carry custom headers, stored encrypted and shown masked | C | T1 |
| FR-END-09 | When an endpoint is disabled, its pending and retrying jobs become `cancelled` with reason `endpoint_disabled`, in-flight attempts finish, and no new jobs are created; cancelled jobs can be replayed after the endpoint is re-enabled | M | R |
| FR-END-10 | In production mode only https URLs are accepted; http is accepted only when the operator enables development mode (decision D4) | M | R |

#### B.7.5 Signing secrets (FR-SEC)

| ID | Requirement | Pri | Source |
| --- | --- | --- | --- |
| FR-SEC-01 | Each endpoint gets a secret of 32 random bytes, shown to users as `whsec_` followed by the standard Base64 encoding of those bytes, and stored with envelope encryption | M | T2, P, R |
| FR-SEC-02 | Rotating a secret starts an overlap window (default 24 hours) in which messages are signed with both old and new secrets | M | T2, T5 |
| FR-SEC-03 | Revealing a secret requires the developer role or higher (decision D3) and writes an audit entry | M | T3 |
| FR-SEC-04 | Signature schemes are versioned (`v1` from V1.0, `v2a` from V1.1); the signature header can carry several signatures of different versions | M | T1, T2 |
| FR-SEC-05 | Message payloads can be encrypted at rest per tenant | C | T1 |
| FR-SEC-06 | Encryption goes through a key-provider interface: a local master-key file in V1.0, OpenBao in V1.1. Unwrapped data keys are cached in memory for at most 5 minutes. If the provider is unreachable and no cached key exists, affected jobs are deferred without using up an attempt and the worker reports not ready; the API stays ready and ingestion continues | M | R |
| FR-SEC-07 | An endpoint can use the asymmetric `v2a` scheme instead of, or alongside, `v1`: the platform generates an ed25519 key pair per secret version, stores the private key (`whsk_`) with envelope encryption and never reveals it, and shows receivers only the public key (`whpk_` followed by the standard Base64 of its 32 bytes). The signed content is `{endpoint ID}.{webhook-id}.{webhook-timestamp}.` followed by the exact body bytes; its SHA-256 hash (the raw 32 bytes) is signed with pure ed25519, and the signature is `v2a,` plus its standard Base64. Rotation and overlap follow FR-SEC-02 | M | T2, P |

#### B.7.6 Message ingestion (FR-ING)

| ID | Requirement | Pri | Source |
| --- | --- | --- | --- |
| FR-ING-01 | A tenant application sends a message (event type, payload) to an application with an API key holding `messages:write` | M | P |
| FR-ING-02 | A repeated request with the same idempotency key within 24 hours returns the original response if its fingerprint (application, event type, payload hash) matches, and `409 Conflict` if it differs; concurrent requests with one key create exactly one message | M | T3, T5, R |
| FR-ING-03 | The message is committed to PostgreSQL before the API returns `202 Accepted` with the message ID | M | T5 |
| FR-ING-04 | The message and one delivery job per subscribed, enabled endpoint are created in the same transaction; fan-out is bounded by the endpoint quota (default 50 jobs per message) | M | P, R |
| FR-ING-05 | Payloads above the size limit (DR-04) are rejected with `413`; the reverse proxy enforces the same limit | M | T3, R |
| FR-ING-06 | The delivered body is the envelope `{type, timestamp, data}`; `data` must be a JSON object, otherwise `422` | M | T1, T2 |

#### B.7.7 Delivery (FR-DEL)

| ID | Requirement | Pri | Source |
| --- | --- | --- | --- |
| FR-DEL-01 | Each attempt is a POST carrying `webhook-id` (the message ID, identical on every retry and replay), `webhook-timestamp` (the attempt time as integer Unix seconds in decimal) and `webhook-signature`. The signed content is the UTF-8 bytes of `{webhook-id}.{webhook-timestamp}.` followed by the exact body bytes sent; the key is the Base64-decoded secret after `whsec_`; each signature is `v1,` plus the standard Base64 (with padding) of the HMAC-SHA256; the header holds one signature per active secret, separated by single spaces; a `v2a` version adds its signature as defined in FR-SEC-07 | M | T2, R |
| FR-DEL-02 | A 2xx response within 15 seconds is success; any other status, timeout, connection or TLS error is a failure, handled by its retry class (FR-DEL-13) | M | T2 |
| FR-DEL-03 | Long-class failures retry after 5 s, 5 min, 30 min, 2 h, 5 h, 10 h, 14 h, 20 h and 24 h (10 attempts over about 3.2 days); short-class failures retry after 5 min and 55 min (3 attempts over 1 hour); every delay gets up to 20% random jitter | M | T2, T3, R |
| FR-DEL-04 | When a job's schedule is exhausted, or its class is no-retry, the job becomes dead-lettered | M | T2 |
| FR-DEL-05 | A worker claims a job by setting lease owner, lease expiry (60 s, renewed while the request runs) and a new fencing token; it records the outcome only if the token is unchanged, so a stale worker never overwrites a newer result; expired leases are claimed again (at-least-once) | M | T1, T5, R |
| FR-DEL-06 | Workers schedule fairly across tenants so one tenant's backlog cannot delay another's ready jobs; the algorithm (for example deficit round robin) and its fairness property are fixed in design | M | T3, T5, R |
| FR-DEL-07 | Each endpoint has a circuit breaker: closed (normal); open after 10 consecutive counting failures, with no attempts; half-open after 60 s, allowing exactly one probe; a successful probe closes it, a failed probe reopens it for 60 s. Network, DNS, TLS and timeout errors and 5xx count; 429, 3xx and other 4xx neither count nor reset the streak; any success resets it | M | T5, R |
| FR-DEL-08 | Each endpoint has a configurable concurrency limit (default 10 in-flight requests) | S | T5 |
| FR-DEL-09 | 3xx responses are not followed; they are recorded as failures with error class `redirect` | M | T2, T4 |
| FR-DEL-10 | Each worker bounds in-flight work by request count and by total payload bytes | S | T1 |
| FR-DEL-11 | A 410 Gone response disables the endpoint and cancels its jobs (FR-END-09); from V1.1 it also triggers notifications (FR-END-06) | M | T2 |
| FR-DEL-12 | On 429, 502, 503 or 504 with a valid `Retry-After` (seconds or HTTP-date), that value replaces the scheduled delay for the next attempt, bounded to 1 s–24 h; an invalid or missing header leaves the schedule unchanged. A 429 also pauses the whole endpoint until its `Retry-After` time (5 s if none is valid): requests already in flight finish, no new request starts during the pause, and afterwards the endpoint takes one request at a time until a request that started after the pause succeeds. A later 429 may extend the pause but never shorten it (independent of FR-DEL-08) | M | T2, R |
| FR-DEL-13 | Every failure gets one retry class, defined in one configuration table: long (network, DNS, TLS and timeout errors, 408, 429, 5xx), short (other 4xx, 3xx), disable (410), no-retry (destination blocked by SSRF rules) | M | T2, R |
| FR-DEL-14 | No database transaction or row lock is held during an HTTP request: claim and commit, send, then record the outcome in a new transaction | M | R |

#### B.7.8 Logs and replay (FR-LOG)

| ID | Requirement | Pri | Source |
| --- | --- | --- | --- |
| FR-LOG-01 | List messages per application, filtered by event type, status and time range, including messages never delivered | M | T2 |
| FR-LOG-02 | List attempts with status code, latency and error class (DNS, connect, TLS, timeout, redirect, http, ssrf\_blocked); response-body capture is off by default per tenant, and when on, bodies are truncated to 4 KB, `Authorization`-style values and token or key patterns are redacted, and in JSON bodies the values of keys named like password, secret, token, key or authorization are replaced | M | T1, T3, R |
| FR-LOG-03 | Replay one message to one endpoint, or to all endpoints that originally received a job for it (still-existing and enabled ones only, not today's subscriptions); a replay creates a new job that reuses the message's `webhook-id`, so a receiver that already processed the message can skip it | M | T2, R |
| FR-LOG-04 | Replay all failed, dead-lettered or cancelled messages for an endpoint since a given time, as a paged background job | M | T1, T3 |
| FR-LOG-05 | Delivery status updates appear in the UI without reload (Server-Sent Events) | S | P |
| FR-LOG-06 | List APIs return payload size, not payload bodies, and cap page size at 100 | M | T1 |

#### B.7.9 Customer portal (FR-POR)

| ID | Requirement | Pri | Source |
| --- | --- | --- | --- |
| FR-POR-01 | A tenant application can create a portal link carrying a 256-bit random token, stored only as a hash, valid for 10 minutes and redeemable once; links are bearer capabilities, documented as for the intended customer only. Redemption exchanges the token for a session scoped to one application, lasting at most 60 minutes, in an HttpOnly, Secure, SameSite=Strict cookie, then redirects to a URL without the token; portal pages send `Referrer-Policy: no-referrer` | M | P, T4, R |
| FR-POR-02 | Through the portal an end customer can manage endpoints, rotate and reveal secrets, read logs and replay; every portal request is checked against the session's application | M | T3, R |
| FR-POR-03 | Tenants can revoke portal links and sessions; link creation and redemption are rate-limited; state-changing portal requests need a CSRF token; portal secret reveals are audit-logged | M | R |

#### B.7.10 Audit and operations (FR-OPS)

| ID | Requirement | Pri | Source |
| --- | --- | --- | --- |
| FR-OPS-01 | Security-relevant actions (login, failed login, key create or revoke, secret reveal or rotate, role change, endpoint change, replay) are written to an append-only, hash-chained audit log; there is one chain per tenant, and writes to it are serialised by locking the tenant's chain head | M | T3, T4 |
| FR-OPS-02 | An operator command verifies the audit hash chain and reports the first broken entry | S | T4 |
| FR-OPS-03 | The API and worker processes each expose `/healthz` (alive) and `/readyz` (the dependencies this process needs in the current release are reachable: for the API, PostgreSQL and, once rate limiting uses it, Valkey; for the worker, PostgreSQL and the key provider) | M | T1, T3 |
| FR-OPS-04 | Each process exposes Prometheus metrics | M | P |
| FR-OPS-05 | API requests are rate-limited per key and per source IP; excess returns `429` with `Retry-After` | M | T4 |
| FR-OPS-06 | Processes validate configuration at start-up and exit with a message naming each invalid setting | S | T1, T3 |
| FR-OPS-07 | Logs never contain secrets, API keys, tokens, or URL userinfo and query strings | M | T1, T4 |

#### B.7.11 API conventions (FR-API)

| ID | Requirement | Pri | Source |
| --- | --- | --- | --- |
| FR-API-01 | Every error uses one JSON shape with a stable code, a message, the request ID and an optional details list of field-level errors; the API is versioned in the path (/v1) and described by an OpenAPI document that CI checks | M | T1, T3 |
| FR-API-02 | Pagination uses opaque cursors bound to their sort order and filters; a mismatched cursor returns `400` | M | T1 |
| FR-API-03 | Creating a resource with an ID or external ID that exists returns `409 Conflict` | M | T1 |

#### B.7.12 V2 additions (CR-19)

Added by CR-19 (B.16.3): the Won't and V2 items of the planning record (A.11, A.12, A.14.3, A.17) and the database draft, which the author decided to build. Priority **V2** means Must for the V2 release; the sprint that builds each is in Part C section 11.5. Source: P (planning record), W (the Won't list in section 11), D (database design draft, `response_headers_safe`).

| ID | Requirement | Pri | Source |
| --- | --- | --- | --- |
| FR-INB-01 | A tenant can create an inbound source on an application; it gets its own ingest URL `POST /v1/in/{source id}`, which needs no API key, accepts JSON bodies only (415 otherwise) and the same 256 KiB limit as FR-ING-04 | V2 | W |
| FR-INB-02 | Each source verifies the sender: Standard Webhooks `v1`, or HMAC-SHA256 over the raw body with a configured header name and encoding. Unsigned, mis-signed or stale (timestamp more than 5 minutes off) requests get 401 and store nothing. Source secrets are sealed like signing secrets (FR-SEC-01) | V2 | W, T4 |
| FR-INB-03 | An accepted inbound request becomes a message of the source's event type, deduplicated by the sender's message ID for 24 hours (as FR-ING-02), and is delivered to the application's endpoints through the normal pipeline | V2 | W |
| FR-TRN-01 | An endpoint can carry a transformation: a declarative template (select, rename, constant and nested fields) applied to the message `data`. No user code, network or file access; template at most 16 KiB; output within the message size limit | V2 | W |
| FR-TRN-02 | The transformed body is computed once when the job is created (ingestion or replay), stored as that job's exact bytes, then signed and delivered as stored (DB-07). A template error fails the job with class `transform_error` and sends nothing | V2 | W |
| FR-DST-01 | An endpoint can deliver to a Kafka topic instead of an HTTP URL: one record per message, key = message ID or ordering key, headers `webhook-id`, `webhook-timestamp`, `webhook-signature`. Broker addresses pass the same address checks as URLs (FR-END-02); retry classes apply as for HTTP | V2 | W, P |
| FR-DST-02 | An endpoint can deliver to an S3-compatible bucket: one object per message under `{prefix}/{yyyy}/{mm}/{dd}/{message id}.json`, signature headers as object metadata. Credentials are sealed like signing secrets; address checks and retry classes as FR-DST-01 | V2 | W, P |
| FR-DEL-15 | An endpoint can turn on ordered delivery by ordering key (the endpoint as a whole, or an `ordering_key` given at ingestion): at most one job per key is in flight, and a job starts only after every earlier job with that key has succeeded, been dead-lettered or been cancelled | V2 | W |
| FR-BIL-01 | Usage is metered per tenant per UTC day: messages accepted, delivery attempts and bytes delivered | V2 | W |
| FR-BIL-02 | Each tenant has a plan with monthly limits on messages, applications and endpoints, set by the operator CLI; ingestion over the message limit gets 429 `plan_limit`. No payment processing (C-01) | V2 | W |
| FR-BIL-03 | Owners and admins can read daily usage for a date range through `GET /v1/usage`, as JSON or CSV | V2 | W |
| FR-LOG-07 | Each attempt stores the receiver's response headers from an allowlist (`content-type`, `content-length`, `retry-after`, `x-request-id`), at most 4 KB, redacted like excerpts (DR-05) | V2 | D |
| FR-SEC-08 | An endpoint can sign with a post-quantum scheme, ML-DSA-65 (FIPS 204), through the versioned header (FR-SEC-04). The scheme label and library are decided by ADR; it is outside Standard Webhooks, so it is contract-tested with verifiers written from the platform's specification in Python, JavaScript and Go | V2 | P (A.11.1) |
| FR-OPS-08 | Requests are traced with OpenTelemetry from the API through the queue to the outbound request (trace context stored on the job), exported to a collector in an opt-in Compose profile; spans carry no secrets, bodies or URL query strings (FR-OPS-07) | V2 | P |
| FR-OPS-09 | Before retention deletes messages and attempts (DR-08), they are archived to S3-compatible storage, encrypted, one object per tenant per day; an admin command fetches and decrypts one tenant-day | V2 | P |

### B.8 Non-functional requirements

V1 has 27 non-functional requirements: 21 release gates that must pass, and 6 performance targets that are measured and published but do not block release. Performance figures assume the reference machine: a 16 GB laptop running the full Docker Compose stack, with the chaos receiver as the customer server.

**Classes.** *Gate*: a failure blocks the release. *Target*: measured on every release and published with its conditions (NFR-PERF-06); missing it is reported, not hidden. *Stretch*: a higher-load figure attempted after the target is met. Target values are set once from the first baseline benchmark and then frozen (RB-1.x).

| ID | Class | Requirement | Measured by |
| --- | --- | --- | --- |
| NFR-PERF-01 | Target | Ingestion API latency p99 < 50 ms at 500 messages/s | k6 |
| NFR-PERF-02 | Target | Sustained ingestion of 1,000 messages/s for 10 minutes with < 0.1% errors | k6 |
| NFR-PERF-03 | Target | Delivery lag (accepted to first attempt) p95 < 1 s with healthy endpoints | Metrics |
| NFR-PERF-04 | Target | Message and attempt list queries p95 < 300 ms with 1 million stored attempts; stretch: 10 million | Seeded benchmark |
| NFR-PERF-05 | Gate | PostgreSQL (from V1.0) and Valkey (from V1.1) are reached through connection pools; no per-request connection setup | Code review, load test |
| NFR-PERF-06 | Gate | Every published benchmark states hardware, PostgreSQL settings, payload size, endpoint count, worker count and concurrency, duration and error rate, and reports queue latency and HTTP latency separately | `docs/benchmarks.md` review |
| NFR-REL-01 | Gate | Zero accepted messages lost when workers or PostgreSQL are killed under load | Chaos test |
| NFR-REL-02 | Gate | Every duplicate delivery carries the same `webhook-id` as the original | Chaos test |
| NFR-REL-03 | Target | With one tenant's endpoints all failing or slow, other tenants' p95 delivery lag rises by < 5% | Noisy-neighbour test |
| NFR-REL-04 | Gate | On SIGTERM, a worker stops claiming jobs and finishes or releases in-flight jobs within 30 s | Integration test |
| NFR-REL-05 | Gate | A job held by a dead worker is claimed again within 2 minutes (lease 60 s + 60 s), and the dead worker's late result is rejected by the fencing token | Chaos test |
| NFR-SCAL-01 | Target | Delivery throughput with 4 worker processes is ≥ 3× that of 1 worker | Benchmark |
| NFR-SEC-01 | Gate | 100% of the security suite passes in CI: cross-tenant, SSRF bypasses, signature replay, token reuse, auth bypass, portal scope, CSRF and revocation | pytest, CI |
| NFR-SEC-02 | Gate | No high or critical findings from Trivy, pip-audit, npm audit, Semgrep, Bandit or gitleaks on the main branch | CI |
| NFR-SEC-03 | Gate | Every tenant-owned table has a PostgreSQL row-level security policy; queries without tenant context return no rows; the application's database role is not a superuser, lacks BYPASSRLS and does not own the tables (migrations run under a separate owner role) | Migration check, tests |
| NFR-SEC-04 | Gate | Secrets (HMAC signing secrets and ed25519 private keys) encrypted with AES-256-GCM under data keys wrapped by the key provider; each encryption uses a random 96-bit nonce, stores the data-key ID, and binds tenant ID, endpoint ID and secret version as associated data; passwords, API keys, portal tokens and refresh tokens stored only as hashes | Code review, tests |
| NFR-SEC-05 | Gate | Security controls mapped to OWASP ASVS Level 2 in `docs/asvs-mapping.md` | Document review |
| NFR-SEC-06 | Gate | No configuration option disables authentication; missing security config stops start-up (fail closed) | Test |
| NFR-MAIN-01 | Gate | Line coverage ≥ 80% for `domain/`, `services/` and `security/` | pytest-cov |
| NFR-MAIN-02 | Gate | Layer rules enforced by import-linter; ruff and mypy (strict) pass | CI |
| NFR-MAIN-03 | Gate | Each significant design decision has an ADR | Document review |
| NFR-OBS-01 | Gate | Aggregate metrics for ingestion rate, delivery success and failure by retry class, latency percentiles, delivery lag, queue depth and circuit-breaker state counts, with a Grafana dashboard; per-tenant detail is served from database-backed views *(V1.1 with FR-OPS-04, CR-05)* | Review |
| NFR-OBS-02 | Gate | Logs are JSON with request ID, message ID and tenant ID on every line | Test |
| NFR-OBS-03 | Gate | No metric label takes unbounded values (tenant, endpoint or message IDs); total series stay under 10,000 *(V1.1 with FR-OPS-04, CR-05)* | Metrics check |
| NFR-PORT-01 | Gate | The whole system starts with `docker compose up` on the reference machine | Manual check |
| NFR-COMP-01 | Gate | `v1` signatures verify with the official Standard Webhooks libraries for Python, JavaScript and Go; `v2a` signatures, which the official libraries do not cover, verify with independent verifiers written from the specification in the same three languages | Contract test |
| NFR-COST-01 | Gate | Building, testing and demoing V1 costs ₹0 | Review |

**V2 additions (CR-19).** All gates of the V2 release unless marked; NFR-COST-01 and the reference machine also apply to V2.

| ID | Class | Requirement | Measured by |
| --- | --- | --- | --- |
| NFR-SCAL-02 | Gate | The delivery queue can run on Kafka (or Redpanda, by ADR) behind the `JobQueue` port. Messages reach it through a transactional outbox, so ingestion stays one PostgreSQL transaction; leases, fencing (FR-DEL-05) and "no lock during HTTP" (FR-DEL-14) still hold | Reliability suite run on both queues |
| NFR-SCAL-03 | Gate | The monolith splits into four deployables: ingestion API, management and portal API, delivery workers, egress proxy. Each starts, scales and fails on its own; table ownership (Part C 5.3) becomes the service boundary | Start-up checks; failure-isolation test |
| NFR-SCAL-04 | Gate | The system runs on a local Kubernetes cluster (kind or k3d), and KEDA scales delivery workers on queue depth between 1 and a configured maximum | Scaling test under k6 load |
| NFR-SEC-07 | Gate | Workers reach the internet only through the egress proxy, which applies the address rules of FR-END-02 and FR-DEL-09 itself; a worker cannot reach internal services directly | Test: direct egress from a worker fails |
| NFR-SEC-08 | Gate | Traffic between services uses mTLS with certificates from an internal CA; plain or wrongly certified connections are refused | Security suite |
| NFR-SEC-09 | Gate | The public edge offers hybrid post-quantum TLS key exchange (X25519MLKEM768) and still serves classic clients | TLS test naming the negotiated group |
| NFR-SEC-10 | Gate | Images are minimal (distroless where possible), run non-root, with a read-only root filesystem and all capabilities dropped; Kubernetes network policies deny by default | Image scan; start-up test; policy test |
| NFR-SEC-11 | Gate | Every release image has an SBOM (Syft) and a cosign signature, and deployment refuses unsigned images; dependencies and base images are pinned (lockfiles, image digests) | Release workflow |
| NFR-SEC-12 | Gate | A dynamic scan (OWASP ZAP API scan against `openapi.json`) runs in CI with no high findings | CI job |
| NFR-MAIN-04 | Gate | The Kubernetes deployment is code (Terraform), recreated from nothing by one command | Clean-cluster check |
| NFR-PERF-07 | Target | V2 is benchmarked against V1 on the same machine and load (throughput, ingestion p99, delivery lag, noisy-neighbour impact, recovery after a worker kill) and the comparison is published, including where V2 is worse | Benchmark report |

### B.9 Data requirements

V1 stores 16 entities under 14 data rules; every tenant-owned row carries a `tenant_id` guarded by row-level security. How large tables are partitioned, keyed and referenced is decided in the database design, after a schema benchmark, within the limits these rules set.

#### B.9.1 Entities

| Entity | Key attributes | Volume | Notes |
| --- | --- | --- | --- |
| Tenant | id, name, created\_at | Low | Root of isolation |
| User | id, email, password hash | Low | Global identity |
| Passkey credential | user\_id, credential ID, public key, sign count | Low | WebAuthn |
| Membership | user\_id, tenant\_id, role | Low | Links users to tenants |
| Refresh token | token hash, family ID, expires\_at, revoked\_at | Medium | Family ID enables reuse detection |
| API key | tenant\_id, prefix, key hash, scopes, last\_used\_at, revoked\_at | Low | Full key never stored |
| Portal token and session | tenant\_id, application\_id, token hash, expires\_at, redeemed\_at, revoked\_at | Medium | Link token is single-use |
| Application | tenant\_id, id, name, external ID | Medium | External ID unique per tenant |
| Event type | tenant\_id, name, description, optional schema | Low |  |
| Endpoint | tenant\_id, application\_id, url, filters, enabled, rate limit, disabled reason, last\_success\_at | Medium |  |
| Endpoint secret | tenant\_id, endpoint\_id, version, scheme (`v1` or `v2a`), encrypted secret or private key, public key (`v2a`), wrapped data key, data-key ID, valid\_from, valid\_until | Medium | Two rows active during rotation |
| Idempotency record | tenant\_id, idempotency key, request fingerprint, message\_id, stored response, expires\_at | High | Unique on (tenant\_id, idempotency key); purged after expiry |
| Message | tenant\_id, application\_id, id, event type, body (exact envelope bytes), created\_at | High | Immutable |
| Delivery job | tenant\_id, message\_id, endpoint\_id, status, retry class, attempt\_count, next\_attempt\_at, lease\_owner, lease\_until, fencing token | High | The queue |
| Attempt | tenant\_id, job\_id, started\_at, status code, latency, error class, optional response excerpt | Very high | Append-only |
| Audit entry | tenant\_id, sequence, actor, action, target, created\_at, prev\_hash, hash | Medium | Append-only, one hash chain per tenant |

#### B.9.2 Data rules

| ID | Rule |
| --- | --- |
| DR-01 | Every tenant-owned table has a `tenant_id` column and a row-level security policy |
| DR-02 | Public IDs are prefixed ULIDs (`msg_`, `ep_`, `app_`); the message ID is the `webhook-id`, generated by the platform, never by the caller, and contains no `.` |
| DR-03 | All timestamps are stored in UTC |
| DR-04 | Payload hard limit 256 KB (configurable); documentation recommends under 20 KB, per the spec |
| DR-05 | Attempt response excerpts, when capture is on, are truncated to 4 KB and redacted (FR-LOG-02) |
| DR-06 | Idempotency keys live in their own table, unique per tenant by a database constraint, with an expiry 24 hours after first use; expired records are purged, which frees the key without touching the message. The fingerprint is SHA-256 over the application ID, event type and the payload canonicalised with the JSON Canonicalization Scheme (RFC 8785), so whitespace and key order do not change it |
| DR-07 | Messages are immutable; a replay creates a new job and attempts, never edits the message |
| DR-08 | Messages, jobs and attempts are kept 30 days by default (configurable 1–90); audit entries 1 year |
| DR-09 | Job states are `pending`, `in_flight`, `retrying`, `succeeded`, `dead` and `cancelled`; only transitions in the delivery state machine (design phase) are allowed |
| DR-10 | Retention must not rely on row-by-row deletes of the largest table: attempts are partitioned by day and expire by dropping whole partitions; messages and jobs, an order of magnitude smaller, are deleted in batches |
| DR-11 | A daily logical backup is encrypted and copied to physically separate storage (an external drive, another machine, or a free off-machine store); another partition or disk in the same machine does not count. Backups are kept 7 days and restore-tested before each release; RPO 24 hours, RTO 1 hour |
| DR-12 | Deleting a tenant removes all of its rows, except audit entries, within 7 days |
| DR-13 | The latest hash of each tenant's audit chain is exported daily outside PostgreSQL with the backup; the operator guide states that a database superuser could rewrite a chain between checkpoints *(V1.1 with FR-OPS-01, CR-06)* |
| DR-14 | The master key (local key file or OpenBao recovery material) is backed up separately from database backups; if it is lost, stored secrets are unrecoverable and every endpoint secret must be rotated, a procedure the operator guide documents |

#### B.9.3 Data classification

| Class | Examples | Protection |
| --- | --- | --- |
| Secret | Signing secrets, ed25519 private keys, data keys, master key | Envelope encryption; reveal is audit-logged; never logged |
| Credential | Passwords, API keys, refresh tokens | Stored only as hashes (Argon2id or SHA-256) |
| Confidential | Payloads (may hold end-user personal data), endpoint URLs | RLS, retention limit, TLS in transit, redacted in logs |
| Integrity-critical | Audit entries | Append-only, hash chain, verified on demand |
| Internal | Metrics, job metadata | Normal access control |

### B.10 Use case model

Twelve use cases cover 62 of the 67 functional requirements; the other five (rate limiting, log redaction, API conventions) apply to every use case. Six use cases carry the core behaviour and are described in full below.

*Figure: V1 use case diagram · 7 actors, 12 use cases*

```mermaid
flowchart LR
  TU["👤 Tenant user"]
  TA["⚙ Tenant application"]
  EC["👤 End customer"]
  OP["👤 Platform operator"]
  CS["⚙ Customer server"]
  CL["⏱ Clock"]
  OB["🔑 OpenBao (V1.1 key provider)"]
  subgraph SYS["Webhook platform V1"]
    UC01(["UC-01 Sign in and manage team"])
    UC02(["UC-02 Manage API keys"])
    UC03(["UC-03 Manage applications and event types"])
    UC04(["UC-04 Open customer portal"])
    UC05(["UC-05 Send message"])
    UC06(["UC-06 Deliver signed webhook"])
    UC07(["UC-07 Retry, dead-letter and notify"])
    UC08(["UC-08 Manage endpoints"])
    UC09(["UC-09 Rotate signing secret"])
    UC10(["UC-10 View delivery logs"])
    UC11(["UC-11 Replay failed messages"])
    UC12(["UC-12 Monitor health and audit"])
  end
  TU --- UC01
  TU --- UC02
  TU --- UC03
  TU --- UC08
  TU --- UC09
  TU --- UC10
  TU --- UC11
  TA --- UC03
  TA --- UC04
  TA --- UC05
  EC --- UC04
  EC --- UC08
  EC --- UC09
  EC --- UC10
  EC --- UC11
  OP --- UC12
  CL --- UC06
  CL --- UC07
  UC06 --- CS
  UC07 --- CS
  UC06 --- OB
  UC09 --- OB
  UC05 -. "«include»" .-> UC06
  UC07 -. "«extend» (attempt failed)" .-> UC06
```

The tenant user reaches seven use cases; delivery (UC-06, UC-07) is started by the clock, not by a person. UC-05 includes UC-06, and UC-07 extends UC-06 when an attempt fails.

#### B.10.1 Use case list

| ID | Use case | Actors | Requirements |
| --- | --- | --- | --- |
| UC-01 | Sign in and manage team | Tenant user | FR-AUTH-01 to 05 |
| UC-02 | Manage API keys | Tenant user | FR-KEY-01 to 03 |
| UC-03 | Manage applications and event types | Tenant user, tenant app | FR-APP-01 to 03 |
| UC-04 | Open customer portal | Tenant app, end customer | FR-POR-01 to 03 |
| UC-05 | Send message | Tenant app | FR-ING-01 to 06 |
| UC-06 | Deliver signed webhook | Clock, customer server, OpenBao | FR-DEL-01, 02, 05, 06, 08–10, 12–14; FR-SEC-06 |
| UC-07 | Retry, dead-letter and notify | Clock, customer server | FR-DEL-03, 04, 07, 11; FR-END-05, 06, 09 |
| UC-08 | Manage endpoints | Tenant user, end customer | FR-END-01 to 04, 07, 08, 10 |
| UC-09 | Rotate signing secret | Tenant user, end customer, OpenBao | FR-SEC-01 to 04, 07 |
| UC-10 | View delivery logs | Tenant user, end customer | FR-LOG-01, 02, 05, 06 |
| UC-11 | Replay failed messages | Tenant user, end customer | FR-LOG-03, 04 |
| UC-12 | Monitor health and audit | Operator | FR-OPS-01 to 04, 06 |

#### B.10.2 UC-05 Send message

**Actor:** tenant app. **Precondition:** valid API key with `messages:write`; application exists. **Postcondition:** message and its delivery jobs are committed.

1. Tenant app posts `{event_type, data}` to an application with an `Idempotency-Key` header.
2. System authenticates the key, checks scope and rate limit.
3. System validates size, envelope and event type.
4. System looks up the idempotency key; none exists.
5. In one transaction, system stores the message and one job per subscribed, enabled endpoint.
6. System returns `202` with the message ID.

**Alternatives:** 4a key exists with the same fingerprint → return the stored response; with a different fingerprint → 409. 4b two requests with one key arrive together → the unique constraint lets one commit; the other gets the stored response or 409. 3a invalid → `413` or `422`. 5a database down → `503`, nothing stored. 2a over limit → `429` with `Retry-After`.

#### B.10.3 UC-06 Deliver signed webhook

**Actor:** clock (job due), customer server. **Precondition:** a `pending` or due `retrying` job; endpoint enabled; breaker closed. **Postcondition:** attempt recorded; job `succeeded` or `retrying`.

1. Worker claims the job with a 60-second lease and a new fencing token, respecting tenant fairness and endpoint concurrency, and commits before any network call.
2. Worker loads the active secret(s), unwrapped through OpenBao.
3. Worker resolves the host and rejects disallowed addresses.
4. Worker sends the POST with the three `webhook-` headers to the checked IP, 15-second timeout.
5. Customer server returns 2xx; worker records the attempt in a new transaction, checks the fencing token, and marks the job `succeeded`.

**Alternatives:** 3a disallowed address → failure, class `ssrf_blocked`. 5a non-2xx, timeout or error → UC-07. 5b 410 → endpoint disabled. 5c 429, 502, 503, 504 → throttle and honour `Retry-After`. 1a worker dies → lease expires, another worker claims the job with a new fencing token. 1b the first worker resumes after its lease expired → its result is rejected because the token changed. 2a key provider unreachable and no cached key → job deferred without using an attempt; readiness fails.

#### B.10.4 UC-07 Retry, dead-letter and notify

**Actor:** clock. **Precondition:** an attempt failed. **Postcondition:** job rescheduled, or `dead` and visible in the logs (the tenant is notified from V1.1).

1. Worker increments the attempt count and updates the endpoint's breaker.
2. If attempts remain, worker sets `next_attempt_at` from the schedule plus jitter and marks `retrying`.
3. If none remain, worker marks the job `dead` and records it in the delivery logs; from V1.1 it also queues an aggregated notification to owners and admins (FR-END-06).
4. If the endpoint has failed every attempt for 5 days, it is disabled and the tenant notified.

#### B.10.5 UC-09 Rotate signing secret

**Actor:** tenant user or end customer. **Precondition:** developer role or a portal session. **Postcondition:** new secret active; old secret valid until the overlap ends.

1. Actor requests rotation for an endpoint.
2. System generates a new 32-byte secret, encrypts it under a new data key wrapped by OpenBao, and stores it as the next version.
3. System returns the new secret once and writes an audit entry.
4. Until the overlap ends (24 hours), every attempt carries one signature per active secret.
5. Clock expires the old secret.

#### B.10.6 UC-11 Replay failed messages

**Actor:** tenant user or end customer. **Precondition:** failed or dead jobs exist. **Postcondition:** new jobs queued; originals unchanged.

1. Actor selects an endpoint and a start time.
2. System creates a background replay task and returns its ID.
3. Task pages through matching jobs (100 at a time) and enqueues a new job for each.
4. Actor follows progress in the logs view; the replay is audit-logged.

**Alternative:** 1a single message → one new job, created immediately.

#### B.10.7 UC-04 Open customer portal

**Actors:** tenant app, end customer. **Precondition:** key with `portal:write`; application exists. **Postcondition:** an application-scoped portal session exists.

1. Tenant app requests a portal link for an application.
2. System stores the hash of a new 256-bit token, valid 10 minutes, and returns the link.
3. End customer opens the link; system checks the hash, expiry and that it was never redeemed, then marks it redeemed.
4. System sets a 60-minute session cookie scoped to that application and a CSRF token.
5. Every portal request is checked against the session's application.

**Alternatives:** 3a link expired, already redeemed or revoked → 401, nothing revealed. 3b too many redemption attempts → 429. 5a tenant revokes the session → next request 401. 5b request names another application → 403.

### B.11 Prioritization (MoSCoW)

V1.0 is done when its 40 Must requirements pass with every release gate that applies to them; V1.1 adds the other 15 Musts. The 9 Should items follow in the order below, and the 3 Could items only if time remains. Within V1.0 the build order is foundation, data model and ingestion, delivery engine, then security hardening; the dashboard and portal come in V1.1.

| Release | Requirements | Count |
| --- | --- | --- |
| V1.0 core (Must) | FR-AUTH-01, 05; FR-KEY-01 to 03; FR-APP-01, 02; FR-END-01, 02, 03, 09, 10; FR-SEC-01, 04, 06 (local key provider); FR-ING-01 to 06; FR-DEL-01 to 05, 09, 11 to 14; FR-LOG-01, 02, 03, 06; FR-OPS-03, 07; FR-API-01 to 03 | 40 |
| V1.1 complete (Must) | FR-AUTH-03, 04; FR-SEC-02, 03, 06 (OpenBao provider), 07; FR-END-06; FR-DEL-06, 07; FR-LOG-04; FR-POR-01 to 03; FR-OPS-01, 04, 05; dashboard UI | 15 |
| After V1.1 (Should, in order) | FR-AUTH-02, FR-DEL-08, FR-DEL-10, FR-END-05, FR-END-07, FR-END-04, FR-OPS-06, FR-OPS-02, FR-LOG-05 | 9 |
| If time remains (Could) | FR-APP-03, FR-SEC-05, FR-END-08; moved to V2 if not started | 3 |
| Non-functional | Gates apply to every release for the features it contains; targets are measured from V1.0 onward | 27 |
| Won't (V1) | Listed below; not re-added without a change request | 8 items |
| V2 (CR-19, sprints in Part C 11.5) | FR-INB-01 to 03; FR-TRN-01, 02; FR-DST-01, 02; FR-DEL-15; FR-BIL-01 to 03; FR-LOG-07; FR-SEC-08; FR-OPS-08, 09; NFR-SCAL-02 to 04; NFR-SEC-07 to 12; NFR-MAIN-04; NFR-PERF-07 | 26 |

**Won't in V1**

| Item | Reason | Planned |
| --- | --- | --- |
| Receiving (inbound) webhooks | Different product; doubles scope | V2 (CR-19): FR-INB-01 to 03 |
| Payload transformations | Scope; security review needed for user code | V2 (CR-19): FR-TRN-01, 02, declarative templates only, no user code |
| Non-HTTP destinations (queues, object storage) | HTTP covers the core problem | V2 (CR-19): FR-DST-01, 02 |
| Ordered (FIFO) delivery per endpoint | Needs partitioned log | V2 (CR-19): FR-DEL-15 |
| Egress proxy and mTLS | Microservice concerns | V2 (CR-19): NFR-SEC-07, 08 |
| Kubernetes and autoscaling | Not needed at laptop scale | V2 (CR-19): NFR-SCAL-04, NFR-MAIN-04 |
| Billing and usage plans | Not a portfolio goal | V2 (CR-19): FR-BIL-01 to 03, metering and plan limits without payments |
| Payload delivery as GET parameters; auth-disable switch | Against the spec; unsafe | Never; kept out of CR-19 |

### B.12 Acceptance criteria

Each of the 55 Must functional requirements has at least one Given/When/Then criterion below (60 in all); each becomes at least one automated test. Non-functional requirements are accepted by the measurement named in section 8.

| ID | Given | When | Then |
| --- | --- | --- | --- |
| FR-AUTH-01 | No account | User registers and logs in | Tenant exists; owner role set; stored password is an Argon2id hash |
| FR-AUTH-03 | A refresh token already rotated once | It is presented again | 401, and every token in its family is revoked |
| FR-AUTH-04 | An admin | Invites a user as viewer | Viewer can read logs and gets 403 on create, replay and secret reveal |
| FR-AUTH-05 | A key with `endpoints:read` only | It calls POST /v1/apps/{app}/messages | 403 before any database write |
| FR-KEY-01 | A developer | Creates a key | Full key returned once; database holds only prefix and hash |
| FR-KEY-02 | Three keys exist | Keys are listed | Each shows prefix, created and last-used times, never the full key |
| FR-KEY-03 | A valid key | It is revoked, then used | Next request gets 401; audit entry written |
| FR-APP-01 | An application with external ID `cust_42` | A second is created with `cust_42` | 409; lookup by `cust_42` returns the first |
| FR-APP-02 | No event types | `invoice.paid` and `invoice paid!` are created | First succeeds; second gets 422 |
| FR-END-01 | An enabled endpoint | It is disabled | No new jobs are created for it |
| FR-END-02 | URLs `https://u:p@x.io`, `https://127.0.0.1`, `https://[::1]`, `https://169.254.169.254`, `https://2130706433`, `https://0x7f.1`, `https://017700000001` | Each is saved | Every one rejected with a field error |
| FR-END-02 | A hostname that resolves to a public IP at save time and to 10.0.0.5 at send time; `HTTPS_PROXY` set in the worker's environment | An attempt is made | Attempt blocked as `ssrf_blocked`; no connection to 10.0.0.5 or to the proxy; a public host is still reached with correct Host header and certificate check |
| FR-END-03 | Filters `invoice.*` | Messages `invoice.paid`, `invoice.line.added`, `invoice`, `user.created` are sent | Jobs created for the first two only |
| FR-END-06 | 200 jobs for one endpoint dead-letter within 10 minutes | Notifications run | Owners and admins get one email for that endpoint in the hour (Mailpit in tests); portal shows a notice |
| FR-END-09 | Endpoint with 5 pending and 3 retrying jobs, one attempt in flight | Endpoint is disabled | 8 jobs become `cancelled` (`endpoint_disabled`); the in-flight attempt completes and is recorded; replay works after re-enabling |
| FR-END-10 | Production mode | `http://example.com/hook` is saved | 422; the same URL is accepted in development mode |
| FR-SEC-01 | A new endpoint | It is created | Secret is `whsec_` + 32 random bytes; stored ciphertext differs from it |
| FR-SEC-02 | Rotation started | A message is sent in the overlap window | `webhook-signature` holds two `v1,` signatures; each verifies with its secret |
| FR-SEC-03 | A viewer and a developer | Each reveals a secret | Viewer 403; developer succeeds; audit entry written |
| FR-SEC-04 | A message sent | Header is parsed | Every signature has a version prefix; unknown versions are ignored by the official libraries |
| FR-SEC-06 | Key provider stopped and data-key cache empty | A job becomes due | Job deferred with its attempt count unchanged; `/readyz` 503 on the worker naming the key provider; the API stays ready and ingestion still returns 202 |
| FR-SEC-07 | An endpoint switched to `v2a` | A message is delivered | `webhook-signature` holds a `v2a,` signature that verifies with the endpoint's `whpk_` key over the endpoint ID, message ID, timestamp and body; the `whsk_` key never appears in an API response or a log |
| FR-ING-01 | Key with `messages:write` | Valid message posted | 202 with a `msg_` ID |
| FR-ING-02 | Message posted with key `k1` | Same request repeated with `k1` within 24 h | Same response and ID; one message row; the same payload with reordered keys and different whitespace counts as identical |
| FR-ING-02 | Key `abc` used for an `invoice.paid` message | Key `abc` sent with an `invoice.cancelled` payload | 409 with code `idempotency_conflict`; no new message |
| FR-ING-02 | No message for key `xyz` | 20 identical requests with `xyz` arrive concurrently | Exactly one message row; every response carries the same ID |
| FR-ING-03 | Database unavailable | Message posted | 503; no 202 is ever returned for an uncommitted message |
| FR-ING-04 | Application with 3 subscribed endpoints | One message posted | One message row and 3 job rows, committed together |
| FR-ING-05 | Limit 256 KB | 300 KB payload posted | 413 from the reverse proxy or the API; nothing stored |
| FR-ING-06 | `data` is the string `"hello"` | Message posted | 422 with a field error in `details` |
| FR-DEL-01 | A job retried twice | Attempts are captured at the receiver | Same `webhook-id` on all three; three different `webhook-timestamp` values; signatures verify |
| FR-DEL-02 | Receiver sleeps 20 s | Attempt made | Recorded as failure, error class `timeout`, after 15 s |
| FR-DEL-03 | Receivers returning 500 and 404 | Clock advanced through the schedules | 500 follows the 10-attempt long schedule; 404 stops after 3 attempts; delays within the jitter bounds |
| FR-DEL-04 | Last scheduled attempt fails | Schedule completes | Job state `dead`; failure visible in delivery logs; from V1.1, FR-END-06 triggered |
| FR-DEL-05 | Worker killed after claiming a job | Lease expires | Another worker delivers it with a higher fencing token; NFR-REL-02 holds |
| FR-DEL-05 | Worker A paused past its lease; worker B reclaims and succeeds | Worker A resumes and reports failure | A's write is rejected; job stays `succeeded` |
| FR-DEL-06 | Tenant A has 100,000 ready jobs, tenant B has 10 | Workers run | Tenant B's jobs start within the NFR-REL-03 bound |
| FR-DEL-07 | 10 consecutive failures | 60 s pass while 50 jobs are ready | Exactly one probe is sent; success closes the breaker, failure reopens it for 60 s; ten 404 or ten 429 responses do not open it |
| FR-DEL-09 | Receiver returns 302 to another URL | Attempt made | Redirect not followed; failure with class `redirect`, short schedule |
| FR-DEL-11 | Receiver returns 410 | Attempt made | Endpoint disabled with reason; FR-END-09 applies |
| FR-DEL-12 | Receiver returns 429 with `Retry-After: 120`, then 503 with `Retry-After: 999999` | Attempts made | Next attempts wait 120 s and 24 h; after the 429 the dispatch gate allows one in-flight request until a success; 502 and 504 with Retry-After: 30 wait 30 s; Retry-After: soon leaves the schedule unchanged |
| FR-DEL-12 | One request in flight when another gets 429 with `Retry-After: 120` | The in-flight request returns 200 | No new request starts for 120 s; then one probe, and normal concurrency only after the probe's 2xx |
| FR-DEL-13 | Responses 408, 401, 410 and an SSRF-blocked address | Attempts made | Classes long, short, disable and no-retry, read from the configuration table |
| FR-DEL-14 | A receiver that holds the connection for 15 s | Attempt made | No open transaction or row lock exists during the request (checked in `pg_stat_activity`) |
| FR-LOG-01 | Messages of mixed status | Filtered by `status=failed` and a time range | Only matching messages, including never-attempted ones |
| FR-LOG-02 | Capture off; then capture on with a receiver echoing `Authorization: Bearer abc` | Attempts listed | No body when off; when on, body ≤ 4 KB with `abc` redacted; error classes correct |
| FR-LOG-03 | A succeeded message | Replayed to one endpoint | New job and attempt with the original `webhook-id`; message unchanged |
| FR-LOG-04 | 5,000 dead jobs since Monday | Bulk replay since Monday | Background job processes them in pages; API memory stays flat |
| FR-LOG-06 | 100 messages of 200 KB each | Listed | Response holds sizes, not bodies; page size never above 100 |
| FR-POR-01 | A portal link | Redeemed twice, or after 10 minutes | Second redemption and late redemption get 401; first creates a 60-minute session cookie and redirects to a URL without the token |
| FR-POR-02 | Valid portal session for application A | Customer manages endpoints and requests application B | Succeeds for A; 403 for B |
| FR-POR-03 | Active portal session | Tenant revokes it; or a POST omits the CSRF token; or 30 redemptions per minute are tried | 401, 403 and 429 respectively |
| FR-OPS-01 | Any audited action | It occurs | Entry hash = hash(previous hash + entry) |
| FR-OPS-03 | Valkey or the key provider stopped | Probes called | `/healthz` 200; `/readyz` 503 naming the dependency, on each process that needs it; 200 on a process that does not |
| FR-OPS-04 | Running system | `/metrics` scraped | Metrics of NFR-OBS-01 present; no tenant-ID labels |
| FR-OPS-05 | Limit 100 requests/s per key | 150 requests in 1 s | Excess get 429 with `Retry-After` |
| FR-OPS-07 | Endpoint URL `https://x.io/h?token=abc` fails | Logs inspected | `abc` never appears; secrets, keys and portal tokens never appear |
| FR-API-01 | Invalid body on any route | Error returned | Body has `code`, `message`, `request_id`, and `details` per field |
| FR-API-02 | Cursor from a list sorted by `created_at` | Reused with another filter | 400 `cursor_mismatch` |
| FR-API-03 | An application with external ID `billing` exists | Another is created with external ID `billing` | 409 `conflict` |

**V2 acceptance criteria (CR-19).** One per V2 functional requirement; each becomes at least one automated test in its sprint.

| ID | Given | When | Then |
| --- | --- | --- | --- |
| FR-INB-01 | An inbound source | A 300 KiB or a non-JSON body is posted to its URL | 413 or 415; nothing stored |
| FR-INB-02 | A source using `v1` | A request arrives with a wrong signature, or a valid one 6 minutes old | 401; no message, no job |
| FR-INB-03 | A signed request accepted once | The sender retries it with the same message ID | 2xx; still one message and one job per endpoint |
| FR-TRN-01 | A template that reads a file, calls a URL or exceeds 16 KiB | It is saved | 422; the endpoint is unchanged |
| FR-TRN-02 | An endpoint with a template | A message is sent and delivered twice (retry) | Both attempts carry the same transformed bytes, and the signature verifies over them |
| FR-DST-01 | A Kafka endpoint whose broker resolves to 10.0.0.5 | It is saved | 422 `ssrf_blocked`, as for an HTTP URL |
| FR-DST-02 | An S3 endpoint | A message is delivered | One object at the documented key whose bytes equal the stored body |
| FR-DEL-15 | Ordered endpoint, messages A then B with one key, A failing | Four workers run and one is killed | B starts only after A succeeds or is dead-lettered |
| FR-BIL-01 | A tenant sends 10 messages, 3 attempts fail then succeed | Usage is read | Day row shows 10 messages and 13 attempts |
| FR-BIL-02 | A plan limit of 100 messages a month, 100 used | Message 101 is sent | 429 `plan_limit`; nothing stored |
| FR-BIL-03 | A viewer | Calls `GET /v1/usage` | 403 |
| FR-LOG-07 | A receiver returns `set-cookie` and `x-request-id` | The attempt is read | `x-request-id` is stored; `set-cookie` is not |
| FR-SEC-08 | An endpoint using the ML-DSA scheme | A message is delivered | The three spec-based verifiers accept it and reject a tampered body |
| FR-OPS-08 | A message sent with tracing on | Its trace is read | One trace spans API, job and outbound request; no secret, body or query string appears in any span |
| FR-OPS-09 | Messages past retention | Retention runs | The tenant-day is in the archive, decrypts with the admin command, and only then are the rows deleted |

### B.13 Constraints and assumptions

Seven constraints bound every design choice; seven assumptions are taken as true and must be rechecked if they change.

| ID | Constraint |
| --- | --- |
| C-01 | Cost is ₹0: open-source software only, no paid cloud services, public GitHub repository; the live demo runs from the developer's laptop through a free tunnel |
| C-02 | One developer builds and maintains V1 |
| C-03 | Core stack from V1.0: Python 3.12, FastAPI, SQLAlchemy 2, Alembic, HTTPX, PostgreSQL 16, Docker Compose, GitHub Actions; Valkey, OpenBao, Next.js, Prometheus, Grafana and Mailpit join in V1.1 as their requirements are built |
| C-04 | Reference hardware is a 16 GB laptop |
| C-05 | Architecture is a modular monolith with closed layers (API process and worker process from one codebase) |
| C-06 | All code is written by the author; MIT references may be studied, ELv2 and SSPL code is never copied |
| C-07 | Webhook format follows the Standard Webhooks specification |

| ID | Assumption | If false |
| --- | --- | --- |
| A-01 | Receivers answer within 15 seconds and process work asynchronously | Raise the timeout per endpoint (V2) |
| A-02 | Receivers deduplicate on `webhook-id`, including replays | Document it prominently; duplicates are inherent to at-least-once delivery |
| A-03 | Receivers verify signatures with a Standard Webhooks library and reject timestamps older than 5 minutes | Publish a verification guide and sample code |
| A-04 | Tenants send their own idempotency keys when they retry | Offer server-side content hashing as a Could item |
| A-05 | Customer servers accept HTTPS from changing source IPs | Static egress IPs come with the V2 egress proxy |
| A-06 | A single PostgreSQL instance holds V1 load | Move the queue to Kafka in V2 |
| A-07 | Self-hosting operators can supply an SMTP server | Notifications fall back to the portal and dashboard notice only |

### B.14 Traceability matrix

Every one of the 108 requirements maps to a module in the repository structure and to a test location, so a requirement without a passing test is visible in CI. Use cases are listed in section 10.

#### B.14.1 Functional requirements

| Requirements | Use case | Design element | Test |
| --- | --- | --- | --- |
| FR-AUTH-01, 02, 03 | UC-01 | `security/passwords.py`, `security/webauthn.py`, `security/tokens.py`, `api/routes/v1/auth.py` | `tests/unit/security/`, `tests/security/test_token_reuse.py` |
| FR-AUTH-04, 05 | UC-01 | `services/membership.py`, `api/dependencies.py` (role and scope checks) | `tests/security/test_auth_bypass.py` |
| FR-KEY-01, 02, 03 | UC-02 | `security/api_keys.py`, `services/api_keys.py` | `tests/integration/test_api_keys.py` |
| FR-APP-01, 02, 03 | UC-03 | `services/applications.py`, `services/event_types.py` | `tests/integration/test_applications.py` |
| FR-END-01, 03, 04, 07, 08 | UC-08 | `services/endpoints.py`, `domain/subscriptions.py` | `tests/integration/test_endpoints.py` |
| FR-END-02, 10, FR-DEL-09 | UC-08, UC-06 | `security/ssrf.py`, `security/http_transport.py`, `worker/sender.py` | `tests/security/test_ssrf_bypasses.py` |
| FR-END-05, 06, 09, FR-DEL-11 | UC-07 | `services/endpoints.py`, `services/notifications.py`, `integrations/mailer.py` | `tests/integration/test_notifications.py` |
| FR-SEC-01 to 07 | UC-09, UC-06 | `security/encryption.py`, `security/key_provider/`, `security/signing.py` (`v1`, `v2a`), `services/secrets.py` | `tests/unit/security/test_signing.py`, `tests/contract/` |
| FR-ING-01 to 06 | UC-05 | `services/ingestion.py`, `domain/payload_envelope.py`, `domain/fingerprint.py`, `db/repositories/messages.py`, `idempotency.py` | `tests/integration/test_ingestion.py` |
| FR-DEL-01, 02, 12 | UC-06 | `worker/sender.py`, `worker/dispatch_gate.py`, `security/signing.py`, `db/repositories/jobs.py` | `tests/integration/test_delivery.py` |
| FR-DEL-03, 04, 13 | UC-07 | `domain/retry_policy.py`, `domain/delivery_state.py` | `tests/unit/domain/` |
| FR-DEL-05, 10, 14 | UC-06 | `worker/dispatcher.py`, `worker/lease_renewer.py`, `db/repositories/jobs.py` | `tests/reliability/test_no_loss.py` |
| FR-DEL-06, 07, 08 | UC-06 | `domain/fairness.py`, `domain/circuit_breaker.py`, `worker/dispatcher.py` | `tests/reliability/test_noisy_neighbour.py` |
| FR-LOG-01 to 06 | UC-10, UC-11 | `services/logs.py`, `services/replay.py`, `api/routes/v1/messages.py`, `attempts.py`, `replay.py` | `tests/integration/test_logs_replay.py` |
| FR-LOG-07 | UC-10 | `security/redaction.py`, `security/http_transport.py`, `db/repositories/jobs.py`, `db/repositories/logs.py` | `tests/security/test_redaction.py`, `tests/security/test_http_transport.py`, `tests/integration/api/test_logs.py` |
| FR-POR-01, 02, 03 | UC-04 | `services/portal.py`, `api/routes/v1/portal.py`, `security/portal_tokens.py` | `tests/security/test_portal_scope.py` |
| FR-OPS-01, 02 | UC-12 | `services/audit.py` | `tests/unit/security/test_audit_chain.py` |
| FR-OPS-03, 04, 06 | UC-12 | `api/routes/v1/health.py`, `observability/metrics.py`, `core/config.py` | `tests/integration/test_ops.py` |
| FR-OPS-05 | — | `security/rate_limit.py`, `api/middleware.py` | `tests/integration/test_rate_limit.py` |
| FR-OPS-07 | — | `core/logging.py` (redaction processor) | `tests/security/test_log_redaction.py` |
| FR-API-01, 02, 03 | — | `api/middleware.py`, `api/schemas/` | `tests/integration/test_api_conventions.py`, `tests/fuzz/` |

#### B.14.2 Non-functional requirements

| Requirements | Design element | Verification |
| --- | --- | --- |
| NFR-PERF-01, 02, 03, 05, 06 | `services/ingestion.py`, connection pools in `db/session.py` | `tools/load-tests/` (k6) |
| NFR-PERF-04 | Indexes and partitions in `migrations/` | `tools/load-tests/seed_10m.py` benchmark |
| NFR-REL-01, 02, 05 | `worker/dispatcher.py`, `worker/lease_renewer.py`, `db/repositories/jobs.py` | `tests/reliability/`, `tools/chaos/` |
| NFR-REL-03, NFR-SCAL-01 | `domain/fairness.py`, `worker/dispatcher.py` | `tests/reliability/test_noisy_neighbour.py`, benchmark |
| NFR-REL-04 | `worker/main.py` (signal handling) | `tests/integration/test_shutdown.py` |
| NFR-SEC-01 | All of `security/` | `tests/security/` in CI |
| NFR-SEC-02 | `.github/workflows/security.yml` | CI gate |
| NFR-SEC-03 | RLS policies in `migrations/` | `tests/security/test_cross_tenant.py` |
| NFR-SEC-04, 06 | `security/encryption.py`, `security/key_provider/`, `core/config.py` | Unit tests, start-up test |
| NFR-SEC-05 | `docs/asvs-mapping.md` | Review |
| NFR-MAIN-01, 02 | `pyproject.toml`, import-linter contracts | CI gate |
| NFR-MAIN-03 | `docs/adr/` | Review |
| NFR-OBS-01, 02, 03 | `observability/`, `core/logging.py`, `infra/monitoring/` | `tests/integration/test_ops.py` |
| NFR-PORT-01 | `docker-compose.yml` | Fresh-clone check before release |
| NFR-COMP-01 | `security/signing.py` | `tests/contract/` with official Python, JavaScript and Go libraries (`v1`) and `tools/contract/` spec-based verifiers (`v2a`) |
| NFR-COST-01 | — | Review |
| NFR-SEC-10 (images) | `backend/Dockerfile`, `dashboard/Dockerfile`, `docker-compose.yml` | Image scan, start-up check (`read_only`, `cap_drop: [ALL]`, non-root) |
| NFR-SEC-11 | `.github/workflows/release.yml`, pinned digests and lockfiles | Syft SBOM and cosign verify in release workflow |
| NFR-SEC-12 | `.github/workflows/security.yml` | OWASP ZAP API scan against `backend/openapi.json` |

#### B.14.3 Data rules

| Rules | Design element | Verification |
| --- | --- | --- |
| DR-01, DR-12 | `migrations/`, `services/tenants.py` | `tests/security/test_cross_tenant.py`, `tests/integration/test_tenant_delete.py` |
| DR-02, DR-03, DR-07 | `domain/`, `db/models.py` | Unit tests |
| DR-04, DR-05, DR-06 | `services/ingestion.py`, `worker/sender.py`, `worker/maintenance.py` | Integration tests |
| DR-08, DR-10 | `cli/admin.py maintain-partitions` (daily attempt partitions), `worker/maintenance.py` (batched deletes) | `tests/integration/test_retention.py` |
| DR-09 | `domain/delivery_state.py` | Unit tests of allowed transitions |
| DR-11, DR-13, DR-14 | Backup service in `docker-compose.yml` | Restore test before release; key backup and audit checkpoint checked against the operator guide (audit checkpoint from V1.1, CR-06) |

Every module named here is in the design's repository structure (Part C section 1). The V2 requirements (CR-19) get their rows here when their sprint's design is written (Part C 11.5).

### B.15 Validation review

The first draft of these requirements (written in chat on 10 December 2026, before elicitation) was reviewed against five checks; 20 defects were found and fixed in this baseline, the largest being a redirect rule that contradicted the specification.

#### B.15.1 Checks applied

| Check | Question asked | Result |
| --- | --- | --- |
| Correctness | Does each requirement match its source (spec, issue, interview)? | 6 defects (#1, 3, 7, 10, 11, 19), all fixed |
| Completeness | Is every use case, actor, spec rule and competitor failure covered? | 12 gaps (#2, 5, 6, 8, 12–18, 20), all filled |
| Consistency | Do any two requirements conflict? | 2 conflicts, both resolved |
| Testability | Does each requirement have a number or a pass/fail condition? | 2 vague requirements (#4, 9), both made measurable |
| Traceability | Does each requirement map to a design element and a test? | All 107 mapped (section 14) |

#### B.15.2 Defects found in the first draft

| # | First draft | Problem | Baseline |
| --- | --- | --- | --- |
| 1 | Redirects are re-validated for SSRF and followed | Spec says do not follow 3xx | FR-DEL-09: never follow; record class `redirect` |
| 2 | No rule for 410 Gone | Spec requires disabling the endpoint | FR-DEL-11 |
| 3 | Timestamp header not specified per attempt | Spec: attempt time, refreshed on each retry | FR-DEL-01 |
| 4 | Retry schedule "exponential with jitter, up to a maximum" | Not testable | FR-DEL-03: exact schedule from the spec |
| 5 | No handling of 429, 502, 504 or `Retry-After` | Spec recommends throttling | FR-DEL-12 |
| 6 | No request timeout | Spec recommends 15–30 s | FR-DEL-02: 15 s |
| 7 | No payload envelope; any JSON accepted | Spec envelope; Convoy crashed on string payloads | FR-ING-06 |
| 8 | Failure notification absent | Spec requires notifying through another channel | FR-END-06, Must |
| 9 | Auto-disable "after a configured period" | Not testable | FR-END-05: 5 days |
| 10 | Single "tenant admin" actor | Interviews showed read-only support staff | Tenant user with four roles (section 6) |
| 11 | Invitations and roles were Should | Viewer restrictions (FR-SEC-03) depend on roles | FR-AUTH-04 is Must |
| 12 | Logs could contain URL credentials | Convoy #2913 | FR-OPS-07 |
| 13 | Bulk replay unbounded | Convoy #2657 | FR-LOG-04: paged background job |
| 14 | List APIs returned payloads | Outpost #1205 | FR-LOG-06 |
| 15 | Attempts lacked an error class | Outpost #1028 | FR-LOG-02 |
| 16 | No API conventions for errors, cursors, conflicts | Outpost #1111, #1112, #1116 | FR-API-01 to 03 |
| 17 | Retention without a mechanism | Outpost #1027; deletes on huge tables are slow | DR-10: daily partitions |
| 18 | No bound on stuck jobs or log-query speed | Convoy stuck deliveries; Svix #2805 | NFR-REL-05, NFR-PERF-04 |
| 19 | "Retry timer" actor | Clock also drives leases and retention | Actor renamed Clock |
| 20 | No backup or tenant-deletion rules | Operator interview | DR-11, DR-12 |

#### B.15.3 Conflicts resolved

- **Retry window and auto-disable.** The retry schedule runs about 3.2 days; auto-disable after 5 days of failure means jobs dead-letter first (with a notification) and the endpoint is disabled later. Intended; documented in UC-07.
- **Signature scheme.** The spec prefers ed25519; the project's goal of a strong margin against known quantum attacks prefers HMAC. Resolved by decision D1 (section 5.1).

#### B.15.4 Residual risks

- Interview findings are simulated; confirm with three real developers once a demo runs.
- Performance target values are provisional until the first baseline benchmark.
- Hook0 issues were not reviewed.
- OpenBao adds operational steps (unsealing, recovery material) that a self-hosting operator must learn; the local key provider remains available.

#### B.15.5 AI-assisted review and RB-1.1 changes

An AI-assisted review of RB-1.0 by ChatGPT (10 December 2026) found no structural problems but 26 points of imprecision, scope and risk; all were resolved in RB-1.1.

| # | Finding | Resolution in RB-1.1 |
| --- | --- | --- |
| 1 | Every failure retried for days, including permanent 4xx | Four retry classes with a short schedule for 4xx (D2, FR-DEL-03, FR-DEL-13) |
| 2 | A stale worker could overwrite a newer result | Fencing token on every claim (FR-DEL-05, NFR-REL-05) |
| 3 | Transaction scope around HTTP calls unstated | FR-DEL-14 |
| 4 | SSRF rule lacked userinfo, IP-form, Host/SNI and proxy details | FR-END-02 |
| 5 | Plain HTTP allowed without stating the consequence | FR-END-10, decision D4 |
| 6 | Same idempotency key with a different payload, and concurrent requests, unspecified | FR-ING-02, DR-06 |
| 7 | Fan-out in one transaction unbounded | FR-ING-04 |
| 8 | Circuit-breaker states incomplete | FR-DEL-07 |
| 9 | `Retry-After` parsing and bounds undefined | FR-DEL-12 |
| 10 | Wildcard subscriptions used in a test but never defined | FR-END-03 |
| 11 | Auto-disable condition ambiguous after retries end | FR-END-05 |
| 12 | Dead-letter emails could flood owners; SMTP undefined | FR-END-06, A-07 |
| 13 | Pending jobs of a disabled endpoint undefined | FR-END-09, `cancelled` state in DR-09 |
| 14 | Response excerpts could hold personal data | Capture off by default, redacted (FR-LOG-02, DR-05) |
| 15 | Replay identity undefined | FR-LOG-03 reuses `webhook-id` |
| 16 | Portal link lifetime, single use, sessions, revocation, CSRF undefined | FR-POR-01 to 03, portal token entity |
| 17 | Errors lacked field details; API versioning unstated | FR-API-01 |
| 18 | Behaviour when OpenBao is down unstated | Key-provider interface (FR-SEC-06), readiness (FR-OPS-03) |
| 19 | Master-key loss and audit-chain rewrite not addressed | DR-13, DR-14 |
| 20 | Backups on the same disk; no recovery objectives | DR-11 |
| 21 | Daily partitioning required before any schema benchmark | DR-10 makes it a design option |
| 22 | Unmeasured performance numbers were release blockers | Gates versus targets; NFR-PERF-06 benchmark conditions |
| 23 | Per-tenant metric labels would explode series counts | NFR-OBS-01, NFR-OBS-03 |
| 24 | 48 Musts presented as one immediate release | V1.0 core and V1.1 complete (sections 1 and 11) |
| 25 | Developer access to secrets not a stated decision | Decision D3 |
| 26 | Every technology a day-one dependency | C-03 phases the stack |

**Review points adopted in another form.** The review recommended treating 400, 401, 403 and 404 as permanent failures; these responses often come from a receiver's half-finished deploy, so they get a short schedule instead (item 1). Partition keys, indexes, foreign keys on partitioned tables and the exact API versioning scheme are design decisions; the requirements set only the limits they must meet, and the database design and API specification decide the rest.

#### B.15.6 Second AI-assisted review and RB-1.2 changes

A second ChatGPT review of RB-1.1 found six inconsistencies, ten precision gaps and two editorial errors; all 18 were resolved in RB-1.2 without adding requirement IDs.

| # | Finding | Resolution in RB-1.2 |
| --- | --- | --- |
| 1 | `Retry-After` handled for 429 and 503 while the spec names 429, 502, 504 | FR-DEL-12 covers 429, 502, 503, 504; the value replaces the scheduled delay, bounded 1 s–24 h |
| 2 | Must FR-DEL-12 relied on Should FR-DEL-08 for throttling | FR-DEL-12 uses its own per-endpoint dispatch gate |
| 3 | Readiness required Valkey before V1.1, and made the API unready when only the worker needs the key provider | FR-OPS-03 and FR-SEC-06 check per process and per release |
| 4 | 24-hour idempotency keys stored on 30-day messages | Separate idempotency-record table (DR-06) |
| 5 | Payload fingerprint undefined | SHA-256 over RFC 8785 canonical JSON (DR-06) |
| 6 | Wire format left implicit | Secret encoding, timestamp, signed bytes, separators and header format in FR-SEC-01 and FR-DEL-01 |
| 7 | Unclear which failures open the breaker | Counting classes in FR-DEL-07 |
| 8 | Replay-to-all target set undefined | Original endpoints only (FR-LOG-03) |
| 9 | AES-GCM nonce, key ID and associated data undefined | NFR-SEC-04 |
| 10 | Portal token could linger in the URL or referrer | Redirect after redemption, no-referrer policy, bearer-capability note (FR-POR-01) |
| 11 | Backups on a second disk in the same machine allowed | Physically separate storage required (DR-11) |
| 12 | Audit chain scope and write ordering undefined | One chain per tenant, serialised writes (FR-OPS-01, DR-13) |
| 13 | Database role privileges could bypass RLS | Non-superuser, no BYPASSRLS, not table owner (NFR-SEC-03) |
| 14 | Auto-disable could be blocked by days without probes | Condition on last success and recent failure, daily probe (FR-END-05) |
| 15 | Fairness algorithm unnamed | Chosen in design, with its fairness property (FR-DEL-06) |
| 16 | Redaction covered headers only, not JSON bodies | Key-name redaction in JSON (FR-LOG-02) |
| 17 | Traceability count still read 97 | Corrected to 107 (15.1) |
| 18 | The first review was called “external” | Labelled AI-assisted throughout; V1.0 no longer implies noisy-neighbour isolation |

#### B.15.7 Third AI-assisted review and RB-1.3 changes

A third ChatGPT review of RB-1.2 found three requirements in V1.0 that depended on V1.1 features and three wording gaps; all six were fixed in RB-1.3, and the requirements phase closes here.

| # | Finding | Resolution in RB-1.3 |
| --- | --- | --- |
| 1 | V1.0 key revocation required the V1.1 audit log | Simple append-only audit table in V1.0, upgraded in V1.1 (FR-KEY-03) |
| 2 | V1.0 handling of 410 required V1.1 notifications | Notifications only from V1.1 (FR-DEL-11) |
| 3 | V1.0 dead-lettering in UC-07 sent V1.1 emails | Logged in V1.0; notified from V1.1 (UC-07, FR-DEL-04 criterion) |
| 4 | Decision D1 called HMAC quantum-resistant without qualification | Reworded: strong margin against known quantum attacks, not post-quantum |
| 5 | Valkey pooling required before Valkey exists | From V1.1 (NFR-PERF-05) |
| 6 | 429 gate behaviour with requests already in flight undefined | In-flight requests finish; repeated 429s do not extend the gate (FR-DEL-12) |

### B.16 Baseline and change control

This report is requirements baseline **RB-1.4** for V1. RB-1.3 was frozen on 10 December 2026 after three AI-assisted review rounds; RB-1.4 applies the four change requests accepted the same day during design (16.1). A requirement changes only through a change request.

**Baseline contents:** 67 functional requirements, 27 non-functional requirements, 14 data rules, 12 use cases, decisions D1 to D4, constraints C-01 to C-07, assumptions A-01 to A-07, and the V1.0 and V1.1 release assignments.

**Change process**

1. Open a GitHub issue labelled `change-request` stating the requirement ID, the change and the reason (new evidence, failed test, new constraint).
2. Assess impact: affected design elements and tests from section 14, effort, and effect on the Must list.
3. Decide: accept, defer to the V2 backlog, or reject. A new Must is accepted only if another Must of similar size moves to Should or V2.
4. On acceptance, update this report, bump the baseline (RB-1.4, RB-1.5…), and update the traceability matrix in the same change.

**Allowed without a change request:** fixing typos, and the one-time setting of performance target values after the first baseline benchmark, recorded as RB-1.5.

**Next phase:** design — data model, delivery state machine, API specification and STRIDE threat model, each traced back to the IDs in this report. Design is complete as DS-1.5 (Part C).

#### B.16.1 Change log: RB-1.3 to RB-1.4

Four change requests were raised during design and accepted on 10 December 2026. They are applied in the sections above.

| CR | Change | Reason | Affected |
| --- | --- | --- | --- |
| CR-01 | FR-DEL-12: a 429 pauses the whole endpoint until its `Retry-After` time; afterwards one request at a time until a request started after the pause succeeds; a later 429 may extend the pause, never shorten it. One acceptance criterion added | RB-1.3 let the endpoint's other jobs keep hitting a receiver that had asked for a pause, and let an older in-flight success reopen it | FR-DEL-12 and its criteria; design DB-05, ADR-0012 |
| CR-02 | Seven editorial corrections, listed below; meaning unchanged | Text out of step with the design | 3.2, 9.1, 10.3, 12, 14 |
| CR-03 | Decision D1 revised: `v1` HMAC stays the default, and from V1.1 an endpoint can use ed25519 `v2a` (new Must FR-SEC-07). Signing private keys are encrypted like secrets; `v2a` is contract-tested with verifiers written from the specification, because the official libraries do not cover it. `v2a` leaves the Won't list | Receivers can verify without holding a shared secret, and signatures show which platform sent them. The baseline owner accepted the new Must without moving another Must out (exception to step 3 of the change process) | 1, 5.1 (D1), FR-SEC-04, FR-SEC-07, FR-DEL-01, NFR-SEC-04, NFR-COMP-01, 9.1, 9.3, 10, 11, 12, 14 |
| CR-04 | DR-10: attempts are partitioned by day and expire by dropping whole partitions; messages and jobs are deleted in batches | The design decided partitioning (DB-08) instead of waiting for the benchmark | DR-10; design DB-08, DB-19 |

**Counts after RB-1.4:** 108 requirements (67 functional: 55 Must, of which 40 in V1.0 and 15 in V1.1, 9 Should, 3 Could; 27 non-functional; 14 data rules) and 60 acceptance criteria.

**CR-02 corrections**

| # | Where | Was | Now |
| --- | --- | --- | --- |
| 1 | 3.2, Svix #2805 row | Bounds latency "at 10 million attempts" | At 1 million stored attempts, stretch 10 million, as NFR-PERF-04 says |
| 2 | 9.1, Message entity | Payload (JSONB) | Body as exact envelope bytes, as DR-07 and design DB-07 require for signatures |
| 3 | 10.3, UC-06 alternative 5c | 429, 502, 504 | 429, 502, 503, 504, as FR-DEL-12 says |
| 4 | 12, FR-AUTH-05 criterion | `POST /v1/messages` | `POST /v1/apps/{app}/messages`, the real route (Part C 8.6) |
| 5 | 12, FR-API-03 criterion | Endpoint created again "with that ID" | A duplicate external ID; IDs are generated by the platform (DR-02) and cannot be supplied |
| 6 | 14.1–14.3 | Planning-era module paths (`delivery/`, `event_ingestion.py`, `envelope.py`, `endpoint_management.py`, `endpoint_health.py`, `replay_service.py`, `secret_rotation.py`, `security/audit.py`, `domain/events.py`, `delivery_jobs.py`) | Design paths (Part C section 1) |
| 7 | 14, closing note; 16 | Modules "not yet in the repository structure"; "RB-1.**3" | All modules are in the design tree; **RB-1.3** |

#### B.16.2 Change log: RB-1.4 to RB-1.5

Accepted by the author on 14 December 2026 during M7 (no GitHub issues were opened; this table is the record).

| CR | Change | Reason | Affected |
| --- | --- | --- | --- |
| CR-05 | NFR-OBS-01 and NFR-OBS-03 move to V1.1 with FR-OPS-04; they are not V1.0 release gates. NFR-OBS-02 (JSON logs) stays in V1.0. NFR-PERF-03 delivery lag is measured from the database (`messages.created_at` to the first attempt) | The gates measure Prometheus metrics, which only FR-OPS-04 (V1.1) provides | NFR-OBS-01, 03; C.11.2 |
| CR-06 | DR-13 moves to V1.1 with FR-OPS-01: V1.0 has no audit hash chain (`audit_events.prev_hash` and `hash` stay NULL), so backups export no checkpoint. The operator guide states that a database superuser can alter audit rows in V1.0 | DR-13 exports the head of a chain that FR-OPS-01 (V1.1) builds | DR-13; C.5.8; traceability |
| CR-07 | NFR-MAIN-03 is met by `docs/adr/README.md`, an index that links the C.10 table and adds ADRs 0015–0017 made during the build, instead of one `docs/adr/NNNN-*.md` file per ADR; the NFR-PERF-04 seeder is `tools/load-tests/seed_attempts.sql`, not `seed_10m.py` | One copy of each ADR to keep current; a psql script is enough to seed | C.10; traceability (NFR-PERF-04, NFR-MAIN-03) |
| CR-08 | C.7.8: the dispatcher skips a tenant whose claim came back empty only when none of its sends are in flight, for 0.25 s instead of 1 s, and an idle pass wakes when a send finishes. A tenant at its endpoint caps is claimed again as soon as a send frees a slot | The first benchmark: a capped tenant was skipped for 1 s, limiting one tenant to about 33 deliveries/s and giving 1.3 s lag at 10 msg/s | C.7.8; `worker/dispatcher.py`; NFR-PERF-03 |
| CR-09 | `delivery_attempts` gains `endpoint_id` (copied from its job at ATTEMPT START; a job never changes endpoint) and the index `(tenant_id, endpoint_id, started_at DESC, id DESC)` (migration 0006). The attempt list runs one fixed query per key (message or endpoint) | Route 31 sorted every attempt of the tenant: 8.4 s at 1M attempts | C.5.3, C.5.6, C.5.7; NFR-PERF-04 |
| CR-10 | The API runs several uvicorn processes (`WEB_CONCURRENCY`, default 4, `WEBHOOK_API_PROCESSES` in `.env`); each has its own pool of up to 15 connections | One process was CPU-bound at about 75 msg/s | C.7.3 deployment; NFR-PERF-01, 02, 05 |
| CR-11 | `lookup.due_tenants()` probes each tenant (earliest claimable job via `delivery_jobs_due`, earliest settleable expired lease via `delivery_jobs_leases`) instead of grouping every due job; same rows and filters (migration 0007); `webhook_lookup` may read `tenants.id` | It grouped every due job on every worker pass: 60–134 ms at 95k–100k due jobs, PostgreSQL 620% CPU under backlog | C.5.4; NFR-PERF-02, 03 |
| CR-12 | V1.1 built in one pass (user decision, 2026-12-16): FR-AUTH-03, 04; FR-SEC-02, 03, 06 (OpenBao), 07; FR-END-06; FR-DEL-06, 07; FR-LOG-04; FR-POR-01 to 03; FR-OPS-01, 04, 05; DR-13; NFR-OBS-01, 03; dashboard. Migration 0008 adds `invitations`, `refresh_tokens` (+ `user_sessions.family_id`), `audit_chain_heads`, `replay_tasks`, `portal_links`, `portal_sessions` and `notices`, nine lookup functions, and `portal` as an audit actor type | The six V1.1 tables of C.5.3 had no DDL; invitations and notices had no table at all | C.5.3, C.5.4 and C.8.6 follow from the code (below); tests written, **not yet run** |
| CR-13 | The portal uses the ordinary `/v1/apps/{app}/...` routes 19–32 with its cookie instead of a separate `/v1/portal/...` mirror: `authorize()` accepts a portal session only when the path names its application, with the portal scopes (endpoints, secrets, messages read, replay) and `X-CSRF-Token` on writes. Only `/v1/portal/session` and `/v1/portal/notices` are portal-specific | One set of routes, one authorization point; a mirror would duplicate 14 routes | C.8.6 "V1.1 routes" |
| CR-14 | Fair scheduling (FR-DEL-06) is a fair-share cap per worker: while n tenants have due work, each holds at most ceil(slots / n) send slots; unused share returns at the next pass. Breaker (FR-DEL-07) state lives on the endpoint row (DB-12); a half-open endpoint gets one slot, like a closed 429 gate | Simplest algorithm with a stated fairness property; reuses the gate's single-slot rule | C.5.6, C.7.8 |
| CR-15 | Rate limits (FR-OPS-05) fail open when Valkey is unreachable (logged); per IP 600/min, per key or session 1200/min, sign-in, registration, refresh and portal links 20/min per IP, all configurable | Failing closed would turn a Valkey outage into an API outage | ADR-0004 |
| CR-16 | Access tokens live 15 minutes and refresh tokens 30 days, rotated on every use; logout revokes the whole family. The dashboard keeps both in HttpOnly, Secure, SameSite=Strict cookies on its own server side and proxies API calls (`/api/proxy`), requiring `x-dashboard: 1` on writes | DB-14 replacement (FR-AUTH-03); refresh lifetime was not specified | DB-14, C.8.2 |
| CR-17 | The nine Shoulds as built: the endpoint rate limit (FR-END-04) caps each claim at the limit less attempts started and jobs leased in the last second; the worker's byte bound (FR-DEL-10) is 16 MiB of bodies and may be exceeded by one claim; the endpoint quota (FR-END-07) is a column on `applications` set by `webhooks.cli.admin set-endpoint-quota`; the attempt stream (FR-LOG-05) polls every 2 s and ends after 5 minutes; passkey login uses discoverable credentials with user verification required (FR-AUTH-02) | Mechanisms were not specified | FR-END-04, FR-DEL-10, FR-END-07, FR-LOG-05, FR-AUTH-02 |
| CR-18 | The three Coulds as built: an event type schema (FR-APP-03) is JSON Schema Draft 2020-12 over the message `data`, at most 64 KiB, local `$ref` only, mismatches answered 422 `validation_failed` with `schema_mismatch` details; custom headers (FR-END-08) are at most 20, stored lowercase as one sealed JSON object with context `tenant/endpoint/headers`, shown as `********`, and may not replace `content-type`, `host`, `user-agent`, `webhook-*` or hop-by-hop headers; payload encryption (FR-SEC-05) is a tenant setting (`encrypt_payloads`, owner only) applied to messages sent after it is turned on, each body sealed with its own data key and context `tenant/message/body`, `body_size` staying the plaintext size (migration 0010) | Mechanisms were not specified | FR-APP-03, FR-END-08, FR-SEC-05 |

#### B.16.3 Change log: RB-1.5 to RB-1.6

Accepted by the author on 17 December 2026. Source: a review of every file in the archive "Webhook Platform V1 — Requirements Analysis Report" (earlier drafts of this record, the design, the requirements report, the database design and the planning record). Every requirement ID in those drafts already exists here; what they add are the Won't and V2 items, now to be built.

| CR | Change | Reason | Affected |
| --- | --- | --- | --- |
| CR-19 | V2 scope: 15 functional (B.7.12) and 11 non-functional (section 8, V2 additions) requirements, each with an acceptance criterion or measure, in sprints S0 to S10 (Part C 11.5). Seven Won't rows move to V2; GET-parameter delivery and the auth-disable switch stay Never. Transformations are declarative templates, not user code; billing is metering and plan limits, with no payments (C-01). Two items already designed but never built are scheduled in S1: the OWASP ZAP scan (now NFR-SEC-12) and Toxiproxy in the reliability suite (C.11.2) | Author's decision to build every planned feature | Sections 7, 8, 11, 12, 14; Part C 11.5; planning A.11.4, A.12, A.14.3, A.17 items 3 and 4 |

**Counts after RB-1.6:** 134 requirements (82 functional: 55 Must, 9 Should, 3 Could, 15 V2; 38 non-functional; 14 data rules) and 75 acceptance criteria.

### Sources

- [Standard Webhooks specification](https://raw.githubusercontent.com/standard-webhooks/standard-webhooks/main/spec/standard-webhooks.md)
- [Svix server issues](https://github.com/svix/svix-webhooks/issues)
- [Convoy issues](https://github.com/frain-dev/convoy/issues) and [Convoy troubleshooting](https://www.getconvoy.io/docs/deployment/install-convoy/troubleshooting)
- [Hookdeck Outpost repository](https://github.com/hookdeck/outpost) and [issues](https://github.com/hookdeck/outpost/issues)
- [Hookdeck retry best practices](https://hookdeck.com/docs/outpost/guides/outbound-webhook-retry-best-practices)

---

## Part C — Design

Design baseline DS-1.5 for RB-1.4: structure, database, state machine, UML, API, threat model, ADRs and sign-off.

### C.1 Repository structure

The V1 repository is one monorepo with two runnable processes (`api` and `worker`) built from one backend package; everything not marked is V1.0, `[1.1]` arrives in V1.1, and `[S]` is a Should item. V2 folders (Kubernetes, Terraform, Kafka) are deliberately absent.

```
webhook-platform/
├── README.md                       # pitch, architecture, benchmarks, quick start
├── LICENSE                         # MIT
├── Makefile                        # dev, test, lint, typecheck, security, bench
├── docker-compose.yml              # caddy, api, worker, postgres, partitions; profile "test" adds chaos-receiver;
│                                   # [1.1] valkey, openbao, mailpit, prometheus, grafana, frontend
├── docker-compose.test.yml         # CI: ephemeral postgres, toxiproxy
├── .env.example                    # every setting documented, no real secrets
├── .pre-commit-config.yaml         # ruff, mypy, gitleaks
│
├── .github/
│   ├── workflows/
│   │   ├── ci.yml                  # lint, mypy, import-linter, tests, coverage gate, image build
│   │   ├── security.yml            # Semgrep, Bandit, pip-audit, npm audit, Trivy, gitleaks, ZAP
│   │   └── contract.yml            # signatures verified by Python, JS and Go libraries
│   ├── ISSUE_TEMPLATE/change-request.md
│   └── dependabot.yml
│
├── docs/
│   ├── requirements/RB-1.4.md      # current baseline
│   ├── design/
│   │   ├── architecture.md
│   │   ├── database.md
│   │   ├── delivery-state-machine.md
│   │   ├── api-spec.md             # narrative; openapi.json is generated and checked in CI
│   │   ├── threat-model.md         # STRIDE
│   │   └── uml/                    # diagram sources (.puml / .mmd) and rendered .svg
│   ├── adr/
│   │   ├── 0001-postgres-as-queue.md
│   │   ├── 0002-custom-asyncio-workers.md
│   │   ├── 0003-row-level-security.md
│   │   ├── 0004-key-provider-and-envelope-encryption.md
│   │   ├── 0005-fencing-tokens.md
│   │   ├── 0006-retry-classes.md
│   │   ├── 0007-signature-schemes.md
│   │   └── 0008 … 0014             # monolith, exact bytes, lock order, sessions, 429 pause,
│   │                               # soft delete, free hosting (design section 10)
│   ├── asvs-mapping.md
│   ├── benchmarks.md               # every run with its conditions (NFR-PERF-06)
│   ├── operator-guide.md           # backups, key recovery, audit checkpoints (DR-11, 13, 14)
│   └── receiver-guide.md           # verifying signatures, deduplicating on webhook-id
│
├── backend/
│   ├── pyproject.toml              # deps, ruff, mypy strict, pytest, import-linter contracts
│   ├── Dockerfile                  # multi-stage, non-root, read-only filesystem
│   ├── alembic.ini
│   ├── migrations/
│   │   ├── env.py                  # runs as the owner role
│   │   └── versions/               # tables, indexes, RLS policies, grants
│   ├── config/
│   │   └── retry_classes.toml      # FR-DEL-13 configuration table
│   │
│   ├── src/webhooks/
│   │   ├── core/                   # cross-cutting
│   │   │   ├── config.py           # typed settings, fail-fast validation
│   │   │   ├── logging.py          # JSON logs with redaction processor
│   │   │   ├── errors.py
│   │   │   ├── ids.py              # prefixed ULIDs (msg_, ep_, app_)
│   │   │   └── clock.py            # injectable clock for retry tests
│   │   │
│   │   ├── domain/                 # pure Python: no FastAPI, no SQL, no network
│   │   │   ├── delivery_state.py   # job states and allowed transitions (DR-09)
│   │   │   ├── retry_classes.py    # failure → class (FR-DEL-13)
│   │   │   ├── retry_policy.py     # schedules, jitter, Retry-After bounds
│   │   │   ├── subscriptions.py    # filter grammar (FR-END-03)
│   │   │   ├── payload_envelope.py # {type, timestamp, data}
│   │   │   ├── fingerprint.py      # RFC 8785 canonical JSON + SHA-256 (DR-06)
│   │   │   ├── circuit_breaker.py  # [1.1] closed / open / half-open
│   │   │   ├── fairness.py         # [1.1] tenant scheduling algorithm
│   │   │   └── ports.py            # Protocols: a repository per aggregate, UnitOfWork,
│   │   │                           # JobQueue, KeyProvider, Clock, Mailer
│   │   │
│   │   ├── services/               # application layer: one use case per function
│   │   │   ├── tenants.py
│   │   │   ├── auth.py             # register, log in
│   │   │   ├── membership.py       # [1.1] invites and roles
│   │   │   ├── api_keys.py
│   │   │   ├── applications.py
│   │   │   ├── event_types.py
│   │   │   ├── endpoints.py        # includes disable → cancel jobs (FR-END-09)
│   │   │   ├── secrets.py          # create, reveal; [1.1] rotate
│   │   │   ├── ingestion.py        # idempotency, message + jobs in one transaction
│   │   │   ├── delivery.py         # record outcomes with fencing check
│   │   │   ├── logs.py
│   │   │   ├── replay.py
│   │   │   ├── audit.py            # append-only; [1.1] hash chain
│   │   │   ├── portal.py           # [1.1]
│   │   │   └── notifications.py    # [1.1] grouped emails
│   │   │
│   │   ├── db/                     # infrastructure: all SQL lives here
│   │   │   ├── models.py
│   │   │   ├── session.py          # pools; SET LOCAL tenant per transaction
│   │   │   └── repositories/
│   │   │       ├── tenants.py, users.py, sessions.py, memberships.py
│   │   │       ├── api_keys.py, applications.py, event_types.py
│   │   │       ├── endpoints.py, secrets.py, audit.py
│   │   │       ├── messages.py, idempotency.py, attempts.py, maintenance.py
│   │   │       └── jobs.py         # claim (SKIP LOCKED), fencing, lease renewal
│   │   │
│   │   ├── security/               # infrastructure: crypto and network safety
│   │   │   ├── passwords.py        # Argon2id
│   │   │   ├── api_keys.py         # generate, hash, verify
│   │   │   ├── signing.py          # Standard Webhooks v1 HMAC (FR-DEL-01); [1.1] v2a ed25519 (FR-SEC-07)
│   │   │   ├── encryption.py       # AES-256-GCM, nonce, associated data
│   │   │   ├── key_provider/
│   │   │   │   ├── local.py        # master-key file
│   │   │   │   └── openbao.py      # [1.1] Transit engine
│   │   │   ├── ssrf.py             # URL and address validation
│   │   │   ├── http_transport.py   # pinned IP, Host and SNI, no env proxies
│   │   │   ├── redaction.py        # logs and response bodies
│   │   │   ├── tokens.py           # [1.1] access and refresh tokens
│   │   │   ├── portal_tokens.py    # [1.1]
│   │   │   ├── rate_limit.py       # [1.1] token bucket in Valkey
│   │   │   └── webauthn.py         # [S] passkeys
│   │   │
│   │   ├── integrations/
│   │   │   ├── mailer.py           # [1.1] SMTP
│   │   │   └── valkey.py           # [1.1]
│   │   │
│   │   ├── observability/
│   │   │   ├── health.py           # per-process readiness checks
│   │   │   └── metrics.py          # [1.1] bounded-label Prometheus metrics
│   │   │
│   │   ├── api/                    # entry point 1: FastAPI process
│   │   │   ├── main.py
│   │   │   ├── dependencies.py     # authentication, scopes, tenant context
│   │   │   ├── middleware.py       # request ID, size limit, security headers
│   │   │   ├── errors.py           # one error shape (FR-API-01)
│   │   │   ├── pagination.py       # cursors bound to sort and filter (FR-API-02)
│   │   │   ├── schemas/
│   │   │   └── routes/v1/
│   │   │       ├── auth.py, tenant.py, api_keys.py, applications.py, event_types.py
│   │   │       ├── endpoints.py, messages.py, attempts.py, replay.py, health.py
│   │   │       └── members.py, portal.py, metrics.py   # [1.1]
│   │   │
│   │   ├── worker/                 # entry point 2: delivery process
│   │   │   ├── main.py             # signals, graceful shutdown (NFR-REL-04)
│   │   │   ├── dispatcher.py       # claim loop, in-flight count and byte bounds
│   │   │   ├── sender.py           # sign, send, classify the result
│   │   │   ├── dispatch_gate.py    # 429 gate (FR-DEL-12)
│   │   │   ├── lease_renewer.py    # no reaper: the claim takes over expired leases (DB-06)
│   │   │   └── maintenance.py      # idempotency purge, retention, secret expiry, replay tasks
│   │   │
│   │   └── cli/
│   │       └── admin.py            # create tenant, maintain-partitions (DB-19), export audit checkpoint;
│   │                               # [S] verify chain
│   │
│   └── tests/
│       ├── conftest.py             # Testcontainers PostgreSQL, fake clock
│       ├── unit/                   # domain/ and security/
│       ├── integration/            # API + database + worker
│       ├── security/               # cross-tenant, SSRF bypasses, replay, auth bypass,
│       │                           # log redaction; [1.1] token reuse, portal scope, CSRF
│       ├── reliability/            # no loss, fencing, no transaction during HTTP;
│       │                           # [1.1] noisy neighbour
│       ├── contract/               # official Standard Webhooks libraries
│       └── fuzz/                   # Schemathesis against openapi.json
│
├── frontend/                       # [1.1] Next.js thin client
│   └── src/
│       ├── app/(auth)/, app/(dashboard)/, app/(portal)/
│       └── lib/api/                # client generated from openapi.json
│
├── tools/
│   ├── chaos-receiver/             # test endpoint: ok, slow, 4xx, 5xx, 410, 429 + Retry-After,
│   │                               # redirect, echo; verifies signatures
│   ├── load-tests/                 # k6 scripts, dataset seeders
│   ├── chaos/                      # Toxiproxy config, worker and database kill scripts
│   └── contract/                   # tiny verifiers in JavaScript and Go; v2a verifiers in Python, JS, Go
│
├── infra/
│   ├── caddy/Caddyfile             # TLS, body size limit (FR-ING-05)
│   ├── postgres/                   # init-roles.sh: the roles of C.5.4
│   ├── backup/                     # encrypted pg_dump, off-machine copy, restore test
│   ├── monitoring/                 # [1.1] prometheus.yml, Grafana dashboards
│   └── openbao/                    # [1.1] dev config, least-privilege policies
│
└── scripts/
    ├── dev-setup.sh
    └── seed.py                     # demo tenant, applications, endpoints
```

### C.2 Changes from the planning-phase structure

Fourteen changes bring the planning-phase tree in line with RB-1.3: V2 folders removed, modules added for requirements written after the tree, and a few names corrected.

| Change | Reason | Requirement |
| --- | --- | --- |
| Removed `infra/k8s/`, `infra/terraform/`, `release.yml`, `tracing.py` | V2 scope; empty folders invite scope creep | Section 11 (Won't) |
| `delivery/` renamed `worker/` | The folder is a process entry point; "delivery" stays the name of a service | C-05 |
| Added `services/` for tenants, auth, keys, applications, event types, logs, audit, portal, notifications | Traceability matrix named them; the planning tree lacked them | Section 14 |
| Added `domain/retry_classes.py`, `subscriptions.py`, `fingerprint.py`, `payload_envelope.py`, `ports.py` | Pure rules introduced by RB-1.1 and RB-1.2 | FR-DEL-13, FR-END-03, DR-06, FR-ING-06 |
| `domain/circuit_breaker.py` and `fairness.py` moved out of the worker | Breaker states and fairness are rules, testable without a network | FR-DEL-06, FR-DEL-07 |
| Added `config/retry_classes.toml` | Retry classes live in one configuration table | FR-DEL-13 |
| Added `repositories/idempotency.py` | Idempotency records are their own table | DR-06 |
| Added `security/key_provider/` (local, OpenBao) and `encryption.py` | Key-provider interface; OpenBao only in V1.1 | FR-SEC-06, NFR-SEC-04 |
| Added `security/http_transport.py` and `redaction.py` | Pinned-IP connections; redaction of logs and bodies | FR-END-02, FR-LOG-02, FR-OPS-07 |
| Added `worker/dispatch_gate.py`, `lease_renewer.py`, `maintenance.py` | 429 gate, lease renewal, purges and replay tasks | FR-DEL-05, FR-DEL-12, DR-06, DR-08 |
| Added `api/errors.py` and `pagination.py` | One error shape; bound cursors | FR-API-01, FR-API-02 |
| Added `infra/caddy/`, `infra/postgres/`, `infra/backup/` | Proxy size limit; separate database roles; off-machine backups | FR-ING-05, NFR-SEC-03, DR-11 |
| Added `tests/contract/`, `tools/contract/`, `contract.yml` | Signatures checked against official libraries | NFR-COMP-01 |
| Added `docs/design/uml/`, ADRs 0005–0007, `operator-guide.md`, `receiver-guide.md` | Design artifacts; decisions D1, D2 and fencing; operator and receiver duties | NFR-MAIN-03, DR-13, DR-14, A-02, A-03 |

### C.3 Module boundaries and import rules

Layers are closed and dependencies point inward: entry points call services, services call the domain, and infrastructure implements the domain's ports; import-linter fails CI when any import breaks these rules.

*Figure: Layers and dependency direction · 4 layers plus core*

```mermaid
flowchart TB
  subgraph EP["Entry points: composition root"]
    api["api/ (FastAPI)"]
    worker["worker/ (delivery)"]
    cli["cli/ (admin)"]
  end
  services["services/: one use case per function"]
  domain["domain/: pure rules and ports (Protocols)"]
  subgraph INF["Infrastructure: adapters implementing the ports"]
    db["db/"]
    security["security/"]
    integrations["integrations/"]
    obs["observability/"]
  end
  core["core/: config, logging, errors, ids, clock"]
  api --> services
  worker --> services
  cli --> services
  services --> domain
  db -. implements .-> domain
  security -. implements .-> domain
  integrations -. implements .-> domain
  EP -- "build and inject" --> INF
  domain --> core
  services --> core
```

Entry points are the composition root: they build the infrastructure objects and pass them to services, so services never import `db/` or `security/` directly.

**Import contracts enforced in CI**

| Contract | Rule |
| --- | --- |
| Layers | `api` and `worker` and `cli` → `services` → `domain`; no layer imports a layer above it |
| Pure domain | `domain` imports only the standard library and `core`; no FastAPI, SQLAlchemy, HTTPX or cryptography |
| No shortcuts | `api` and `worker` may not import `db.repositories` (they go through `services`) |
| Independent entry points | `api` and `worker` never import each other |
| Contained crypto | Only `security` imports the `cryptography` and `argon2` packages |
| Contained network | Only `security.http_transport` creates outbound HTTP clients |

**Module ownership.** Each table has one owning repository module, and only that module's service writes it, with one table split by responsibility. On `endpoints`, *configuration* (URL, filters, user enable and disable) belongs to `services/endpoints.py`; *operational state* (the 429 gate, `last_success_at`, `last_claimed_at`, the V1.1 breaker, and the automatic disable on 410) belongs to `services/delivery.py` through `JobQueue.claim` and `JobQueue.record`, inside the same transaction as the job it concerns. The worker role's column grants (DB-16) enforce that split in the database. In V2 these owners become the service boundaries.

**Ports and wiring.** Services depend only on the Protocols in `domain/ports.py`; SQLAlchemy and security modules implement them, and each entry point builds the concrete objects once and passes them in (constructor injection, no framework). Repositories are shaped by use cases, not generic CRUD:

| Port | Key operations | Implemented by |
| --- | --- | --- |
| `UnitOfWork` | `begin(tenant_id)` sets the tenant context; commit, rollback | `db/session.py` |
| `TenantRepository` | `get`, `add`, `update_settings`, `request_deletion`, `list_deleting`, `mark_deleted` | `db/repositories/tenants.py` |
| `UserRepository` | `get_by_email`, `add` | `db/repositories/users.py` |
| `SessionRepository` | `add`, `lookup(token_hash)`, `revoke(token_hash)`, `purge_expired` | `db/repositories/sessions.py` |
| `MembershipRepository` | `list_for_user(user_id)`, `role_of(user_id)`, `add` | `db/repositories/memberships.py` |
| `ApiKeyRepository` | `lookup(key_id)`, `add`, `revoke`, `touch_last_used` | `db/repositories/api_keys.py` |
| `ApplicationRepository` | `get`, `get_by_external_id`, `add`, `update`, `archive` | `db/repositories/applications.py` |
| `EventTypeRepository` | `get`, `list`, `add`, `archive` | `db/repositories/event_types.py` |
| `EndpointRepository` | `get`, `list_for_fanout(application_id)`, `add`, `update`, `disable_and_cancel_jobs`, `mark_deleted` | `db/repositories/endpoints.py` |
| `SecretRepository` | `active_versions(endpoint_id)`, `add_version`, `expire` | `db/repositories/secrets.py` |
| `IngestionRepository` | `claim_idempotency_key`, `read_idempotency`, `add_message`, `add_jobs` |
| `MaintenanceRepository` | `purge_expired_idempotency`, `purge_retention_batch`, `purge_tenant_batch`, `remove_deleted_resources` | `db/repositories/maintenance.py` | `db/repositories/messages.py`, `idempotency.py` |
| `JobQueue` | `due_tenants`, `claim`, `start_attempt`, `renew`, `record`, `defer` | `db/repositories/jobs.py` |
| `AttemptRepository` | `list_for_job`, `list_for_endpoint` | `db/repositories/attempts.py` |
| `AuditLog` | `append(event)` | `db/repositories/audit.py` |
| `KeyProvider` | `wrap`, `unwrap`, `key_id` | `security/key_provider/` |
| `Clock`, `Mailer` | `now()`; `send(notice)` | `core/clock.py`; `integrations/mailer.py` (V1.1) |

The import contracts therefore allow `db`, `security` and `integrations` to import `domain`, never `services`; unit tests swap every port for an in-memory fake.

### C.4 Design artifacts and their order

Sixteen artifacts were planned in four rounds, the database design and the delivery state machine first because the queue, idempotency, fencing, retries and replay all depend on them. All are complete, and the table records what each one ended up showing: the diagrams are in section 7, the API specification in section 8 and the threat model, with its data-flow diagram, in section 9; section 11 records the sign-off.

| Round | Artifact | What it shows | Where | Drives |
| --- | --- | --- | --- | --- |
| 1 | Database design (ER diagram, tables, indexes, RLS) | 15 V1.0 tables (21 by V1.1), keys, constraints, roles, lookup functions, queue SQL | Section 5 | DR-01 to DR-14, NFR-SEC-03 |
| 1 | State machine diagram | 6 job states, 10 transitions, leases, fencing, cancel, replay | Section 6, 7.9 | DR-09, FR-DEL-03 to 05, FR-END-09 |
| 1 | Package diagram | Entry points, inner layers and adapters, with the import contracts | 7.1 | NFR-MAIN-02 |
| 1 | Component diagram | Tunnel, Caddy, API, worker, PostgreSQL, key provider, receivers | 7.2 | C-05 |
| 2 | API specification | Routes, schemas, auth, errors, pagination, idempotency, outbound contract | Section 8 | FR-API-01 to 03, FR-ING |
| 2 | Sequence diagrams | Send a message; delivery with lease takeover; 429 pause and probe; secret rotation (V1.1) | 7.10 | UC-05, UC-06, FR-DEL-12, UC-09 |
| 2 | Activity diagram | Worker loop: claim, unwrap, attempt start, address check, send, record | 7.8 | FR-DEL-01 to 14 |
| 2 | Communication diagram | One delivery after the claim, as numbered messages between objects | 7.11 | UC-06 |
| 2 | Interaction overview diagram | How ingestion, claim, takeover, 429 and retry interactions chain | 7.12 | UC-05 to UC-07, UC-11 |
| 3 | Deployment diagram | Docker Compose services, laptop, outbound tunnel, backups | 7.3 | NFR-PORT-01, C-01 |
| 3 | STRIDE threat model with data-flow diagram | 4 external parties, 4 processes, 4 stores, 3 trust boundaries; threats T01–T32 | Section 9 | NFR-SEC-01, NFR-SEC-05 |
| 3 | Composite structure diagram | Inside the worker: dispatcher, gate, sender, renewer, maintenance and four ports | 7.5 | FR-DEL-05, FR-DEL-12 |
| 3 | Timing diagram | Lease, renewal, takeover and the 429 pause over time | 7.13 | FR-DEL-05, NFR-REL-05 |
| 4 | Object diagram | One message fanned out to two endpoints, ten seconds after a 429 | 7.4 | FR-ING-04, FR-DEL-12 |
| 4 | Profile diagram | Six project stereotypes: tenantScoped, adapter, port, lookupFunction, fenced, entryPoint | 7.6 | DR-01, C-05 |
| 4 | Use case diagram | Copied from the requirements report (Part B section 10) and kept in sync | 7.7 | UC-01 to UC-12 |

A class diagram of the domain layer remains optional: it is not in the requested list, but interviewers often ask for it, and it can be generated from `domain/` once that code exists. Diagram sources live in `docs/design/uml/` as Mermaid (or PlantUML) so they are versioned with the code.

### C.5 Database design

V1.0 uses 15 PostgreSQL tables (21 by V1.1), all unpartitioned at first; tenant isolation rests on three layers that catch different mistakes (5.4 states what each does and does not stop) — service authorization, composite foreign keys that include `tenant_id`, and row-level security — and the queue relies on leases plus fencing tokens rather than locks held across network calls.

This design merges an AI-assisted draft (ChatGPT, 10 December 2026) with a review that fixed seven gaps in it; the decisions below are final for implementation unless a benchmark or test disproves them.

#### C.5.1 Key decisions

| ID | Decision | Why | Requirement |
| --- | --- | --- | --- |
| DB-01 | Public IDs are a prefix plus a 26-character Crockford ULID (`msg_01J…`), stored as `text` with a CHECK on the pattern | Sortable, unguessable, no `.` | DR-02 |
| DB-02 | Event types must be registered; unknown types get 422 `unknown_event_type` (checked in the service, no foreign key, so types can be archived) | A typo such as `invoice.piad` would otherwise match `invoice.*` subscribers | FR-APP-02, FR-ING-01 |
| DB-03 | The idempotency record is inserted first; an expired key is reclaimed in the same statement with `ON CONFLICT … DO UPDATE … WHERE expires_at < now()` | One atomic step; concurrent duplicates wait on the unique index | DR-06, FR-ING-02 |
| DB-04 | Workers find tenants with due work through a narrow `SECURITY DEFINER` function `due_tenants(limit)` that returns only tenant IDs and due times | No general RLS bypass; input to the fair scheduler | DR-01, FR-DEL-06 |
| DB-05 | The 429 gate is two endpoint columns: `gate_closed_at` (one request at a time until a success) and `gate_not_before` (no request before this time, set from `Retry-After` or 5 s by default). A later 429 can move `gate_not_before` later, never earlier; only a success from an attempt that started at or after `gate_not_before` (the probe) clears both | The gate is shared by every worker and survives crashes; the receiver's requested pause applies to the whole endpoint | FR-DEL-12 |
| DB-06 | No separate reaper: the claim also takes jobs whose lease has expired, closes their open attempt in the same transaction (claim statement 3; statement 2 settles those that may not be sent again), and the new fencing token rejects the old worker's write | One fewer process and one fewer race | FR-DEL-05, NFR-REL-05 |
| DB-07 | The delivery body is built once at ingestion and stored as exact bytes (`body bytea`); retries and replays send those bytes | Re-serialising JSONB with RFC 8785 would alter integers above 2^53 and break "send exactly what was signed" | FR-DEL-01, DR-07 |
| DB-08 | `delivery_attempts` is partitioned by day on `started_at` from the first migration; every other table starts unpartitioned (5.8) | Attempts are by far the largest table, and dropping a day's partition removes it without row-by-row deletes (DR-10) | DR-10 |
| DB-09 | API keys have the form `whk_<key id>_<secret>`; a `SECURITY DEFINER` function `lookup_api_key(key_id)` returns tenant, scopes, hash and revocation for one key | The tenant is unknown until the key is read, and RLS hides keys without tenant context | FR-KEY-01, FR-AUTH-05 |
| DB-10 | Login reads a user's memberships through a second RLS policy keyed on `app.user_id` | Login has a user but no tenant yet | FR-AUTH-01 |
| DB-11 | Fan-out matching runs in Python (`domain/subscriptions.py`) on at most 50 endpoints, then jobs are inserted in the same transaction | One authoritative filter grammar; SQL `LIKE` treats `_` in event types as a wildcard | FR-END-03, FR-ING-04 |
| DB-12 | Breaker state (V1.1) lives on the endpoint row in PostgreSQL, not in Valkey | Shared across workers without adding Valkey to the delivery path | FR-DEL-07 |
| DB-13 | Every claim locks the endpoint rows it draws from (`FOR NO KEY UPDATE SKIP LOCKED`, DB-15) and takes at most `slots = limit − live leases` jobs per endpoint, where the limit is 1 while the gate is closed and `max_in_flight` (default 10) otherwise; endpoints are taken least recently claimed first, so one endpoint's backlog cannot starve the others | Two workers can never both see spare capacity on one endpoint; one mechanism serves the gate and the concurrency limit | FR-DEL-08, FR-DEL-12 |
| DB-14 | V1.0 signs users in with an opaque 256-bit session token sent as a bearer header, stored as a SHA-256 hash in `user_sessions`, valid 1 hour, revoked on logout. V1.1 replaces it with 15-minute access tokens and rotating refresh tokens (FR-AUTH-03) and a cookie for the dashboard | V1.0 has no browser UI, so no cookies and no CSRF surface; tokens are revocable, unlike stateless JWTs | FR-AUTH-01, FR-AUTH-05 |

Added in DS-1.2 (Review 6):

| ID | Decision | Why | Requirement |
| --- | --- | --- | --- |
| DB-15 | One lock order everywhere: endpoints, then jobs, then attempts. CLAIM becomes three statements so each table is locked in its own statement; RECORD locks the endpoint before its fenced job update. Row locks use `FOR NO KEY UPDATE`. Deadlocks, lock timeouts and lost connections are retried up to 3 times | RECORD (job then endpoint) and CLAIM (endpoint then job) could deadlock; within one statement PostgreSQL does not promise which CTE locks first | FR-DEL-05, NFR-REL-05 |
| DB-16 | Least-privilege grants per role, column-level on `endpoints` for the worker, with `USAGE` on schema `lookup` for callers | The worker writes endpoint operational state but must never change a URL, filter or secret | NFR-SEC-03 |

Added in DS-1.4 (Review 8):

| ID | Decision | Why | Requirement |
| --- | --- | --- | --- |
| DB-17 | Deleting a tenant is a request, not a cascade: `DELETE /v1/tenant` (owner) sets `tenants.status = 'deleting'`, revokes the tenant's API keys and disables its endpoints (T9) in one transaction; the worker's maintenance loop then deletes the tenant's rows in batches, children first, and finally clears the tenant's name and sets `status = 'deleted'`. `audit_events` and the tenant row stay as a tombstone, so audit foreign keys remain valid | DR-12 asks for every row except audit entries to go within 7 days; one huge cascade would hold locks and block the queue | DR-12 |

Added in DS-1.5 (Review 9):

| ID | Decision | Why | Requirement |
| --- | --- | --- | --- |
| DB-18 | Every secret version has a `scheme`. `v1` stores the 32-byte HMAC secret; `v2a` stores the 32-byte ed25519 private seed, both encrypted the same way, and also keeps the 32-byte public key in clear. The header carries one signature per active version, so moving an endpoint from `v1` to `v2a` is an ordinary rotation with the 24-hour overlap | One table and one rotation path serve both schemes; the public key is not secret | FR-SEC-02, FR-SEC-07, NFR-SEC-04 |
| DB-19 | Partitions of `delivery_attempts` are created 7 days ahead and dropped after the retention period by the `maintain-partitions` command of `cli/admin.py`, which a Compose service runs hourly under the owner role. There is no default partition | Creating and dropping partitions needs table ownership, and NFR-SEC-03 forbids the API and worker roles owning tables | DR-08, DR-10, NFR-SEC-03 |

No schema decision is left open: Review 9 settled DB-08 by partitioning attempts by day.

#### C.5.2 Entity-relationship diagram

*Figure: ER diagram · V1.0 delivery tables*

```mermaid
erDiagram
  tenants ||--o{ memberships : has
  users ||--o{ memberships : holds
  users ||--o{ user_sessions : "signs in with"
  tenants ||--o{ api_keys : owns
  tenants ||--o{ applications : owns
  tenants ||--o{ event_types : registers
  tenants ||--o{ audit_events : records
  applications ||--o{ endpoints : has
  applications ||--o{ messages : receives
  endpoints ||--o{ endpoint_filters : "subscribes with"
  endpoints ||--o{ endpoint_secrets : "signs with"
  messages ||--o{ delivery_jobs : "fans out to"
  endpoints ||--o{ delivery_jobs : "is target of"
  delivery_jobs ||--o{ delivery_attempts : records
  delivery_jobs |o--o{ delivery_jobs : "replay of"
  messages ||--o| idempotency_records : "created by"
  tenants {
    text id PK
    text status
    boolean response_capture
  }
  users {
    text id PK
    text email UK
    text password_hash
  }
  memberships {
    text tenant_id PK
    text user_id PK
    text role
  }
  user_sessions {
    bigint id PK
    bytea token_hash UK
    timestamptz expires_at
  }
  api_keys {
    text tenant_id PK
    text id PK
    bytea secret_hash
    text_array scopes
  }
  applications {
    text tenant_id PK
    text id PK
    text external_id
    timestamptz archived_at
  }
  event_types {
    text tenant_id PK
    text name PK
    timestamptz archived_at
  }
  endpoints {
    text tenant_id PK
    text id PK
    text url
    boolean enabled
    timestamptz gate_closed_at
    timestamptz gate_not_before
    integer max_in_flight
    timestamptz last_claimed_at
  }
  endpoint_filters {
    text tenant_id PK
    text endpoint_id PK
    text pattern PK
  }
  endpoint_secrets {
    text tenant_id PK
    text endpoint_id PK
    integer version PK
    bytea ciphertext
    timestamptz valid_until
  }
  messages {
    text tenant_id PK
    text id PK
    text event_type
    bytea body
  }
  idempotency_records {
    text tenant_id PK
    text idempotency_key PK
    bytea fingerprint
    timestamptz expires_at
  }
  delivery_jobs {
    text tenant_id PK
    text id PK
    text status
    integer attempt_count
    integer short_failures
    text lease_owner
    bigint fencing_token
  }
  delivery_attempts {
    text tenant_id PK
    text id PK
    integer attempt_number
    bigint fencing_token
    text error_class
  }
  audit_events {
    text tenant_id PK
    bigint id PK
    text action
    bytea hash
  }
```

Replay adds rows to `delivery_jobs` for the same message and endpoint, which is why no unique constraint covers that pair; the idempotency record points at the message it created and expires 24 hours later without touching it.

#### C.5.3 Tables

Fifteen tables serve V1.0; six more arrive with V1.1 and the Should items. Every tenant-owned table has the primary key `(tenant_id, id)` so child tables can reference it with a composite foreign key.

| Table | Release | Owner module | Notes |
| --- | --- | --- | --- |
| `tenants` | V1.0 | services/tenants.py | Global registry, no RLS; column grants limit what each role reads and writes (5.4); a deleted tenant stays as a nameless tombstone (DB-17) |
| `users` | V1.0 | services/auth.py | Global identity; normalised email unique |
| `user_sessions` | V1.0 | services/auth.py | Hashed 1-hour bearer tokens (DB-14); global, no RLS; replaced in V1.1 |
| `memberships` | V1.0 | services/auth.py, membership.py | Owner row only in V1.0; invites and roles in V1.1 |
| `api_keys` | V1.0 | services/api\_keys.py | SHA-256 of the secret part; never the raw key |
| `applications` | V1.0 | services/applications.py | External ID unique per tenant |
| `event_types` | V1.0 | services/event\_types.py | Key `(tenant_id, name)`; `archived_at` instead of delete |
| `endpoints` | V1.0 | services/endpoints.py | Gate, concurrency limit and (V1.1) breaker columns live here |
| `endpoint_filters` | V1.0 | services/endpoints.py | One row per subscription pattern |
| `endpoint_secrets` | V1.0 | services/secrets.py | Encrypted; two rows valid during rotation; scheme `v1`, or `v2a` from V1.1 (DB-18) |
| `messages` | V1.0 | services/ingestion.py | Immutable; exact body bytes |
| `idempotency_records` | V1.0 | services/ingestion.py | 24-hour keys, separate from messages |
| `delivery_jobs` | V1.0 | services/delivery.py | The queue |
| `delivery_attempts` | V1.0 | services/delivery.py | One row per authorized attempt (5.6); partitioned by day (DB-08) |
| `audit_events` | V1.0 | services/audit.py | Insert-only grant; hash columns used from V1.1 |
| `refresh_tokens` | V1.1 | services/auth.py | Token families for reuse detection |
| `portal_links` | V1.1 | services/portal.py | Single-use, 10-minute bearer tokens (hashes only) |
| `portal_sessions` | V1.1 | services/portal.py | 60-minute application-scoped sessions |
| `audit_chain_heads` | V1.1 | services/audit.py | One row per tenant, locked to append |
| `replay_tasks` | V1.1 | services/replay.py | Paged bulk replay with a cursor |
| `passkey_credentials` | Should | services/auth.py | WebAuthn |

The V1.0 delivery tables, as the first migrations will create them:

```sql
CREATE TABLE applications (
  tenant_id    text NOT NULL REFERENCES tenants(id),
  id           text NOT NULL CHECK (id ~ '^app_[0-9A-HJKMNP-TV-Z]{26}$'),
  name         text NOT NULL,
  external_id  text CHECK (external_id !~ '^app_'),   -- never mistaken for an ID (8.6)
  archived_at  timestamptz,                         -- DELETE archives (8.6)
  created_at   timestamptz NOT NULL DEFAULT now(),
  updated_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id)
);
CREATE UNIQUE INDEX applications_external_id_uq
  ON applications (tenant_id, external_id) WHERE external_id IS NOT NULL;

CREATE TABLE event_types (
  tenant_id    text NOT NULL REFERENCES tenants(id),
  name         text NOT NULL CHECK (name ~ '^[a-zA-Z0-9_]+(\.[a-zA-Z0-9_]+)*$'),
  description  text,
  archived_at  timestamptz,
  created_at   timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, name)
);

CREATE TABLE endpoints (
  tenant_id              text NOT NULL,
  id                     text NOT NULL CHECK (id ~ '^ep_[0-9A-HJKMNP-TV-Z]{26}$'),
  application_id         text NOT NULL,
  url                    text NOT NULL,
  description            text CHECK (length(description) <= 255),
  deleted_at             timestamptz,          -- DELETE marks, maintenance removes (8.6)
  enabled                boolean NOT NULL DEFAULT true,
  disabled_reason        text,
  disabled_at            timestamptz,
  last_success_at        timestamptz,
  gate_closed_at         timestamptz,          -- FR-DEL-12: one request at a time until a success
  gate_not_before        timestamptz,          -- FR-DEL-12: no request before this time (Retry-After)
  max_in_flight          integer NOT NULL DEFAULT 10 CHECK (max_in_flight BETWEEN 1 AND 100),
  last_claimed_at        timestamptz,          -- DB-13: claim rotation, least recent first
  breaker_state          text NOT NULL DEFAULT 'closed'
                         CHECK (breaker_state IN ('closed','open','half_open')),   -- V1.1
  consecutive_failures   integer NOT NULL DEFAULT 0,                              -- V1.1
  breaker_open_until     timestamptz,                                             -- V1.1
  created_at             timestamptz NOT NULL DEFAULT now(),
  updated_at             timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, application_id) REFERENCES applications (tenant_id, id)
);

CREATE TABLE endpoint_filters (
  tenant_id    text NOT NULL,
  endpoint_id  text NOT NULL,
  pattern      text NOT NULL CHECK (pattern = '*' OR pattern ~ '^[a-zA-Z0-9_]+(\.[a-zA-Z0-9_]+)*(\.\*)?$'),
  PRIMARY KEY (tenant_id, endpoint_id, pattern),
  FOREIGN KEY (tenant_id, endpoint_id) REFERENCES endpoints (tenant_id, id) ON DELETE CASCADE
);

CREATE TABLE endpoint_secrets (
  tenant_id         text NOT NULL,
  endpoint_id       text NOT NULL,
  version           integer NOT NULL CHECK (version > 0),
  scheme            text NOT NULL DEFAULT 'v1' CHECK (scheme IN ('v1','v2a')),   -- DB-18
  ciphertext        bytea NOT NULL,                -- v1: HMAC secret; v2a: ed25519 private seed
  public_key        bytea,                         -- v2a only: 32 bytes, shown as whpk_
  nonce             bytea NOT NULL CHECK (length(nonce) = 12),
  wrapped_data_key  bytea NOT NULL,
  data_key_id       text NOT NULL,
  valid_from        timestamptz NOT NULL,
  valid_until       timestamptz,
  CHECK ((scheme = 'v2a') = (public_key IS NOT NULL AND length(public_key) = 32)),
  PRIMARY KEY (tenant_id, endpoint_id, version),
  FOREIGN KEY (tenant_id, endpoint_id) REFERENCES endpoints (tenant_id, id) ON DELETE CASCADE
);

CREATE TABLE messages (
  tenant_id       text NOT NULL,
  id              text NOT NULL CHECK (id ~ '^msg_[0-9A-HJKMNP-TV-Z]{26}$'),
  application_id  text NOT NULL,
  event_type      text NOT NULL,
  body            bytea NOT NULL,              -- exact envelope bytes that are signed and sent
  body_size       integer NOT NULL CHECK (body_size BETWEEN 1 AND 262144),
  CHECK (body_size = octet_length(body)),
  created_at      timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, application_id) REFERENCES applications (tenant_id, id)
);

CREATE TABLE idempotency_records (
  tenant_id        text NOT NULL,
  idempotency_key  text NOT NULL CHECK (length(idempotency_key) BETWEEN 1 AND 255),
  fingerprint      bytea NOT NULL CHECK (length(fingerprint) = 32),
  message_id       text NOT NULL,
  response         jsonb NOT NULL,
  created_at       timestamptz NOT NULL DEFAULT now(),
  expires_at       timestamptz NOT NULL,
  PRIMARY KEY (tenant_id, idempotency_key),
  FOREIGN KEY (tenant_id, message_id) REFERENCES messages (tenant_id, id)
    ON DELETE CASCADE DEFERRABLE INITIALLY DEFERRED   -- record is inserted before the message
);

CREATE TABLE delivery_jobs (
  tenant_id         text NOT NULL,
  id                text NOT NULL CHECK (id ~ '^job_[0-9A-HJKMNP-TV-Z]{26}$'),
  message_id        text NOT NULL,
  endpoint_id       text NOT NULL,
  status            text NOT NULL CHECK (status IN
                      ('pending','in_flight','retrying','succeeded','dead','cancelled')),
  retry_class       text CHECK (retry_class IN ('long','short','disable','no_retry')),
  attempt_count     integer NOT NULL DEFAULT 0 CHECK (attempt_count BETWEEN 0 AND 10),  -- authorized attempts (section 5.6)
  short_failures    integer NOT NULL DEFAULT 0,  -- consecutive short-class failures (section 6.2)
  next_attempt_at   timestamptz NOT NULL DEFAULT now(),
  lease_owner       text,
  lease_until       timestamptz,
  fencing_token     bigint NOT NULL DEFAULT 0,
  last_error_class  text,
  cancel_reason     text,
  replay_of_job_id  text,
  created_at        timestamptz NOT NULL DEFAULT now(),
  updated_at        timestamptz NOT NULL DEFAULT now(),
  finished_at       timestamptz,
  PRIMARY KEY (tenant_id, id),
  FOREIGN KEY (tenant_id, message_id)  REFERENCES messages (tenant_id, id),
  FOREIGN KEY (tenant_id, endpoint_id) REFERENCES endpoints (tenant_id, id),
  FOREIGN KEY (tenant_id, replay_of_job_id) REFERENCES delivery_jobs (tenant_id, id) ON DELETE SET NULL (replay_of_job_id),
  CHECK ((lease_owner IS NULL) = (lease_until IS NULL)),
  CHECK ((status = 'in_flight') = (lease_owner IS NOT NULL)),
  CHECK ((status IN ('succeeded','dead','cancelled')) = (finished_at IS NOT NULL))
);

CREATE TABLE delivery_attempts (
  tenant_id         text NOT NULL,
  id                text NOT NULL CHECK (id ~ '^att_[0-9A-HJKMNP-TV-Z]{26}$'),
  job_id            text NOT NULL,
  endpoint_id       text NOT NULL,  -- the job's endpoint, for route 31 (CR-09)
  attempt_number    integer NOT NULL CHECK (attempt_number > 0),
  fencing_token     bigint NOT NULL,
  worker_id         text NOT NULL,
  started_at        timestamptz NOT NULL,
  finished_at       timestamptz,
  status_code       integer,
  latency_ms        integer,
  error_class       text,                       -- dns, connect, tls, timeout, redirect, http,
                                                -- ssrf_blocked, lease_expired
  response_excerpt       text CHECK (octet_length(response_excerpt) <= 4096),
  response_headers_safe  text CHECK (octet_length(response_headers_safe) <= 4096),
  PRIMARY KEY (tenant_id, id, started_at),       -- keys of a partitioned table must include started_at
  FOREIGN KEY (tenant_id, job_id) REFERENCES delivery_jobs (tenant_id, id)
) PARTITION BY RANGE (started_at);               -- one partition per UTC day (DB-08, DB-19)
CREATE INDEX delivery_attempts_job
  ON delivery_attempts (tenant_id, job_id, attempt_number);
CREATE INDEX delivery_attempts_open
  ON delivery_attempts (tenant_id, job_id) WHERE finished_at IS NULL;
CREATE INDEX delivery_attempts_endpoint  -- CR-09
  ON delivery_attempts (tenant_id, endpoint_id, started_at DESC, id DESC);
-- PostgreSQL cannot enforce uniqueness across partitions on columns that leave out started_at,
-- so "one attempt number per job" and "one open attempt per job" (6.3) are kept by the
-- protocol in 5.6 and checked by tests (5.9), not by unique indexes.
```

The identity tables and `audit_events`, which the delivery tables reference:

```sql
CREATE TABLE tenants (                               -- global: no RLS (5.4 column grants)
  id                     text PRIMARY KEY CHECK (id ~ '^ten_[0-9A-HJKMNP-TV-Z]{26}$'),
  name                   text CHECK (length(name) BETWEEN 1 AND 100),
  status                 text NOT NULL DEFAULT 'active'
                         CHECK (status IN ('active','deleting','deleted')),
  response_capture       boolean NOT NULL DEFAULT false,      -- FR-LOG-02, off by default (8.9)
  deletion_requested_at  timestamptz,                         -- DR-12: rows gone within 7 days
  created_at             timestamptz NOT NULL DEFAULT now(),
  CHECK ((status = 'active') = (deletion_requested_at IS NULL)),
  CHECK ((status = 'deleted') = (name IS NULL))               -- tombstone keeps no name
);

CREATE TABLE users (                                 -- global identity: no RLS
  id             text PRIMARY KEY CHECK (id ~ '^usr_[0-9A-HJKMNP-TV-Z]{26}$'),
  email          text NOT NULL CHECK (email = lower(email) AND length(email) <= 254),
  password_hash  text NOT NULL,                      -- Argon2id PHC string, never the password
  created_at     timestamptz NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX users_email_uq ON users (email);   -- email normalised before insert

CREATE TABLE user_sessions (                         -- DB-14; global, read only through lookup functions
  id          bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
  user_id     text NOT NULL REFERENCES users(id) ON DELETE CASCADE,
  token_hash  bytea NOT NULL UNIQUE CHECK (length(token_hash) = 32),   -- SHA-256 of the token
  created_at  timestamptz NOT NULL DEFAULT now(),
  expires_at  timestamptz NOT NULL,
  revoked_at  timestamptz
);

CREATE TABLE memberships (                           -- RLS: tenant_isolation and own_memberships (DB-10)
  tenant_id   text NOT NULL REFERENCES tenants(id),
  user_id     text NOT NULL REFERENCES users(id),
  role        text NOT NULL CHECK (role IN ('owner','admin','developer','viewer')),
  created_at  timestamptz NOT NULL DEFAULT now(),
  PRIMARY KEY (tenant_id, user_id)
);

CREATE TABLE api_keys (                              -- token: whk_<key id>_<secret> (DB-09)
  tenant_id     text NOT NULL REFERENCES tenants(id),
  id            text NOT NULL CHECK (id ~ '^key_[0-9A-HJKMNP-TV-Z]{26}$'),
  name          text NOT NULL CHECK (length(name) BETWEEN 1 AND 100),
  secret_hash   bytea NOT NULL CHECK (length(secret_hash) = 32),       -- SHA-256 of the secret part
  scopes        text[] NOT NULL CHECK (cardinality(scopes) > 0 AND scopes <@ ARRAY[
                  'applications:read','applications:write','event_types:read','event_types:write',
                  'endpoints:read','endpoints:write','secrets:reveal','messages:read',
                  'messages:write','replay:write','portal:write']::text[]),
  created_by    text NOT NULL REFERENCES users(id),
  created_at    timestamptz NOT NULL DEFAULT now(),
  last_used_at  timestamptz,
  revoked_at    timestamptz,
  PRIMARY KEY (tenant_id, id)
);
CREATE UNIQUE INDEX api_keys_id_uq ON api_keys (id);   -- lookup_api_key() before the tenant is known

CREATE TABLE audit_events (                          -- insert-only for the app roles (T08)
  tenant_id    text NOT NULL REFERENCES tenants(id), -- tenant row is kept as a tombstone (DB-17)
  id           bigint GENERATED ALWAYS AS IDENTITY,
  occurred_at  timestamptz NOT NULL DEFAULT now(),
  actor_type   text NOT NULL CHECK (actor_type IN ('user','api_key','system')),
  actor_id     text,                                 -- usr_ or key_ ID; NULL for the system
  action       text NOT NULL,                        -- e.g. api_key.revoked, endpoint.disabled_by_410
  target_type  text,
  target_id    text,
  request_id   text,
  details      jsonb NOT NULL DEFAULT '{}',          -- never secrets or tokens (FR-OPS-07)
  prev_hash    bytea,                                -- V1.1 hash chain (FR-OPS-01)
  hash         bytea,                                -- V1.1
  PRIMARY KEY (tenant_id, id)
);
```

`users` and `user_sessions` hold no tenant data; every other table above except `tenants` gets the RLS policy below. V1.1 invitations add their own table and columns with the `members` routes.

#### C.5.4 Roles, row-level security and lookup functions

Seven database roles separate who sets up the server, who can change the schema and who runs queries; neither application role can bypass RLS or owns a table (NFR-SEC-03).

| Role | Login | Used by | Privileges (DB-16) |
| --- | --- | --- | --- |
| `webhook_bootstrap` | Yes | `infra/postgres/init-roles.sh` only (CR-22, ADR-0032) | The superuser PostgreSQL is initialised with. Creates the other roles; its password is given to no other service |
| `webhook_owner` | Migrations, partition maintenance, backup and restore only | Alembic; `maintain-partitions` (DB-19); `infra/backup/` | A plain role: no `SUPERUSER`, `BYPASSRLS` or `CREATEROLE`; `CREATEDB` for restores; member of `webhook_lookup`; may `SET ROLE webhook_backup`. Owns the database, schemas `public` and `lookup` and every table; the only role with `CREATE` on either schema |
| `webhook_app` | Yes | API process | `USAGE` on `public` and `lookup`. SELECT, INSERT, UPDATE, DELETE on tenant tables through RLS, except: INSERT and SELECT only on `audit_events`; INSERT only on `user_sessions`; no SELECT on `api_keys.secret_hash`. SELECT and INSERT on `users`. On `tenants`: INSERT (registration), SELECT, and UPDATE of `name`, `response_capture`, `status` and `deletion_requested_at` only. EXECUTE on `lookup_api_key`, `lookup_session`, `revoke_session`, `lookup_portal_link` |
| `webhook_worker` | Yes | Worker process | `USAGE` on `public` and `lookup`. SELECT, INSERT, UPDATE on `delivery_jobs` and `delivery_attempts`; SELECT on `endpoints`, `endpoint_secrets`, `messages`; column-level UPDATE on `endpoints` (`last_success_at`, `last_claimed_at`, `gate_closed_at`, `gate_not_before`, `enabled`, `disabled_reason`, `disabled_at`, `updated_at`; the V1.1 breaker columns); DELETE on `delivery_attempts`, `delivery_jobs`, `messages`, `idempotency_records`, `endpoint_secrets` for retention and expiry, and on `applications`, `endpoints`, `endpoint_filters` for soft-delete cleanup (8.9); DELETE on `event_types`, `api_keys` and `memberships` for tenant deletion (DB-17); on `tenants`, SELECT (`id`, `status`, `response_capture`, `deletion_requested_at`) and UPDATE (`name`, `status`); INSERT on `audit_events`. EXECUTE on `due_tenants`, `purge_sessions`. No UPDATE on `url`, filters or secrets |
| `webhook_lookup` | No | Owns the lookup functions | `BYPASSRLS`; `USAGE` on `public`; column-level SELECT on exactly the columns the functions read, plus `UPDATE (revoked_at)` and DELETE on `user_sessions` |
| `webhook_backup` | No | `pg_dump --role` in `infra/backup/backup.sh` | `BYPASSRLS` and `pg_read_all_data`: RLS is forced on the owner too, so a dump as the owner would fail. Reads only |
| `webhook_scaler` | Yes, where its password is set | KEDA in `infra/k8s` (CR-24, ADR-0034) | `USAGE` on `lookup` and EXECUTE on `lookup.due_job_count`; no table |

Every tenant-owned table gets the same policy, and every transaction sets the tenant with `set_config('app.tenant_id', :tenant, true)`, which ends with the transaction so it cannot leak through the connection pool:

```sql
ALTER TABLE endpoints ENABLE ROW LEVEL SECURITY;
ALTER TABLE endpoints FORCE ROW LEVEL SECURITY;
CREATE POLICY tenant_isolation ON endpoints
  USING      (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''))
  WITH CHECK (tenant_id = NULLIF(current_setting('app.tenant_id', true), ''));

-- memberships also allows a signed-in user to list their own tenants at login (DB-10)
CREATE POLICY own_memberships ON memberships FOR SELECT
  USING (user_id = NULLIF(current_setting('app.user_id', true), ''));
```

**What RLS guarantees, and what it does not.** `app.tenant_id` is an ordinary setting, not a trusted identity: any session that can run arbitrary SQL can set it to another tenant. RLS therefore protects against *the application's own mistakes* (a query that forgets its tenant filter, a repository bug), and composite foreign keys protect against cross-tenant references. Neither stops an attacker who can run SQL as `webhook_app`, either by SQL injection or with stolen database credentials; that attacker can reach every tenant's rows that role can reach. The design narrows that case instead of claiming to prevent it:

- All SQL goes through SQLAlchemy with bound parameters; a Semgrep rule fails CI on SQL built with string formatting or f-strings.
- The tenant context is set in exactly one place, `UnitOfWork.begin()`, from the authenticated principal, never from a request field.
- `webhook_app` and `webhook_worker` hold only the DML each table needs: no DDL, no ownership, no `BYPASSRLS`, and no direct read of `api_keys` secrets or `user_sessions` (5.4 functions).
- The database port is reachable only from the API and worker containers, and the credentials live only in their environment.
- What such an attacker reads is limited: signing secrets are encrypted under a key that is not in the database, and API keys, sessions and passwords are stored as hashes.

The STRIDE threat model records stolen database credentials and SQL injection as threats that RLS alone does not mitigate.

Narrow functions answer the questions that come before a tenant is known. They run as `webhook_lookup`, a `NOLOGIN` role with `BYPASSRLS` that holds column-level `SELECT` on exactly the columns these functions read (plus `UPDATE (revoked_at)` and `DELETE` on `user_sessions`); nothing else runs as it. Every function is hardened the same way:

- `SECURITY DEFINER`, owned by `webhook_lookup`, created by a migration in a schema `lookup` where only the owner role can create objects.
- `SET search_path = pg_catalog, pg_temp`, with every table schema-qualified (`public.api_keys`), so an object a caller creates can never be picked up; `pg_temp` is named last because otherwise PostgreSQL searches it first.
- `LANGUAGE sql` with bound parameters only: no dynamic SQL and no `EXECUTE`.
- `REVOKE ALL ON FUNCTION … FROM PUBLIC`, then `GRANT EXECUTE` to the one caller role below.
- The first migration runs `REVOKE CREATE ON SCHEMA public FROM PUBLIC`. That is already the default from PostgreSQL 15, but the design states it rather than relying on it.

A migration test reads `pg_proc` and fails if any `SECURITY DEFINER` function has no pinned `search_path` or is executable by `PUBLIC`.

**Schema grants.** The first migration runs `REVOKE ALL ON SCHEMA lookup FROM PUBLIC`, then `GRANT USAGE ON SCHEMA lookup TO webhook_app, webhook_worker`: a role can call a function only with both `USAGE` on its schema and `EXECUTE` on the function. The permission tests in 5.9 connect as `webhook_app` and `webhook_worker` themselves, never as the owner, so a missing grant fails a test rather than production.

| Function | Returns | Caller | Why it is needed |
| --- | --- | --- | --- |
| `lookup_api_key(key_id)` | tenant\_id, secret\_hash, scopes, revoked\_at | `webhook_app` | Authenticate a key before the tenant is known (DB-09); the hash is compared in constant time in Python |
| `lookup_session(token_hash)` | user\_id, expires\_at, revoked\_at | `webhook_app` | Authenticate a V1.0 session (DB-14) without letting the app read other sessions |
| `revoke_session(token_hash)` | whether a session was revoked | `webhook_app` | Log out |
| `purge_sessions()` | rows deleted | `webhook_worker` | Delete sessions expired for more than a day, in batches |
| `due_tenants(max_tenants)` | tenant\_id, earliest due time | `webhook_worker` | Find tenants with claimable work without reading their jobs (DB-04) |
| `lookup_portal_link(token_hash)` | tenant\_id, application\_id, expiry, redeemed, revoked | `webhook_app` | Redeem a portal link before the tenant is known (V1.1) |

`due_tenants()` applies the same endpoint filters as the claim, so a tenant whose only due work sits behind a 429 pause or an open breaker is not returned. *(CR-11: migration 0007 keeps these filters and results but probes each tenant through `delivery_jobs_due` and `delivery_jobs_leases` with `LIMIT 1`, instead of grouping every due job; the text below is the original form. CR-27: migration 0022 keeps them too, but settles a tenant without a usable endpoint from its endpoints alone.)*

```sql
CREATE FUNCTION lookup.due_tenants(max_tenants integer)
RETURNS TABLE (tenant_id text, due_at timestamptz)
LANGUAGE sql STABLE SECURITY DEFINER
SET search_path = pg_catalog, pg_temp
AS $$
  SELECT j.tenant_id, min(j.next_attempt_at) AS due_at
  FROM public.delivery_jobs j
  JOIN public.endpoints e ON e.tenant_id = j.tenant_id AND e.id = j.endpoint_id
  WHERE (    e.enabled                                                       -- claimable work
         AND (e.gate_not_before IS NULL OR e.gate_not_before <= now())         -- 429 pause
         AND (e.breaker_open_until IS NULL OR e.breaker_open_until <= now())   -- V1.1 breaker
         AND (   (j.status IN ('pending','retrying') AND j.next_attempt_at <= now())
              OR (j.status = 'in_flight' AND j.lease_until < now() AND j.attempt_count < 10)))
     OR (    j.status = 'in_flight' AND j.lease_until < now()                -- work to settle
         AND (j.attempt_count >= 10 OR NOT e.enabled))
  GROUP BY j.tenant_id
  ORDER BY due_at
  LIMIT max_tenants
$$;
REVOKE ALL ON FUNCTION lookup.due_tenants(integer) FROM PUBLIC;
GRANT EXECUTE ON FUNCTION lookup.due_tenants(integer) TO webhook_worker;
```

A tenant whose endpoints are merely full (every slot leased) can still be returned; the claim then takes nothing, and the dispatcher skips that tenant for one second.

**V1.0 sign-in (DB-14).** `user_sessions` holds `id`, `user_id`, `token_hash`, `created_at`, `expires_at` and `revoked_at`. The raw token exists only in the login response and the client's `Authorization` header: the table stores its SHA-256 hash, and log redaction drops that header. `webhook_app` may only `INSERT` into the table; reads go through `lookup_session`, logout through `revoke_session`, and the worker's maintenance loop calls `purge_sessions`. A session is valid when it is found, not revoked and not expired. The user then picks a tenant, and every later transaction runs with that tenant context and the user's role from `memberships`.

#### C.5.5 Ingestion transaction

One transaction claims the idempotency key, stores the message and creates the jobs; the API returns 202 only after it commits (FR-ING-02 to 04).

```sql
BEGIN;
SELECT set_config('app.tenant_id', :tenant_id, true);

-- 1. Claim the key first. A live key makes this return no row; an expired key is reclaimed.
INSERT INTO idempotency_records (tenant_id, idempotency_key, fingerprint, message_id, response, expires_at)
VALUES (:tenant_id, :key, :fingerprint, :message_id, :response, now() + interval '24 hours')
ON CONFLICT (tenant_id, idempotency_key) DO UPDATE
  SET fingerprint = EXCLUDED.fingerprint, message_id = EXCLUDED.message_id,
      response = EXCLUDED.response, created_at = now(), expires_at = EXCLUDED.expires_at
  WHERE idempotency_records.expires_at < now()
RETURNING message_id;
-- No row: ROLLBACK, read the live record, return its response (same fingerprint) or 409.

-- 2. Store the exact body bytes built once by domain/payload_envelope.py.
INSERT INTO messages (tenant_id, id, application_id, event_type, body, body_size)
VALUES (:tenant_id, :message_id, :application_id, :event_type, :body, :body_size);

-- 3. One job per matching endpoint; matching ran in Python on at most 50 endpoints (DB-11).
INSERT INTO delivery_jobs (tenant_id, id, message_id, endpoint_id, status)
SELECT :tenant_id, j.id, :message_id, j.endpoint_id, 'pending'
FROM unnest(:job_ids::text[], :endpoint_ids::text[]) AS j(id, endpoint_id);

COMMIT;
```

A concurrent request with the same key blocks on the unique index until the first commits, then sees the live record and returns the same answer, so 20 parallel duplicates create one message. Integers above 2^53 lose precision in the RFC 8785 fingerprint, so the API guide tells tenants to send them as strings; the delivered body itself keeps the tenant's exact digits (DB-07).

#### C.5.6 Queue: claim, attempt, renew, record

Each delivery uses four short transactions and no transaction is open while the HTTP request runs (FR-DEL-14). Every write after the claim is guarded by the fencing token.

```sql
-- LOCK ORDER (DB-15): every transaction that locks rows in more than one of these tables
-- takes them as endpoints, then delivery_jobs, then delivery_attempts. Row locks are
-- FOR NO KEY UPDATE, so the KEY SHARE locks of foreign-key checks (job and attempt
-- inserts) never wait on them.

-- CLAIM (one transaction, three statements; tenant chosen from due_tenants())
BEGIN;
SELECT set_config('app.tenant_id', :tenant_id, true);

-- 1. Lock the endpoints this claim may touch, least recently claimed first; skip any held elsewhere
SELECT e.id,
       (e.enabled
        AND (e.gate_not_before IS NULL OR e.gate_not_before <= now())          -- 429 pause
        AND (e.breaker_open_until IS NULL OR e.breaker_open_until <= now()))   -- V1.1 breaker
         AS claimable
FROM endpoints e
WHERE e.tenant_id = :tenant_id
  AND (   (    e.enabled
           AND (e.gate_not_before IS NULL OR e.gate_not_before <= now())
           AND (e.breaker_open_until IS NULL OR e.breaker_open_until <= now())
           AND EXISTS (SELECT 1 FROM delivery_jobs d                           -- work to send
                       WHERE d.tenant_id = e.tenant_id AND d.endpoint_id = e.id
                         AND (   (d.status IN ('pending','retrying') AND d.next_attempt_at <= now())
                              OR (d.status = 'in_flight' AND d.lease_until < now()
                                  AND d.attempt_count < 10))))
       OR EXISTS (SELECT 1 FROM delivery_jobs d                                -- work to settle
                  WHERE d.tenant_id = e.tenant_id AND d.endpoint_id = e.id
                    AND d.status = 'in_flight' AND d.lease_until < now()
                    AND (d.attempt_count >= 10 OR NOT e.enabled)))
ORDER BY e.last_claimed_at NULLS FIRST, e.id
LIMIT :max_endpoints
FOR NO KEY UPDATE OF e SKIP LOCKED;
-- the worker keeps every returned id as :locked, and those with claimable = true as :claimable

-- 2. Settle expired leases that may not be sent again: dead if enabled, cancelled if disabled
WITH settled AS (
  UPDATE delivery_jobs j
  SET status        = CASE WHEN e.enabled THEN 'dead' ELSE 'cancelled' END,
      cancel_reason = CASE WHEN e.enabled THEN NULL ELSE 'endpoint_disabled' END,
      last_error_class = 'lease_expired', lease_owner = NULL, lease_until = NULL,
      fencing_token = j.fencing_token + 1, finished_at = now(), updated_at = now()
  FROM endpoints e
  WHERE e.tenant_id = :tenant_id AND e.id = ANY(:locked)
    AND j.tenant_id = e.tenant_id AND j.endpoint_id = e.id
    AND j.status = 'in_flight' AND j.lease_until < now()
    AND (j.attempt_count >= 10 OR NOT e.enabled)
  RETURNING j.tenant_id, j.id, j.fencing_token - 1 AS old_token
)
UPDATE delivery_attempts a                       -- attempts after jobs: reads settled's rows
SET finished_at = now(), error_class = 'lease_expired'
FROM settled s
WHERE a.tenant_id = s.tenant_id AND a.job_id = s.id
  AND a.fencing_token = s.old_token AND a.finished_at IS NULL;

-- 3. Lease up to `slots` jobs per claimable endpoint, close taken-over attempts, rotate
WITH budget AS (
  SELECT e.tenant_id, e.id AS endpoint_id,
         LEAST(:per_endpoint_cap,
               CASE WHEN e.gate_closed_at IS NOT NULL THEN 1 ELSE e.max_in_flight END
               - (SELECT count(*) FROM delivery_jobs l
                  WHERE l.tenant_id = e.tenant_id AND l.endpoint_id = e.id
                    AND l.status = 'in_flight' AND l.lease_until >= now())) AS slots
  FROM endpoints e
  WHERE e.tenant_id = :tenant_id AND e.id = ANY(:claimable)
),
picked AS (
  SELECT p.tenant_id, p.id, p.fencing_token AS old_token
  FROM budget b
  CROSS JOIN LATERAL (
    SELECT j.tenant_id, j.id, j.fencing_token
    FROM delivery_jobs j
    WHERE j.tenant_id = b.tenant_id AND j.endpoint_id = b.endpoint_id
      AND (   (j.status IN ('pending','retrying') AND j.next_attempt_at <= now())
           OR (j.status = 'in_flight' AND j.lease_until < now() AND j.attempt_count < 10))
    ORDER BY j.next_attempt_at, j.id
    LIMIT GREATEST(b.slots, 0)
    FOR NO KEY UPDATE SKIP LOCKED
  ) p
),
leased AS (
  UPDATE delivery_jobs j
  SET status = 'in_flight', lease_owner = :worker_id,
      lease_until = now() + interval '60 seconds',
      fencing_token = j.fencing_token + 1, updated_at = now()
  FROM picked p
  WHERE j.tenant_id = p.tenant_id AND j.id = p.id
  RETURNING j.id, j.message_id, j.endpoint_id, j.fencing_token, j.attempt_count,
            j.short_failures, p.old_token
),
closed AS (                    -- attempts after jobs: reads leased's rows
  UPDATE delivery_attempts a
  SET finished_at = now(), error_class = 'lease_expired'
  FROM leased l
  WHERE a.tenant_id = :tenant_id AND a.job_id = l.id
    AND a.fencing_token = l.old_token AND a.finished_at IS NULL
),
touched AS (                   -- rotation; these rows were locked in statement 1
  UPDATE endpoints e SET last_claimed_at = now()
  WHERE e.tenant_id = :tenant_id AND e.id = ANY(:locked)
)
SELECT id, message_id, endpoint_id, fencing_token, attempt_count, short_failures FROM leased;
COMMIT;

-- ATTEMPT START (one transaction, after the secret is unwrapped; DNS resolution and the SSRF check run
-- after it, so a DNS failure or a blocked address is recorded on this attempt;
-- the request is sent only after COMMIT, and any error before it rolls back both statements)
BEGIN;
SELECT set_config('app.tenant_id', :tenant_id, true);
UPDATE delivery_jobs SET attempt_count = attempt_count + 1, updated_at = now()
WHERE tenant_id = :tenant_id AND id = :job_id
  AND status = 'in_flight' AND fencing_token = :token AND attempt_count < 10
RETURNING attempt_count;       -- 0 rows: ROLLBACK and do not send (ownership lost)
INSERT INTO delivery_attempts (tenant_id, id, job_id, endpoint_id, attempt_number, fencing_token, worker_id, started_at)
VALUES (:tenant_id, :attempt_id, :job_id, :attempt_count, :token, :worker_id, now())
RETURNING started_at;          -- kept by the worker for the gate rule in RECORD
COMMIT;

-- RENEW (every 20 s while the request runs; 0 rows = ownership lost, see below)
UPDATE delivery_jobs SET lease_until = now() + interval '60 seconds'
WHERE tenant_id = :tenant_id AND id = :job_id AND status = 'in_flight' AND fencing_token = :token;

-- RECORD (one transaction: endpoint, then job, then attempt; the fenced job update alone proves ownership)
BEGIN;
SELECT set_config('app.tenant_id', :tenant_id, true);
SET LOCAL lock_timeout = '5s';

-- 1. Lock the endpoint first. endpoint_id came from the claim and never changes on a job;
--    this read decides nothing about ownership.
SELECT enabled, gate_closed_at, gate_not_before
FROM endpoints
WHERE tenant_id = :tenant_id AND id = :endpoint_id
FOR NO KEY UPDATE;
-- domain/delivery_state.decide(outcome, this row, counters) now picks the new status:
-- any non-2xx result on a disabled endpoint ends cancelled (T8), never retrying.

-- 2. Job, fenced
UPDATE delivery_jobs
SET status = :new_status, retry_class = :retry_class, short_failures = :short_failures,
    next_attempt_at = :next_attempt_at, lease_owner = NULL, lease_until = NULL,
    last_error_class = :error_class, cancel_reason = :cancel_reason,
    finished_at = :finished_at, updated_at = now()
WHERE tenant_id = :tenant_id AND id = :job_id AND status = 'in_flight' AND fencing_token = :token
RETURNING id;
-- 0 rows: ROLLBACK and discard the result; a newer claim owns the job.

-- 3. This worker's attempt
UPDATE delivery_attempts
SET finished_at = now(), status_code = :status_code, latency_ms = :latency_ms,
    error_class = :error_class, response_excerpt = :response_excerpt,
    response_headers_safe = :response_headers_safe
WHERE tenant_id = :tenant_id AND job_id = :job_id
  AND fencing_token = :token AND finished_at IS NULL
  AND started_at = :started_at   -- from ATTEMPT START; prunes to one partition (DB-08)
RETURNING id;                  -- must be exactly 1 row, else ROLLBACK: a job and its attempt close together

-- 4. Endpoint (locked in step 1): exactly one of the following, chosen by the outcome
-- 4a. 2xx: record success; clear the gate only if this attempt was the probe
UPDATE endpoints
SET last_success_at = now(), updated_at = now(),
    gate_closed_at  = CASE WHEN gate_not_before <= :started_at THEN NULL ELSE gate_closed_at  END,
    gate_not_before = CASE WHEN gate_not_before <= :started_at THEN NULL ELSE gate_not_before END
WHERE tenant_id = :tenant_id AND id = :endpoint_id;

-- 4b. 429: close the gate; a later pause can extend an earlier one, never shorten it
UPDATE endpoints
SET gate_closed_at  = COALESCE(gate_closed_at, now()),
    gate_not_before = GREATEST(COALESCE(gate_not_before, now()), now() + :pause),
    updated_at = now()
WHERE tenant_id = :tenant_id AND id = :endpoint_id;

-- 4c. 410 (T8): disable the endpoint, cancel its other waiting jobs (T9), audit the change
UPDATE endpoints
SET enabled = false, disabled_reason = 'gone', disabled_at = now(), updated_at = now()
WHERE tenant_id = :tenant_id AND id = :endpoint_id;
UPDATE delivery_jobs
SET status = 'cancelled', cancel_reason = 'endpoint_disabled', finished_at = now(), updated_at = now()
WHERE tenant_id = :tenant_id AND endpoint_id = :endpoint_id AND status IN ('pending','retrying');
-- plus one audit event, endpoint.disabled_by_410, appended through the AuditLog port

-- V1.1: breaker counters change here for failures that count (FR-DEL-07)
COMMIT;
-- On SQLSTATE 40P01 (deadlock), 55P03 (lock timeout) or a lost connection, the worker rolls back and
-- retries the whole transaction up to 3 times. Retrying is safe because every write is fenced: if an
-- earlier try did commit, the retry's job update finds 0 rows, and the worker confirms its own result
-- by reading its attempt row, which is then finished.
```

**Gate and concurrency (DB-05, DB-13).** Because every claim locks the endpoint rows it draws from, two workers can never both count spare capacity on the same endpoint. A 429 closes the gate and sets `gate_not_before`, and no claim takes work for that endpoint before then. Requests already in flight finish normally, but their results never open the gate: RECORD clears it only for an attempt that started at or after `gate_not_before`, and that can only be the probe. The probe also waits until the older requests have finished, because a closed gate allows one live lease in total. If an older request returns another 429, `gate_not_before` moves later, never earlier; the probe's success then no longer counts, and a new probe follows the new pause. Every time involved comes from the database clock (`now()`), so worker clocks never matter. The default limit of 10 applies from V1.0; making it configurable per endpoint is FR-DEL-08 (Should).

**A failed probe.** If the probe gets a 500 or times out, the gate stays closed but its pause has passed, so at the next claim the endpoint's next due job becomes the new probe, while the failed job waits out its own retry delay. The endpoint stays single-file, one request at a time, until a request succeeds; a 429 starts a new pause instead.

**Endpoint rotation (DB-13).** The claim orders endpoints by `last_claimed_at` and moves every endpoint it locked to the back (claim statement 3), including ones that had no free slot. An endpoint with 10,000 waiting jobs therefore cannot keep a small endpoint of the same tenant waiting behind it: with `max_endpoints = k`, every endpoint with due work is reached within ceil(n / k) claims of its tenant, where n is the number of endpoints with due work. Fairness between tenants remains the V1.1 scheduler's job (FR-DEL-06).

**RECORD integrity.** RECORD succeeds only if the job update and the attempt update each change exactly one row. If the attempt row is missing, the transaction rolls back, the worker logs an invariant violation, and the job stays `in_flight` until its lease expires and another worker takes it over, so the job history and the attempt log can never disagree.

**Lost lease during a request.** If RENEW changes no row, another worker owns the job. The worker stops renewing and skips RECORD, which would fail anyway. It cannot recall a request already on the wire, so the receiver may get that message twice, once from each worker: the at-least-once case the receiver guide covers by deduplicating on `webhook-id`.

**Expired leases.** The claim takes over a job whose lease expired and, in the same statement (claim statement 3), closes the open attempt that carries the previous fencing token, with error class `lease_expired`. The protocol keeps at most one open attempt per job (6.3), so there is never more than one to close. That attempt already counted, so a job that crashes workers repeatedly still reaches dead-letter instead of looping.

**Expired leases that may not be sent again (claim statement 2).** Two kinds of expired lease must never get a new one: a job that has already used its 10th authorized attempt, and a job whose endpoint was disabled while it was in flight. Without the settle statement the first would loop forever, because ATTEMPT START refuses it and its lease keeps expiring, and the second would never be claimed, because the claim reads only enabled endpoints. The settle statement finishes them directly: `dead` when the endpoint is enabled, `cancelled` with `endpoint_disabled` when it is not. It ignores the 429 pause and the breaker, because it sends nothing, and it closes the open attempt as `lease_expired`. `due_tenants()` returns tenants that have such jobs, so they are settled even when nothing else is due.

**Key provider down.** If no data key can be unwrapped, the worker skips ATTEMPT START and releases the job with a guarded update: status becomes `pending` if `attempt_count = 0` and `retrying` otherwise, `next_attempt_at` moves 30 seconds ahead, and `attempt_count` is unchanged (FR-SEC-06). No extra column is needed: before ATTEMPT START a job has made exactly `attempt_count` attempts, so the count alone says which waiting state it came from.

**Authorized attempts.** `attempt_count` counts attempts a worker was authorized to send. ATTEMPT START increments it and inserts the attempt row in one transaction, so the two never disagree, and the request goes out only after that commit. If the worker dies between the commit and the network call, an attempt is counted that the receiver never saw; the next claim closes it as `lease_expired`.

**Trade-off.** Counting authorized attempts keeps the cap absolute: a job never causes more than 10 requests, and a job that kills every worker that touches it still stops. The cost is that repeated crashes in that narrow window can use up the budget with fewer than 10 real requests. That cost is visible, because each such attempt appears in the attempt log as `lease_expired`, and recoverable, because a dead job can be replayed (FR-LOG-03). The retry limit in RB-1.3 is an upper bound, and this keeps it.

**Retry-After parsing (RFC 9110).** The value is either a whole number of seconds or an HTTP date. A date is turned into a delay against the response's own `Date` header when there is one, so a receiver with a wrong clock still gets the pause it meant; otherwise against the database clock. Anything else (negative, fractional, unparseable, repeated) is ignored: the gate uses 5 s and the job keeps its schedule. The result is bounded to 1 s–24 h, so a date in the past gives 1 s. Parsing lives in `domain/retry_policy.py` with table-driven tests.

**One claim path.** Only `JobQueue.claim` moves a job to `in_flight`. Replay creates new `pending` jobs (T1) and leaves sending to the claim, and the maintenance loop deletes and expires data but never sends. A test scans the `db/` package and fails if any other statement sets `status = 'in_flight'`.

#### C.5.7 Indexes

Eleven indexes start the schema; each is kept only if `EXPLAIN (ANALYZE, BUFFERS)` on seeded data shows it is used.

| Index | Serves |
| --- | --- |
| `delivery_jobs (tenant_id, next_attempt_at, id) WHERE status IN ('pending','retrying')` | Claim of due jobs |
| `delivery_jobs (tenant_id, lease_until) WHERE status = 'in_flight'` | Claim of expired leases; gate check |
| `delivery_jobs (next_attempt_at, tenant_id) WHERE status IN ('pending','retrying')` | `due_tenants()` across tenants (no longer used by it after CR-11; drop if EXPLAIN shows no other use) |
| `delivery_jobs (tenant_id, endpoint_id, status, created_at)` | Endpoint log, replay selection, cancel on disable, live-lease count |
| `delivery_jobs (tenant_id, message_id)` | Message detail, replay-to-all original endpoints |
| `delivery_attempts (tenant_id, job_id, attempt_number)` (per partition; not unique, DB-08) | Attempt history |
| `delivery_attempts (tenant_id, job_id) WHERE finished_at IS NULL` (per partition; not unique) | Closing the open attempt on takeover |
| `delivery_attempts (tenant_id, endpoint_id, started_at DESC, id DESC)` (per partition; migration 0006, CR-09) | Endpoint attempt list (route 31) |
| `messages (tenant_id, application_id, created_at DESC, id DESC)` | Message list with bound cursors |
| `idempotency_records (expires_at)` | Purge of expired keys |
| `endpoints (tenant_id, application_id) WHERE enabled` | Fan-out candidates |
| `api_keys (id)` (unique) | `lookup_api_key()` |

#### C.5.8 Retention, partitioning and backups

Attempts expire with their daily partitions. Jobs and messages are deleted afterwards by the worker's maintenance loop, in batches of 5,000 rows per tenant, oldest first, so foreign keys never block. Idempotency records are purged hourly once expired and never cascade to messages.

**Partitioning (DB-08, DB-19).** `delivery_attempts` is partitioned by day on `started_at`, as DR-10 requires. `maintain-partitions` keeps 7 future daily partitions and drops a partition once all of its rows are older than the retention period, which is set per instance (DR-08). A job is deleted only after it finished before the oldest remaining partition begins: every attempt of a job started before the job finished, so its attempts are already gone and the foreign key never blocks. There is no default partition, so an attempt outside every partition makes its ATTEMPT START fail; the worker logs it and its readiness check reports it. Tenant deletion (DB-17) still removes one tenant's attempt rows in batches. The NFR-PERF-04 benchmark seeds one million attempts per day for 30 days and checks claim latency while partitions are dropped.

**Backups (DR-11, DR-14).** `infra/backup/` runs `pg_dump` daily, encrypts it with `age`, copies it to physically separate storage, keeps seven copies, and from V1.1 exports each tenant's latest audit hash alongside (DR-13, deferred with the FR-OPS-01 chain by CR-06). The master key file is backed up separately. A release is blocked until a restore test decrypts a signing secret with the recovered master key.

#### C.5.9 Database tests

| Test | Expected | Requirement |
| --- | --- | --- |
| Query any tenant table with no tenant context | Zero rows | NFR-SEC-03 |
| Tenant A reads, updates or inserts with tenant B's IDs | Zero rows or rejected by RLS | DR-01 |
| Job pointing at another tenant's endpoint | Rejected by composite foreign key | DR-01 |
| Connection reused after tenant A's transaction | Tenant context empty | NFR-SEC-03 |
| `webhook_app` tries `SET row_security = off` or table DDL | Permission denied | NFR-SEC-03 |
| Every `SECURITY DEFINER` function in `pg_proc` | Pinned `search_path`; not executable by `PUBLIC` | NFR-SEC-03 |
| Each lookup function called as its caller role, then as the other role | Succeeds; then permission denied | DB-16 |
| Every statement in 5.5 run as `webhook_app`, every statement in 5.6 as `webhook_worker` | All succeed | DB-16 |
| `webhook_worker` updates `endpoints.url`, a filter or a secret | Permission denied | DB-16 |
| SQL built with string formatting anywhere in `backend/` | Semgrep fails CI | NFR-SEC-03 |
| API key authentication with no tenant context | `lookup_api_key()` returns the tenant; wrong secret rejected in constant time | FR-KEY-01 |
| User with two tenants logs in; then logs out | Both memberships listed; the session token is rejected after logout | FR-AUTH-01 |
| `webhook_app` selects from `user_sessions` | Permission denied; `lookup_session()` returns only the row for the given hash | DB-14 |
| 20 concurrent requests, one idempotency key | One message, one set of jobs | FR-ING-02 |
| Same key after 24 h, record not yet purged | Reclaimed; new message accepted | DR-06 |
| Payload with integer `12345678901234567891` | Receiver gets the same digits; signature verifies | DB-07, FR-DEL-01 |
| Insert a message whose `body_size` differs from its body length | Rejected by CHECK | DB-07 |
| Set a lease owner without a lease expiry | Rejected by CHECK | FR-DEL-05 |
| Two workers claim concurrently | Disjoint jobs | FR-DEL-05 |
| Four workers run CLAIM and RECORD against one endpoint for 1,000 rounds | No deadlock (40P01) and no lock timeout | DB-15 |
| A 410 is recorded while another worker claims the same endpoint | RECORD waits for the claim's endpoint lock, then disables and cancels; no deadlock | DB-15 |
| Deadlock forced inside RECORD | Retried; exactly one result recorded and one attempt closed | DB-15 |
| Connection dropped at RECORD's COMMIT | The retry finds 0 rows; the attempt row shows whether the first try committed; never two results | FR-DEL-05 |
| Worker paused past its lease | Its RENEW and RECORD affect 0 rows; job keeps the newer result; its attempt closed as `lease_expired` | FR-DEL-05 |
| Failure injected between the two ATTEMPT START statements | Both rolled back; `attempt_count` unchanged; nothing sent | FR-DEL-05 |
| RECORD when the attempt row is missing | Whole transaction rolled back; job stays `in_flight` until takeover | FR-DEL-05 |
| User disables the endpoint while a RECORD for a timeout waits on its lock | Job ends `cancelled`, not `retrying` | FR-END-09 |
| Four workers, one endpoint with limit 10, 100 due jobs | Never more than 10 live leases on that endpoint | DB-13 |
| `max_endpoints = 2`; endpoints A and B with 10,000 jobs each, C with 50 | C claimed within two claims of the tenant | DB-13 |
| 429 with `Retry-After: 120` | No request to that endpoint for 120 s, then exactly one probe; others start after its 2xx | FR-DEL-12 |
| Three requests in flight; one gets 429 with `Retry-After: 120`, another gets 200 five seconds later | Gate stays closed; no new request for 120 s | FR-DEL-12 |
| Probe in flight when an older request returns 429 | Pause extended; the probe's 2xx leaves the gate closed; a new probe follows the new pause | FR-DEL-12 |
| Probe gets 500, another job is due | Next job becomes the probe; never two requests at once; the failed job keeps its own retry delay | FR-DEL-12 |
| `Retry-After` as an HTTP date, receiver's `Date` header 10 minutes ahead of ours | Pause equals the date minus the receiver's `Date` | FR-DEL-12 |
| Tenant whose only due jobs sit behind a 429 pause | Not returned by `due_tenants()` | DB-04 |
| Receiver holds the connection 15 s | No open transaction in `pg_stat_activity` | FR-DEL-14 |
| Key provider stopped | Job back to its waiting state, `attempt_count` unchanged | FR-SEC-06 |
| Partition drop and retention batch during load | Claim p95 within target; correct rows removed | DR-08, DR-10 |
| `maintain-partitions` run twice, then with the clock moved past retention | 7 future daily partitions exist; old partitions dropped; the second run changes nothing | DB-19 |
| `webhook_app` or `webhook_worker` creates or drops a partition | Permission denied | DB-19, NFR-SEC-03 |
| After the four-worker, crash and takeover tests: any job with two open attempts or a repeated attempt number | None found | DB-08, 6.3 |
| `v2a` secret version created | Public key stored in clear and returned; private seed stored encrypted and never returned; `v2a` signature verifies with the spec-based verifiers | DB-18, FR-SEC-07 |
| Tenant deletion requested while a job is in flight | API keys refused on the next request; the in-flight job ends `cancelled` or `succeeded`; maintenance removes every row except `audit_events`, and the tenant row keeps no name | DR-12, DB-17 |

### C.6 Delivery state machine

A delivery job moves through six states and ends in exactly one terminal state — `succeeded`, `dead` or `cancelled`; every move after a claim is guarded by the fencing token, so a worker that lost its lease can never change a job (DR-09, FR-DEL-05).

*Figure: Delivery job state machine · 6 states, 10 transitions*

```mermaid
stateDiagram-v2
  direction LR
  [*] --> pending : T1 ingest or replay
  pending --> in_flight : T2 claim
  retrying --> in_flight : T2 claim
  in_flight --> in_flight : T3 takeover of an expired lease
  in_flight --> pending : T4 key provider down, no attempt yet
  in_flight --> retrying : T4 key provider down, attempts made
  in_flight --> succeeded : T5 2xx within 15 s
  in_flight --> retrying : T6 failure, retries remain
  in_flight --> dead : T7 retries exhausted, no-retry class, or settled after attempt 10
  in_flight --> cancelled : T8 410, failure on a disabled endpoint, or settled
  pending --> cancelled : T9 endpoint disabled
  retrying --> cancelled : T9 endpoint disabled
  succeeded --> [*] : T10 terminal
  dead --> [*] : T10 terminal
  cancelled --> [*] : T10 terminal
```

The only way out of `in_flight` other than a result is an expired lease, which the next claim takes over with a higher token. `domain/delivery_state.py` holds this table; any transition not listed raises an error.

#### C.6.1 Transitions

| # | From → To | Trigger | Guard | Effect | Release | Requirement |
| --- | --- | --- | --- | --- | --- | --- |
| T1 | (new) → pending | Message ingested, or replay requested | Endpoint enabled; filter matches (ingestion) or job is in the original fan-out (replay) | Job created; token 0; attempts 0; `replay_of_job_id` set for replays | V1.0 | FR-ING-04, FR-LOG-03 |
| T2 | pending / retrying → in\_flight | Claim | Due; endpoint enabled; past `gate_not_before`; free slot (1 while gated, else `max_in_flight`); breaker allows (V1.1); fair share (V1.1) | Lease 60 s; token + 1 | V1.0 (breaker, fairness V1.1) | FR-DEL-05, 06, 07, 12 |
| T3 | in\_flight → in\_flight | Claim of an expired lease (endpoint enabled, fewer than 10 attempts used) | `lease_until < now()` | Token + 1; previous open attempt closed as `lease_expired` in the same statement | V1.0 | FR-DEL-05, NFR-REL-05 |
| T4 | in\_flight → pending / retrying | Key provider unavailable before the attempt starts | Token matches; no data key cached | `pending` if `attempt_count = 0`, else `retrying`; due in 30 s; attempts unchanged | V1.0 | FR-SEC-06 |
| T5 | in\_flight → succeeded | 2xx within 15 s | Token matches | `finished_at`; endpoint `last_success_at`; gate cleared only if this attempt was the probe (5.6); breaker reset | V1.0 | FR-DEL-02 |
| T6 | in\_flight → retrying | Failure of class long or short | Token matches; retries remain (6.2) | Next due time from 6.2; a 429 closes the gate and sets `gate_not_before` | V1.0 | FR-DEL-03, 12, 13 |
| T7 | in\_flight → dead | Failure | Token matches; retries exhausted, or class no-retry. Also the claim's settle statement: an expired lease after the 10th attempt (no new lease) | `finished_at`; notification queued from V1.1 | V1.0 | FR-DEL-04 |
| T8 | in\_flight → cancelled | 410 (class disable), any failure after the endpoint was disabled, or the claim's settle statement: an expired lease on a disabled endpoint | Token matches | On 410, the endpoint is disabled in the same transaction and every other waiting job of that endpoint takes T9; `cancel_reason` set | V1.0 | FR-DEL-11, FR-END-09 |
| T9 | pending / retrying → cancelled | Endpoint disabled (by a user or by T8) | — | `cancel_reason = endpoint_disabled`; replayable after re-enabling | V1.0 | FR-END-09 |
| T10 | succeeded / dead / cancelled | — | — | None: terminal; replay creates a new job through T1 | V1.0 | DR-07 |

An in-flight attempt on an endpoint that gets disabled is allowed to finish (FR-END-09): a 2xx still ends in `succeeded`, any failure ends in `cancelled` (T8).

#### C.6.2 When retries run out

The two schedules share one job, because a receiver can answer 500 on one attempt and 404 on the next. Two counters decide:

| Counter | Counts | Job becomes `dead` when |
| --- | --- | --- |
| `attempt_count` | Every authorized attempt (5.6); each causes at most one HTTP request | It reaches 10 (the long schedule's length) |
| `short_failures` | Consecutive short-class failures; reset by any other result | It reaches 3 |

The next delay comes from the class of the latest failure: long uses 5 s, 5 min, 30 min, 2 h, 5 h, 10 h, 14 h, 20 h, 24 h indexed by `attempt_count`; short uses 5 min then 55 min indexed by `short_failures`. Each gets up to 20% jitter, and a valid `Retry-After` on 429, 502, 503 or 504 replaces the delay within 1 s–24 h. The `short_failures` column in section 5.3 holds the second counter.

Counting is one-based and the delay is chosen after the failure is recorded:

| Failure just recorded | Long class: next delay | Short class: next delay |
| --- | --- | --- |
| Attempt 1 (or short streak 1) | 5 s | 5 min |
| Attempt 2 (or short streak 2) | 5 min | 55 min |
| Short streak 3 | — | Dead |
| Attempt 3 | 30 min | — |
| Attempt 4 | 2 h | — |
| Attempt 5 | 5 h | — |
| Attempt 6 | 10 h | — |
| Attempt 7 | 14 h | — |
| Attempt 8 | 20 h | — |
| Attempt 9 | 24 h | — |
| Attempt 10 | Dead | Dead |

Any result other than a short-class failure resets `short_failures` to 0, including long-class failures and a deferral (T4).

**Mixed classes.** The long schedule is indexed by `attempt_count`, the job's total authorized attempts, not by how many long-class failures it has had. A job that fails 404, 500, 500 therefore waits 5 min (short streak 1), then 5 min (attempt 2), then 30 min (attempt 3). This is deliberate: backoff keeps growing with the job's age, so switching between failure types can never restart the fast early retries.

#### C.6.3 Invariants

- `status = in_flight` exactly when a lease owner and lease expiry are set; terminal exactly when `finished_at` is set (both are CHECK constraints).
- `fencing_token` only increases, by one per claim.
- `attempt_count` never exceeds 10 and only grows in the ATTEMPT START transaction.
- Every update after a claim includes `fencing_token = :token`; an update affecting zero rows means the worker lost the job and must discard its result.
- A terminal job is never updated; replays and history go to new rows.
- At most one attempt row per job is open (`finished_at IS NULL`) at a time, and attempt numbers do not repeat. Because `delivery_attempts` is partitioned (DB-08), the protocol keeps both, not a unique index: ATTEMPT START increments `attempt_count` on the fenced job row and inserts in the same transaction, and every takeover closes the previous lease's attempt first. Tests check both (5.9).

#### C.6.4 State machine tests

| Test | Expected |
| --- | --- |
| Every pair of states not in 6.1 | `domain/delivery_state.py` raises `InvalidTransition` |
| 10 long failures | `dead` after the 10th attempt; delays match the schedule within jitter |
| 500, 404, 404, 404 | `dead` after the third consecutive 404 |
| 404, 500, 404, 404 | Still retrying after the fourth attempt (streak reset by the 500) |
| 404, 500, 500 | Delays 5 min, 5 min, 30 min (long schedule indexed by total attempts) |
| Worker killed during the request | T3 then T5 or T6 by another worker; one attempt marked `lease_expired` |
| Worker crashes after committing ATTEMPT START for attempt 10, before sending | After lease expiry the job becomes `dead`, its attempt closes as `lease_expired`, and it is never claimed again |
| Endpoint disabled while a job is in flight; that worker then crashes | After lease expiry the job becomes `cancelled` (`endpoint_disabled`) |
| Key provider down at claim | T4; `attempt_count` unchanged |
| Endpoint disabled with jobs waiting and one in flight | Waiting jobs T9; in-flight job T5 on 2xx or T8 on failure |

### C.7 UML diagrams

The thirteen UML diagrams below describe the design (DS-1.5) from different angles. They add no new decisions: every name, state, step and timing comes from sections 1–6, and 7.14 records the check of each diagram against them.

#### C.7.1 Package diagram

*Figure: Package diagram · 3 entry points, 2 inner layers, 4 adapters*

```mermaid
flowchart TB
  subgraph E["«entryPoint» packages"]
    api["api"]
    worker["worker"]
    cli["cli"]
  end
  subgraph I["Inner layers"]
    services["services"]
    domain["domain"]
  end
  subgraph A["«adapter» packages"]
    db["db"]
    security["security"]
    integrations["integrations"]
    observability["observability"]
  end
  core["core"]
  api -->|import| services
  worker -->|import| services
  cli -->|import| services
  services -->|import| domain
  api -. "import: build adapters" .-> A
  worker -. "import: build adapters" .-> A
  cli -. "import: build adapters" .-> A
  db -->|"import (implements ports)"| domain
  security -->|"import (implements ports)"| domain
  integrations -->|"import (implements ports)"| domain
  domain --> core
  A --> core
  api x--x worker
```

The arrows are the import-linter contracts of section 3. Entry points are the only packages that see both services and adapters, because they build the adapters and hand them to the services.

#### C.7.2 Component diagram

*Figure: Component diagram · V1.0 runtime parts and their interfaces*

```mermaid
flowchart LR
  tenant["Tenant app or user"] -->|HTTPS| tunnel["cloudflared"]
  tunnel -->|HTTP| caddy["Caddy: TLS headers, 270,336-byte body limit"]
  caddy -->|"REST /v1"| apiC["API process (FastAPI)"]
  apiC -->|"SQL as webhook_app"| pg[("PostgreSQL 16: data and job queue")]
  workerC["Worker process (asyncio)"] -->|"SQL as webhook_worker"| pg
  apiC -->|"KeyProvider: wrap"| kp["Local key file (V1.0) / OpenBao (V1.1)"]
  workerC -->|"KeyProvider: unwrap"| kp
  workerC -->|"HTTPS POST, signed"| recv["Customer servers"]
```

The API never calls a receiver and the worker never serves a tenant, so the two processes meet only in PostgreSQL. Each uses its own database role.

#### C.7.3 Deployment diagram

*Figure: Deployment diagram · V1.0 on one laptop behind Cloudflare Tunnel*

```mermaid
flowchart TB
  subgraph NET["Internet"]
    tapp["Tenant apps and users"]
    cf["Cloudflare edge"]
    recv["Customer servers"]
    store[("Separate backup storage")]
  end
  subgraph LAP["«device» Laptop: no inbound port open"]
    subgraph DC["«executionEnvironment» Docker Compose network"]
      cfd["cloudflared"]
      caddy["caddy"]
      api["api"]
      worker["worker"]
      pg[("postgres + volume pgdata")]
      bak["backup job: pg_dump, age"]
      parts["partitions: maintain-partitions hourly, owner role"]
      chaos["chaos-receiver (profile test)"]
    end
    key["master key file (mounted read-only)"]
  end
  tapp -->|HTTPS| cf
  cfd -->|"outbound tunnel (dials out)"| cf
  cfd --> caddy --> api
  api --> pg
  worker --> pg
  api -.-> key
  worker -.-> key
  worker -->|"outbound HTTPS, not through the tunnel"| recv
  bak --> pg
  parts --> pg
  bak -->|"encrypted copy"| store
```

No port on the laptop is open to the internet: `cloudflared` dials out to Cloudflare, and the worker's POSTs leave through the laptop's normal outbound connection, not the tunnel.

#### C.7.4 Object diagram

*Figure: Object diagram · one message fanned out to two endpoints, after a 429*

```mermaid
flowchart LR
  msg["msg1 : Message
  event_type = invoice.paid
  created_at = 13:05:00.000"]
  job1["job1 : DeliveryJob
  status = retrying
  attempt_count = 1
  next_attempt_at = 13:07:00.400"]
  job2["job2 : DeliveryJob
  status = succeeded
  attempt_count = 1"]
  ep1["ep1 : Endpoint
  enabled = true
  gate_closed_at = 13:05:00.400
  gate_not_before = 13:07:00.400"]
  ep2["ep2 : Endpoint
  enabled = true
  gate_closed_at = null"]
  a1["att1 : DeliveryAttempt
  status_code = 429
  Retry-After = 120"]
  a2["att2 : DeliveryAttempt
  status_code = 200"]
  msg --- job1
  msg --- job2
  job1 --- ep1
  job2 --- ep2
  job1 --- a1
  job2 --- a2
```

A snapshot ten seconds into one delivery. The two endpoints of one message move independently: `job2` finished while `ep1` was paused, and nothing about `ep1` slows `ep2` down.

#### C.7.5 Composite structure diagram

*Figure: Composite structure diagram · parts and ports of the worker process*

```mermaid
flowchart LR
  subgraph W["Worker process"]
    disp["dispatcher: claim loop, in-flight cap"]
    gate["dispatch_gate: 429 rule"]
    send["sender: sign, send, classify"]
    ren["lease_renewer: every 20 s"]
    maint["maintenance: purges, retention"]
    pJQ(("JobQueue port"))
    pKP(("KeyProvider port"))
    pHT(("HttpTransport port"))
    pCL(("Clock port"))
  end
  disp --> gate
  disp --> send
  send --> ren
  disp --> pJQ
  send --> pJQ
  ren --> pJQ
  maint --> pJQ
  send --> pKP
  send --> pHT
  disp --> pCL
  pJQ ===|jobs| dbA["db adapter: PostgreSQL"]
  pKP ===|keys| kpA["key provider adapter"]
  pHT ===|http| htA["security/http_transport: pinned IP"]
```

The four ports are the worker's only ways in and out. Every part depends on ports from `domain/ports.py`; `jobs`, `http` and `keys` are the adapters the entry point passes in.

#### C.7.6 Profile diagram

*Figure: Profile diagram · 6 stereotypes on 4 UML metaclasses*

```mermaid
classDiagram
  class MClass["Class"] {
    <<metaclass>>
  }
  class MInterface["Interface"] {
    <<metaclass>>
  }
  class MOperation["Operation"] {
    <<metaclass>>
  }
  class MPackage["Package"] {
    <<metaclass>>
  }
  class tenantScoped {
    <<stereotype>>
    tenant_id in primary key
    RLS policy tenant_isolation
  }
  class adapter {
    <<stereotype>>
    implements a port
  }
  class port {
    <<stereotype>>
    Protocol in domain/ports.py
  }
  class lookupFunction {
    <<stereotype>>
    SECURITY DEFINER in schema lookup
    pinned search_path
  }
  class fenced {
    <<stereotype>>
    WHERE fencing_token = token
  }
  class entryPoint {
    <<stereotype>>
    composition root
  }
  tenantScoped --|> MClass : extends
  adapter --|> MClass : extends
  port --|> MInterface : extends
  lookupFunction --|> MOperation : extends
  fenced --|> MOperation : extends
  entryPoint --|> MPackage : extends
```

The stereotypes name rules that tests enforce: `«tenantScoped»` by the RLS tests, `«lookupFunction»` by the `pg_proc` check, `«fenced»` by the stale-worker tests, and `«port»` and `«entryPoint»` by import-linter.

#### C.7.7 Use case diagram

*Figure: Use case diagram · 12 use cases, 7 actors (from RB-1.3 section 10)*

```mermaid
flowchart LR
  TU["👤 Tenant user"]
  TA["⚙ Tenant application"]
  EC["👤 End customer"]
  OP["👤 Platform operator"]
  CS["⚙ Customer server"]
  CL["⏱ Clock"]
  OB["🔑 OpenBao (V1.1 key provider)"]
  subgraph SYS["Webhook platform V1"]
    UC01(["UC-01 Sign in and manage team"])
    UC02(["UC-02 Manage API keys"])
    UC03(["UC-03 Manage applications and event types"])
    UC04(["UC-04 Open customer portal"])
    UC05(["UC-05 Send message"])
    UC06(["UC-06 Deliver signed webhook"])
    UC07(["UC-07 Retry, dead-letter and notify"])
    UC08(["UC-08 Manage endpoints"])
    UC09(["UC-09 Rotate signing secret"])
    UC10(["UC-10 View delivery logs"])
    UC11(["UC-11 Replay failed messages"])
    UC12(["UC-12 Monitor health and audit"])
  end
  TU --- UC01
  TU --- UC02
  TU --- UC03
  TU --- UC08
  TU --- UC09
  TU --- UC10
  TU --- UC11
  TA --- UC03
  TA --- UC04
  TA --- UC05
  EC --- UC04
  EC --- UC08
  EC --- UC09
  EC --- UC10
  EC --- UC11
  OP --- UC12
  CL --- UC06
  CL --- UC07
  UC06 --- CS
  UC07 --- CS
  UC06 --- OB
  UC09 --- OB
  UC05 -. "«include»" .-> UC06
  UC07 -. "«extend» (attempt failed)" .-> UC06
```

Unchanged from the frozen requirements baseline. OpenBao appears because it is the V1.1 key provider; in V1.0 a local key file plays that role.

#### C.7.8 Activity diagram

*Figure: Activity diagram · the worker loop, one tenant per pass*

```mermaid
flowchart TD
  start((start)) --> pick["Pick a tenant from due_tenants()"]
  pick --> claim["CLAIM: lock endpoints, settle, lease"]
  claim --> any{"Jobs leased?"}
  any -- no --> skip["Skip this tenant for 0.25 s, unless it has sends in flight (CR-08)"] --> pick
  any -- yes --> hand["Hand each job to a sender task"]
  hand --> cap{"Below the in-flight cap?"}
  cap -- yes --> pick
  cap -- no --> waitc["Wait for a sender to finish"] --> pick
  hand -.->|per job| unwrap["Unwrap the signing secret"]
  unwrap --> keyok{"Data key available?"}
  keyok -- no --> defer["T4: defer 30 s, attempt not used"] --> e1((end))
  keyok -- yes --> astart["ATTEMPT START"]
  astart --> own{"1 row?"}
  own -- no --> e2((end: ownership lost))
  own -- yes --> resolve["Resolve DNS, SSRF check"]
  resolve --> safe{"Allowed address?"}
  safe -- no --> rec["RECORD"]
  safe -- yes --> post["POST signed body to the checked IP, renew lease every 20 s"]
  post --> renewed{"Lease kept?"}
  renewed -- no --> e3((end: skip RECORD))
  renewed -- yes --> classify["Classify the result"] --> rec
  rec --> e4((end))
```

The dispatcher does not wait for sends: after handing claimed jobs to senders it claims again, up to its in-flight cap. Each exit on the right ends that job's pass without writing a result; ATTEMPT START and RECORD are the only steps that write delivery history. The address is resolved and checked after ATTEMPT START, so a DNS failure or a blocked address becomes a recorded attempt rather than a silent skip.

#### C.7.9 State machine diagram

*Figure: the delivery job state machine drawn in section 6 (6 states; T4 drawn as arrows).*

The same diagram as section 6, now with the key-provider deferral (T4) drawn as arrows rather than only a note. The claim's settle statement adds no new arrow: its two outcomes are the existing in\_flight → dead (T7) and in\_flight → cancelled (T8) edges.

#### C.7.10 Sequence diagrams

Four interactions cover the paths where ordering matters most.

**a. Send a message.**

*Figure: Sequence a · send a message (UC-05)*

```mermaid
sequenceDiagram
  autonumber
  participant App as Tenant app
  participant Caddy
  participant API
  participant PG as PostgreSQL
  App->>Caddy: POST /v1/apps/{app}/messages with Idempotency-Key
  Caddy->>API: forward if body at most 270,336 bytes
  API->>PG: lookup_api_key(key_id)
  PG-->>API: tenant, scopes, hash
  API->>API: verify secret, scope messages:write, build envelope bytes and fingerprint
  API->>PG: BEGIN, set tenant, INSERT idempotency_records ON CONFLICT
  alt new key or expired key
    PG-->>API: message_id
    API->>PG: read enabled endpoints of the application (at most 50)
    API->>API: match filters in Python (DB-11)
    API->>PG: INSERT messages, INSERT delivery_jobs, COMMIT
    API-->>App: 202 id and endpoints_matched
  else live key
    PG-->>API: no row
    API->>PG: ROLLBACK, read the live record
    alt same fingerprint
      API-->>App: 202 stored response, Idempotent-Replayed true
    else different fingerprint
      API-->>App: 409 idempotency_conflict
    end
  end
```

The idempotency insert comes first, so a concurrent duplicate waits on the unique index and then takes the lower branch. Fan-out matching runs in Python before the job insert (DB-11).

**b. Delivery with lease takeover.**

*Figure: Sequence b · delivery with lease takeover (UC-06)*

```mermaid
sequenceDiagram
  autonumber
  participant A as Worker A
  participant B as Worker B
  participant PG as PostgreSQL
  participant R as Receiver
  A->>PG: CLAIM, job leased with token 5
  A->>PG: ATTEMPT START, attempt 3, token 5
  A->>R: POST, webhook-id msg_1
  Note over A: Worker A stalls, RENEW stops
  Note over PG: lease_until passes
  B->>PG: CLAIM takes over the expired lease, token 6, closes attempt 3 as lease_expired (T3)
  B->>PG: ATTEMPT START, attempt 4, token 6
  B->>R: POST, same webhook-id msg_1
  R-->>B: 200
  B->>PG: RECORD with token 6, job succeeded (T5)
  R-->>A: 200, late
  A->>PG: RECORD, endpoint lock, then fenced job update with token 5
  PG-->>A: 0 rows, ROLLBACK, result discarded
  Note over R: duplicate dropped on webhook-id
```

The takeover costs one duplicate POST at most, and the shared `webhook-id` lets the receiver drop it. Worker A's late RECORD locks the endpoint (a read that decides nothing), then its fenced job update finds 0 rows and the whole transaction rolls back, so it changes neither the job nor the endpoint.

**c. 429 pause and probe.**

*Figure: Sequence c · 429 pause and probe (FR-DEL-12)*

```mermaid
sequenceDiagram
  autonumber
  participant A as Worker A
  participant B as Worker B
  participant C as Worker C
  participant PG as PostgreSQL
  participant R as Receiver
  A->>R: POST job1, started t0
  B->>R: POST job2, started t0 + 1 s
  R-->>A: 429, Retry-After 120
  A->>PG: RECORD 4b, gate closed, gate_not_before = t0 + 120 s, job1 retrying
  R-->>B: 200, started before the pause
  B->>PG: RECORD 4a, started_at before gate_not_before, gate stays closed, job2 succeeded
  Note over PG: no claim for this endpoint until gate_not_before
  C->>PG: CLAIM after gate_not_before, 1 slot while the gate is closed
  PG-->>C: job3 leased, it is the probe
  C->>R: POST job3
  R-->>C: 200
  C->>PG: RECORD 4a, started_at at or after gate_not_before, gate cleared
  Note over PG: up to max_in_flight requests again
```

The review-2 race in one picture: B's success arrives during the pause but started before it, so the gate stays closed. Only job3, started after the pause, may clear it.

**d. Rotate a signing secret (V1.1).**

*Figure: Sequence d · rotate a signing secret (UC-09, V1.1)*

```mermaid
sequenceDiagram
  autonumber
  participant U as Tenant user
  participant API
  participant KP as Key provider
  participant PG as PostgreSQL
  participant W as Worker
  participant R as Receiver
  U->>API: POST .../endpoints/{endpoint_id}/secret/rotate
  API->>KP: wrap a new data key
  KP-->>API: wrapped key
  API->>PG: BEGIN, INSERT secret version v+1, SET valid_until of v to now + 24 h, audit event, COMMIT
  API-->>U: 200, new whsec_ secret, shown once
  W->>PG: read active versions v and v+1
  W->>R: POST, webhook-signature carries v1 signature for v and for v+1
  Note over R: install the new secret at any time before v expires
  Note over W,PG: after valid_until only v+1 signs, maintenance destroys v
```

Adding v+1 and setting v's `valid_until` happen in one transaction. The receiver can install the new secret at any point before version v expires, because every POST in that window carries a signature for each valid version.

#### C.7.11 Communication diagram

*Figure: Communication diagram · one delivery after the claim*

```mermaid
flowchart LR
  disp[":Dispatcher"] -->|"1: claim()"| jq[":JobQueue"]
  disp -->|"2: deliver(job)"| snd[":Sender"]
  snd -->|"3: unwrap(secret)"| kp[":KeyProvider"]
  snd -->|"4: start_attempt()"| jq
  snd -->|"5: resolve and check(url)"| ssrf[":SsrfGuard"]
  snd -->|"6: post(signed body)"| ht[":HttpTransport"]
  ht -->|"6.1: HTTPS POST"| rc[":Receiver"]
  ren[":LeaseRenewer"] -->|"*[every 20 s]: renew()"| jq
  snd -->|"7: record(outcome)"| jq
```

The same delivery as sequence 7.10 b, drawn as links between objects. The numbering shows that everything after the claim is driven by one sender, except the renewer's timer.

#### C.7.12 Interaction overview diagram

*Figure: Interaction overview diagram · how the sequence diagrams chain*

```mermaid
flowchart TD
  s((start)) --> refA["ref: Sequence a, send a message"]
  refA --> claim["CLAIM (5.6)"]
  replay["ref: replay, new pending job (T1)"] --> claim
  claim --> key{"Data key available?"}
  key -- no --> t4["T4: back to pending or retrying"] --> claim
  key -- yes --> start["ATTEMPT START, then the request"]
  start --> out{"Outcome"}
  out -- 2xx --> ok((succeeded))
  out -- "429" --> refC["ref: Sequence c, 429 pause and probe"] --> claim
  out -- "failure, retries left" --> retry["T6 retrying"] --> claim
  out -- "retries exhausted or no-retry" --> dead((dead))
  out -- "410, or failure on a disabled endpoint" --> canc((cancelled))
  out -- "lease lost" --> refB["ref: Sequence b, lease takeover"] --> claim
```

Each frame is a sequence diagram or SQL step defined elsewhere. Every path either ends or returns to the claim, which is why the claim is the one place that enforces leases, the gate, rotation and settling.

#### C.7.13 Timing diagram

*Figure: Timing diagram · lease takeover and 429 pause*

```mermaid
gantt
  title Leases and the 429 pause (minutes:seconds from t0)
  dateFormat HH:mm:ss
  axisFormat %M:%S
  section Worker A
  lease, token 5              :a1, 00:00:00, 20s
  renewed lease               :a2, 00:00:20, 60s
  A stalls, no more renewals  :milestone, m1, 00:00:25, 0s
  section Worker B
  takeover claim, token 6     :milestone, m2, 00:01:20, 0s
  lease, token 6              :b1, 00:01:20, 20s
  renewed lease               :b2, 00:01:40, 60s
  section Endpoint gate
  429 recorded                :milestone, m3, 00:01:40, 0s
  pause until gate_not_before :g1, 00:01:40, 120s
  probe in flight             :g2, 00:03:40, 5s
  gate cleared                :milestone, m4, 00:03:45, 0s
```

The two timers that hand work from one owner to another: the lease (60 s, renewed every 20 s) and the 429 pause (120 s here). The lanes match sequences 7.10 b and 7.10 c. Mermaid has no UML timing notation, so this is drawn as a timeline; times are seconds from t0.

#### C.7.14 Review of the diagrams

Each diagram was rendered and checked against the sections it draws on. In this compiled record the diagrams are redrawn in Mermaid; where Mermaid lacks a UML notation (timing, profile, communication, use case, object, composite structure, deployment, activity), the nearest Mermaid form is used with the same content. Four content errors and one design gap were found and fixed; the rest were layout faults (labels crossing lines).

| Diagram | Checked against | Result |
| --- | --- | --- |
| 7.1 Package | Section 3 import contracts | Correct |
| 7.2 Component | Section 1 tree, 5.4 roles | Correct |
| 7.3 Deployment | C-03, 5.8 backups | Correct; three label overlaps fixed |
| 7.4 Object | 5.3 DDL, 5.6 gate rule, 6.2 | Values consistent: a 120 s pause sets both `gate_not_before` and `next_attempt_at` |
| 7.5 Composite structure | Worker modules, 5.6 | Correct |
| 7.6 Profile | Sections 3, 5.4, 5.6 | Footnote named three of the six lookup functions; now names the `lookup` schema |
| 7.7 Use case | RB-1.3 section 10 | Unchanged |
| 7.8 Activity | 5.6, 6.1 | **Two errors.** A join bar made the worker wait for every send before claiming again, which would deliver one tenant at a time; replaced by a per-job end. The address check sat before ATTEMPT START, which exposed a design gap (Review 5, #38) |
| 7.9 State machine | 6.1 | **Error.** T4 appeared only as a note; arrows added |
| 7.10 Sequences a–d | 5.5, 5.6, 5.9 tests | Correct; lifelines now break around notes |
| 7.11 Communication | 7.10 b | Correct; footnote moved off a box |
| 7.12 Interaction overview | 6.1 | **Error.** A 410 led to “Retry or dead” instead of cancelled, and T4 was missing; both fixed |
| 7.13 Timing | 5.6 timings, 6.2 | Durations drawn to scale (20 s renew, 60 s lease, 120 s pause); correct |

### C.8 API specification

This section is the contract the FastAPI code and its generated OpenAPI document must match. It covers every V1.0 route in full and lists the V1.1 routes so V1.0 names leave room for them. Requirement IDs refer to RB-1.4.

#### C.8.1 Conventions

| Topic | Rule | Requirement |
| --- | --- | --- |
| Base path | `https://<host>/v1/...`; the version is in the path, and a breaking change means `/v2` | FR-API-01 |
| Transport | HTTPS only through Caddy; HSTS on; `Cache-Control: no-store` on every API response | FR-END-10 |
| Format | JSON in UTF-8; requests need `Content-Type: application/json` (else 415); field names in `snake_case`; unknown request fields are rejected (422), never ignored | FR-API-01 |
| JSON parsing | Duplicate keys, `NaN` and `Infinity` rejected (422); nesting deeper than 64 levels rejected (422); integers kept exactly and decimals kept as written (parsed as `Decimal`), so the delivered body keeps the sender's digits (DB-07) | FR-ING-06 |
| Size | The envelope built from a message must be at most 262,144 bytes (DR-04), else 413 `payload_too_large`; Caddy rejects request bodies above 270,336 bytes before they reach the API | FR-ING-05 |
| IDs | Prefixed ULIDs created by the platform: `app_`, `ep_`, `msg_`, `job_`, `att_`, `key_`, `usr_`, `ten_` (DB-01); never supplied by the caller | DR-02 |
| Time | RFC 3339 in UTC with a `Z` suffix and millisecond precision, for example `2026-12-10T13:05:09.123Z` | DR-03 |
| Request ID | Every response carries `X-Request-Id` (`req_` + ULID). An incoming `X-Request-Id` is ignored, so clients cannot inject values into logs | NFR-OBS-02 |
| Writes | Create returns 201 with a `Location` header; delete returns 204; actions such as `disable` return 200 with the updated resource | FR-API-03 |
| OpenAPI | Generated by FastAPI, committed as `openapi.json`; CI fails if the generated file differs from the committed one | FR-API-01 |

#### C.8.2 Authentication and authorization

| Credential | Format | Who uses it | Tenant |
| --- | --- | --- | --- |
| API key | `Authorization: Bearer whk_<key id>_<secret>`; the secret is 32 random bytes in base64url | Tenant apps (UC-03, UC-05) | Fixed by the key |
| User session (V1.0) | `Authorization: Bearer whs_<token>`; 32 random bytes in base64url, valid 1 hour (DB-14) | People and the CLI | Chosen per request with `X-Tenant-Id: ten_...`; the caller must be a member |
| Access and refresh tokens (V1.1) | Replace the session token (FR-AUTH-03); the dashboard receives them in cookies | People | As above |
| Portal session (V1.1) | HttpOnly, Secure, SameSite=Strict cookie plus `X-CSRF-Token` on writes | End customers | Fixed to one application |

**Order of checks on every request.** Authenticate; resolve the tenant; check the key's scope or the user's role; set the tenant context (`UnitOfWork.begin`); only then read data (FR-AUTH-05). A resource that does not exist or belongs to another tenant returns 404 `not_found` in both cases, so IDs cannot be probed across tenants.

**API key scopes.** A key carries any of: `applications:read`, `applications:write`, `event_types:read`, `event_types:write`, `endpoints:read`, `endpoints:write`, `secrets:reveal`, `messages:read`, `messages:write`, `replay:write`, and `portal:write` from V1.1. Each `:write` scope includes its `:read` scope. API keys, members and tenant settings can be managed only with a user session, so a leaked key can never create another key or raise its own rights.

**Roles.** In V1.0 every tenant has one member, its owner, who may call every route. V1.1 adds admin, developer and viewer (FR-AUTH-04) and checks each route against the role matrix in RB-1.3 section 6; revealing a secret then needs developer or higher (FR-SEC-03).

**Sign-in errors.** An unknown email and a wrong password give the same 401 `invalid_credentials`, and the API hashes a dummy password for unknown emails so both take the same time.

#### C.8.3 Errors

Every error has one shape (FR-API-01):

```json
{
  "error": {
    "code": "validation_failed",
    "message": "Request body is invalid.",
    "request_id": "req_01JF3Q8V0Z6G2N8M4B7K5C1D9E",
    "details": [
      { "field": "filters[1]", "code": "invalid_filter", "message": "Use an event type, a prefix ending in .*, or *." }
    ]
  }
}
```

| Status | Code | When |
| --- | --- | --- |
| 400 | `bad_request` | Body is not valid JSON |
| 400 | `invalid_cursor` | Cursor was forged, malformed or expired (FR-API-02) |
| 400 | `cursor_mismatch` | A valid cursor used with other filters or sort (FR-API-02) |
| 401 | `unauthenticated` | Missing, malformed, unknown, revoked or expired credential |
| 401 | `invalid_credentials` | Login failed |
| 403 | `forbidden` | Authenticated, but the key lacks the scope, the user lacks the role, or a key called a session-only route |
| 403 | `not_a_member` | `X-Tenant-Id` names a tenant the user does not belong to |
| 404 | `not_found` | No such resource in this tenant |
| 409 | `conflict` | ID, external ID, event type name or email already exists (FR-API-03) |
| 409 | `idempotency_conflict` | Idempotency key reused with a different fingerprint (FR-ING-02) |
| 409 | `quota_exceeded` | The application already has 50 endpoints (FR-ING-04) |
| 409 | `endpoint_disabled` | Replay targets a disabled endpoint (FR-END-09) |
| 413 | `payload_too_large` | Envelope above 262,144 bytes (FR-ING-05) |
| 415 | `unsupported_media_type` | Not `application/json` |
| 422 | `validation_failed` | Field-level errors, listed in `details` |
| 422 | `unknown_event_type` | Event type not registered, or archived (DB-02) |
| 422 | `url_not_allowed` | Endpoint URL fails the FR-END-02 checks; `details` says which |
| 422 | `https_required` | `http` URL outside development mode (FR-END-10) |
| 429 | `rate_limited` | V1.1, with `Retry-After` (FR-OPS-05) |
| 500 | `internal_error` | Unexpected failure; the body never includes a stack trace |
| 503 | `unavailable` | PostgreSQL unreachable; nothing was stored |

#### C.8.4 Pagination

List routes take `limit` (1 to 100, default 50) and `cursor`, and answer `{"data": [...], "next_cursor": "..."}`, with `next_cursor` null on the last page (FR-LOG-06). Lists are newest first, by `(created_at DESC, id DESC)`, matching the indexes in 5.7. A cursor is base64url of `{v, last created_at, last id, hash of the filters and sort}` followed by an HMAC-SHA256 tag under the server's cursor key, so a client cannot forge one (400 `invalid_cursor`), and a cursor used with different filters or sort returns 400 `cursor_mismatch` (FR-API-02). Cursors expire after 24 hours.

#### C.8.5 Idempotency

`POST /v1/apps/{app}/messages` accepts an optional `Idempotency-Key` header of 1 to 255 printable ASCII characters, scoped to the tenant and kept 24 hours (DR-06). Same key and same fingerprint: the stored 202 response comes back with `Idempotent-Replayed: true`. Same key and a different fingerprint: 409 `idempotency_conflict`. Concurrent requests with one key wait on the unique index and then take one of those two paths (5.5). Tenant apps should always send a key; without one, a retried request can create a second message.

#### C.8.6 Routes

`{app}` accepts an application ID (`app_...`) or its external ID; external IDs may not start with `app_`, so the two can never be confused. Auth gives the API key scope; “session” means a user session only.

| # | Method and path | Auth | Success | Notable errors | Release | Requirement |
| --- | --- | --- | --- | --- | --- | --- |
| 1 | `POST /v1/auth/register` | none | 201: user, tenant, session token | 409 email taken; 422 password not 12–128 characters | V1.0 | FR-AUTH-01 |
| 2 | `POST /v1/auth/login` | none | 200: session token, expiry, memberships | 401 `invalid_credentials` | V1.0 | FR-AUTH-01 |
| 3 | `POST /v1/auth/logout` | session | 204 | 401 | V1.0 | DB-14 |
| 4 | `GET /v1/auth/me` | session | 200: user and memberships | 401 | V1.0 | FR-AUTH-01 |
| 5 | `GET /v1/tenant` | session | 200: name, `response_capture`, status | 403 | V1.0 | FR-LOG-02 |
| 6 | `PATCH /v1/tenant` | session (owner) | 200 | 422 | V1.0 | FR-LOG-02 |
| 7 | `POST /v1/api-keys` | session | 201: key shown once | 422 unknown scope | V1.0 | FR-KEY-01 |
| 8 | `GET /v1/api-keys` | session | 200: prefix, scopes, created and last used | — | V1.0 | FR-KEY-02 |
| 9 | `DELETE /v1/api-keys/{key_id}` | session | 204; refused from the next request; audited | 404 | V1.0 | FR-KEY-03 |
| 10 | `POST /v1/apps` | `applications:write` | 201 | 409 external ID exists | V1.0 | FR-APP-01, FR-API-03 |
| 11 | `GET /v1/apps` | `applications:read` | 200 page | 400 cursor | V1.0 | FR-APP-01 |
| 12 | `GET /v1/apps/{app}` | `applications:read` | 200 | 404 | V1.0 | FR-APP-01 |
| 13 | `PATCH /v1/apps/{app}` | `applications:write` | 200 | 409, 422 | V1.0 | FR-APP-01 |
| 14 | `DELETE /v1/apps/{app}` | `applications:write` | 204: archived (below) | 404 | V1.0 | FR-APP-01 |
| 15 | `POST /v1/event-types` | `event_types:write` | 201 | 409, 422 bad name | V1.0 | FR-APP-02 |
| 16 | `GET /v1/event-types` | `event_types:read` | 200 page; `include_archived` | — | V1.0 | FR-APP-02 |
| 17 | `PATCH /v1/event-types/{name}` | `event_types:write` | 200: description only | 404 | V1.0 | FR-APP-02 |
| 18 | `DELETE /v1/event-types/{name}` | `event_types:write` | 204: archived; sending it then gives 422 | 404 | V1.0 | DB-02 |
| 19 | `POST /v1/apps/{app}/endpoints` | `endpoints:write` | 201 | 422 `url_not_allowed`, `https_required`, `unknown_event_type`; 409 `quota_exceeded` | V1.0 | FR-END-01 to 03, 10; FR-SEC-01 |
| 20 | `GET /v1/apps/{app}/endpoints` | `endpoints:read` | 200 page | — | V1.0 | FR-END-01 |
| 21 | `GET /v1/apps/{app}/endpoints/{endpoint_id}` | `endpoints:read` | 200 | 404 | V1.0 | FR-END-01 |
| 22 | `PATCH /v1/apps/{app}/endpoints/{endpoint_id}` | `endpoints:write` | 200; a new URL is checked again | 422 as row 19 | V1.0 | FR-END-01, 02 |
| 23 | `POST /v1/apps/{app}/endpoints/{endpoint_id}/disable` | `endpoints:write` | 200; waiting jobs cancelled (T9) | 404 | V1.0 | FR-END-09 |
| 24 | `POST /v1/apps/{app}/endpoints/{endpoint_id}/enable` | `endpoints:write` | 200; disable fields and 429 gate cleared | 404 | V1.0 | FR-END-01 |
| 25 | `DELETE /v1/apps/{app}/endpoints/{endpoint_id}` | `endpoints:write` | 204: deleted (below) | 404 | V1.0 | FR-END-01 |
| 26 | `GET /v1/apps/{app}/endpoints/{endpoint_id}/secret` | `secrets:reveal` | 200: each active version with its scheme: the `whsec_` secret for `v1`, only the `whpk_` public key for `v2a` (the `whsk_` key is never returned); audited | 404 | V1.0 | FR-SEC-01, 03 |
| 27 | `POST /v1/apps/{app}/messages` | `messages:write` | 202: message ID, matched endpoint count | 409 `idempotency_conflict`; 413; 415; 422 | V1.0 | FR-ING-01 to 06 |
| 28 | `GET /v1/apps/{app}/messages` | `messages:read` | 200 page; filters `event_type`, `status`, `since`, `until`; sizes, not bodies | 400 cursor | V1.0 | FR-LOG-01, 06 |
| 29 | `GET /v1/apps/{app}/messages/{message_id}` | `messages:read` | 200: envelope and one delivery row per endpoint | 404 | V1.0 | FR-LOG-01 |
| 30 | `GET /v1/apps/{app}/messages/{message_id}/attempts` | `messages:read` | 200 page | 404 | V1.0 | FR-LOG-02 |
| 31 | `GET /v1/apps/{app}/endpoints/{endpoint_id}/attempts` | `messages:read` | 200 page; filters `status`, `since` | 404 | V1.0 | FR-LOG-02 |
| 32 | `POST /v1/apps/{app}/messages/{message_id}/replay` | `replay:write` | 202: new job IDs; body `{endpoint_id}` or empty for all original endpoints | 409 `endpoint_disabled`; 422 endpoint never received it | V1.0 | FR-LOG-03 |
| 33 | `GET /healthz`, `GET /readyz` | none | 200; `/readyz` 503 when a dependency is down | — | V1.0 | FR-OPS-03 |
| 34 | `DELETE /v1/tenant` | session (owner) | 202: `deletion_requested_at`; keys revoked, endpoints disabled; audited | 403 not owner | V1.0 | DR-12, DB-17 |

**V1.1 routes, reserved now.** `POST /v1/auth/refresh` (FR-AUTH-03); `GET`, `POST /v1/members/invitations`, `PATCH`, `DELETE /v1/members/{user_id}` (FR-AUTH-04); `POST .../endpoints/{endpoint_id}/secret/rotate` with an optional `{scheme}` that switches between `v1` and `v2a` under the same overlap (FR-SEC-02, FR-SEC-07); `POST .../endpoints/{endpoint_id}/replay` with `{since, statuses}` and `GET /v1/replay-tasks/{task_id}` (FR-LOG-04); `POST /v1/apps/{app}/portal-links`, `DELETE /v1/apps/{app}/portal-sessions`, `GET /portal/redeem` and the cookie-authenticated `/v1/portal/...` mirror of routes 19–32 for one application (FR-POR-01 to 03); `GET /v1/audit-events` (FR-OPS-01); `GET /metrics` on an internal port only, never through Caddy (FR-OPS-04). Passkey routes under `/v1/auth/passkeys` follow as a Should (FR-AUTH-02).

**As built (V1.1, CR-12, CR-13):** the reserved routes exist as listed, plus `GET /v1/members`, `POST /v1/members/invitations/accept`, `DELETE /v1/members/invitations/{invitation_id}`, `GET /v1/portal/session` and `GET /v1/portal/notices`. The portal calls routes 19–32 themselves with its cookie (CR-13). `/metrics` is served by the api process on its own port 8000 and refused by Caddy; the worker serves it on port 9100.

**Deleting.** History must outlive deletion, so neither delete removes rows at once. Deleting an **application** sets `archived_at`: it vanishes from lists and lookups (404), new messages to it get 404, and its endpoints are disabled with their waiting jobs cancelled (T9). Deleting an **endpoint** sets `deleted_at` and disables it the same way; its secret rows are destroyed once no job of the endpoint is in flight. Maintenance removes an archived application or deleted endpoint once retention has removed every job and message that refers to it. The endpoint quota of 50 counts endpoints that are not deleted.

Deleting the **tenant** (route 34) follows DB-17: from the request on, the tenant's API keys fail with 401, its members get 403 `not_a_member` for it because membership checks ignore tenants that are not `active`, and nothing new is delivered; the maintenance loop removes the rows within 7 days (DR-12) and keeps the audit history.

**Message status** (route 28). It is derived from the message's jobs, in this order of precedence: `pending` if any job is pending, retrying or in flight; otherwise `failed` if any job is dead or cancelled; otherwise `succeeded`; `no_endpoints` if it matched none. It is computed, not stored, because messages are immutable (DR-07); the list benchmark (NFR-PERF-04) checks the cost.

#### C.8.7 Representations

```json
// POST /v1/apps/app_01JF.../messages      Idempotency-Key: ord-7781-paid
{ "event_type": "invoice.paid", "data": { "invoice_id": "in_42", "amount": 12999 } }

// 202 Accepted
{ "id": "msg_01JF3Q8V0Z6G2N8M4B7K5C1D9E", "event_type": "invoice.paid",
  "created_at": "2026-12-10T13:05:09.123Z", "endpoints_matched": 2 }

// Endpoint (routes 19–25)
{ "id": "ep_01JF...", "application_id": "app_01JF...", "url": "https://hooks.example.com/billing",
  "description": "Billing service", "filters": ["invoice.*"], "enabled": true,
  "signing": [ { "version": 1, "scheme": "v1", "valid_until": null } ],
  "disabled_reason": null, "disabled_at": null, "last_success_at": "2026-12-10T13:05:10.402Z",
  "throttled_until": null, "created_at": "2026-12-01T08:00:00.000Z", "updated_at": "2026-12-01T08:00:00.000Z" }

// Message in a list (route 28): sizes, never bodies
{ "id": "msg_01JF...", "event_type": "invoice.paid", "created_at": "2026-12-10T13:05:09.123Z",
  "body_size": 98, "status": "pending" }

// Message detail (route 29)
{ "id": "msg_01JF...", "event_type": "invoice.paid", "created_at": "2026-12-10T13:05:09.123Z",
  "body_size": 98, "status": "pending",
  "body": { "type": "invoice.paid", "timestamp": "2026-12-10T13:05:09.123Z", "data": { "invoice_id": "in_42", "amount": 12999 } },
  "deliveries": [ { "endpoint_id": "ep_01JF...", "job_id": "job_01JF...", "status": "retrying",
                    "attempt_count": 1, "next_attempt_at": "2026-12-10T13:07:09.000Z", "last_error_class": "http" } ] }

// Attempt (routes 30–31); response_excerpt is null unless the tenant turned capture on
{ "id": "att_01JF...", "job_id": "job_01JF...", "endpoint_id": "ep_01JF...", "message_id": "msg_01JF...",
  "attempt_number": 1, "started_at": "2026-12-10T13:05:09.410Z", "finished_at": "2026-12-10T13:05:09.902Z",
  "status_code": 429, "latency_ms": 492, "error_class": "http", "response_excerpt": null,
  "response_headers_safe": { "retry-after": "60" } }
```

`throttled_until` exposes `gate_not_before` so a tenant can see why an endpoint is quiet. The secret never appears in an endpoint representation; only route 26 returns it.

#### C.8.8 Outbound webhook contract

This is what a customer server receives, and what `docs/receiver-guide.md` documents.

| Part | Value |
| --- | --- |
| Request | `POST` to the endpoint URL, sent to the IP checked at attempt time with the original Host and SNI; redirects are not followed (FR-DEL-09) |
| Headers | `content-type: application/json`, `webhook-id`, `webhook-timestamp`, `webhook-signature`, `user-agent: WebhookPlatform/1.0`; no cookies, no credentials |
| Body | The stored envelope bytes, unchanged on every retry and replay: `{"type", "timestamp", "data"}` |
| Signature | `v1,` + standard Base64 of HMAC-SHA256 over `{webhook-id}.{webhook-timestamp}.` followed by the body bytes, keyed with the bytes after `whsec_`; one signature per active version, space-separated (FR-DEL-01). From V1.1 a `v2a` version adds `v2a,` + standard Base64 of the pure ed25519 signature over the SHA-256 of `{endpoint id}.{webhook-id}.{webhook-timestamp}.` and the body; receivers verify with the `whpk_` key (FR-SEC-07) |
| Success | Any 2xx within 15 seconds (FR-DEL-02) |
| Platform reads | At most 4 KB of the response body, and only when capture is on; then it closes the connection |

The receiver should verify the signature over the raw body before parsing it; reject a `webhook-timestamp` more than 5 minutes from its own clock, which stops replays of captured requests; deduplicate on `webhook-id`, because delivery is at least once; answer 2xx quickly and work asynchronously; return 410 to unsubscribe and 429 with `Retry-After` to slow the platform down.

#### C.8.9 Schema additions from the API (DS-1.3)

Writing the routes exposed four columns the schema lacked: `tenants.response_capture boolean NOT NULL DEFAULT false` (FR-LOG-02 capture is off by default per tenant), `applications.archived_at`, `endpoints.description` and `endpoints.deleted_at`. The application CHECK on external IDs keeps `{app}` unambiguous. The DDL in 5.3 now includes them; lists and fan-out add `archived_at IS NULL` and `deleted_at IS NULL` to their filters, and the worker role gains `SELECT (response_capture)` on `tenants` and DELETE on `applications`, `endpoints` and `endpoint_filters` for the cleanup above (DB-16).

### C.9 Threat model (STRIDE)

The model covers V1.0 as deployed in 7.3, plus the V1.1 portal where its threats differ. Each threat names the design decision that mitigates it and the test that proves it; what no control removes is listed as residual risk in 9.4.

#### C.9.1 Data flows and trust boundaries

*Figure: Data-flow diagram · 4 external parties, 4 processes, 4 stores, 3 trust boundaries*

```mermaid
flowchart LR
  subgraph EXT["Outside TB1: internet"]
    app["Tenant app"]
    usr["Tenant user"]
    rcv["Customer servers"]
  end
  edge["Cloudflare edge"]
  subgraph LAP["Inside TB2: laptop"]
    caddy(["Caddy"])
    api(["API"])
    wrk(["Worker"])
    bak(["Backup job"])
    key[("Key file")]
    logs[("Logs")]
    subgraph DBZ["Inside TB3: database"]
      pg[("PostgreSQL")]
    end
  end
  bst[("Backup storage")]
  app -->|"F1 API key, messages"| edge
  usr -->|"F2 password, session token"| edge
  edge -->|"F3 public requests"| caddy
  caddy -->|"F4 requests"| api
  api <-->|"F5 tenant data"| pg
  wrk <-->|"F6 jobs, encrypted secrets"| pg
  wrk -->|"F7 signed payloads"| rcv
  api <-->|"F8 wrap"| key
  wrk <-->|"F8 unwrap"| key
  pg -->|"F9 dump"| bak
  bak -->|"F9 age-encrypted"| bst
  api -->|"F10 metadata"| logs
  wrk -->|"F10 metadata"| logs
```

| Flow | From → to | Data | Crosses | Protection |
| --- | --- | --- | --- | --- |
| F1 | Tenant app → edge | API key, messages | TB1 | TLS; key checked at the API |
| F2 | Tenant user → edge | Password, session token | TB1 | TLS; Argon2id at the API |
| F3 | Edge → Caddy | All public requests | TB2 | Outbound-only tunnel; no listening port on the laptop |
| F4 | Caddy → API | Requests within 270,336 bytes | — | Compose network only |
| F5 | API ↔ PostgreSQL | Tenant data | TB3 | `webhook_app` role, RLS, bound parameters |
| F6 | Worker ↔ PostgreSQL | Jobs, secrets (encrypted) | TB3 | `webhook_worker` role, column grants, fencing |
| F7 | Worker → customer servers | Signed payloads | TB2, TB1 | HTTPS, HMAC signature, pinned IP, SSRF checks |
| F8 | API, worker ↔ key file | Data-key wrap and unwrap | — | File outside the database; unwrapped keys cached at most 5 minutes |
| F9 | PostgreSQL → backup storage | Full database dump | TB2 | `age` encryption before it leaves the laptop |
| F10 | Processes → logs | Request metadata | — | Redaction processor; no secrets, keys, tokens or query strings |

#### C.9.2 Threats and mitigations

| ID | STRIDE | Target | Threat | Mitigation | Verified by |
| --- | --- | --- | --- | --- | --- |
| T01 | S | F1 | Guessing or stealing an API key | 256-bit keys shown once; only SHA-256 stored; constant-time compare; revocation effective on the next request (FR-KEY-01, 03) | 5.9 key tests |
| T02 | S | F2 | Stealing a session token | 1-hour expiry, stored hashed, revoked on logout; sent as a header, so no cookie for CSRF to ride (DB-14) | 5.9 session tests |
| T03 | S | F7 | Forging webhooks to a receiver | Per-endpoint 32-byte secrets; HMAC over ID, timestamp and body (FR-DEL-01); from V1.1, `v2a` ed25519, where the receiver holds no secret at all (FR-SEC-07); receiver guide (8.8) | Contract tests: official libraries for `v1`, spec-based verifiers for `v2a` (NFR-COMP-01) |
| T04 | S, E | F7 | Endpoint URL or DNS rebinding pointing at internal services (SSRF) | Checks on save and at every attempt; connect to the checked IP; no redirects, no proxies; blocked attempts recorded as `ssrf_blocked`, class no-retry (FR-END-02, FR-DEL-13) | SSRF bypass suite (NFR-SEC-01) |
| T05 | E, I | F5 | Tenant A reaching tenant B's rows by ID | Tenant from the credential only; composite foreign keys; RLS; 404 for foreign IDs (8.2) | Cross-tenant suite |
| T06 | T | F7 | Altering a payload in transit | HTTPS required outside development mode; signature covers the exact body bytes (FR-END-10) | Signature tests |
| T07 | T | F6 | A stale worker overwriting a newer result | Fencing token on every write after the claim (DB-06, 5.6) | Paused-worker test |
| T08 | T, R | F5 | Editing or deleting audit history | Insert-only grants in V1.0; per-tenant hash chain in V1.1 (FR-OPS-01); daily head export (DR-13) | Grant tests; V1.1 chain verifier |
| T09 | T, I | F9 | Reading or altering a backup | `age` encryption, separate storage, restore test before each release (DR-11) | Release checklist |
| T10 | T | F5 | One tenant's idempotency key colliding with another's | Keys unique per `(tenant_id, key)` (DR-06) | Idempotency tests |
| T11 | R | API | A tenant denying it revoked a key, revealed a secret or lost an endpoint | Audit events for key create and revoke, secret reveal, and automatic disable on 410; request IDs in logs | Audit tests |
| T12 | R | F7 | A receiver denying it was sent a webhook | Attempt log: time, status, latency, error class; stable `webhook-id` | Attempt log tests |
| T13 | I | F10 | Secrets, keys or tokens written to logs | Redaction processor; `Authorization` and query strings dropped (FR-OPS-07) | Log redaction tests |
| T14 | I | F5, F6 | Signing secrets or `v2a` private keys read from a database copy | Envelope encryption under a key that is not in the database (NFR-SEC-04) | Encryption tests |
| T15 | I | F6 | Customer data in captured response bodies | Capture off by default; 4 KB; redaction (FR-LOG-02) | Redaction tests |
| T16 | I | API | Internals leaking through errors | One error shape; 500 without stack traces (8.3) | Schemathesis fuzzing |
| T17 | I | F2 | Learning which emails have accounts | Same error and timing for unknown email and wrong password; registration still reveals existing emails (residual R4) | Timing test |
| T18 | I | API | Enumerating IDs or forging cursors | ULIDs with 80 random bits; HMAC-signed cursors; 404 across tenants (8.4) | Cursor tests |
| T19 | S | F7 | Replaying a captured webhook to the receiver | Receiver rejects timestamps more than 5 minutes off and deduplicates on `webhook-id` (8.8) | Receiver guide; library defaults |
| T20 | D | F4 | Oversized or deeply nested payloads | 256 KB limit at Caddy and API; depth 64; duplicate keys rejected (8.1) | Fuzz and size tests |
| T21 | D | F7 | One message amplified into many requests | At most 50 endpoints per application (FR-ING-04) | Quota test |
| T22 | D | Worker | Slow or hanging receivers exhausting workers | 15 s timeout; per-endpoint and per-worker in-flight caps; 4 KB read cap; no transaction during HTTP (FR-DEL-14) | Chaos receiver: slow mode |
| T23 | D | Worker | One tenant's backlog starving others | Endpoint rotation in V1.0 (DB-13); fair scheduling (FR-DEL-06) and rate limits (FR-OPS-05) in V1.1 | Noisy-neighbour test (NFR-REL-03) |
| T24 | D | F8 | Key provider outage stopping delivery | Deferral without using an attempt; worker reports not ready (FR-SEC-06) | Key-provider test |
| T25 | D, E | F3 | Attacks on a laptop exposed to the internet | No inbound port; the tunnel dials out; only Caddy is reachable through it | Port scan in the release checklist |
| T26 | E | API | A leaked key raising its own rights | Scopes; keys cannot manage keys, members or tenant settings (8.2) | Scope tests |
| T27 | E | F5 | SQL injection or stolen database credentials | Bound parameters and a Semgrep rule; least-privilege roles; RLS is not a boundary against this (5.4) | Semgrep in CI; grant tests |
| T28 | E | F5 | Abusing `SECURITY DEFINER` functions | Pinned `search_path`, own schema, explicit grants (5.4) | `pg_proc` check |
| T29 | E | Build | A compromised dependency or image | Locked dependencies; pip-audit, Trivy, gitleaks; Dependabot (NFR-SEC-02) | CI security job |
| T30 | E | Containers | A process compromise spreading | Non-root containers, read-only filesystem, no Docker socket mounted | Image check in CI |
| T31 | S, I | Portal (V1.1) | A portal link reused or leaked through Referer | Single use, 10 minutes, stored hashed; redirect drops the token; `Referrer-Policy: no-referrer` (FR-POR-01) | Portal suite |
| T32 | T | Portal (V1.1) | Cross-site requests from a customer's browser | SameSite=Strict cookie plus CSRF token on writes (FR-POR-03) | CSRF tests |
| T33 | I | F6 | Sensitive receiver response headers (`set-cookie`, tokens) stored on attempts | Allowlist (`content-type`, `content-length`, `retry-after`, `x-request-id`), 4 KB cap, DR-05 redaction (FR-LOG-07) | Redaction and attempt tests |
| T34 | E | Containers | Shell or extra binaries exploited inside a compromised runtime container | Distroless non-root runtime, read-only rootfs, all capabilities dropped (NFR-SEC-10) | Image and compose checks |
| T35 | T | Build | Tampered or unverified release images and unpinned base layers | Pinned base digests and lockfiles, Syft SBOM, cosign signature verification (NFR-SEC-11) | Release workflow |
| T36 | E, I | API | Regression exposing injection, auth bypass or error leaks at runtime | OWASP ZAP dynamic API scan against `openapi.json` (NFR-SEC-12) | CI security job |
| T37 | S | Inbound (V2 S3) | Spoofed or unsigned request on unauthenticated `POST /v1/in/{source_id}` | `standard_v1` / `hmac_sha256` constant-time HMAC check before JSON parsing; sealed source secret opened outside transaction (FR-INB-02) | `test_inbound.py`, `test_rls_and_lookups.py` |
| T38 | T, R | Inbound (V2 S3) | Replayed or stale webhook accepted as new event | 5-minute timestamp window enforced (`401` outside); 24 h source-scoped idempotency deduplication (FR-INB-02, FR-INB-03) | `test_inbound.py`, `unit/security/test_inbound.py` |
| T39 | D | Inbound (V2 S3) | Unauthenticated flood or oversized/non-JSON payload on `POST /v1/in/{source_id}` | Per-source (`inb:{id}`) and per-IP rate limits (`429`); 415 for non-JSON; 256 KiB cap (`413`) before signature/DB lookup (FR-INB-01) | `test_inbound.py`, `test_rate_limit.py` |

#### C.9.3 Coverage by STRIDE category

Spoofing: T01–T04, T19, T31. Tampering: T06–T10, T32. Repudiation: T08, T11, T12. Information disclosure: T05, T13–T18, T31. Denial of service: T20–T25. Elevation of privilege: T04, T05, T26–T30. Every V1.0 threat has a test in the security, reliability or contract suites, which NFR-SEC-01 makes a release gate; `docs/asvs-mapping.md` (NFR-SEC-05) maps the same controls to ASVS Level 2 during implementation.

#### C.9.4 Residual risks

| ID | Risk | Why it remains | Owner action |
| --- | --- | --- | --- |
| R1 | Anyone with `webhook_app` credentials or an SQL injection can read every tenant | RLS trusts a session setting (5.4) | Keep T27 controls; documented in the operator guide |
| R2 | A database superuser can rewrite an audit chain between daily checkpoints | The superuser is outside every control (DR-13) | Compare exported heads |
| R3 | No per-tenant rate limit in V1.0 | FR-OPS-05 is a V1.1 item | Run V1.0 only as a demo with known tenants |
| R4 | Registration reveals whether an email has an account | No email verification in V1 | Rate-limit registration in V1.1 |
| R5 | Losing the master key loses every signing secret | By design of envelope encryption (DR-14) | Separate key backup; rotation procedure |
| R6 | A laptop that is off or offline delivers nothing | Free hosting constraint (C-01) | Accepted for V1; V2 moves to cloud hosting |

### C.10 Architecture decision records

NFR-MAIN-03 asks for an ADR per significant decision. Each row below becomes `docs/adr/NNNN-<title>.md` in MADR format (context, decision, alternatives, consequences, links) when the repository is created; the table is the content they must carry.

| ADR | Decision | Main alternative, and why not | Consequence | Status |
| --- | --- | --- | --- | --- |
| 0001 | PostgreSQL is the job queue (`SKIP LOCKED`, leases) | Kafka, Redis streams or a Celery broker: more infrastructure, and the message and its jobs could not commit in one transaction | One store to run and back up; queue throughput bounded by PostgreSQL; V2 may add Kafka | Accepted |
| 0002 | Custom asyncio workers | Celery: its acknowledgement model gives no fencing tokens or lease control | More code to own, but claim, renew and record are exactly as designed | Accepted |
| 0003 | Row-level security plus composite foreign keys for tenancy | A schema or database per tenant: migrations multiply per tenant | Tenant context set in every transaction; RLS is not a boundary against SQL injection (5.4) | Accepted |
| 0004 | Envelope encryption (AES-256-GCM) behind a key-provider port | One static key in configuration, or pgcrypto: the key would sit beside the data | Local key file in V1.0, OpenBao in V1.1; the master key needs its own backup (DR-14) | Accepted |
| 0005 | Leases with fencing tokens; no transaction during HTTP | Row locks held across the request: open transactions during network calls (FR-DEL-14) | At-least-once delivery; receivers deduplicate on `webhook-id` | Accepted |
| 0006 | Retry classes from one configuration table | One schedule for every failure: pointless long retries of 4xx | Two counters per job (6.2) | Accepted |
| 0007 | HMAC-SHA256 `v1` by default; ed25519 `v2a` per endpoint from V1.1 (decision D1, revised by CR-03) | `v2a` only: breakable by Shor's algorithm, while 256-bit HMAC keeps a wide margin against Grover's; `v1` only: every receiver must keep a shared secret and cannot prove who signed | Two schemes in one versioned header (FR-SEC-04, DB-18); `v2a` signs over the endpoint ID as the specification requires; the official libraries do not cover `v2a`, so contract tests use verifiers written from the specification | Accepted |
| 0008 | Modular monolith with hexagonal layers, enforced by import-linter | Microservices in V1: deployment cost and distributed transactions | Two processes from one codebase; V2 splits along the owners in section 3 | Accepted |
| 0009 | Store the exact envelope bytes (`bytea`) | JSONB re-serialised per attempt: large integers and key order could change and break signatures | No SQL queries into payloads, which no requirement needs | Accepted |
| 0010 | One lock order; the claim as three statements (DB-15) | A single-statement claim: PostgreSQL does not order locks between CTEs | Two extra round trips per claim; deadlock-free by construction, with bounded retry | Accepted |
| 0011 | Opaque, hashed bearer sessions in V1.0 (DB-14) | Stateless JWTs cannot be revoked; cookies would need CSRF defences with no UI | Replaced by the FR-AUTH-03 tokens in V1.1 | Accepted |
| 0012 | Endpoint-wide 429 pause with a single probe (DB-05) | Per-job `Retry-After` only, as RB-1.3 reads: other jobs keep hitting a receiver that asked for a pause | FR-DEL-12 rewritten by CR-01 in RB-1.4 | Accepted |
| 0013 | Soft delete for applications and endpoints (8.6) | Cascading deletes erase delivery history; restrictive keys make deleting impossible for 30 days | Maintenance removes rows once retention has cleared their history | Accepted |
| 0014 | Free hosting: laptop with Cloudflare Tunnel; Vercel for the V1.1 dashboard (C-01, NFR-COST-01) | Free cloud tiers that sleep or cap usage; a paid server | No inbound ports; delivery stops when the laptop is off (R6) | Accepted |

### C.11 Design sign-off

#### C.11.1 Coverage of the V1.0 Must requirements

All 40 V1.0 Musts are covered by a design element, a route or worker step, and a test.

| Requirements | Design | API or worker | Tests |
| --- | --- | --- | --- |
| FR-AUTH-01, 05 | DB-10, DB-14, 8.2 | Routes 1–4; check order in 8.2 | Session, scope and cross-tenant tests (5.9) |
| FR-KEY-01 to 03 | DB-09, `lookup_api_key` (5.4) | Routes 7–9 | Key and audit tests |
| FR-APP-01, 02 | 5.3, DB-02 | Routes 10–18 | API contract tests (Schemathesis) |
| FR-END-01, 02, 03, 09, 10 | DB-11, T9, `security/ssrf.py`, 8.6 | Routes 19–25; attempt-time checks (7.8) | SSRF suite; disable and replay tests |
| FR-SEC-01, 04, 06 | NFR-SEC-04 encryption, key provider, T4 | Route 26; worker unwrap | Encryption and key-provider tests |
| FR-ING-01 to 06 | 5.5, DB-03, DB-07, DB-11, 8.1, 8.5 | Route 27 | Idempotency, size, big-integer and envelope tests |
| FR-DEL-01 to 05, 09, 11 to 14 | 5.6, section 6, 8.8 | Worker loop (7.8) | 5.9 and 6.4; contract tests (NFR-COMP-01) |
| FR-LOG-01, 02, 03, 06 | 8.4, 8.6, 8.9 | Routes 28–32 | Pagination, redaction and replay tests |
| FR-OPS-03, 07 | 9.2 T13 | Route 33; log redaction processor | Readiness and redaction tests |
| FR-AUTH-01 (tenant settings), DR-12 | DB-17, 8.9 | Routes 5, 6, 34; maintenance loop | Tenant deletion test (5.9) |
| FR-API-01 to 03 | 8.1, 8.3, 8.4 | Every route | OpenAPI check in CI; cursor tests |

The 15 V1.1 Musts have their routes reserved (8.6) and their tables, columns and threats designed (5.3, 9.2); their detailed design is refreshed when V1.1 starts.

#### C.11.2 Release gates and where they are enforced

| Gate | Enforced by |
| --- | --- |
| NFR-SEC-01, NFR-SEC-03, NFR-SEC-06 | pytest security suite and migration checks on every pull request |
| NFR-SEC-02, NFR-MAIN-02 | CI lint and security jobs on every pull request |
| NFR-MAIN-01 | Coverage gate of 80% on `domain/`, `services/`, `security/` |
| NFR-REL-01, 02, 04, 05 | Reliability suite with Toxiproxy and worker kills, before each release |
| NFR-COMP-01 | Contract job verifying `v1` signatures with the official Python, JavaScript and Go libraries, and `v2a` signatures with spec-based verifiers in the same languages |
| NFR-PERF-05, 06; NFR-OBS-01 to 03 | Code review and the benchmark and metrics checks, before each release (NFR-OBS-01 and 03 from V1.1, CR-05) |
| NFR-SEC-04, NFR-SEC-05, NFR-MAIN-03, NFR-PORT-01, NFR-COST-01 | Release checklist: encryption review, ASVS mapping, ADRs (section 10), `docker compose up`, zero cost |

#### C.11.3 Open items

The decisions that were open are closed: CR-01 to CR-04 are accepted in RB-1.4, decision D1 now includes `v2a` (CR-03), and DB-08 is settled (Review 9). What remains belongs to implementation and blocks no coding.

| Item | Closes when |
| --- | --- |
| NFR performance target values | Set once from the first benchmark (RB-1.5), as section 16 of the requirements allows |
| `docs/asvs-mapping.md` | Written during implementation from 9.2 |
| Project name | Chosen before the repository is public |

#### C.11.4 Baseline and entry to coding

This document is design baseline **DS-1.5**, for requirements baseline RB-1.4. The design is complete: repository structure, module boundaries, database, delivery state machine, thirteen UML diagrams, API specification, threat model, ADRs and traceability are all written and reviewed. Coding starts with the milestones below, each finished only when its tests pass against PostgreSQL 16.

| Milestone | Scope | Exit criterion |
| --- | --- | --- |
| M1 | Repository, CI skeleton, `core/` and `domain/` (IDs, envelope, fingerprint, retry policy, state machine, signing) | Unit tests green; import-linter contracts in place |
| M2 | Roles, migrations, RLS, lookup functions, attempt partitions and `maintain-partitions`, repositories | 5.9 permission and isolation tests green |
| M3 | Auth, API keys, applications, event types, endpoints (routes 1–26) | Contract tests against `openapi.json` |
| M4 | Ingestion (route 27) | Idempotency and concurrency tests |
| M5 | Worker: claim, attempt start, renew, record, chaos receiver | 5.9 and 6.4 queue tests, including four workers and deadlock tests |
| M6 | Logs and replay (routes 28–32), tenant deletion (route 34), health | Remaining V1.0 acceptance criteria |
| M7 | Reliability, security and contract suites; backups; first benchmark | All V1.0 release gates in 11.2 |

#### C.11.5 V2 sprint plan (CR-19)

V2 follows V1 (A.12): first the new features on the existing monolith, where each is cheap to test on PostgreSQL, then storage, then the architecture moves that depend on them (Kafka before the service split, the split before Kubernetes). A sprint is a scope box, not a date (A.16.1). Each sprint:

1. Starts with its design: rows in this Part (tables, routes, states, STRIDE rows in section 9, traceability in Part B 14), and an ADR for each open choice, raising the design baseline (DS-1.6, DS-1.7 and so on).
2. Is built in small blocks with `/next-block`, each with its tests (the Part B 12 criterion or the section 8 measure), committed with its IDs.
3. Ends when its exit criterion and every earlier gate pass (`verify-block -Mode release`).

The architecture rules and invariants in `CLAUDE.md` still hold. Where a sprint must change one (S7, S8), its ADR says how the guarantee is kept.

| Sprint | Theme | Requirements | Design work and open choices | Exit criterion |
| --- | --- | --- | --- | --- |
| S0 | Verify V1.1, Shoulds, Coulds | CR-12 to CR-18 (no new scope) | None; run the verification phase recorded in the handoff | Release verification green, reviewed and committed; V1 tagged |
| S1 | Close V1 gaps; supply chain; image hardening | NFR-SEC-12 (ZAP); Toxiproxy in the reliability suite (NFR-REL-01, 02 as C.11.2 states); NFR-SEC-11; NFR-SEC-10 for images; FR-LOG-07 | Attempt column for safe headers; distroless images for api and worker | ZAP job green; reliability suite runs through Toxiproxy; images signed, with SBOM, read-only root filesystem |
| S2 | Ordered delivery; usage and plans | FR-DEL-15; FR-BIL-01 to 03 | CLAIM rule for ordering keys (5.6) and its interaction with the breaker, 429 gate and replay; usage table; plan columns; route for usage | FR-DEL-15 test with four workers and a kill; plan-limit and usage tests |
| S3 | Inbound webhooks | FR-INB-01 to 03 | Unauthenticated route: STRIDE rows, per-source rate limit, source secrets | Security suite covers unsigned, replayed, stale and oversized requests |
| S4 | Transformations | FR-TRN-01, 02 | ADR: template language and where it runs (`domain/` stays pure Python); per-job body storage | Transformed bytes are what is signed and sent, on retry and replay |
| S5 | Tracing and post-quantum cryptography | FR-OPS-08; FR-SEC-08; NFR-SEC-09 | ADR: ML-DSA library and scheme label; collector profile; Caddy key-exchange setting | Trace test with redaction; ML-DSA contract tests in three languages; TLS group test |
| S6 | Object storage | FR-OPS-09; FR-DST-02 | ADR: MinIO, SeaweedFS or Garage (A.17 item 4); archive format and key | Archive written before deletion and restorable; S3 delivery test |
| S7 | Kafka | NFR-SCAL-02; FR-DST-01 | ADR: Kafka or Redpanda (A.17 item 3); outbox; how leases and fencing map onto the log; FR-DEL-15 order kept by partition key | Reliability suite passes on both queues; Kafka delivery test |
| S8 | Service split | NFR-SCAL-03; NFR-SEC-07; NFR-SEC-08 | Service boundaries from table ownership; internal CA; egress proxy; Compose first | Failure-isolation test; direct worker egress fails; mTLS refusal test |
| S9 | Kubernetes | NFR-SCAL-04; NFR-SEC-10 network policies; NFR-MAIN-04 | ADR: kind or k3d; Terraform layout; KEDA trigger | Cluster rebuilt by one command; KEDA scales under k6 load; deny-by-default policy test |
| S10 | V2 release | NFR-PERF-07; every gate | Benchmark conditions identical to `docs/benchmarks.md` | V1-versus-V2 report published; V2 tagged |

**Alongside any sprint after S0:** contributions to open-source webhook projects (A.7.8). This is not a requirement and has no gate.

**Risks.** S7 to S9 run Kafka, several services and a cluster on the 16 GB reference machine (A.16.2): measure memory at the start of S7 and cut replicas before scope. Every tool must stay free (C-01).

### C.12 Design review log

An AI-assisted review (ChatGPT, 10 December 2026) of sections 1–6 found 15 points; 13 changed the design and 2 were already settled by RB-1.3.

| # | Finding | Resolution |
| --- | --- | --- |
| 1 | 429 gate lacked a pause time and probe rule | `gate_not_before` from `Retry-After`, one probe, cleared on success (DB-05, 5.6) |
| 2 | Claim did not enforce per-endpoint concurrency | Endpoint-row locking with per-endpoint slots (DB-13) |
| 3 | No V1.0 sign-in mechanism | Hashed 1-hour bearer sessions in `user_sessions` (DB-14) |
| 4 | Only four ports defined | Repository and unit-of-work Protocols in `domain/ports.py` (section 3) |
| 5 | Retry indexing ambiguous | One-based table in 6.2 |
| 6 | Partial leases allowed by the CHECK | Separate owner/expiry CHECK |
| 7 | `attempt_count` lower bound, `body_size` consistency, replay foreign key | CHECKs and a self-reference with `ON DELETE SET NULL` |
| 8 | T4 could not tell `pending` from `retrying` | Derived from `attempt_count` (5.6, T4) |
| 9 | Crash between ATTEMPT START and send | Defined as an authorized attempt (5.6) |
| 10 | 410 did not say what happens to other waiting jobs | T8 triggers T9 for the endpoint |
| 11 | Expired-lease attempt closure not in the claim SQL | Step 4 of the claim (now part of claim statement 3, DB-15) |
| 12 | Chaos receiver ran as a normal service | Compose profile `test` |
| 13 | Retention decision left open | Benchmark and decision required before V1.0 ships (5.8) |
| 14 | `Retry-After` status codes said to differ from the requirements | Not changed: RB-1.3 FR-DEL-12 lists 429, 502, 503 and 504, matching section 6.2 |
| 15 | Breaker and fair scheduling release questioned | Not changed: RB-1.3 section 11 assigns FR-DEL-06 and FR-DEL-07 to V1.1; the T2 release column now shows it |

#### Review 2

A second AI-assisted review (ChatGPT, 10 December 2026, rated 8.5/10) confirmed the first round's fixes and raised 12 more points; all 12 changed the design.

| # | Finding | Resolution |
| --- | --- | --- |
| 16 | A success from a request already in flight could clear a newer 429 gate | Only an attempt that started at or after `gate_not_before` (the probe) clears it; a later 429 never shortens the pause (5.6) |
| 17 | RECORD showed only the job update and did not set `retry_class` | Full transaction: job first (ownership), then attempt, then endpoint by outcome |
| 18 | ATTEMPT START statements not shown as one transaction | One transaction with an `attempt_count < 10` guard; the request is sent only after commit |
| 19 | Counting authorized attempts needed a stated trade-off | Trade-off paragraph in 5.6; the 6.2 counter description corrected |
| 20 | `user_sessions` readable by the app role | Insert-only grant; `lookup_session`, `revoke_session`, `purge_sessions` |
| 21 | `SECURITY DEFINER` hardening underspecified | Own schema, `search_path = pg_catalog, pg_temp`, qualified names, no dynamic SQL, explicit grants, `pg_proc` test (5.4) |
| 22 | Ports missing tenants, users, sessions, memberships and event types | Five repositories added (section 3) |
| 23 | `due_tenants()` returned tenants whose only work was paused | Same endpoint filters as the claim (5.4) |
| 24 | Takeover could close an attempt from the wrong lease | Matched on the previous fencing token; one-open-attempt unique index (replaced by protocol checks in Review 9, #69) |
| 25 | `Retry-After` parsing undefined | Seconds or HTTP date, receiver's `Date` for clock skew, invalid values ignored, 1 s–24 h bounds |
| 26 | Another code path might bypass the claim's locking | Only `JobQueue.claim` sets `in_flight`, enforced by a test |
| 27 | The separate `database.md` draft could drift from this design | This document is the single source; `docs/design/database.md` will be exported from section 5, and the earlier standalone draft is retired |

#### Review 3

A third AI-assisted review (ChatGPT, 10 December 2026, rated 8.8/10) judged the architecture ready for implementation and raised four issues and four smaller points. Seven changed the design; one needs no change.

| # | Finding | Resolution |
| --- | --- | --- |
| 28 | RECORD did not require the attempt update to hit exactly one row | `RETURNING id`; anything but one row rolls back the whole transaction (5.6) |
| 29 | RLS presented as an independent boundary, though `app.tenant_id` can be set by any SQL session | Guarantee restated: RLS stops application mistakes, not SQL injection or stolen credentials; mitigations listed (5.4); "independent" removed from section 5 |
| 30 | `ORDER BY e.id` could starve endpoints behind long backlogs | `last_claimed_at` rotation; every locked endpoint moves to the back (DB-13) |
| 31 | Mixed short/long indexing unstated | Rule and example in 6.2; test in 6.4 |
| 32 | RENEW with 0 rows undefined | Worker stops renewing and skips RECORD; possible duplicate covered by `webhook-id` (5.6) |
| 33 | No test for a failed probe | Behaviour stated (5.6) and tested (5.9) |
| 34 | SQL is still design examples | Agreed: the Testcontainers suite runs every query here against PostgreSQL 16 before the design is called frozen |
| 35 | Keep the retention decision open until the benchmark | No change: 5.8 already requires the benchmark before V1.0 ships |

#### Review 4

A fourth AI-assisted review (ChatGPT, 10 December 2026, rated 9/10) found one critical edge case; checking it turned up a second of the same kind.

| # | Finding | Resolution |
| --- | --- | --- |
| 36 | A worker crashing after committing attempt 10 left the job `in_flight` forever: every takeover was refused by ATTEMPT START | Step 0 of the claim settles it as `dead` without a new lease (5.6, T7); now claim statement 2 (DB-15) |
| 37 | Found while fixing 36: an expired lease on a disabled endpoint was never claimed, because the claim reads only enabled endpoints | Step 0 (now claim statement 2) settles it as `cancelled`; `due_tenants()` returns such tenants (5.4, 5.6, T8) |

With these fixed, the design is frozen as **DS-1.0**. Later changes go through change control like the requirements baseline, and the PostgreSQL 16 test suite is the next check on every decision here.

#### Review 5 (diagram self-review)

Drawing section 7 against DS-1.0 found one design gap, which changes the frozen design under change control (**DS-1.1**), and three diagram errors that did not.

| # | Finding | Resolution |
| --- | --- | --- |
| 38 | ATTEMPT START ran after the address check, but a DNS failure or blocked address must be saved as an attempt (`dns`, `ssrf_blocked`), and RECORD now needs exactly one open attempt row. Recording a blocked address would always have rolled back | DNS resolution and the SSRF check moved after ATTEMPT START (5.6 comment, 7.8, 7.11). Such an attempt counts toward the 10, like any authorized attempt |
| 39 | Activity diagram implied the worker waits for all sends before claiming again | Diagram fixed; the design already says the dispatcher bounds in-flight jobs rather than waiting |
| 40 | State machine drew T4 only as a note | Arrows added |
| 41 | Interaction overview sent a 410 to retry and omitted T4 | Fixed |

The design baseline is now **DS-1.1**.

#### Review 6

An AI-assisted review (ChatGPT, 10 December 2026, rated 8.4/10, “not ready to freeze”) found two blockers and four gaps; checking the first blocker turned up a second inversion inside the claim itself. All changed the design, which is now **DS-1.2**.

| # | Finding | Resolution |
| --- | --- | --- |
| 42 | Lock-order inversion: CLAIM locked endpoint then job, RECORD job then endpoint, so the two could deadlock | One order everywhere, endpoint → job → attempt; RECORD locks the endpoint first; bounded retry on 40P01, 55P03 and lost connections (DB-15) |
| 43 | Found while fixing 42: the claim's settle CTE locked jobs in the same statement that locked endpoints, with no guaranteed order | CLAIM split into three statements: lock endpoints, settle, lease (DB-15) |
| 44 | `webhook_worker` had only SELECT on endpoints, yet RECORD and the rotation write it | Column-level UPDATE on the operational columns only; full role table rewritten (DB-16) |
| 45 | Callers lacked `USAGE` on schema `lookup` | Schema grants and role-based permission tests (5.4, 5.9) |
| 46 | “Only `services/endpoints.py` changes endpoints” contradicted RECORD | Ownership split into configuration and operational state (section 3) |
| 47 | A failure on a just-disabled endpoint could be scheduled for retry | RECORD decides the outcome from the endpoint row it has locked: non-2xx on a disabled endpoint ends cancelled |
| 48 | Retention and partitioning still open | DB-08 stated as the one open schema decision |
| 49 | Build the delivery path before the extra tooling | Agreed; this is the implementation order |

The review also asked that the SQL be run against PostgreSQL 16 with multi-worker tests before sign-off. That is the first implementation milestone, not a document change.

#### Review 7 (completing the design)

Writing the API specification and the threat model, and checking them against RB-1.3 line by line, found four gaps.

| # | Finding | Resolution |
| --- | --- | --- |
| 50 | FR-DEL-12 in RB-1.3 forbids extending any time limit and defines no endpoint pause, but DB-05 (Review 1) added both without a change request | CR-01 proposed in the requirements report as a tracked suggestion; ADR-0012. Accepted in Review 9 (#65) |
| 51 | FR-LOG-02 needs response capture switchable per tenant, and no column held it | `tenants.response_capture` (8.9) |
| 52 | Deleting an application or endpoint was impossible under the foreign keys from messages and jobs | Soft delete with maintenance cleanup (8.6, ADR-0013) |
| 53 | The worker had no grants to read the capture setting or to clean up deleted rows | DB-16 extended (8.9) |

The design baseline became **DS-1.3**.

#### Review 8 (compiling the SDLC record)

Compiling planning, requirements and design into one file and checking each part against the others found eleven points. Five changed the design (**DS-1.4**); the rest were wording left behind by earlier rounds, and seven requirement texts were proposed for correction as CR-02.

| # | Finding | Resolution |
| --- | --- | --- |
| 54 | ADR-0007 and 11.3 named the Standard Webhooks ed25519 scheme `v1a`; the specification calls it `v2a` | Corrected |
| 55 | DB-05 still said a new 429 "sets a new" `gate_not_before`, and nothing about the probe, contradicting Review 2 (#16) | DB-05 restated: extend only, cleared only by the probe |
| 56 | DB-06 said expired attempts close "in the same statement", and DB-13 said `FOR UPDATE`, both from before DB-15 | Restated as claim statement 3 and `FOR NO KEY UPDATE` |
| 57 | The identity tables and `audit_events` had no DDL; 5.3 pointed to a file that does not exist yet | DDL added to 5.3 |
| 58 | DR-12 and the owner role require deleting a tenant, but no route or process did it | Route 34 and DB-17; worker grants in 5.4; test in 5.9 |
| 59 | The role table in 5.4 lacked the grants that 8.9 added, and the `tenants` row in 5.3 said the app may read only `id` and `status` | 5.3 and 5.4 rewritten |
| 60 | The FR-API-02 criterion expects `cursor_mismatch`, which 8.3 did not define | 8.3 splits `invalid_cursor` (forged, expired) from `cursor_mismatch` (other filters) |
| 61 | The ports table offered `ApplicationRepository.delete`, though applications are archived, and no port for maintenance | `archive`, `mark_deleted`, `MaintenanceRepository` |
| 62 | Section 4 still described the planned diagrams (three jobs in the object diagram, a portal sequence, ingestion in the communication diagram) | Table rewritten to match section 7 |
| 63 | Sequence 7.10 b said the stale RECORD fails at its first statement; since DB-15 the first statement is the endpoint lock | Caption corrected |
| 64 | Requirement texts out of step with the design (route path, 503 in UC-06, JSONB, module paths and others) | CR-02, accepted in Review 9 (#66) |

The design baseline became **DS-1.4**.

#### Review 9 (baseline decisions, 10 December 2026)

A final AI-assisted review (ChatGPT, rated 9/10, "ready to code") found no new defects and listed four decisions for the baseline owner. All four were taken, and the design follows them as **DS-1.5**.

| # | Decision | Design change |
| --- | --- | --- |
| 65 | CR-01 accepted: FR-DEL-12 now describes the endpoint pause the design already had | None; ADR-0012 no longer pending |
| 66 | CR-02 accepted: seven editorial corrections | None |
| 67 | D1 revised by CR-03: ed25519 `v2a` per endpoint from V1.1 (FR-SEC-07) | DB-18; `scheme` and `public_key` on `endpoint_secrets`; route 26, V1.1 rotate route, 8.7, 8.8, T03, T14, ADR-0007, contract verifiers |
| 68 | DB-08 settled: partition `delivery_attempts` by day; CR-04 rewrites DR-10 to match | Partitioned DDL (5.3); DB-19 `maintain-partitions` under the owner role; 5.7, 5.8, 5.9; RECORD prunes by `started_at` |
| 69 | Found while applying 68: PostgreSQL cannot keep a unique index across partitions unless it includes `started_at`, so the one-open-attempt index and the attempt-number constraint can no longer be enforced by the database | Both kept by the protocol in 5.6, stated in 6.3 and checked by tests in 5.9 |

The design baseline is now **DS-1.5** for requirements baseline RB-1.4, and the design phase is complete (section 11).

### C.13 Post-V1.0 Change Requests & V2 Baseline Addendum (CR-20 to CR-29, DS-1.6..DS-1.15)

- **CR-20 (`FR-INB-03`):** Inbound deduplication keys by signed sender message ID when the inbound scheme signs one, or by SHA-256 of the raw request body when the scheme signs only the body (`hmac_sha256`, valid within the 24 h idempotency window; operators should prefer timestamped schemes).
- **CR-21 (Design-record reconciliation from V1 implementation, D5):**
  - **C.3 Ports:** Added `SecretCipher` (`security/encryption.py`), `Tracer` (`observability/tracing.py`), `ObjectStorage` (`security/s3_client.py`), `OutboxRepository`, `KafkaQueueBroker`, and `KafkaDestinationClient` (`integrations/kafka_client.py`); repository ports are introduced alongside the service that calls them.
  - **C.8.3 / C.8.6 Response Shapes & Errors:** Route 26 returns `{"data": [{"version", "scheme", "secret", "public_key", "valid_until"}]}`; HTTP 405 answers `method_not_allowed`; route 31 filters `status` as `succeeded` (2xx) / `failed` (recorded error); route 32 returns `{"data": [{"endpoint_id", "job_id"}]}` (422 `not_delivered` for unsubscribed targets, 202 `[]` when no original endpoint stays enabled); route 34 returns 202 `{"deletion_requested_at"}` (403 `not_a_member` on repeat); endpoint disable cancels waiting jobs with `cancel_reason = 'endpoint_disabled'` (`'endpoint_gone'` on 410).
  - **C.5.5 / A.10 / Security:** Ingestion reads matching endpoints before inserting the idempotency record (`endpoints_matched`) and keeps ingestion queries in `db/repositories/messages.py`; JSON logging uses stdlib `logging` (`core/logging.py`) instead of `structlog`; DR-13 audit checkpoint export arrived with V1.1 `FR-OPS-01` via `lookup.audit_chain_heads()` under plain `webhook_owner`; OWASP ZAP API scanning is enforced via `NFR-SEC-12` in `.github/workflows/security.yml`.
- **CR-22 (C.5.4, ADR-0032; accepted by the author, 18 December 2026):** PostgreSQL is initialised by a separate superuser, `webhook_bootstrap`; `webhook_owner` is a plain role, and `webhook_backup` (NOLOGIN, `BYPASSRLS`, `pg_read_all_data`) is what `pg_dump` runs as. Reason: PostgreSQL 16 cannot remove `SUPERUSER` from its bootstrap role, so the V2 Compose stack did not start on an empty volume. No requirement changes; NFR-SEC-03 ("migrations run under a separate owner role") now holds with an owner that is not a superuser.
- **CR-23 (FR-BIL-01, NFR-PERF-07; accepted by the author, 18 December 2026):** migration `0020` adds `daily_usage.shard` (0 to 15) and makes the primary key `(tenant_id, usage_date, shard)`. Writers add to a random shard and readers sum them, because every accepted message and every recorded attempt queued on one row. No requirement changes.
- **CR-24 (C.5.4, NFR-SCAL-04, ADR-0034; accepted by the author, 18 December 2026):** migration `0021` adds `lookup.due_job_count(max_n)` and the login role `webhook_scaler`, which may execute it and read no table. The autoscaler could not count jobs under forced RLS. No requirement changes.
- **CR-25 (FR-APP-03, FR-DEL-15, FR-TRN-01, FR-DST-01, FR-DST-02, FR-INB-01, FR-INB-02, FR-BIL-01 to FR-BIL-03, FR-SEC-05, FR-LOG-01, FR-LOG-03, FR-LOG-04; accepted by the author, 19 December 2026):** the dashboard gets controls for V2 features that had only API routes: event types and their JSON schema, endpoint destination kinds (`http`, `s3`, `kafka`) with ordered delivery and transform templates, inbound sources, usage and plan, the tenant's payload encryption setting, and message detail with single replay and a bulk-replay task that refreshes itself. Reason: these features could be used only through the API. Dashboard only: no backend, API, schema or migration change. Tenant deletion stays API-only. No requirement changes.
- **CR-26 (FR-AUTH-01, FR-AUTH-04, FR-APP-03, FR-DST-01, FR-DST-02, FR-INB-01, FR-BIL-03, FR-SEC-05, FR-LOG-01, FR-LOG-03; Accepted by the author, 19 December 2026):** browser end-to-end tests of the dashboard. Adds `@playwright/test` (Apache-2.0, exact version) as a development dependency of the dashboard, the tests in `dashboard/e2e/`, and a CI job `e2e` that runs them in Chromium against the Compose stack. Every flow also checks that no secret is in a URL, that the browser reaches the API only through the dashboard, that session cookies are HttpOnly, and that the console has no unexpected error. Reason: the screens of CR-25 were checked by hand only. No runtime change. No requirement changes.
- **CR-27 (C.5.4, DB-04, NFR-REL-03; proposed, 19 December 2026):** migration `0022` replaces `lookup.due_tenants()` with the same rows and filters. A tenant whose endpoints are all disabled, paused or behind an open breaker is skipped after one look at its endpoints instead of after reading its whole backlog, and the function is PL/pgSQL so a connection can keep its plan. Run 8 found this query to be the main contributor to the Kafka noisy-neighbour miss. No requirement changes.
- **CR-28 (production readiness programme; accepted by the author, 22 December 2026):** the scope after V2 adds the fixes for the production-readiness audit (`audit/production-readiness/`, P1-01 to P3-04), a dashboard redesign on the CR-29 tokens, HA PostgreSQL with PITR (CloudNativePG), object storage (Garage), logs (Loki), traces (Tempo), alert rules with runbooks (Alertmanager), deploy environments with rollback, and OpenBao (ADR-0038). Plan: `docs/PRODUCTION-PLAN.md`; schedule: six sprints in `docs/SPRINT-PLAN.md`. Account features (P2-05: password reset, email verification, lockout) are not part of it and need their own change request. No requirement row changes here; each block names the IDs it affects.
- **CR-29 (dashboard styling, ADR-0018; accepted by the author, 21 December 2026):** the dashboard's styles are built with Tailwind CSS v4 (`tailwindcss` and `@tailwindcss/turbopack`, MIT, development dependencies) instead of hand-written CSS alone. The colour and size tokens move into Tailwind's `@theme`, so utilities such as `bg-panel` and `text-muted` use the same values; the existing element and component rules move into `@layer base` and `@layer components`, so utilities can override them and pages can move to utilities one at a time. The dark sidebar and top-bar layout (`nav.tsx`, `icons.tsx`, `empty.tsx`) comes with it. Reason: one maintained styling system instead of a growing hand-written stylesheet (PRODUCTION-PLAN decision 2). Dashboard only: no backend, API, schema or requirement change; the CSP is unchanged because the CSS is still a static file. (CR-28 is the number reserved by `docs/PRODUCTION-PLAN.md`.)
- **Design correction to S8 (ADR-0033, V2-VERIFY-03, 18 December 2026; no requirement changes):** as first built, only the worker-to-egress-proxy hop used mTLS, every container mounted all keys including the CA's, the services could not read them, no service on the internal network could resolve a public name (so no endpoint with a host name could be saved or delivered to), and the stack had no `partitions` service. `docker-compose.split.yml` now meets NFR-SEC-08 on every hop; `scripts/split-smoke.sh` is the S8 exit check (mTLS refusal, direct worker egress fails, failure isolation).
- **Design correction to S5 (NFR-SEC-09, 18 December 2026; no requirement changes):** as first built, the `pq-tls` proxy issued no certificate, so every TLS handshake failed. `scripts/pq-smoke.sh` is the TLS test that names the negotiated group.
- **Design corrections to S6, S7 and S9 (ADR-0034, ADR-0035, 18 December 2026; no requirement changes):** see those ADRs. State and open gates: `docs/V2-IMPLEMENTATION-TRACKER.md`.
- **V2 Sprint Completions (DS-1.6..DS-1.15, ADR-0018..0030):**
  - **S1–S3:** Hardened Debian 13 distroless images, Toxiproxy chaos tests, Syft SBOM + keyless `cosign`, ZAP scan, ordered delivery (`FR-DEL-15`), usage metering/plans (`FR-BIL-01..03`), inbound webhooks (`FR-INB-01..03`), plus D1–D4 fixes (`SecretUnsealError`, advisory-locked maintenance, event-type restore, partial unique app external ID, SHA-pinned CI + Trivy backup scan).
  - **S4 (`DS-1.9`):** Declarative JSON transformation DSL (`domain/transform.py`) and nullable per-job `delivery_jobs.body` (`migrations/0016_s4_transformations.py`).
  - **S5 (`DS-1.10`):** OpenTelemetry OTLP/HTTP distributed tracing (`FR-OPS-08`), FIPS 204 `mldsa65` signatures (`FR-SEC-08`) with Python/Node/Go contract verifiers, and Caddy `X25519MLKEM768` PQ TLS (`NFR-SEC-09`).
  - **S6 (`DS-1.11`):** Pure SigV4 `HttpxObjectStorage`, `s3` endpoints (`FR-DST-02`), and verified gzip+AES-256-GCM S3 archiving before retention deletion (`FR-OPS-09`, `cli/admin.py fetch-archive`).
  - **S7 (`DS-1.12`):** Transactional `job_outbox`, `OutboxRelay`, Kafka consumer with PostgreSQL fencing (`NFR-SCAL-02`), and SSRF-checked `kafka` endpoints (`FR-DST-01`).
  - **S8 (`DS-1.13`):** Split ASGI apps (`ingestion_app`, `management_app`, `NFR-SCAL-03`), mTLS-protected SSRF egress proxy (`webhooks.egress.main`, `NFR-SEC-07`), and ECDSA P-256 mTLS (`NFR-SEC-08`).
  - **S9 (`DS-1.14`):** `infra/k8s/base` manifests + default-deny `NetworkPolicy` (`NFR-SEC-10`), KEDA PostgreSQL scaler (`NFR-SCAL-04`), and OpenTofu IaC + `scripts/k8s-up.*` (`NFR-MAIN-04`).
  - **S10 (`DS-1.15`):** V2 benchmark harness (`tools/load-tests/run-v2-bench.sh`, `docs/benchmarks-v2.md`, `NFR-PERF-07`).
