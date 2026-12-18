# Benchmarks (NFR-PERF-01 to 07)

Every run states its conditions (NFR-PERF-06). Queue latency and HTTP latency are reported
separately; both come from the database (`tools/load-tests/delivery.sql`), because V1.0 has no
metrics (CR-05).

## Run 6 — 18 December 2026, V2 optimised + worker JIT off, against V1 and V2 of run 4

Run 5's code plus `jit = off` on the worker's connections (diagnosis below). Same driver, overlays
and conditions as runs 4 and 5; each scenario once, on a fresh stack.

| Measure | V1 (run 4) | V2 (run 4) | V2 + JIT off (run 6) |
| --- | --- | --- | --- |
| Lag, 5 msg/s: queue p95 | 243 ms | 250 ms | **237 ms**; 1,202/1,202 |
| Noisy neighbour: B's queue p95 | 255 ms (+4.7%) | 1,362 ms (+444%) | **255 ms** (+7.8% on this run's lag, +5.0% on V1's); 1,200/1,200; postgres 15% |
| Worker kill, 20 msg/s | 6 re-attempted after 60.3 s; queue p95 92 s | 0 re-attempted; p95 4.7 s | **4 re-attempted after 60.4 s** (lease), no duplicate 2xx; 7,202/7,202; queue p95 5.6 s |
| Peak 500/s: accepted | 65.9 msg/s, 1.03% errors | 66.3 msg/s, 0% | **88.0 msg/s**, 0.23% errors |
| Peak: delivery | 2,093 attempts (≈16/s) | 286 (≈2/s) | **2,356** (≈18/s) |
| Sustained 100/s, 10 min: accepted | 65.1 msg/s, 0.81% errors | 52.0 msg/s, 0.07% | **71.9 msg/s**, 0.64% errors |
| Sustained: delivery | 10,587 attempts (≈17.6/s) | 773 (≈1.3/s) | **9,948** (≈16.6/s) |
| CPU, sustained at 5 min | api 406%, postgres 317%, workers 5–89% | api 393%, postgres 459%, workers 0–7% | api 410%, postgres 344%, workers 5–68% |

V2 now matches V1 on delivery, ingests 10–35% more, and the noisy-neighbour regression is gone
(B's rise is at the 5% line of NFR-REL-03: within this laptop's run-to-run noise, so repeat runs
decide met or missed). Worker-kill lease recovery was exercised for the first time on V2 and is
within NFR-REL-05's 2 minutes. Still missed by both versions: NFR-PERF-01 (p99 < 50 ms at
500/s) and NFR-PERF-02 (1,000 msg/s, < 0.1% errors) on this hardware.

## Run 5 — 18 December 2026, V2 optimised (`v2-optimize`) against run 4's V2

Run 4's conditions, driver and overlays unchanged (including `WEBHOOK_PLAIN_OWNER=false`), one
fresh stack per scenario, each scenario once. Code: `main` (`10c6761`) plus migration 0020
(`daily_usage` sharded over 16 rows per tenant and day), one transaction per message when the
tenant does not encrypt payloads, and the rate-limit counts skipped for endpoints without a limit.

| Measure | Run 4 V2 | Run 5 V2 optimised | Change |
| --- | --- | --- | --- |
| Peak, 500/s offered: accepted | 66.3 msg/s (7,957), p99 34.4 s | **97.9 msg/s** (11,747), p99 29.5 s, 0.05% errors | **+48%** |
| Sustained, 100/s for 10 min: accepted | 52.0 msg/s, 0.07% errors, p99 40.9 s | **85.5 msg/s**, 0.17% errors, p99 31.4 s | **+64%** (V1: 65 msg/s); errors above the 0.1% target |
| Delivery under load | Peak 286 attempts (≈2/s); sustained 773 (≈1.3/s) | Peak 1,227 (≈10/s); sustained 1,943 (≈3.2/s) | 2.5–4× better, still far below V1's 16–17/s |
| Lag, 5 msg/s (NFR-PERF-03) | Queue p95 250 ms | Queue p95 244 ms, p99 269 ms; 1,200/1,200 | Same |
| Worker kill, 20 msg/s | Queue p95 4.7 s; 0 re-attempted | Queue p95 **281 ms**, max 737 ms; 7,200/7,200; 0 re-attempted | Better; lease recovery still not exercised |
| Noisy neighbour, B's p95 lag | 1,362 ms | **5,360 ms**, p99 7.1 s; 1,202/1,202 | **Worse**, see note |
| CPU at 5 min, sustained | api 393%, postgres 459%, workers 0–7% | api 406%, postgres 380%, workers 0.4–8% | Workers still idle |

Notes:

- Ingestion gained most: the per-message transaction and the hot usage row were the limit there.
- Delivery under load is still starved with idle workers and a busy PostgreSQL: 20 send slots at
  about 70 ms HTTP could do far more than 10/s, so the cost is in the claim and RECORD statements
  while PostgreSQL is saturated. Not yet diagnosed; next step is `pg_stat_statements` or lock waits
  during the sustained run.
- Noisy neighbour: in this run tenant B's API p95 was 1.0 s (run 4: 106 ms) at the same load, which
  points to machine noise as well as delivery; tenant A again made almost no attempts (42 against
  run 4's 24; its endpoints' breakers open, FR-DEL-07). Repeat this scenario before drawing a
  conclusion.

### Delivery diagnosis (18 December 2026): JIT on the claim query

Profile: 100 msg/s for 4 min, 4 workers, `pg_stat_statements` and `pg_stat_activity` samples
(driver `profile.sh`, overlay enabling `pg_stat_statements`; not committed).

- Workers waited on `Lock: tuple` (the endpoint rows). RECORD's `lock_for_record` averaged 640 ms
  and CLAIM 3 (`_LEASE`) 733 ms.
- On an idle database with 24k pending jobs, `_LEASE` took 1.7 s, of which **1.65 s was LLVM JIT
  compilation** (150 functions, inlining and optimisation); with `jit = off` it took 53 ms. V2's
  ordered-delivery `NOT EXISTS` subplan is costed as a sequential scan per row, which lifts the
  estimate to about 840k, above `jit_above_cost` (100k) and the inline/optimise thresholds (500k).
  Each claim compiled for 1.7 s while holding its endpoints, and RECORD queued behind it. V1's
  query stayed under the threshold.
- Fix: the worker connects with `server_settings={"jit": "off"}` (`worker/main.py`).

| Same profile | JIT on | JIT off |
| --- | --- | --- |
| `_LEASE` mean | 733 ms | **15.5 ms** |
| `lock_for_record` mean | 640 ms | 174 ms |
| Jobs delivered in 4 min | 1,820 (≈7.6/s) | **4,927 (≈20.5/s)**, above V1's 16–17/s |
| Ingestion accepted | 81.7 msg/s, 0.05% errors | 68.7 msg/s, 0.45% errors |
| CPU | postgres 228%, workers 2–18% | postgres 282%, workers 3–76% |

What is left: RECORD still waits about 170 ms on its endpoint row, the per-endpoint lock order of
DB-15 with 2 endpoints (run 3). Ingestion fell as delivery took a share of PostgreSQL. CLAIM 3
still reads every pending job of an endpoint to pick 10 (30 ms at 12k per endpoint), which grows
with the backlog. Each figure is from one run.

## Run 4 — 17 December 2026, V1 (`v1.1.0`) versus V2 (`main`), NFR-PERF-07

### Conditions (identical for both versions, NFR-PERF-06)

| Item | Value |
| --- | --- |
| Hardware, Docker | As run 1: i5-1240P (16 threads), 16 GB RAM, Docker Desktop engine 29.10.1, WSL 2 VM with 16 CPUs and 7.6 GB |
| Commits | V1: tag `v1.1.0` (`8e842d6`), built from a separate git worktree. V2: `main` at `6de874e` |
| Stack | `docker-compose.yml` + `tools/load-tests/compose.bench.yml` + a run overlay (below), project `whbench`; k6 → caddy → api. Each scenario on a **fresh stack** (`down -v`, `up`); one stack at a time; V1 ran first, then V2 |
| PostgreSQL | 16.16, image defaults as run 1 |
| API | 4 uvicorn processes (`WEBHOOK_API_PROCESSES=4`); Valkey rate limiter on, limits raised to 100,000,000 per minute (one k6 IP and key would otherwise be throttled at 10/s) |
| Workers | **4** in every scenario (`--scale worker=4`); 100 sends in flight per worker, 10 per endpoint (DB-13) |
| Tenants, endpoints | 1 tenant per k6 run, 1 application, **2 endpoints** subscribed to every type (2 jobs per message) |
| Receivers | Caddy answering `200 ok`; for the noisy tenant a second Caddy answering `500` (203.0.114.11, same isolated bridge) |
| Payload | 1,024-byte `data` string (envelope about 1.1 KB) |
| Load generator | k6 2.4.0 (`grafana/k6:2.4.0`), `tools/load-tests/ingest.js` (identical in both versions), constant-arrival-rate, 200 pre-allocated / 1,000 max VUs |
| Mode | `WEBHOOK_DEV_MODE=true`; Kafka, tracing, S3, egress proxy and split services off (V2 defaults) |
| Measures | Ingestion from k6 (`http_req_duration`, accepted = 202 checks). Queue latency (accepted → first attempt started) and HTTP latency from `tools/load-tests/delivery.sql` with an explicit tenant filter. CPU from one `docker stats` sample (noisy: at the end; peak: at 60 s; sustained: at 5 min) |

V2 needed one workaround: on a fresh volume its postgres exits, because `init-roles.sh` runs
`ALTER ROLE webhook_owner NOSUPERUSER` (`WEBHOOK_PLAIN_OWNER=true`) and PostgreSQL 16 refuses
that on the bootstrap user ("The bootstrap user must have the SUPERUSER attribute"). The V2 runs
set `WEBHOOK_PLAIN_OWNER=false`, so the owner stays a superuser as in V1. The owner role is used
only by `migrate` and `partitions`, not on the measured paths. Fixed afterwards by V2-VERIFY-02
(ADR-0032): a separate bootstrap superuser, so no workaround is needed.

### Scenarios

1. **Lag**: 5 msg/s for 2 min.
2. **Noisy neighbour**: tenant A sends 50 msg/s for 150 s to 2 endpoints answering 500; tenant B
   starts 15 s later and sends 5 msg/s for 2 min to healthy endpoints (scenario 1's load). B's
   figures are compared with scenario 1.
3. **Worker kill**: 20 msg/s for 3 min; at 60 s `docker kill -s KILL` one of the 4 workers (not
   restarted); measured 150 s after the load ends.
4. **Peak**: 500 msg/s offered for 2 min.
5. **Sustained**: 100 msg/s offered for 10 min (run 3's load).

### Results

| Measure | Target | V1 (`v1.1.0`) | V2 (`main`) | Verdict |
| --- | --- | --- | --- | --- |
| Ingestion peak (NFR-PERF-01) | p99 < 50 ms at 500 msg/s | **65.9 msg/s** accepted, 1.03% errors; p50 13.7 s, p99 46.0 s; 52,017 iterations dropped | **66.3 msg/s** accepted, 0% errors; p50 16.1 s, p99 34.4 s; 52,044 dropped | Both **missed**; same capacity, V2 fewer errors |
| Sustained ingestion (NFR-PERF-02) | 1,000 msg/s, 10 min, < 0.1% errors | 100/s offered: **65.1 msg/s** accepted, **0.81%** errors, p99 42.6 s | 100/s offered: **52.0 msg/s** accepted, **0.07%** errors, p99 40.9 s | Both **missed**; V2 accepts **20% less** |
| Delivery lag (NFR-PERF-03) | p95 < 1 s, healthy endpoints | Queue p50 106 ms, **p95 243 ms**, p99 266 ms; HTTP p95 13 ms; 1,200/1,200 succeeded | Queue p50 120 ms, **p95 250 ms**, p99 268 ms; HTTP p95 8 ms; 1,200/1,200 succeeded | Both **met** |
| Noisy neighbour (NFR-REL-03) | B's p95 lag rises < 5% | B: p95 **255 ms** (+4.7%), p99 281 ms; 1,202/1,202 succeeded. Postgres 17% CPU | B: p95 **1,362 ms (+444%)**, p50 784 ms, p99 1,702 ms; 1,202/1,202 succeeded. Postgres 52% CPU | V1 **met** (barely); V2 **missed**, and over the 1 s lag target |
| Worker kill (NFR-REL-01, 05) | no loss; reclaimed within 2 min | 7,200/7,200 jobs succeeded; 6 jobs held by the killed worker re-attempted after **60.3 s** (lease); no duplicate 2xx. Queue p95 92 s (40 jobs/s is above V1's delivery rate) | 7,202/7,202 succeeded; queue p95 **4.7 s**, max 5.7 s; **0 jobs re-attempted**: the killed worker held no claim, so lease recovery was not exercised | V1 **met**; V2 no loss, recovery **not measured** |
| Delivery under load | — | Peak: 2,093 attempts in about 2.2 min (≈16/s); sustained: 10,587 attempts in about 10 min (≈17/s) | Peak: **286** attempts (≈2/s); sustained: **773** attempts (≈1.3/s); worker CPU 0–7% | **V2 much worse** |
| CPU (`docker stats`) | — | Peak: api 402%, postgres 380%, workers 8–79%. Sustained: api 406%, postgres 317%, workers 5–89% | Peak: api 380%, postgres 371%, workers 4–7%. Sustained: api 393%, postgres 459%, workers 0–7% | V2 postgres busier, workers idle |

### Where V2 is worse

1. **Delivery starves while ingestion is heavy.** With the API saturated, V2 delivered about a
   tenth of V1's attempts (1.3/s against 17/s in the sustained run) while its workers sat near 0%
   CPU and PostgreSQL used more CPU than V1. At light load (20 msg/s) V2 delivered faster than
   V1 (queue p95 4.7 s against 92 s), so the difference appears only under ingestion pressure.
   The cause is not diagnosed; the V2 additions on the ingestion and claim paths (ordered-delivery
   index and claim filter, `daily_usage` counter row, plan-limit check, outbox) are where to look.
2. **Noisy neighbour.** A tenant whose endpoints all fail raised a healthy tenant's p95 lag from
   250 ms to 1.36 s in V2 (V1: 243 → 255 ms). PostgreSQL CPU was 3× V1's during that scenario.
3. **Sustained ingestion** accepted 20% fewer messages (52 against 65 msg/s), with fewer errors.
4. **The Compose stack does not start as committed** (above).

### Run notes

- V1's first noisy-neighbour run was discarded: its owner role is a superuser, so the per-tenant
  `SET app.tenant_id` did not filter and both tenants' figures were mixed. It was repeated on a
  fresh stack with explicit tenant filters; that first run also showed API p95 of about 4 s
  (against 42 ms in the repeat), which is laptop noise to keep in mind for single runs.
- V1 here ingests less than run 3 (65 against 95 msg/s): V1.1 added the Valkey rate limiter, usage
  and audit work to each request since run 3. Both versions in this run share those costs.
- Each scenario ran once; differences under about 10% are within run-to-run noise on this laptop.
- Not run: Kafka queue backend and split services with the egress proxy (off by the author's
  decision, 2026-12-17), list queries (NFR-PERF-04), 1 versus 4 workers (NFR-SCAL-01).

### Reproduce run 4

V1 from a worktree (`git worktree add <dir> v1.1.0`), V2 from `main`; per scenario, on a fresh stack:

```
docker compose -p whbench --env-file <bench.env> -f docker-compose.yml -f tools/load-tests/compose.bench.yml -f tools/load-tests/compose.run4.yml up -d --scale worker=4
docker run --rm --network whbench_default -v "$PWD/tools/load-tests:/s:ro" -e RATE=5 -e DURATION=2m grafana/k6:2.4.0 run /s/ingest.js
docker compose -p whbench exec -T postgres psql -U webhook_bootstrap -d webhooks -v since="<run start>" -v tenant=<ten_...> -f - < tools/load-tests/delivery.sql
docker compose -p whbench exec -T postgres psql -U webhook_bootstrap -d webhooks -v since="<run start>" -v tenant=<ten_...> -f - < tools/load-tests/recovery.sql
docker compose -p whbench down -v --remove-orphans
```

The noisy tenant adds `-e RATE=50 -e DURATION=150s -e RECEIVER=http://203.0.114.11:9000/fail`.
On commits before ADR-0032, use `-U webhook_owner`, and for V2 set `WEBHOOK_PLAIN_OWNER: "false"` on postgres.

## Run 3 — 14 December 2026, after CR-11 (`due_tenants()` probe), dev machine

Same conditions as run 2's sustained run (4 API processes, 4 workers, 2 endpoints, 100 msg/s
offered for 10 min, fresh stack), plus migration 0007.

| Measure | Run 3 | Run 2 |
| --- | --- | --- |
| `due_tenants()` with ~100k due jobs | 2.4 ms idle (old query on the same data: 60 ms); **16 ms** at the end of the run with 102k pending | 134 ms |
| Ingestion accepted | **95 msg/s**, 0.04% errors, p50 4.9 s, p99 24.6 s | 88 msg/s, 0.14% errors, p99 30.3 s |
| Delivery | about **22 attempts/s**; 102,073 jobs pending at the end; HTTP p95 143 ms | about 19 attempts/s |
| CPU (`docker stats` at 5 min) | api 408%, **postgres 402%**, workers 89 / 41 / 27 / 5% | postgres 620% |

`due_tenants()` no longer grows with the backlog, but it was not what held delivery back. What
limits delivery now is per endpoint: each attempt locks its endpoint row (`FOR NO KEY UPDATE`,
the DB-15 lock order) at ATTEMPT START and RECORD, and an endpoint has at most 10 sends in
flight (DB-13), so with 2 endpoints the sends queue on two rows while ingestion keeps
PostgreSQL busy. That ordering is core to the claim design (ADR 0010); changing it is a design
decision, not a tuning step. Runs with more endpoints per tenant would show how far it spreads.

## Run 2 — 14 December 2026, after CR-08, CR-09, CR-10, dev machine

Same machine, PostgreSQL settings, payload, receiver, k6 version and 2 endpoints as run 1. Changes:
the dispatcher no longer skips a tenant that is only at its endpoint caps, and its idle pause is
0.25 s (CR-08); attempts carry `endpoint_id` with an index for route 31 (CR-09, migration 0006);
the API runs **4 uvicorn processes** (CR-10). Workers: 1 for the lag and 500/s runs, **4**
(`--scale worker=4`) for the sustained run. Each run on a fresh stack except the 500/s run, which
followed the lag run.

| Requirement | Target | Load | Result | Run 1 | Verdict |
| --- | --- | --- | --- | --- | --- |
| NFR-PERF-01 ingestion latency | p99 < 50 ms at 500 msg/s | 500 msg/s offered, 2 min | **117 msg/s** accepted, 0.01% errors; p50 7.3 s, p99 24.3 s. CPU: api 409% (4 processes), postgres 318%, worker 96% | 75 msg/s, p99 38 s | **Missed** |
| NFR-PERF-02 sustained ingestion | 1,000 msg/s for 10 min, < 0.1% errors | 100 msg/s offered, 10 min, 4 workers | 88 msg/s accepted, **0.14% errors**, p50 6.9 s, p99 30.3 s; postgres 620% CPU | 60 msg/s held, 0 errors | **Missed**; 100/s is above capacity |
| NFR-PERF-03 delivery lag | p95 < 1 s | 10 msg/s, 30 s, 1 worker | Queue **p50 134 ms, p95 306 ms, p99 317 ms**; HTTP p50 8 ms, p95 13 ms; 600/600 succeeded | p95 2.18 s | **Met** at low load |
| NFR-PERF-03 under load | — | 100 msg/s (200 jobs/s), 4 workers | About 19 attempts/s; 95,436 jobs pending at the end; HTTP p95 190 ms | 33/s at 60 msg/s | Backlog grows |
| NFR-PERF-04 list queries | p95 < 300 ms with 1M attempts | 1,013,319 attempts, 553,643 messages; 20 iterations/s × 3 lists, 2 min, workers stopped | All three lists: **p50 15 ms, p95 25 ms, p99 31 ms**, 0 errors. Route 31 single query 1.7 ms (index scan per partition) | Route 31 8.4 s, 48% timeouts | **Met** |
| NFR-PERF-05 pools | Pools, no per-request connections | all runs | 4 API pools + 4 worker pools within `max_connections` 100; no connection errors | | **Pass** |

### What limits it now

1. **`due_tenants()` grows with the backlog.** It groups every due job on each call (134 ms with
   95k due jobs), and every worker calls it on every pass; PostgreSQL reached 620% CPU in the
   sustained run. A cheaper form (for example reading `delivery_jobs_due_global` per tenant, or
   caching it for a pass interval) changes C.5.4/C.5.6 and needs the author's decision.
2. **Two hot endpoint rows.** Every attempt locks its endpoint row (`FOR NO KEY UPDATE`, the lock
   order of DB-15), so with 2 endpoints the 4 workers mostly wait on each other (two workers near
   idle). More endpoints spread this; it is the design's per-endpoint ordering, not a defect.
3. **The API path is CPU-heavy**: about 34 ms of CPU per accepted message (4 cores for 117 msg/s).
   Profiling the request (several statements per message, RLS settings, JSON canonicalisation) is
   the next step before more processes.
4. On this laptop the load generator, PostgreSQL, the API and the workers share 16 threads, so
   absolute numbers are low; the ratios between runs are the useful part.

## Run 1 — 14 December 2026, first baseline, dev machine

**These are laptop figures, not server figures.** The load generator, the receiver and the
platform share one machine.

### Conditions

| Item | Value |
| --- | --- |
| Hardware | Intel Core i5-1240P (12 cores, 16 threads), 16 GB RAM, NVMe SSD (WD SN740), Windows 11 Home |
| Docker | Docker Desktop, engine 29.10.1, WSL 2 VM with 16 CPUs and 7.6 GB RAM |
| Commit | `99f7f46` plus the uncommitted M7 block 7 changes (Caddy in front of the API) |
| Stack | `docker-compose.yml` + `tools/load-tests/compose.bench.yml`, project `whbench`; requests go k6 → caddy → api |
| PostgreSQL | 16.16, image defaults: `shared_buffers` 128 MB, `work_mem` 4 MB, `effective_cache_size` 4 GB, `max_connections` 100, `synchronous_commit` on, `fsync` on |
| API | 1 uvicorn process; SQLAlchemy pool 5 + 10 overflow |
| Workers | 1 worker; at most 100 sends in flight, 10 per endpoint (DB-13) |
| Tenants, applications, endpoints | 1 tenant per run, 1 application, **2 endpoints** subscribed to every type (each message gives 2 jobs) |
| Receiver | Caddy answering `200 ok` immediately, on an isolated bridge (`compose.bench.yml`) |
| Payload | `data` with a 1,024-byte string; the stored envelope is about 1.1 KB |
| Load generator | k6 2.4.0 (`grafana/k6:2.4.0`), constant-arrival-rate executor |
| Mode | `WEBHOOK_DEV_MODE=true` (plain HTTP to the receiver) |

### Results

| Requirement | Target | Load | Result | Verdict |
| --- | --- | --- | --- | --- |
| NFR-PERF-01 ingestion latency | p99 < 50 ms at 500 msg/s | 500 msg/s offered for 2 min | Only **75 msg/s** accepted; 0.48% errors (timeouts); p50 10.4 s, p99 38.2 s; 50,285 requests not sent (k6 ran out of VUs) | **Missed** |
| NFR-PERF-02 sustained ingestion | 1,000 msg/s for 10 min, < 0.1% errors | not run at 1,000/s (capacity is about 75/s, row above); **60 msg/s for 10 min** instead | 35,985 accepted, **0 errors**, 16 dropped; p50 33 ms, p95 2.34 s, p99 5.03 s | **Missed** at the target rate; stable at 60/s |
| NFR-PERF-03 delivery lag | p95 < 1 s, healthy endpoints | 10 msg/s for 10 s (smoke run) | Queue p50 1.31 s, p95 2.18 s, p99 2.40 s; HTTP p50 33 ms, p95 40 ms; 202/202 succeeded | **Missed** |
| NFR-PERF-03 under load | — | 60 msg/s (120 jobs/s) for 10 min | Delivery throughput about **33 attempts/s**; 63,816 jobs still pending at the end; HTTP p50 55 ms, p95 89 ms, 0 failed | Backlog grows |
| NFR-PERF-04 list queries | p95 < 300 ms with 1M attempts | 1,028,992 attempts, 549,153 messages; 20 iterations/s × 3 lists, 2 min, worker stopped | Messages list (route 28) 23 ms, message attempts (route 30) 269 ms single query; **endpoint attempts (route 31) 8.4 s single query, idle database**; under load p50 30 s, 48% of requests timed out at 60 s | **Missed** (route 31) |
| NFR-PERF-05 pools | Pools, no per-request connections | all runs | One engine per process; no connection errors | **Pass** |

### What limits it

1. **API: one process, CPU-bound.** At 150 msg/s offered, the api container used 99.5% of one core
   while PostgreSQL used 90% (`docker stats`). The first lever is more API processes
   (uvicorn `--workers` or several `api` replicas behind caddy), then profiling the request path.
2. **Worker pacing.** When a tenant's endpoints are at their in-flight cap, the next claim finds
   nothing and the dispatcher skips the tenant for 1 s (`worker/dispatcher.py`, `SKIP`). With
   2 endpoints × 10 in flight, one tenant gets about 20 sends per second plus send time, which
   matches the 33 attempts/s measured and the 1.3 s lag at 10 msg/s.
3. **Route 31 has no supporting index.** Listing an endpoint's attempts joins every attempt to its
   job and sorts all of them (`Sort Method: external merge, Disk: 110 MB`). C.5.7 has no index on
   `delivery_attempts` by time, and attempts carry no `endpoint_id`. *(Optimized in CR-09 / migration 0006; see `docs/benchmarks-v2.md` for V2 comparisons.)*
4. **Known accepted limits (D5, CR-21):** After CR-08..CR-11, single-tenant throughput stays ~22
   deliveries/s (per-endpoint lock at `ATTEMPT START`/`RECORD` plus 10-in-flight cap DB-13) and the
   API spends ~34 ms CPU per message; `daily_usage` uses a single counter row per tenant-day;
   ordered delivery tracks database commit order so concurrent producers sharing an `ordering_key`
   must serialize externally; `hmac_sha256` inbound sources replay if reused after the 24 h key
   expires (prefer timestamped inbound schemes).

### Not covered by this run

- C.5.8 asks the NFR-PERF-04 benchmark to seed 1M attempts **per day for 30 days** and measure
  claim latency while partitions are dropped. This run seeded 1M attempts into one day and measured
  no claim latency; route 31 already misses its target at that size.
- Seeded IDs are random, not time-ordered ULIDs, so ID order differs from `created_at` order.

None of these is a V1.0 release gate (C.11.2: performance targets are measured and published).
Changing them changes the design (C.5.7, C.7.8, deployment), so they wait for the author's
decision. The target values stay as written until then; RB-1.5 sets them after the fixes are
decided.

### Reproduce

```
docker compose -p whbench --env-file <bench.env> -f docker-compose.yml -f tools/load-tests/compose.bench.yml up -d --build
docker run --rm --network whbench_default -v "$PWD/tools/load-tests:/s" -e RATE=500 -e DURATION=2m -e EMAIL=bench-<unique>@example.com grafana/k6:2.4.0 run /s/ingest.js
docker compose -p whbench exec -T postgres psql -U webhook_bootstrap -d webhooks -v since="<run start, UTC>" < tools/load-tests/delivery.sql
docker compose -p whbench stop worker
docker compose -p whbench exec -T postgres psql -U webhook_bootstrap -d webhooks -v tenant=<ten_...> -v messages=500000 < tools/load-tests/seed_attempts.sql
docker run --rm --network whbench_default -v "$PWD/tools/load-tests:/s" -e EMAIL=<the ingest EMAIL> grafana/k6:2.4.0 run /s/lists.js
docker compose -p whbench down -v
```

`<bench.env>` needs `POSTGRES_PASSWORD`, `WEBHOOK_OWNER_PASSWORD`, `WEBHOOK_APP_PASSWORD`, `WEBHOOK_WORKER_PASSWORD`,
`WEBHOOK_CURSOR_KEY`, `WEBHOOK_MASTER_KEY_FILE` (32 random bytes, base64) and
`WEBHOOK_DEV_MODE=true`.
