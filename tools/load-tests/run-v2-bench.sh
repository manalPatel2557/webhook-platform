#!/usr/bin/env sh
# NFR-PERF-07: the five scenarios of docs/benchmarks.md run 4, each on a fresh stack.
#   sh tools/load-tests/run-v2-bench.sh postgres|kafka|split [results directory]
# About 25 minutes. Run one at a time, with nothing else on the machine. Everything it starts is
# project "whbench" with throwaway secrets, removed at the end. Needs Docker only.
set -eu
export MSYS_NO_PATHCONV=1
cd "$(dirname "$0")/../.."
cfg=${1:?postgres, kafka or split}
case $cfg in postgres | kafka | split) ;; *) echo "unknown configuration $cfg"; exit 2 ;; esac
R=$(pwd -W 2>/dev/null || pwd)  # Git Bash: a path Docker for Windows accepts
W=${2:-tools/load-tests/results}
out=$W/$cfg
mkdir -p "$out"
out=$(cd "$out" && (pwd -W 2>/dev/null || pwd))
keys=$(mktemp -d)
keys=$(cd "$keys" && (pwd -W 2>/dev/null || pwd))
rand() { od -An -N24 -tx1 /dev/urandom | tr -d ' \n'; }
head -c 32 /dev/urandom | base64 >"$keys/master.key"
{ for v in POSTGRES_PASSWORD WEBHOOK_OWNER_PASSWORD WEBHOOK_APP_PASSWORD WEBHOOK_WORKER_PASSWORD WEBHOOK_CURSOR_KEY; do echo "$v=$(rand)"; done
  echo "WEBHOOK_MASTER_KEY_FILE=$keys/master.key"; echo WEBHOOK_DEV_MODE=true; echo WEBHOOK_API_PROCESSES=4
  echo WEBHOOK_RATE_IP_PER_MIN=100000000; echo WEBHOOK_RATE_KEY_PER_MIN=100000000; echo WEBHOOK_HTTP_PORT=18000
  [ "$cfg" = kafka ] && echo WEBHOOK_QUEUE_BACKEND=kafka || echo WEBHOOK_QUEUE_BACKEND=postgres; } >"$keys/env"
case $cfg in
  split) files="-f docker-compose.split.yml -f tools/load-tests/compose.bench.split.yml -f tools/load-tests/compose.noisy.split.yml"; net=whbench_egress_net; prof=none;;
  *) files="-f docker-compose.yml -f tools/load-tests/compose.bench.yml -f tools/load-tests/compose.run4.yml"; net=whbench_default; prof=$cfg;;
esac
dc() { docker compose -p whbench --profile $prof --env-file "$keys/env" $files "$@"; }
trap 'dc down -v --remove-orphans >/dev/null 2>&1 || true; rm -rf "$keys"' EXIT
k6() { n=$1; shift; docker run --rm --network $net -v "$R/tools/load-tests:/s:ro" "$@" grafana/k6:2.4.0 run /s/ingest.js >"$out/$n.k6" 2>&1 || echo "k6 $n rc=$?"; }
tenant() { grep -o 'ten_[0-9A-Z]*' "$out/$1.k6" | head -1; }
psql() { dc exec -T postgres psql -U webhook_bootstrap -d webhooks "$@"; }
broker() { [ "$cfg" = kafka ] || return 0; { dc ps kafka --format '{{.Status}}'; psql -tAc "SELECT 'written '||pg_sequence_last_value(pg_get_serial_sequence('job_outbox','seq')::regclass)||' unpublished '||(SELECT count(*) FROM job_outbox)"; dc exec -T kafka /opt/kafka/bin/kafka-consumer-groups.sh --bootstrap-server kafka:29092 --describe --group webhook-workers 2>/dev/null | awk '$4 ~ /^[0-9]+$/ {c+=$4} $5 ~ /^[0-9]+$/ {e+=$5} END {print "consumed " c+0 " published " e+0}'; } >"$out/$1.broker" 2>&1; }
figures() { broker "$1"; psql -v since="$since" -v tenant="$(tenant $1)" -f - <tools/load-tests/delivery.sql >"$out/$1.sql.txt" 2>&1; }
drained() { i=0; while [ $i -lt ${2:-60} ] && [ "$(psql -tAc "SELECT count(*) FROM delivery_jobs WHERE tenant_id='$(tenant $1)' AND status IN ('pending','retrying','in_flight')")" != 0 ]; do i=$((i+1)); sleep 1; done; }
fresh() { dc down -v --remove-orphans >/dev/null 2>&1; dc up -d --scale worker=4 >/dev/null 2>&1
  j=0; until docker run --rm --network $net caddy:2.11-alpine wget -qO- http://caddy:8080/readyz >/dev/null 2>&1; do j=$((j+1)); [ $j -lt 120 ] || { echo "stack not ready"; dc ps -a; exit 1; }; sleep 1; done
  until [ "$(docker ps -q -f name=whbench-worker -f health=healthy | wc -l)" -ge 4 ]; do j=$((j+1)); [ $j -lt 240 ] || { echo "workers not healthy"; exit 1; }; sleep 1; done
  if [ "$cfg" = kafka ]; then k=0; until dc logs kafka 2>&1 | grep -q 'Kafka Server started'; do k=$((k+1)); [ $k -lt 60 ] || { echo 'broker not started'; exit 1; }; sleep 1; done; fi
  since=$(psql -tAc "SELECT now()"); echo "[$(date +%T)] $cfg $1"; }
dc build -q >/dev/null 2>&1
fresh lag;   k6 lag -e RATE=5 -e DURATION=2m; drained lag; figures lag
fresh noisy; k6 noisyA -e EMAIL=a@example.com -e RATE=50 -e DURATION=150s -e RECEIVER=http://203.0.114.11:9000/fail & a=$!; sleep 15
  k6 noisyB -e EMAIL=b@example.com -e RATE=5 -e DURATION=2m; docker stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}' >"$out/noisy.stats"; wait $a; drained noisyB; figures noisyB
fresh kill;  (sleep 60; docker kill -s KILL whbench-worker-1 >/dev/null) & k6 kill -e RATE=20 -e DURATION=3m; wait; drained kill 150; figures kill
  psql -v since="$since" -v tenant="$(tenant kill)" -f - <tools/load-tests/recovery.sql >"$out/kill.recovery.txt" 2>&1
fresh peak;  (sleep 60; docker stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}' >"$out/peak.stats") & k6 peak -e RATE=500 -e DURATION=2m; wait; figures peak
fresh sustained; (sleep 300; docker stats --no-stream --format '{{.Name}} {{.CPUPerc}} {{.MemUsage}}' >"$out/sustained.stats") & k6 sustained -e RATE=100 -e DURATION=10m; wait; figures sustained
echo "[$(date +%T)] $cfg done"
