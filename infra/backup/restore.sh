#!/bin/sh
# Restores one backup into a new database (DR-11). usage: restore.sh <file.dump.age> <database>
# Reads PGHOST, PGUSER, PGPASSWORD like backup.sh, and BACKUP_AGE_IDENTITY_FILE (the age private
# key, mounted only for the restore). The login roles must already exist: infra/postgres/init-roles.sh
# creates them on a new server. Never touches an existing database: createdb fails first.
set -eu -o pipefail
[ $# -eq 2 ] || { echo "usage: restore.sh <file.dump.age> <database>" >&2; exit 2; }
: "${BACKUP_AGE_IDENTITY_FILE:?set BACKUP_AGE_IDENTITY_FILE (the age private key file)}"
createdb -- "$2"
# a failed restore drops the half-filled database it created, so a retry can start clean
trap '[ $? -eq 0 ] || dropdb --if-exists -- "$2"' EXIT
age --decrypt --identity "$BACKUP_AGE_IDENTITY_FILE" "$1" | pg_restore --exit-on-error --dbname="$2"
echo "restored $(basename "$1") into database $2"
