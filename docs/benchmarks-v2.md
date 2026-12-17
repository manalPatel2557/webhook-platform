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
2. `run-v2-bench.sh` (`tools/load-tests/run-v2-bench.sh`) runs `ingest.js` and exports k6 JSON
   summaries without modifying threshold expectations (`docs/benchmarks.md`).

## Comparison Matrix (run `tools/load-tests/run-v2-bench.sh` on Docker host)

| Configuration | Ingestion throughput | Ingestion p95 / p99 | Delivery lag p95 | Errors | Status |
| --- | --- | --- | --- | --- | --- |
| V1 Monolith (`v1.1.0`, run 4) | 65.9 msg/s at 500/s offered; 65.1 msg/s sustained | 34.6 s / 46.0 s at 500/s offered | 243 ms (5 msg/s) | 1.03% peak, 0.81% sustained | Measured (`docs/benchmarks.md` run 4) |
| V2 Postgres Monolith (`6de874e`, run 4) | 66.3 msg/s at 500/s offered; 52.0 msg/s sustained | 28.7 s / 34.4 s at 500/s offered | 250 ms (5 msg/s) | 0% peak, 0.07% sustained | Measured (`docs/benchmarks.md` run 4; delivery under load and noisy neighbour worse) |
| V2 Kafka Outbox (`WEBHOOK_QUEUE_BACKEND=kafka`) | _pending Docker run_ | _pending Docker run_ | _pending Docker run_ | _pending_ | Pending execution |
| V2 Split + Egress Proxy (`docker-compose.split.yml`) | _pending Docker run_ | _pending Docker run_ | _pending Docker run_ | _pending_ | Pending execution |

> [!NOTE]
> Never invent numbers: populate the pending V2 rows after running
> `sh tools/load-tests/run-v2-bench.sh` on the target host with Docker running.
