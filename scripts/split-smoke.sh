#!/usr/bin/env sh
# Starts docker-compose.split.yml as its own project with throwaway secrets, checks mTLS, egress
# isolation, delivery and failure isolation (NFR-SCAL-03, NFR-SEC-07, NFR-SEC-08), then removes
# only what it started. Run from the repository root:  sh scripts/split-smoke.sh
# The front port is 18000 (WEBHOOK_HTTP_PORT). KEEP=1 leaves the stack running.
# QUEUE=kafka runs it with Kafka as the job queue (NFR-SCAL-02).
set -eu
export MSYS_NO_PATHCONV=1  # Git Bash on Windows: keep container paths as written
project="whsplit-smoke-$$"
work=$(mktemp -d)
root=$(pwd -W 2>/dev/null || pwd)
host_work=$(cd "$work" && (pwd -W 2>/dev/null || pwd))
rand() { od -An -N24 -tx1 /dev/urandom | tr -d ' \n'; }
head -c 32 /dev/urandom | base64 >"$work/master.key"
chmod 644 "$work/master.key"  # a Compose file secret keeps the host file's owner and mode
{
  for v in POSTGRES_PASSWORD WEBHOOK_OWNER_PASSWORD WEBHOOK_APP_PASSWORD WEBHOOK_WORKER_PASSWORD \
    WEBHOOK_CURSOR_KEY; do echo "$v=$(rand)"; done
  echo "WEBHOOK_MASTER_KEY_FILE=$host_work/master.key"
  echo "WEBHOOK_QUEUE_BACKEND=${QUEUE:-postgres}"
  echo "WEBHOOK_DEV_MODE=true"  # the receiver speaks plain HTTP
  echo "WEBHOOK_HTTP_PORT=${WEBHOOK_HTTP_PORT:-18000}"
} >"$work/env"
dc() {
  docker compose -p "$project" --profile "${QUEUE:-postgres}" --env-file "$host_work/env" -f docker-compose.split.yml \
    -f tools/load-tests/compose.bench.split.yml "$@"
}
cleanup() {
  status=$?
  [ "$status" -eq 0 ] || dc logs --no-color --tail 25 2>/dev/null || true
  if [ "${KEEP:-0}" = 1 ]; then
    echo "kept: project $project, env $work/env"
  else
    dc down -v --remove-orphans --rmi local >/dev/null 2>&1 || true
    rm -rf "$work"
  fi
  exit "$status"
}
trap cleanup EXIT
probe() { dc run --rm --no-deps -T -v "$root/scripts/split_probe.py:/probe.py:ro" "$@"; }

dc up -d --build --quiet-pull
echo "== certificate files (uid:gid mode)"
dc run --rm --no-deps -T certs python -c '
import os, pathlib
for f in sorted(pathlib.Path("/pki").glob("*/*.key")):
    s = os.stat(f); print(f"{f} {s.st_uid}:{s.st_gid} {s.st_mode & 0o777:o}")
    assert s.st_mode & 0o077 == 0, f
'
echo "== probes"
probe worker python /probe.py >"$work/probe.log" || { grep -v '^STATE ' "$work/probe.log"; exit 1; }
grep -v '^STATE ' "$work/probe.log"
PROBE_STATE=$(sed -n 's/^STATE //p' "$work/probe.log")
export PROBE_STATE
if [ "${QUEUE:-postgres}" = kafka ]; then
  echo "== the outbox went through Kafka"
  n=0
  until [ "$(dc exec -T postgres psql -U webhook_bootstrap -d webhooks -tAc "SELECT
      pg_sequence_last_value(pg_get_serial_sequence('job_outbox', 'seq')::regclass) > 0
      AND NOT EXISTS (SELECT FROM job_outbox)")" = t ]; do
    n=$((n + 1)); [ "$n" -lt 60 ] || { echo "FAIL the outbox is not published"; exit 1; }
    sleep 1
  done
  echo "PASS every pointer was acknowledged by the broker"
fi
echo "== management-api stopped"
dc stop management-api >/dev/null 2>&1
probe -e PROBE_STATE worker python /probe.py isolation
echo "== rerun keeps the certificates"
dc run --rm --no-deps -T certs | grep 'none, all are current'
if dc logs --no-color 2>/dev/null | grep -E 'Traceback|Rate limiter unavailable'; then
  echo "FAIL errors in the logs"; exit 1
fi
echo "PASS split stack"
