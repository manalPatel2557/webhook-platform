#!/bin/sh
# One backup run (DR-11, design C.5.8): pg_dump, encrypt with age, copy to physically separate
# storage, keep the newest seven in each place. Reads libpq's PGHOST, PGUSER, PGPASSWORD and
# PGDATABASE; BACKUP_AGE_RECIPIENT (an age public key: the private key never sits here); and
# BACKUP_OFFSITE_DIR, the host folder on separate storage that Compose mounts at /backups/offsite.
# DR-13 (V1.1): each tenant's latest audit-chain hash is also exported, outside PostgreSQL, as a
# plain checkpoint file beside the dump, so a rewritten chain shows against an older checkpoint.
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
chain="${name%.dump.age}.audit-chain.tsv"
trap 'rm -f "$LOCAL/$name.part" "$OFFSITE/$name.part" "$LOCAL/$chain.part" "$OFFSITE/$chain.part"' EXIT

# --role: the owner is a plain role and RLS is forced on it, so pg_dump as the owner would fail
pg_dump --format=custom --role=webhook_backup | age --encrypt --recipient "$BACKUP_AGE_RECIPIENT" >"$LOCAL/$name.part"
mv "$LOCAL/$name.part" "$LOCAL/$name"
cp "$LOCAL/$name" "$OFFSITE/$name.part"
mv "$OFFSITE/$name.part" "$OFFSITE/$name"

# DR-13: tenant, hex hash, time; hashes reveal nothing, so the checkpoint is not encrypted
psql --no-psqlrc --tuples-only --no-align --field-separator="$(printf '\t')" \
  --command "SELECT tenant_id, encode(last_hash, 'hex'), updated_at FROM lookup.audit_chain_heads()" \
  >"$LOCAL/$chain.part"
mv "$LOCAL/$chain.part" "$LOCAL/$chain"
cp "$LOCAL/$chain" "$OFFSITE/$chain.part"
mv "$OFFSITE/$chain.part" "$OFFSITE/$chain"

for dir in "$LOCAL" "$OFFSITE"; do  # names sort by time: drop all but the newest KEEP
  for kind in dump.age audit-chain.tsv; do
    ls -1 "$dir"/webhooks-*."$kind" 2>/dev/null | sort -r | tail -n +$((KEEP + 1)) | while read -r old; do
      rm -f -- "$old"
    done
  done
done
echo "backup written: $name ($(wc -c <"$LOCAL/$name") bytes)"
