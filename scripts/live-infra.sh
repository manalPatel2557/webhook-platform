#!/usr/bin/env sh
# Runs backend/tests/integration/db/test_live_infra.py against real Kafka and Valkey with mutual TLS
# (as docker-compose.split.yml runs them) and SeaweedFS with access keys (as docker-compose.yml
# does), each cut off and brought back by Toxiproxy (NFR-SCAL-02, FR-OPS-05, FR-OPS-09, NFR-SEC-08).
# Its own project and throwaway secrets; removes only what it started.
# Run from the repository root:  sh scripts/live-infra.sh      (KEEP=1 leaves it running)
set -eu
export MSYS_NO_PATHCONV=1  # Git Bash on Windows: keep container paths as written
project="whlive-$$"
work=$(mktemp -d)
host_work=$(cd "$work" && (pwd -W 2>/dev/null || pwd))
rand() { od -An -N24 -tx1 /dev/urandom | tr -d ' \n'; }
{
  for v in POSTGRES_PASSWORD WEBHOOK_OWNER_PASSWORD WEBHOOK_APP_PASSWORD WEBHOOK_WORKER_PASSWORD \
    WEBHOOK_CURSOR_KEY WEBHOOK_ARCHIVE_S3_ACCESS_KEY WEBHOOK_ARCHIVE_S3_SECRET_KEY; do echo "$v=$(rand)"; done
  echo "WEBHOOK_MASTER_KEY_FILE=$host_work/env"  # required by the file, used by nothing here
} >"$work/env"
dc() {
  docker compose -p "$project" --profile kafka --env-file "$host_work/env" --project-directory . \
    -f docker-compose.split.yml -f tools/live-infra/compose.yml "$@"
}
cleanup() {
  status=$?
  [ "$status" -eq 0 ] || dc logs --no-color --tail 30 kafka valkey seaweedfs certs 2>/dev/null || true
  if [ "${KEEP:-0}" = 1 ]; then
    echo "kept: project $project, env $work/env"
  else
    dc down -v --remove-orphans --rmi local >/dev/null 2>&1 || true
    rm -rf "$work"
  fi
  exit "$status"
}
trap cleanup EXIT
dc up -d --build --quiet-pull kafka valkey seaweedfs toxiproxy testdb
dc run --rm -T tests
echo "PASS live infrastructure"
