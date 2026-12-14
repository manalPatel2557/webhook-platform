#!/bin/sh
# One backup run (DR-11, design C.5.8): pg_dump, encrypt with age, copy to physically separate
# storage, keep the newest seven in each place. Reads libpq's PGHOST, PGUSER, PGPASSWORD and
# PGDATABASE; BACKUP_AGE_RECIPIENT (an age public key: the private key never sits here); and
# BACKUP_OFFSITE_DIR, the host folder on separate storage that Compose mounts at /backups/offsite.
set -eu -o pipefail
: "${BACKUP_AGE_RECIPIENT:?set BACKUP_AGE_RECIPIENT (an age public key) in .env}"
: "${BACKUP_OFFSITE_DIR:?set BACKUP_OFFSITE_DIR (physically separate storage, DR-11) in .env}"
LOCAL=${BACKUP_LOCAL:-/backups/local}
OFFSITE=${BACKUP_OFFSITE:-/backups/offsite}
KEEP=7  # one a day: seven days (DR-11)

# the operator creates .offsite on the separate storage: an unmounted drive leaves an empty local
# folder behind the bind mount, and copies must not land on this machine unnoticed
[ -e "$OFFSITE/.offsite" ] || { echo "no $OFFSITE/.offsite: is the separate storage mounted?" >&2; exit 1; }
# a run killed by SIGKILL (docker stop, OOM) skips the trap below; one writer, so this is safe
rm -f -- "$LOCAL"/*.part "$OFFSITE"/*.part

name="webhooks-$(date -u +%Y%m%dT%H%M%SZ).dump.age"
# a failed run leaves no half-written file that could pass for a backup
trap 'rm -f "$LOCAL/$name.part" "$OFFSITE/$name.part"' EXIT

pg_dump --format=custom | age --encrypt --recipient "$BACKUP_AGE_RECIPIENT" >"$LOCAL/$name.part"
mv "$LOCAL/$name.part" "$LOCAL/$name"
cp "$LOCAL/$name" "$OFFSITE/$name.part"
mv "$OFFSITE/$name.part" "$OFFSITE/$name"

for dir in "$LOCAL" "$OFFSITE"; do  # names sort by time: drop all but the newest KEEP
  ls -1 "$dir"/webhooks-*.dump.age | sort -r | tail -n +$((KEEP + 1)) | while read -r old; do
    rm -f -- "$old"
  done
done
echo "backup written: $name ($(wc -c <"$LOCAL/$name") bytes)"
