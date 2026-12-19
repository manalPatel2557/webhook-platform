# V2 Benchmarks (NFR-PERF-07)

V2 performance comparison across three topologies under laptop conditions
(same baseline hardware as [docs/benchmarks.md](benchmarks.md)):

- **V1/Postgres Monolith:** `docker-compose.yml` + `tools/load-tests/compose.bench.yml`
- **V2/Kafka Outbox:** `--profile kafka` with `WEBHOOK_QUEUE_BACKEND=kafka`
- **V2/Split Services + Egress Proxy:** `docker-compose.split.yml`

## Known V1 Limits (recorded per D5 before V2 measurement)

1. `delivery_attempts` list & endpoint-attempt queries were optimized in CR-09 (migration 0006)
   and `lookup.due_tenants()` in CR-11 (migration 0007); remaining V1 bottlenecks on the single
   16 GB laptop are single-tenant worker concurrency (10-in-flight cap per endpoint, DB-13) and
   API CPU (~34 ms/msg under 4 uvicorn workers).
2. `tools/load-tests/run-v2-bench.sh` runs the five scenarios of run 4 and needs Docker only.

## Run 8: noisy neighbour on the Kafka queue, 19 December 2026 (NFR-REL-03)

Repeats the scenario that run 7 missed, on `c888734`, with the fair-share changes of PRs 35 and 40. Same laptop, load and settings as
run 7, but three pairs of runs, each half on a fresh stack. Tenant B sends 5/s to healthy endpoints: alone, then while tenant A
sends 50/s to endpoints that answer 500. **The target (a rise under 5%) was met in two pairs and missed in one, so it is not met reliably.**

| Measure | Run 7 | Pair 1 | Pair 2 | Pair 3 |
| --- | --- | --- | --- | --- |
| B's p95 lag, alone | 242 ms | 215 ms | 212 ms | 212 ms |
| B's p95 lag, with A | 1,685 ms | 355 ms | 212 ms | 219 ms |
| Rise (target < 5%) | +596% | **+65%** | -0.1% | +3% |
| B's API p95, alone / with A | 65 / 4,700 ms | 38 / 325 ms | 51 / 66 ms | 71 / 67 ms |
| API CPU, one sample at the end of B's load | 357% | 206% | 107% | 111% |

- Every run is complete: all of B's deliveries succeeded, all of A's messages were accepted, and every pointer written was published and consumed.
- **An earlier series is discarded:** +212%, +23% and +9%, measured while the laptop ran on battery. This one ran on mains power,
  checked before every stack. Whether run 7 ran on battery is not known.
- Method: the `lag` and `noisy` steps of `run-v2-bench.sh kafka`, three times, without publishing PostgreSQL's port (5432 was in use).

### Where the lag comes from

A second series, also on mains power, timed each stage of B's deliveries and every SQL statement. The added timing slows the stack a
little, so compare these figures only with each other. Each figure is a fresh stack.

| Setup | B's p95 lag | Average | Against B alone | Time in `lookup.due_tenants` |
| --- | --- | --- | --- | --- |
| Kafka, B alone | 219, 215, 214 ms | 216 ms | | 15 s |
| Kafka, with A | 234, 273, 245 ms | 251 ms | **+16%** | 49 to 61 s |
| Kafka, with A, cheaper `due_tenants` | 230, 219, 220 ms | 223 ms | +3% | 8 to 9 s |
| Kafka, with A at 25/s | 223, 211 ms | 217 ms | +1% | 27 to 29 s |
| PostgreSQL queue, with A | 252, 247, 249 ms | 249 ms | not measured | 23 to 24 s |

- **Main contributor: `lookup.due_tenants`**, which each worker calls to find tenants with due work. While A's endpoints are blocked, it
  reads through A's whole backlog (about 3,500 blocks a call) to find nothing to send, and PostgreSQL plans the query again on every call.
- **Why Kafka suffers more:** arriving pointers wake the workers, so they call it about 4,750 times a run, against 3,350 on the PostgreSQL
  queue. The outbox adds load to the same database. No single stage explains the rise: the API's transaction, the pick-up
  and the start of the attempt all get slower.
- The cheaper version skips tenants without a usable endpoint and keeps its query plan. It was changed only in the throwaway database, and
  the two changes were not tested apart. Run 8 used the original; migration 0022 (CR-27) has the cheaper version, and the
  benchmark has not been repeated on it.
- **Spikes are not fully explained.** In every Kafka run with A at full load the laptop's clock speed fell at some point; in the worst run B's
  p95 reached 587 ms in that stretch. The PostgreSQL and half-load runs had no such drop. That is a match in time, not proof.
- Two or three runs per setup, on one laptop: the ranges of the normal and the cheaper version do not overlap, but it is a small sample.

## Run 7: final verification, 18 December 2026

Run 4's conditions and scenarios ([docs/benchmarks.md](benchmarks.md): laptop, 4 API processes, 4 workers, 2
endpoints, 1 KB payload, rate limits raised), on `64d61bd` plus the V2 verification changes of the release PR. Every scenario
ran once, on a fresh stack, with nothing else running. V1 is run 4's figure, not measured again.
Reproduce: `sh tools/load-tests/run-v2-bench.sh postgres|kafka|split`.

| Measure | V1 (`v1.1.0`, run 4) | V2, PostgreSQL queue | V2, Kafka queue | V2, split stack |
| --- | --- | --- | --- | --- |
| Peak, 500/s offered: accepted | 65.9/s, 1.03% errors | **85.7/s**, 0.03% errors | 63.5/s, 0.33% errors | 72.8/s, 0.04% errors |
| Peak: API p95 / p99 | 34.6 s / 46.0 s | 22.2 s / 29.2 s | 29.9 s / 38.9 s | 24.3 s / 32.0 s |
| Sustained, 100/s offered, 10 min: accepted | 65.1/s, 0.81% errors | **85.1/s**, 0.03% errors | 63.7/s, 0.33% errors | 68.0/s, 0.36% errors |
| Sustained: API p95 / p99 | p99 42.6 s | 21.9 s / 29.2 s | 30.0 s / 38.2 s | 29.2 s / 38.5 s |
| Delivery attempts, peak / sustained run | 2,093 / 10,587 | **3,915 / 17,197** | 3,075 / 13,235 | 2,758 / 11,139 |
| Delivery lag at 5/s, p95 (NFR-PERF-03) | 243 ms | 247 ms | 242 ms | 234 ms |
| Noisy neighbour: B's p95 lag (NFR-REL-03, < 5% rise) | 255 ms (+4.7%) | 250 ms (+1%), met | **1,685 ms (+596%), missed** | 230 ms (no rise), met |
| Worker kill at 20/s | 7,200/7,200; 6 re-attempted | 7,200/7,200; p95 lag 186 ms | 7,202/7,202; p95 605 ms | 7,202/7,202; p95 558 ms |

What it shows:

- **Targets missed by every version on this laptop:** NFR-PERF-01 (p99 < 50 ms at 500/s) and NFR-PERF-02
  (1,000/s, < 0.1% errors). The API processes use all of their CPU (about 400%).
- **The Kafka queue is slower than the PostgreSQL queue here.** It adds a broker and an outbox write to the same
  PostgreSQL transaction. It also missed noisy-neighbour isolation: tenant A's load raised the API's CPU to 357%
  (PostgreSQL queue: 69%). Not diagnosed, and from one run. Repeated in run 8 below.
- **The split stack** costs about 20% of sustained ingestion against the single stack.
- **Lease recovery after a worker kill was not exercised:** the killed worker held no job in any run. Nothing was lost
  or delivered twice. Run 6 exercised it (60 s).
- A first Kafka run was discarded: the broker of `docker-compose.yml` had never started, so it measured the workers'
  fallback. The script now refuses to run without a broker and records what went through it: every pointer written was
  published and consumed (77,668 in the sustained run).
- One run each: differences under about 10% are noise on this laptop.
