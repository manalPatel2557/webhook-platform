#!/bin/sh
# Restore test, a release gate (DR-11, DR-14, design C.5.8). From the repository root, with the
# stack running and at least one endpoint created:  sh infra/backup/restore-test.sh
# Backs up the live database with a throwaway age key, checks retention and encryption, restores
# into a fresh database, opens every signing secret there with the master key, then drops it.
# The release procedure in docs/operator-guide.md repeats the restore with the real backup and keys.
set -eu
export MSYS_NO_PATHCONV=1  # Git Bash on Windows: keep container paths as written
db=webhooks_restore_test
c="docker compose --profile backup --profile restore"
drop() { $c run --rm --no-deps backup dropdb --if-exists -- "$db" >/dev/null; }
drop
trap drop EXIT
$c run --rm --no-deps -e RESTORE_DB="$db" backup sh /backup/self-test.sh
RESTORE_DB="$db" $c run --rm --no-deps restore-check
echo "PASS restore test"
