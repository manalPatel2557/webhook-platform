#!/usr/bin/env sh
# NFR-PERF-07: Reproduce V2 laptop benchmark (monolith Postgres vs Kafka queue vs split).
set -eu

ENV_FILE="${1:-.env}"
RESULTS_DIR="${RESULTS_DIR:-tools/load-tests/results}"
mkdir -p "$RESULTS_DIR"

run_case() {
  name="$1"
  shift
  echo "=== V2 Benchmark: $name ==="
  docker compose -p "whbench_$name" --env-file "$ENV_FILE" "$@" up -d --build --wait
  k6 run --summary-export "$RESULTS_DIR/${name}-ingest.json" tools/load-tests/ingest.js || true
  docker compose -p "whbench_$name" --env-file "$ENV_FILE" "$@" down -v
}

run_case "postgres_monolith" -f docker-compose.yml -f tools/load-tests/compose.bench.yml
WEBHOOK_QUEUE_BACKEND=kafka run_case "kafka_outbox" \
  --profile kafka -f docker-compose.yml -f tools/load-tests/compose.bench.yml

echo "Results exported to $RESULTS_DIR. Record measured numbers in docs/benchmarks-v2.md."
